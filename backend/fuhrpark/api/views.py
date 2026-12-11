from django.conf import settings
from django.db import transaction
from django.db.models import Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from ..models import (
    Auftrag,
    Auftragsfoto,
    Auftragsverlauf,
    Bindungsanfrage,
    Defekt,
    Defektgruppe,
    Dokument,
    Einstellungen,
    Fahrzeug,
    Fahrzeugnutzung,
    Mitarbeiter,
)
from ..services import mail as mail_service
from ..services import nutzung as nutzung_service
from ..services.bilder import BildFehler, bild_aufbereiten
from . import serializers as s


class NamenssucheThrottle(AnonRateThrottle):
    scope = "namenssuche"


class BindungThrottle(AnonRateThrottle):
    scope = "bindung"


def _mitarbeiter(request):
    return request.user.mitarbeiter


def _nutzungen_prefetch():
    return Prefetch(
        "nutzungen",
        queryset=Fahrzeugnutzung.objects.filter(ende__isnull=True).select_related("mitarbeiter"),
    )


# ---------------------------------------------------------------------------
# Einrichtung / Gerätebindung
# ---------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([NamenssucheThrottle])
def namenssuche(request):
    q = request.query_params.get("q", "").strip()
    if len(q) < 2:
        return Response([])
    treffer = Mitarbeiter.objects.filter(aktiv=True).exclude(e_mail="")
    for teil in q.split():
        treffer = treffer.filter(Q(vorname__istartswith=teil) | Q(name__istartswith=teil))
    return Response([{"id": m.pk, "name": m.anzeigename} for m in treffer[:10]])


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([BindungThrottle])
def bindung_anfordern(request):
    try:
        mitarbeiter_id = int(request.data.get("mitarbeiter_id"))
    except (TypeError, ValueError):
        return Response({"fehler": "Bitte einen Namen auswählen."}, status=400)
    beschreibung = str(request.data.get("beschreibung", ""))[:200]
    mitarbeiter = Mitarbeiter.objects.filter(pk=mitarbeiter_id, aktiv=True).exclude(e_mail="").first()
    if mitarbeiter:
        from ..tasks import bindung_mail

        _, token = Bindungsanfrage.anlegen(mitarbeiter, beschreibung, ip=request.client_ip or None)
        link = f"{settings.APP_BASIS_URL}{reverse('bindung-bestaetigen', args=[token])}"
        bindung_mail(mitarbeiter.pk, link, beschreibung)
    # Immer dieselbe Antwort, damit niemand Namen ausprobieren kann.
    return Response({"ok": True})


@api_view(["GET"])
def ich(request):
    m = _mitarbeiter(request)
    nutzungen = Fahrzeugnutzung.objects.filter(mitarbeiter=m, ende__isnull=True).select_related("fahrzeug")
    einst = Einstellungen.laden()
    return Response(
        {
            "id": m.pk,
            "vorname": m.vorname,
            "name": m.anzeigename,
            "fahrzeuge": [
                {"id": n.fahrzeug_id, "kennzeichen": n.fahrzeug.kennzeichen, "typ": n.fahrzeug.typ, "seit": n.beginn}
                for n in nutzungen
            ],
            "aufloesung": einst.aufloesung_uhrzeit.strftime("%H:%M"),
        }
    )


@api_view(["POST"])
def abmelden(request):
    request.auth.delete()
    antwort = Response({"ok": True})
    antwort.delete_cookie(settings.GERAET_COOKIE_NAME, path="/", samesite="Strict")
    return antwort


# ---------------------------------------------------------------------------
# Fahrzeuge, Defekte
# ---------------------------------------------------------------------------


@api_view(["GET"])
def fahrzeuge(request):
    qs = Fahrzeug.objects.exclude(status=Fahrzeug.Status.AUSGEMUSTERT).prefetch_related(_nutzungen_prefetch())
    typ = request.query_params.get("typ")
    if typ:
        qs = qs.filter(typ=typ)
    q = Fahrzeug.normalisiere_kennzeichen(request.query_params.get("q", ""))
    if q:
        qs = qs.filter(kennzeichen_suche__contains=q)
    return Response(s.FahrzeugListeSerializer(qs[:50], many=True).data)


@api_view(["GET"])
def fahrzeug_detail(request, pk):
    f = get_object_or_404(
        Fahrzeug.objects.prefetch_related(_nutzungen_prefetch()).select_related("fs_klasse"), pk=pk
    )
    return Response(s.FahrzeugDetailSerializer(f).data)


