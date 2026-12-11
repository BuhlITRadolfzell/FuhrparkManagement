from types import SimpleNamespace

import pytest

from fuhrpark.ldap import AdFehler, ad_abgleich
from fuhrpark.models import Mitarbeiter

pytestmark = pytest.mark.django_db


def fake_verbindung(eintraege):
    def paged_search(*args, **kwargs):
        return [{"type": "searchResEntry", "attributes": e} for e in eintraege]

    return SimpleNamespace(extend=SimpleNamespace(standard=SimpleNamespace(paged_search=paged_search)))


def ad_eintrag(sam, vorname, name, mail, uac=512):
    return {"sAMAccountName": sam, "givenName": vorname, "sn": name, "mail": mail, "mobile": "", "userAccountControl": uac}


def test_abgleich_legt_an_aendert_und_deaktiviert():
    Mitarbeiter.objects.create(ad_benutzername="alt", vorname="Ex", name="Kollege")
    stat = ad_abgleich(fake_verbindung([
        ad_eintrag("YVES", "Yves", "Muster", "yves@firma.test"),
        ad_eintrag("anna", "Anna", "Beispiel", "anna@firma.test", uac=514),  # im AD deaktiviert
    ]))
    assert stat == {"gesamt": 2, "neu": 2, "geaendert": 0, "deaktiviert": 1}
    assert Mitarbeiter.objects.get(ad_benutzername="yves").e_mail == "yves@firma.test"
    assert not Mitarbeiter.objects.get(ad_benutzername="anna").aktiv
    assert not Mitarbeiter.objects.get(ad_benutzername="alt").aktiv

    stat = ad_abgleich(fake_verbindung([ad_eintrag("yves", "Yves", "Neu", "yves@firma.test")]))
    assert stat["geaendert"] == 1
    assert Mitarbeiter.objects.get(ad_benutzername="yves").name == "Neu"


def test_leere_gruppe_bricht_ab():
    Mitarbeiter.objects.create(ad_benutzername="yves", vorname="Yves", name="Muster")
    with pytest.raises(AdFehler):
        ad_abgleich(fake_verbindung([]))
    assert Mitarbeiter.objects.get().aktiv
