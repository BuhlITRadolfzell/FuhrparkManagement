import re
from datetime import datetime, time

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from fuhrpark.models import (
    Auftrag,
    Bindungsanfrage,
    Defekt,
    Einstellungen,
    Fahrzeug,
    Fahrzeugnutzung,
    Geraet,
)
from fuhrpark.services.nutzung import faellige_aufloesen

from .conftest import client_fuer

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Gerätebindung
# ---------------------------------------------------------------------------


def test_ohne_geraet_gibt_es_401():
    assert APIClient().get("/api/ich").status_code == 401


def test_namenssuche_findet_aktive_mitarbeiter(mitarbeiter, kollege):
    r = APIClient().get("/api/einrichtung/namen", {"q": "yv"})
    assert r.json() == [{"id": mitarbeiter.pk, "name": "Yves Muster"}]
    assert APIClient().get("/api/einrichtung/namen", {"q": "y"}).json() == []


def test_bindung_per_mail_link(mitarbeiter):
    r = APIClient().post("/api/einrichtung/anfordern", {"mitarbeiter_id": mitarbeiter.pk}, format="json")
    assert r.status_code == 200
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["yves@firma.test"]
    link = re.search(r"https://fuhrpark\.test:8443(/e/\S+)", mail.outbox[0].body).group(1)

    browser = Client(enforce_csrf_checks=False)
    # GET (z. B. durch einen Link-Scanner) bindet noch nichts
    assert browser.get(link).status_code == 200
    assert Geraet.objects.count() == 0

    antwort = browser.post(link)
    assert antwort.status_code == 200
    assert Geraet.objects.filter(mitarbeiter=mitarbeiter).count() == 1
    assert browser.cookies["fp_geraet"]["samesite"] == "Strict"

    api = APIClient()
    api.cookies["fp_geraet"] = browser.cookies["fp_geraet"].value
    assert api.get("/api/ich").json()["name"] == "Yves Muster"

    # Link ist nur einmal nutzbar
    assert Client().post(link).status_code == 410


def test_bindung_unbekannter_name_verraet_nichts(db):
    r = APIClient().post("/api/einrichtung/anfordern", {"mitarbeiter_id": 999}, format="json")
    assert r.status_code == 200
    assert mail.outbox == []


def test_abgelaufener_link(mitarbeiter):
    anfrage, token = Bindungsanfrage.anlegen(mitarbeiter)
    anfrage.gueltig_bis = timezone.now() - timezone.timedelta(minutes=1)
    anfrage.save()
    assert Client().post(f"/e/{token}").status_code == 410


def test_gesperrtes_geraet(mitarbeiter, client):
    Geraet.objects.update(gesperrt=True)
    assert client.get("/api/ich").status_code == 401


# ---------------------------------------------------------------------------
# Meldungen
# ---------------------------------------------------------------------------


def _defekt(typ, name="Platt / Luftverlust"):
    return Defekt.objects.get(gruppe__fahrzeugtyp=typ, gruppe__name="Reifen und Räder", name=name)


def test_fahrzeugsuche_nach_kennzeichen(client, kfz, anhaenger):
    r = client.get("/api/fahrzeuge", {"q": "kn ab 12", "typ": "kfz"})
    assert [f["kennzeichen"] for f in r.json()] == ["KN-AB 123"]


def test_maengelmeldung_komplett(client, kfz, einstellungen, foto):
    r = client.post(
        "/api/auftraege",
        {
            "art": "mangel",
            "fahrzeug": kfz.pk,
            "defekt": _defekt("kfz").pk,
            "position": "vl",
            "fahrbereit": "nein",
            "bemerkung": "Nagel im Reifen",
            "fotos": [foto(), foto("b.jpg")],
        },
        format="multipart",
    )
    assert r.status_code == 201, r.json()
    auftrag = Auftrag.objects.get()
    assert auftrag.nummer == f"M-{timezone.localdate().year}-0001"
    assert auftrag.dringend
    assert auftrag.fotos.count() == 2
    with Image.open(auftrag.fotos.first().datei.path) as bild:
        assert max(bild.size) == 2000
    assert auftrag.bericht.name.endswith(".pdf")
    kfz.refresh_from_db()
    assert kfz.status == Fahrzeug.Status.GESPERRT

    assert len(mail.outbox) == 1
    m = mail.outbox[0]
    assert sorted(m.to) == sorted(["werkstatt@firma.test", "fuhrpark@firma.test", "chef@firma.test", "yves@firma.test"])
    assert m.subject.startswith("DRINGEND: Mangel KN-AB 123")
    assert m.attachments[0][0] == f"{auftrag.nummer}.pdf"
    assert m.attachments[0][1][:4] == b"%PDF"
    assert auftrag.mails.get().status == "gesendet"


