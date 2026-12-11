from django.urls import reverse
from rest_framework import serializers

from ..models import Auftrag, Defekt, Defektgruppe, Dokument, Fahrzeug, Fahrzeugtyp

KD_WUENSCHE = [
    "Ölwechsel",
    "Bremsen prüfen",
    "Reifenwechsel Sommer/Winter",
    "Klimaanlage warten",
    "Scheibenwischer erneuern",
    "Flüssigkeiten / AdBlue auffüllen",
    "HU/AU fällig",
    "Beleuchtung prüfen",
]

MAX_FOTOS = 5


class FahrzeugListeSerializer(serializers.ModelSerializer):
    typ_text = serializers.CharField(source="get_typ_display")
    status_text = serializers.CharField(source="get_status_display")
    aktuell_bei = serializers.SerializerMethodField()

    class Meta:
        model = Fahrzeug
        fields = ["id", "typ", "typ_text", "kennzeichen", "hersteller", "modell", "status", "status_text", "aktuell_bei"]

    def get_aktuell_bei(self, obj):
        offen = [n for n in obj.nutzungen.all() if n.ende is None]
        return offen[0].mitarbeiter.anzeigename if offen else None


class DokumentSerializer(serializers.ModelSerializer):
    art_text = serializers.CharField(source="get_art_display")
    url = serializers.SerializerMethodField()
    ist_pdf = serializers.SerializerMethodField()

    class Meta:
        model = Dokument
        fields = ["id", "art", "art_text", "seite", "url", "ist_pdf"]

    def get_url(self, obj):
        return reverse("api-dokument", args=[obj.pk])

    def get_ist_pdf(self, obj):
        return obj.datei.name.lower().endswith(".pdf")


class FahrzeugDetailSerializer(FahrzeugListeSerializer):
    fs_klasse = serializers.StringRelatedField()
    bremsart_text = serializers.CharField(source="get_bremsart_display")
    dokumente = serializers.SerializerMethodField()
    offene_maengel = serializers.SerializerMethodField()

    class Meta(FahrzeugListeSerializer.Meta):
        fields = FahrzeugListeSerializer.Meta.fields + [
            "fin",
            "erstzulassung",
            "zul_gesamtmasse",
            "leergewicht",
            "naechste_hu",
            "fs_klasse",
            "standort",
            "sitzplaetze",
            "anhaengerkupplung",
            "anhaengelast_gebremst",
            "anhaengelast_ungebremst",
            "kraftstoff",
            "km_stand",
            "naechster_kd_km",
            "naechster_kd_datum",
            "bremsart",
            "bremsart_text",
            "achsen",
            "ladeflaeche_laenge_cm",
            "ladeflaeche_breite_cm",
            "reifengroesse",
            "dokumente",
            "offene_maengel",
        ]

    def get_dokumente(self, obj):
        docs = obj.dokumente.filter(art=Dokument.Art.FAHRZEUGSCHEIN)
        return DokumentSerializer(docs, many=True).data

    def get_offene_maengel(self, obj):
        offen = obj.auftraege.exclude(status=Auftrag.Status.ERLEDIGT).select_related("defekt")
        return [
            {"nummer": a.nummer, "text": a.kurztext, "datum": a.erstellt_am, "status": a.get_status_display()}
            for a in offen
        ]


class DefektSerializer(serializers.ModelSerializer):
    class Meta:
        model = Defekt
        fields = ["id", "name", "position_abfragen", "bemerkung_pflicht"]


class DefektgruppeSerializer(serializers.ModelSerializer):
    defekte = serializers.SerializerMethodField()

    class Meta:
        model = Defektgruppe
        fields = ["id", "name", "defekte"]

    def get_defekte(self, obj):
        return DefektSerializer([d for d in obj.defekte.all() if d.aktiv], many=True).data


class AuftragListeSerializer(serializers.ModelSerializer):
    kennzeichen = serializers.CharField(source="fahrzeug.kennzeichen")
    art_text = serializers.CharField(source="get_art_display")
    status_text = serializers.CharField(source="get_status_display")
    text = serializers.CharField(source="kurztext")

    class Meta:
        model = Auftrag
        fields = ["id", "nummer", "art", "art_text", "kennzeichen", "text", "status", "status_text", "dringend", "erstellt_am", "erledigt_am"]


class AuftragAnlegenSerializer(serializers.Serializer):
    art = serializers.ChoiceField(choices=Auftrag.Art.choices)
    fahrzeug = serializers.PrimaryKeyRelatedField(
        queryset=Fahrzeug.objects.exclude(status=Fahrzeug.Status.AUSGEMUSTERT)
    )
    defekt = serializers.PrimaryKeyRelatedField(
        queryset=Defekt.objects.filter(aktiv=True, gruppe__aktiv=True).select_related("gruppe"),
        required=False,
        allow_null=True,
    )
    position = serializers.ChoiceField(choices=Auftrag.Position.choices, required=False, allow_blank=True)
    fahrbereit = serializers.ChoiceField(choices=Auftrag.Fahrbereit.choices, required=False, allow_blank=True)
    km_stand = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=3_000_000)
    bemerkung = serializers.CharField(required=False, allow_blank=True, max_length=4000)
    kd_wuensche = serializers.ListField(
        child=serializers.CharField(max_length=200), required=False, max_length=20
    )
    fotos = serializers.ListField(
        child=serializers.ImageField(), required=False, max_length=MAX_FOTOS, allow_empty=True
    )

    def validate(self, daten):
        fahrzeug = daten["fahrzeug"]
        fehler = {}
        fotos = daten.get("fotos") or []
        if daten["art"] == Auftrag.Art.MANGEL:
            defekt = daten.get("defekt")
            if not defekt:
                fehler["defekt"] = "Bitte den Defekt auswählen."
            elif defekt.gruppe.fahrzeugtyp != fahrzeug.typ:
                fehler["defekt"] = "Der Defekt passt nicht zum Fahrzeugtyp."
            elif defekt.bemerkung_pflicht and not daten.get("bemerkung", "").strip():
                fehler["bemerkung"] = "Bitte den Defekt kurz beschreiben."
            if defekt and defekt.position_abfragen and not daten.get("position"):
                fehler["position"] = "Bitte die Position angeben."
            if not daten.get("fahrbereit"):
                fehler["fahrbereit"] = "Bitte angeben, ob das Fahrzeug fahrbereit ist."
            if not fotos:
                fehler["fotos"] = "Mindestens ein Foto ist Pflicht."
        else:
            if fahrzeug.typ != Fahrzeugtyp.KFZ:
                fehler["fahrzeug"] = "Kundendienst kann nur für KFZ angefordert werden."
            if daten.get("km_stand") is None:
                fehler["km_stand"] = "Bitte den KM-Stand eingeben."
            daten["defekt"] = None
            daten["position"] = ""
            daten["fahrbereit"] = ""
        if len(fotos) > MAX_FOTOS:
            fehler["fotos"] = f"Höchstens {MAX_FOTOS} Fotos."
        if fehler:
            raise serializers.ValidationError(fehler)
        return daten
