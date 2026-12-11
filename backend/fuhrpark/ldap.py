"""Anbindung an das Active Directory.

* ``ad_abgleich()`` liest die Mitglieder der Gruppe "Fuhrpark Mitarbeiter" und pflegt die
  Tabelle Mitarbeiter (läuft stündlich als Hintergrundjob).
* ``AdAdminBackend`` meldet Mitglieder der Gruppe "Fuhrpark Admin" mit Windows-Benutzer
  und Passwort an der Verwaltung an.
"""

import logging
import ssl

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend
from django.db import transaction
from django.utils import timezone

from .models import Mitarbeiter

log = logging.getLogger(__name__)

# Verschachtelte Gruppenmitgliedschaft im AD (LDAP_MATCHING_RULE_IN_CHAIN)
IN_KETTE = "1.2.840.113556.1.4.1941"
ATTRIBUTE = ["sAMAccountName", "givenName", "sn", "displayName", "mail", "mobile", "userAccountControl"]
KONTO_DEAKTIVIERT = 0x2


class AdFehler(Exception):
    pass


def _escape(wert: str) -> str:
    from ldap3.utils.conv import escape_filter_chars

    return escape_filter_chars(wert)


def _server():
    import ldap3

    cfg = settings.LDAP
    if not cfg["URL"]:
        raise AdFehler("LDAP_URL ist nicht gesetzt.")
    tls = None
    if cfg["URL"].startswith("ldaps://"):
        tls = ldap3.Tls(
            validate=ssl.CERT_REQUIRED if cfg["ZERTIFIKAT_PRUEFEN"] else ssl.CERT_NONE
        )
    return ldap3.Server(cfg["URL"], use_ssl=cfg["URL"].startswith("ldaps://"), tls=tls, connect_timeout=10)


def dienst_verbindung():
    import ldap3

    cfg = settings.LDAP
    conn = ldap3.Connection(
        _server(), user=cfg["BIND_DN"], password=cfg["BIND_PASSWORT"], receive_timeout=30
    )
    if not conn.bind():
        raise AdFehler(f"Anmeldung des Dienstkontos fehlgeschlagen: {conn.result.get('description')}")
    return conn


def _wert(eintrag, name):
    wert = eintrag.get(name)
    if isinstance(wert, list):
        wert = wert[0] if wert else ""
    return "" if wert is None else str(wert)


def gruppenmitglieder(conn, gruppen_dn):
    cfg = settings.LDAP
    filt = (
        "(&(objectCategory=person)(objectClass=user)"
        f"(memberOf:{IN_KETTE}:={_escape(gruppen_dn)}))"
    )
    eintraege = conn.extend.standard.paged_search(
        cfg["BASIS_DN"], filt, attributes=ATTRIBUTE, paged_size=500, generator=False
    )
    return [e["attributes"] for e in eintraege if e.get("type") == "searchResEntry"]


def ad_abgleich(verbindung=None):
    """Gleicht die Mitarbeiter mit der AD-Gruppe ab. Gibt eine kurze Statistik zurück."""
    cfg = settings.LDAP
    conn = verbindung or dienst_verbindung()
    eintraege = gruppenmitglieder(conn, cfg["GRUPPE_MITARBEITER"])
    if not eintraege:
        # Lieber nichts tun als alle Mitarbeiter zu sperren, wenn die Abfrage leer ist.
        raise AdFehler("Die Gruppe Fuhrpark Mitarbeiter ist leer oder nicht lesbar; Abgleich abgebrochen.")

    jetzt = timezone.now()
    gesehen = set()
    neu = geaendert = 0
    with transaction.atomic():
        for e in eintraege:
            benutzer = _wert(e, "sAMAccountName").lower()
            if not benutzer:
                continue
            gesehen.add(benutzer)
            uac = int(_wert(e, "userAccountControl") or 0)
            daten = {
                "vorname": _wert(e, "givenName") or _wert(e, "displayName"),
                "name": _wert(e, "sn"),
                "e_mail": _wert(e, "mail"),
                "handy": _wert(e, "mobile"),
                "aktiv": not (uac & KONTO_DEAKTIVIERT),
            }
            ma, angelegt = Mitarbeiter.objects.get_or_create(ad_benutzername=benutzer, defaults=daten)
            if angelegt:
                neu += 1
            else:
                aenderung = {k: v for k, v in daten.items() if getattr(ma, k) != v}
                if aenderung:
                    for k, v in aenderung.items():
                        setattr(ma, k, v)
                    ma.save()
                    geaendert += 1
            Mitarbeiter.objects.filter(pk=ma.pk).update(zuletzt_abgeglichen=jetzt)
        deaktiviert = (
            Mitarbeiter.objects.filter(aktiv=True).exclude(ad_benutzername__in=gesehen).update(aktiv=False)
        )
    statistik = {"gesamt": len(gesehen), "neu": neu, "geaendert": geaendert, "deaktiviert": deaktiviert}
    log.info("AD-Abgleich: %s", statistik)
    return statistik


def _anmeldename(benutzername: str) -> str:
    if "@" in benutzername or "\\" in benutzername:
        return benutzername
    suffix = settings.LDAP["UPN_SUFFIX"]
    return f"{benutzername}@{suffix}" if suffix else benutzername


def _sam(benutzername: str) -> str:
    if "\\" in benutzername:
        return benutzername.split("\\", 1)[1].lower()
    return benutzername.split("@", 1)[0].lower()


def ist_admin(conn, sam):
    cfg = settings.LDAP
    filt = (
        f"(&(objectCategory=person)(objectClass=user)(sAMAccountName={_escape(sam)})"
        f"(memberOf:{IN_KETTE}:={_escape(cfg['GRUPPE_ADMIN'])}))"
    )
    conn.search(cfg["BASIS_DN"], filt, attributes=["givenName", "sn", "mail"])
    if not conn.entries:
        return None
    attrs = conn.entries[0].entry_attributes_as_dict
    return {k: (v[0] if v else "") for k, v in attrs.items()}


class AdAdminBackend(BaseBackend):
    """Anmeldung an der Verwaltung mit AD-Benutzer und Passwort (nur Gruppe Fuhrpark Admin)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password or not settings.LDAP["URL"]:
            return None
        import ldap3

        try:
            benutzer_conn = ldap3.Connection(
                _server(), user=_anmeldename(username), password=password, receive_timeout=15
            )
            if not benutzer_conn.bind():
                return None
            benutzer_conn.unbind()
            sam = _sam(username)
            conn = dienst_verbindung()
            eintrag = ist_admin(conn, sam)
            conn.unbind()
        except Exception:  # Netzwerk- oder Konfigurationsfehler
            log.exception("AD-Anmeldung fehlgeschlagen")
            return None

        User = get_user_model()
        user, _ = User.objects.get_or_create(username=sam)
        if eintrag is None:
            if user.is_staff:
                user.is_staff = user.is_superuser = False
                user.save()
            return None
        user.first_name = str(eintrag.get("givenName", ""))[:150]
        user.last_name = str(eintrag.get("sn", ""))[:150]
        user.email = str(eintrag.get("mail", ""))
        user.is_staff = user.is_superuser = user.is_active = True
        user.set_unusable_password()
        user.save()
        return user

    def get_user(self, user_id):
        User = get_user_model()
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None
