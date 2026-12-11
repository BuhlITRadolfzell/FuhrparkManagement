from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .auth import geraet_cookie_setzen
from .models import (
    Auftrag,
    Auftragsfoto,
    Bindungsanfrage,
    Dokument,
    Einstellungen,
    Fahrzeug,
    Fahrzeugnutzung,
    Geraet,
    hash_wert,
)


@never_cache
@require_http_methods(["GET", "POST"])
def bindung_bestaetigen(request, token):
    """Bestätigungslink aus der Mail.

    GET zeigt nur einen Knopf; erst der POST bindet das Handy. So lösen Link-Scanner in
    Mailprogrammen (z. B. Defender Safe Links) die Bindung nicht versehentlich aus.
    """
    anfrage = (
        Bindungsanfrage.objects.select_related("mitarbeiter")
        .filter(token_hash=hash_wert(token))
        .first()
    )
    if anfrage is None or not anfrage.gueltig or not anfrage.mitarbeiter.aktiv:
        return render(request, "fuhrpark/bindung_ergebnis.html", {"erfolg": False}, status=410)

    if request.method == "GET":
        return render(
            request, "fuhrpark/bindung_bestaetigen.html", {"mitarbeiter": anfrage.mitarbeiter}
        )

    with transaction.atomic():
        anfrage = Bindungsanfrage.objects.select_for_update().get(pk=anfrage.pk)
        if not anfrage.gueltig:
            return render(request, "fuhrpark/bindung_ergebnis.html", {"erfolg": False}, status=410)
        anfrage.eingeloest_am = timezone.now()
        anfrage.save(update_fields=["eingeloest_am"])
        beschreibung = anfrage.beschreibung or _geraet_beschreibung(request)
        geraet, schluessel = Geraet.anlegen(anfrage.mitarbeiter, beschreibung)

    antwort = render(
        request,
        "fuhrpark/bindung_ergebnis.html",
        {"erfolg": True, "mitarbeiter": geraet.mitarbeiter, "weiter": "/"},
    )
    return geraet_cookie_setzen(antwort, schluessel)


def _geraet_beschreibung(request):
    ua = request.META.get("HTTP_USER_AGENT", "")
    if "iPhone" in ua:
        return "iPhone"
    if "Android" in ua:
        return "Android"
    return "Browser"


@never_cache
def statusseite(request, token):
    einst = Einstellungen.laden()
    if not constant_time_compare(token, einst.status_token):
        raise Http404
    fahrzeuge = list(
        Fahrzeug.objects.exclude(status=Fahrzeug.Status.AUSGEMUSTERT).order_by("typ", "kennzeichen")
    )
    offen = {
        n.fahrzeug_id: n
        for n in Fahrzeugnutzung.objects.filter(ende__isnull=True).select_related("mitarbeiter")
    }
    gruppen = []
    for typ, titel in (("kfz", "KFZ"), ("anhaenger", "Anhänger")):
        zeilen = []
        for f in (f for f in fahrzeuge if f.typ == typ):
            nutzung = offen.get(f.pk)
            if f.status in (Fahrzeug.Status.WERKSTATT, Fahrzeug.Status.GESPERRT):
                klasse, text = f.status, f.get_status_display()
                if nutzung:
                    text += f" – bei {nutzung.mitarbeiter.anzeigename}"
            elif nutzung:
                klasse, text = "vergeben", nutzung.mitarbeiter.anzeigename
            else:
                klasse, text = "frei", "Frei"
            zeilen.append({"fahrzeug": f, "nutzung": nutzung, "klasse": klasse, "text": text})
        if zeilen:
            gruppen.append({"titel": titel, "zeilen": zeilen})
    antwort = render(
        request,
        "fuhrpark/status.html",
        {
            "gruppen": gruppen,
            "jetzt": timezone.localtime(),
            "heute": timezone.localdate().strftime("%Y%m%d"),
            "vergeben": len(offen),
            "gesamt": len(fahrzeuge),
        },
    )
    antwort["X-Robots-Tag"] = "noindex, nofollow"
    antwort["Referrer-Policy"] = "no-referrer"
    return antwort


# ---------------------------------------------------------------------------
# Dateien für die Verwaltung (nur angemeldete Admins)
# ---------------------------------------------------------------------------


@staff_member_required
def verwaltung_datei(request, art, pk):
    if art == "dokument":
        feld = get_object_or_404(Dokument, pk=pk).datei
    elif art == "foto":
        feld = get_object_or_404(Auftragsfoto, pk=pk).datei
    elif art == "bericht":
        auftrag = get_object_or_404(Auftrag, pk=pk)
        if not auftrag.bericht:
            from .services.pdf import bericht_speichern

            bericht_speichern(auftrag)
        feld = auftrag.bericht
    else:
        raise Http404
    if not feld:
        raise Http404
    return FileResponse(feld.open("rb"), as_attachment=False)


@staff_member_required
def nfc_qr(request, pk):
    import qrcode
    import qrcode.image.svg

    fahrzeug = get_object_or_404(Fahrzeug, pk=pk)
    if not fahrzeug.nfc_code:
        raise Http404
    bild = qrcode.make(fahrzeug.nfc_url, image_factory=qrcode.image.svg.SvgPathImage, box_size=12)
    return HttpResponse(bild.to_string(encoding="unicode"), content_type="image/svg+xml")