def test_foto_ist_pflicht(client, kfz):
    r = client.post(
        "/api/auftraege",
        {"art": "mangel", "fahrzeug": kfz.pk, "defekt": _defekt("kfz").pk, "position": "vl", "fahrbereit": "ja"},
        format="multipart",
    )
    assert r.status_code == 400
    assert "fotos" in r.json()


def test_defekt_muss_zum_typ_passen(client, anhaenger, foto):
    r = client.post(
        "/api/auftraege",
        {"art": "mangel", "fahrzeug": anhaenger.pk, "defekt": _defekt("kfz").pk, "position": "vl", "fahrbereit": "ja", "fotos": [foto()]},
        format="multipart",
    )
    assert r.status_code == 400
    assert "defekt" in r.json()


def test_anhaenger_meldung(client, anhaenger, einstellungen, foto):
    r = client.post(
        "/api/auftraege",
        {"art": "mangel", "fahrzeug": anhaenger.pk, "defekt": _defekt("anhaenger").pk, "position": "hl", "fahrbereit": "eingeschraenkt", "fotos": [foto()]},
        format="multipart",
    )
    assert r.status_code == 201
    assert len(mail.outbox) == 1


def test_kundendienst(client, kfz, einstellungen):
    r = client.post(
        "/api/auftraege",
        {"art": "kundendienst", "fahrzeug": kfz.pk, "km_stand": 61000, "kd_wuensche": ["Ölwechsel", "Bremsen prüfen"]},
        format="multipart",
    )
    assert r.status_code == 201, r.json()
    a = Auftrag.objects.get()
    assert a.nummer.startswith("K-")
    assert a.kd_wuensche == ["Ölwechsel", "Bremsen prüfen"]
    kfz.refresh_from_db()
    assert kfz.km_stand == 61000
    assert "Ölwechsel, Bremsen prüfen" in mail.outbox[0].body


def test_kundendienst_nicht_fuer_anhaenger(client, anhaenger):
    r = client.post("/api/auftraege", {"art": "kundendienst", "fahrzeug": anhaenger.pk, "km_stand": 1}, format="multipart")
    assert r.status_code == 400


def test_meine_meldungen_nur_eigene(client, kollege, kfz, einstellungen, foto):
    andere = client_fuer(kollege)
    andere.post("/api/auftraege", {"art": "kundendienst", "fahrzeug": kfz.pk, "km_stand": 5}, format="multipart")
    assert client.get("/api/auftraege").json() == []


# ---------------------------------------------------------------------------
# NFC und Auflösung
# ---------------------------------------------------------------------------


def test_nfc_uebernahme_und_kollege(client, kollege, kfz):
    code = kfz.nfc_code_erneuern()
    r = client.post(f"/api/nfc/{code.lower()}/uebernehmen")
    assert r.status_code == 200
    assert r.json()["fahrzeug"]["aktuell_bei"] == "Yves Muster"

    r2 = client_fuer(kollege).post(f"/api/nfc/{code}/uebernehmen")
    assert r2.json()["vorher"] == "Yves Muster"
    assert Fahrzeugnutzung.objects.filter(ende__isnull=True).get().mitarbeiter == kollege
    assert Fahrzeugnutzung.objects.get(mitarbeiter__vorname="Yves").ende_grund == "uebernommen"


