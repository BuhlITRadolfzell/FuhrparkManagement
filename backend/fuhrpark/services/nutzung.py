"""Fahrzeugzuordnung per NFC-Tag und automatische Auflösung."""

from django.db import transaction
from django.utils import timezone

from ..models import Einstellungen, Fahrzeug, Fahrzeugnutzung


@transaction.atomic
def uebernehmen(fahrzeug: Fahrzeug, mitarbeiter):
    """Ordnet das Fahrzeug dem Mitarbeiter zu. Gibt (nutzung, vorherige_nutzung) zurück."""
    Fahrzeug.objects.select_for_update().filter(pk=fahrzeug.pk).first()
    offen = Fahrzeugnutzung.objects.filter(fahrzeug=fahrzeug, ende__isnull=True).first()
    if offen and offen.mitarbeiter_id == mitarbeiter.pk:
        return offen, None
    vorher = None
    if offen:
        offen.beenden(Fahrzeugnutzung.EndeGrund.UEBERNOMMEN)
        vorher = offen
    nutzung = Fahrzeugnutzung.objects.create(fahrzeug=fahrzeug, mitarbeiter=mitarbeiter)
    return nutzung, vorher


def zurueckgeben(fahrzeug: Fahrzeug, mitarbeiter) -> bool:
    offen = Fahrzeugnutzung.objects.filter(
        fahrzeug=fahrzeug, mitarbeiter=mitarbeiter, ende__isnull=True
    ).first()
    if not offen:
        return False
    offen.beenden(Fahrzeugnutzung.EndeGrund.ZURUECKGEGEBEN)
    return True


def faellige_aufloesen(jetzt=None) -> int:
    """Beendet alle Zuordnungen, die vor der heutigen Auflösezeit begonnen haben.

    Läuft alle 5 Minuten; dadurch werden auch verpasste Läufe (Server aus) nachgeholt.
    """
    jetzt = jetzt or timezone.now()
    einst = Einstellungen.laden()
    grenze = einst.naechste_aufloesung(jetzt)
    if grenze is None or jetzt < grenze:
        # Vor der heutigen Auflösezeit: Zuordnungen aus Vortagen trotzdem beenden.
        heute_null = timezone.localtime(jetzt).replace(hour=0, minute=0, second=0, microsecond=0)
        offene = Fahrzeugnutzung.objects.filter(ende__isnull=True, beginn__lt=heute_null)
        if not einst.aufloesung_wochenende and timezone.localtime(jetzt).weekday() >= 5:
            # Am Wochenende ohne Auflösung bleiben Zuordnungen bis Montag bestehen.
            return 0
    else:
        offene = Fahrzeugnutzung.objects.filter(ende__isnull=True, beginn__lt=grenze)
    anzahl = 0
    for nutzung in offene:
        nutzung.beenden(Fahrzeugnutzung.EndeGrund.AUTOMATISCH, jetzt)
        anzahl += 1
    return anzahl
