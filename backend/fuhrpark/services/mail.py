"""Mailversand mit Protokoll. Der eigentliche Versand läuft als Hintergrundjob (tasks.py)."""

from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.utils import timezone

from ..models import Auftrag, Einstellungen, Mailprotokoll


def _senden(protokoll: Mailprotokoll, text: str, anhang=None):
    nachricht = EmailMessage(
        subject=protokoll.betreff,
        body=text,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=protokoll.empfaenger.split(","),
    )
    if anhang:
        nachricht.attach(*anhang)
    protokoll.versuche += 1
    try:
        nachricht.send(fail_silently=False)
    except Exception as exc:
        protokoll.status = Mailprotokoll.Status.FEHLER
        protokoll.letzter_fehler = str(exc)[:2000]
        protokoll.save()
        raise
    protokoll.status = Mailprotokoll.Status.GESENDET
    protokoll.gesendet_am = timezone.now()
    protokoll.letzter_fehler = ""
    protokoll.save()


def meldung_senden(auftrag: Auftrag, protokoll: Mailprotokoll, pdf: bytes):
    text = render_to_string(
        "fuhrpark/mails/meldung.txt", {"a": auftrag, "basis": settings.APP_BASIS_URL}
    )
    _senden(protokoll, text, (f"{auftrag.nummer}.pdf", pdf, "application/pdf"))


def meldung_protokoll(auftrag: Auftrag) -> Mailprotokoll | None:
    einst = Einstellungen.laden()
    empfaenger = list(einst.empfaenger)
    if einst.kopie_an_melder and auftrag.melder.e_mail:
        empfaenger.append(auftrag.melder.e_mail)
    if not empfaenger:
        return None
    art = "Mangel" if auftrag.art == Auftrag.Art.MANGEL else "Kundendienst"
    dringend = "DRINGEND: " if auftrag.dringend else ""
    betreff = f"{dringend}{art} {auftrag.fahrzeug.kennzeichen}: {auftrag.kurztext} [{auftrag.nummer}]"
    return Mailprotokoll.objects.create(
        auftrag=auftrag,
        art=Mailprotokoll.Art.MELDUNG,
        empfaenger=",".join(dict.fromkeys(empfaenger)),
        betreff=betreff[:250],
    )


def erledigt_protokoll(auftrag: Auftrag) -> Mailprotokoll | None:
    if not auftrag.melder.e_mail:
        return None
    return Mailprotokoll.objects.create(
        auftrag=auftrag,
        art=Mailprotokoll.Art.ERLEDIGT,
        empfaenger=auftrag.melder.e_mail,
        betreff=f"Erledigt: {auftrag.fahrzeug.kennzeichen} {auftrag.kurztext} [{auftrag.nummer}]"[:250],
    )


def erledigt_senden(auftrag: Auftrag, protokoll: Mailprotokoll):
    text = render_to_string("fuhrpark/mails/erledigt.txt", {"a": auftrag})
    _senden(protokoll, text)


def bindung_senden(mitarbeiter, link: str, beschreibung: str):
    protokoll = Mailprotokoll.objects.create(
        art=Mailprotokoll.Art.BINDUNG,
        empfaenger=mitarbeiter.e_mail,
        betreff="Fuhrpark-App: Handy bestätigen",
    )
    text = render_to_string(
        "fuhrpark/mails/bindung.txt",
        {
            "m": mitarbeiter,
            "link": link,
            "beschreibung": beschreibung,
            "minuten": settings.GERAET_BINDUNG_LINK_MINUTEN,
        },
    )
    _senden(protokoll, text)


def uebernahme_senden(nutzung, neuer_mitarbeiter):
    vorher = nutzung.mitarbeiter
    if not vorher.e_mail:
        return
    protokoll = Mailprotokoll.objects.create(
        art=Mailprotokoll.Art.UEBERNAHME,
        empfaenger=vorher.e_mail,
        betreff=f"Fuhrpark: {nutzung.fahrzeug.kennzeichen} wurde übernommen",
    )
    text = render_to_string(
        "fuhrpark/mails/uebernahme.txt",
        {"n": nutzung, "neu": neuer_mitarbeiter},
    )
    _senden(protokoll, text)