def test_nfc_unbekannter_code(client):
    assert client.post("/api/nfc/XXXXXXXX/uebernehmen").status_code == 404


def test_zurueckgeben(client, kfz):
    client.post(f"/api/nfc/{kfz.nfc_code_erneuern()}/uebernehmen")
    assert client.post(f"/api/fahrzeuge/{kfz.pk}/zurueckgeben").status_code == 200
    assert not Fahrzeugnutzung.objects.filter(ende__isnull=True).exists()


def _lokal(tag, stunde, minute=0):
    return timezone.make_aware(datetime.combine(tag, time(stunde, minute)))


def test_aufloesung_um_17_uhr(mitarbeiter, kfz):
    tag = timezone.localdate()
    Fahrzeugnutzung.objects.create(fahrzeug=kfz, mitarbeiter=mitarbeiter, beginn=_lokal(tag, 8))
    assert faellige_aufloesen(_lokal(tag, 16, 55)) == 0
    assert faellige_aufloesen(_lokal(tag, 17, 0)) == 1
    assert Fahrzeugnutzung.objects.get().ende_grund == "automatisch"


def test_nach_17_uhr_uebernommen_bleibt_bis_zum_naechsten_tag(mitarbeiter, kfz):
    tag = timezone.localdate()
    Fahrzeugnutzung.objects.create(fahrzeug=kfz, mitarbeiter=mitarbeiter, beginn=_lokal(tag, 18))
    assert faellige_aufloesen(_lokal(tag, 18, 5)) == 0
    morgen = tag + timezone.timedelta(days=1)
    assert faellige_aufloesen(_lokal(morgen, 6)) == 1  # verpasster Lauf wird nachgeholt


# ---------------------------------------------------------------------------
# Statusseite und Verwaltung
# ---------------------------------------------------------------------------


def test_statusseite(mitarbeiter, kfz, anhaenger):
    Fahrzeugnutzung.objects.create(fahrzeug=kfz, mitarbeiter=mitarbeiter)
    token = Einstellungen.laden().status_token
    r = Client().get(f"/status/{token}")
    inhalt = r.content.decode()
    assert r.status_code == 200
    assert "Yves Muster" in inhalt and "KN-X 9" in inhalt and "Frei" in inhalt
    assert "yves@firma.test" not in inhalt
    assert r["X-Robots-Tag"] == "noindex, nofollow"
    assert Client().get("/status/falsch").status_code == 404


def test_verwaltung_nur_intern():
    assert Client().get("/verwaltung/", HTTP_X_FORWARDED_FOR="8.8.8.8").status_code == 403
    assert Client().get("/verwaltung/", HTTP_X_FORWARDED_FOR="192.168.1.20").status_code == 302


def test_erledigt_schickt_mail_an_melder(client, kfz, einstellungen, foto, admin_client):
    client.post(
        "/api/auftraege",
        {"art": "mangel", "fahrzeug": kfz.pk, "defekt": _defekt("kfz").pk, "position": "vl", "fahrbereit": "nein", "fotos": [foto()]},
        format="multipart",
    )
    auftrag = Auftrag.objects.get()
    mail.outbox.clear()
    r = admin_client.post(
        f"/verwaltung/fuhrpark/auftrag/{auftrag.pk}/change/",
        {
            "status": "erledigt", "bearbeiter": "Werkstatt", "abschlussnotiz": "Reifen getauscht", "interne_notiz": "",
            **{f"{p}-{k}": v for p in ("fotos", "verlauf", "mails") for k, v in {"TOTAL_FORMS": 0, "INITIAL_FORMS": 0}.items()},
        },
        HTTP_X_FORWARDED_FOR="10.0.0.5",
    )
    assert r.status_code == 302, r.content.decode()[:2000]
    auftrag.refresh_from_db()
    assert auftrag.erledigt_am is not None
    assert [m.to for m in mail.outbox] == [["yves@firma.test"]]
    assert "Reifen getauscht" in mail.outbox[0].body
    kfz.refresh_from_db()
    assert kfz.status == Fahrzeug.Status.AKTIV
