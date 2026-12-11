"""Hintergrundjobs (Huey): PDF und Mails, AD-Abgleich, automatische Auflösung."""

import logging

from huey import crontab
from huey.contrib.djhuey import db_periodic_task, db_task

from .models import Auftrag, Mailprotokoll
from .services import mail, nutzung, pdf

log = logging.getLogger(__name__)


@db_task(retries=5, retry_delay=120)
def meldung_verarbeiten(auftrag_id, protokoll_id=None):
    """Erzeugt das PDF und schickt die Meldung. Wiederholt bei Fehlern bis zu 5-mal.

    Das Mailprotokoll wird beim Absenden angelegt, damit Wiederholungen denselben Eintrag nutzen.
    """
    auftrag = Auftrag.objects.select_related("fahrzeug", "melder", "defekt__gruppe").get(pk=auftrag_id)
    inhalt = pdf.bericht_speichern(auftrag)
    if protokoll_id is None:
        log.warning("Keine Empfänger für %s eingetragen.", auftrag.nummer)
        return
    protokoll = Mailprotokoll.objects.get(pk=protokoll_id)
    if protokoll.status != Mailprotokoll.Status.GESENDET:
        mail.meldung_senden(auftrag, protokoll, inhalt)


@db_task(retries=5, retry_delay=120)
def erledigt_mail(auftrag_id, protokoll_id):
    auftrag = Auftrag.objects.select_related("fahrzeug", "melder", "defekt").get(pk=auftrag_id)
    protokoll = Mailprotokoll.objects.get(pk=protokoll_id)
    if protokoll.status != Mailprotokoll.Status.GESENDET:
        mail.erledigt_senden(auftrag, protokoll)


@db_task(retries=3, retry_delay=60)
def bindung_mail(mitarbeiter_id, link, beschreibung):
    from .models import Mitarbeiter

    mail.bindung_senden(Mitarbeiter.objects.get(pk=mitarbeiter_id), link, beschreibung)


@db_task(retries=3, retry_delay=60)
def uebernahme_mail(nutzung_id, mitarbeiter_id):
    from .models import Fahrzeugnutzung, Mitarbeiter

    mail.uebernahme_senden(
        Fahrzeugnutzung.objects.select_related("fahrzeug", "mitarbeiter").get(pk=nutzung_id),
        Mitarbeiter.objects.get(pk=mitarbeiter_id),
    )


@db_periodic_task(crontab(minute="*/5"))
def zuordnungen_aufloesen():
    anzahl = nutzung.faellige_aufloesen()
    if anzahl:
        log.info("%s Fahrzeugzuordnungen automatisch aufgelöst.", anzahl)


@db_periodic_task(crontab(minute="7"))
def ad_abgleich_stuendlich():
    from django.conf import settings

    from .ldap import AdFehler, ad_abgleich

    if not settings.LDAP["URL"]:
        return
    try:
        ad_abgleich()
    except AdFehler as exc:
        log.error("AD-Abgleich: %s", exc)
