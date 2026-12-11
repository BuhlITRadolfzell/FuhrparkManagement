import io
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from fuhrpark.models import Einstellungen, Fahrzeug, Geraet, Mitarbeiter


@pytest.fixture(autouse=True)
def medien(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.APP_BASIS_URL = "https://fuhrpark.test:8443"


@pytest.fixture
def einstellungen(db):
    e = Einstellungen.laden()
    e.empfaenger_1 = "werkstatt@firma.test"
    e.empfaenger_2 = "fuhrpark@firma.test"
    e.empfaenger_3 = "chef@firma.test"
    e.save()
    return e


@pytest.fixture
def mitarbeiter(db):
    return Mitarbeiter.objects.create(
        ad_benutzername="yves", vorname="Yves", name="Muster", e_mail="yves@firma.test", handy="0170 1"
    )


@pytest.fixture
def kollege(db):
    return Mitarbeiter.objects.create(ad_benutzername="anna", vorname="Anna", name="Beispiel", e_mail="anna@firma.test")


def client_fuer(mitarbeiter):
    _, schluessel = Geraet.anlegen(mitarbeiter, "Test")
    c = APIClient()
    c.cookies["fp_geraet"] = schluessel
    return c


@pytest.fixture
def client(mitarbeiter):
    return client_fuer(mitarbeiter)


@pytest.fixture
def kfz(db):
    return Fahrzeug.objects.create(
        typ="kfz", kennzeichen="KN-AB 123", hersteller="VW", modell="Caddy", fin="WVWZZZ1KZAW000001",
        erstzulassung=date(2021, 3, 1), zul_gesamtmasse=2300, naechste_hu=date(2027, 3, 1),
        sitzplaetze=5, kraftstoff="Diesel", km_stand=40000, naechster_kd_km=60000,
        anhaengerkupplung=True, anhaengelast_gebremst=1500, anhaengelast_ungebremst=700,
    )


@pytest.fixture
def anhaenger(db):
    return Fahrzeug.objects.create(
        typ="anhaenger", kennzeichen="KN-X 9", hersteller="Humbaur", modell="HA 752513", fin="WHD00000000000001",
        erstzulassung=date(2019, 5, 1), zul_gesamtmasse=750, leergewicht=180, naechste_hu=date(2027, 5, 1),
        bremsart="ungebremst", achsen=1, ladeflaeche_laenge_cm=251, ladeflaeche_breite_cm=130,
    )


@pytest.fixture
def foto():
    def mache(name="foto.jpg"):
        puffer = io.BytesIO()
        Image.new("RGB", (3000, 2000), (200, 30, 30)).save(puffer, "JPEG")
        return SimpleUploadedFile(name, puffer.getvalue(), content_type="image/jpeg")

    return mache


@pytest.fixture(autouse=True)
def on_commit_sofort(monkeypatch):
    """Tests laufen in einer Transaktion; Hintergrundjobs sollen trotzdem sofort laufen."""
    from django.db import transaction

    monkeypatch.setattr(transaction, "on_commit", lambda func, using=None, robust=False: func())