@api_view(["GET"])
def defektgruppen(request):
    typ = request.query_params.get("typ", "kfz")
    gruppen = Defektgruppe.objects.filter(fahrzeugtyp=typ, aktiv=True).prefetch_related(
        Prefetch("defekte", queryset=Defekt.objects.order_by("reihenfolge", "name"))
    )
    return Response(s.DefektgruppeSerializer(gruppen, many=True).data)


@api_view(["GET"])
def kd_wuensche(request):
    return Response(s.KD_WUENSCHE)


@api_view(["GET"])
def dokument(request, pk):
    doc = get_object_or_404(Dokument, pk=pk, art=Dokument.Art.FAHRZEUGSCHEIN, fahrzeug__isnull=False)
    return FileResponse(doc.datei.open("rb"), as_attachment=False)


# ---------------------------------------------------------------------------
# Aufträge
# ---------------------------------------------------------------------------


@api_view(["GET", "POST"])
def auftraege(request):
    m = _mitarbeiter(request)
    if request.method == "GET":
        qs = Auftrag.objects.filter(melder=m).select_related("fahrzeug", "defekt")[:30]
        return Response(s.AuftragListeSerializer(qs, many=True).data)

    ser = s.AuftragAnlegenSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    d = ser.validated_data
    try:
        bilder = [bild_aufbereiten(f) for f in d.get("fotos") or []]
    except BildFehler as exc:
        return Response({"fotos": [str(exc)]}, status=400)

    fahrzeug = d["fahrzeug"]
    with transaction.atomic():
        auftrag = Auftrag.objects.create(
            art=d["art"],
            fahrzeug=fahrzeug,
            melder=m,
            defekt=d.get("defekt"),
            position=d.get("position", ""),
            fahrbereit=d.get("fahrbereit", ""),
            dringend=d.get("fahrbereit") == Auftrag.Fahrbereit.NEIN,
            km_stand=d.get("km_stand"),
            bemerkung=d.get("bemerkung", "").strip(),
            kd_wuensche=[w.strip() for w in d.get("kd_wuensche", []) if w.strip()],
        )
        for bild in bilder:
            Auftragsfoto.objects.create(auftrag=auftrag, datei=bild)
        Auftragsverlauf.objects.create(
            auftrag=auftrag, neuer_status=auftrag.status, notiz="Gemeldet per App", benutzer=m.anzeigename
        )
        felder = []
        if d.get("km_stand") and (fahrzeug.km_stand or 0) < d["km_stand"]:
            fahrzeug.km_stand = d["km_stand"]
            felder.append("km_stand")
        if auftrag.dringend and fahrzeug.status == Fahrzeug.Status.AKTIV:
            fahrzeug.status = Fahrzeug.Status.GESPERRT
            felder.append("status")
        if felder:
            fahrzeug.save(update_fields=felder)
        protokoll = mail_service.meldung_protokoll(auftrag)

    from ..tasks import meldung_verarbeiten

    transaction.on_commit(lambda: meldung_verarbeiten(auftrag.pk, protokoll.pk if protokoll else None))
    return Response(s.AuftragListeSerializer(auftrag).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# NFC
# ---------------------------------------------------------------------------


def _fahrzeug_per_code(code):
    return get_object_or_404(
        Fahrzeug.objects.exclude(status=Fahrzeug.Status.AUSGEMUSTERT), nfc_code=code.upper()
    )


@api_view(["POST"])
def nfc_uebernehmen(request, code):
    fahrzeug = _fahrzeug_per_code(code)
    m = _mitarbeiter(request)
    nutzung, vorher = nutzung_service.uebernehmen(fahrzeug, m)
    if vorher and Einstellungen.laden().info_bei_uebernahme:
        from ..tasks import uebernahme_mail

        transaction.on_commit(lambda: uebernahme_mail(vorher.pk, m.pk))
    return Response(
        {
            "fahrzeug": s.FahrzeugListeSerializer(
                Fahrzeug.objects.prefetch_related(_nutzungen_prefetch()).get(pk=fahrzeug.pk)
            ).data,
            "seit": nutzung.beginn,
            "vorher": vorher.mitarbeiter.anzeigename if vorher else None,
            "aufloesung": Einstellungen.laden().aufloesung_uhrzeit.strftime("%H:%M"),
        }
    )


@api_view(["POST"])
def zurueckgeben(request, pk):
    fahrzeug = get_object_or_404(Fahrzeug, pk=pk)
    if not nutzung_service.zurueckgeben(fahrzeug, _mitarbeiter(request)):
        raise Http404
    return Response({"ok": True})

