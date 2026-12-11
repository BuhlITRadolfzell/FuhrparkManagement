from datetime import date

from django.core.management.base import BaseCommand

from fuhrpark.models import Einstellungen, Fahrzeug, Mitarbeiter


class Command(BaseCommand):
    help = "Legt Beispieldaten zum Ausprobieren an (nicht im Betrieb verwenden)."

    def handle(self, *args, **options):
        Mitarbeiter.objects.get_or_create(
            ad_benutzername="demo", defaults={"vorname": "Demo", "name": "Fahrer", "e_mail": "demo@example.com"}
        )
        Fahrzeug.objects.get_or_create(
            kennzeichen="KN-FP 100",
            defaults=dict(
                typ="kfz", hersteller="VW", modell="Transporter", fin="WV2ZZZ7HZPH000001", erstzulassung=date(2023, 1, 1),
                zul_gesamtmasse=3000, naechste_hu=date(2027, 1, 1), sitzplaetze=3, kraftstoff="Diesel",
                km_stand=25000, naechster_kd_km=30000, anhaengerkupplung=True, anhaengelast_gebremst=2500,
                anhaengelast_ungebremst=750,
            ),
        )
        Fahrzeug.objects.get_or_create(
            kennzeichen="KN-FP 200",
            defaults=dict(
                typ="anhaenger", hersteller="Böckmann", modell="TL-AL 2513", fin="W09000000000000001"[:17],
                erstzulassung=date(2020, 6, 1), zul_gesamtmasse=1300, leergewicht=320, naechste_hu=date(2026, 6, 1),
                bremsart="gebremst", achsen=1, ladeflaeche_laenge_cm=251, ladeflaeche_breite_cm=130,
            ),
        )
        for f in Fahrzeug.objects.filter(nfc_code__isnull=True):
            f.nfc_code_erneuern()
        e = Einstellungen.laden()
        self.stdout.write(f"Statusseite: {e.status_url}")
        for f in Fahrzeug.objects.all():
            self.stdout.write(f"{f.kennzeichen}: {f.nfc_url}")
