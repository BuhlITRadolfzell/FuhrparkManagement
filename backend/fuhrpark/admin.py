from django import forms
from django.contrib import admin, messages
from django.contrib.auth.models import Group
from django.db import transaction
from django.forms.models import BaseInlineFormSet
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from .models import (
    Auftrag,
    Auftragsfoto,
    Auftragsverlauf,
    Defekt,
    Defektgruppe,
    Dokument,
    Einstellungen,
    Fahrzeug,
    Fahrzeugnutzung,
    Fuehrerscheinklasse,
    Geraet,
    Mailprotokoll,
    Mitarbeiter,
    MitarbeiterKlasse,
)
from .services import mail as mail_service

admin.site.unregister(Group)


def datei_link(art, pk, text="Öffnen"):
    return format_html('<a href="{}" target="_blank">{}</a>', reverse("verwaltung-datei", args=[art, pk]), text)


# ---------------------------------------------------------------------------
# Fahrzeuge
# ---------------------------------------------------------------------------


class FahrzeugscheinFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        vorhanden = any(
            f.cleaned_data and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("datei")
            for f in self.forms
        )
        if not vorhanden:
            raise forms.ValidationError("Bitte mindestens einen Scan des Fahrzeugscheins hochladen.")


class FahrzeugscheinInline(admin.TabularInline):
    model = Dokument
    formset = FahrzeugscheinFormSet
    fk_name = "fahrzeug"
    fields = ["art", "seite", "datei", "ansehen"]
    readonly_fields = ["ansehen"]
    extra = 1
    verbose_name = "Fahrzeugschein-Scan"
    verbose_name_plural = "Fahrzeugschein-Scans (Foto oder PDF, wird in der App angezeigt)"

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        formset.form.base_fields["art"].initial = Dokument.Art.FAHRZEUGSCHEIN
        return formset

    @admin.display(description="")
    def ansehen(self, obj):
        return datei_link("dokument", obj.pk) if obj.pk else ""


@admin.register(Fahrzeug)
class FahrzeugAdmin(admin.ModelAdmin):
    list_display = ["kennzeichen", "typ", "hersteller", "modell", "status", "naechste_hu", "aktuell_bei", "hat_nfc"]
    list_filter = ["typ", "status", "standort"]
    search_fields = ["kennzeichen", "fin", "hersteller", "modell"]
    inlines = [FahrzeugscheinInline]
    readonly_fields = ["nfc_anzeige"]
    actions = ["nfc_code_erzeugen", "zuordnung_beenden"]
    fieldsets = [
        ("Allgemein", {"fields": ["typ", "kennzeichen", "hersteller", "modell", "fin", "erstzulassung", "status", "standort"]}),
        ("Gewichte und Prüfung", {"fields": ["zul_gesamtmasse", "leergewicht", "naechste_hu", "fs_klasse"]}),
        (
            "Nur KFZ",
            {
                "fields": [
                    "sitzplaetze",
                    "kraftstoff",
                    "km_stand",
                    ("anhaengerkupplung", "anhaengelast_gebremst", "anhaengelast_ungebremst"),
                    ("naechster_kd_km", "naechster_kd_datum"),
                ]
            },
        ),
        ("Nur Anhänger", {"fields": ["bremsart", "achsen", ("ladeflaeche_laenge_cm", "ladeflaeche_breite_cm")]}),
        ("Weitere Angaben", {"classes": ["collapse"], "fields": ["reifengroesse", "versicherung", "eigentum", "notizen"]}),
        ("NFC-Tag", {"fields": ["nfc_anzeige"]}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("nutzungen__mitarbeiter")

    @admin.display(description="Aktuell bei")
    def aktuell_bei(self, obj):
        offen = [n for n in obj.nutzungen.all() if n.ende is None]
        return offen[0].mitarbeiter.anzeigename if offen else "–"

    @admin.display(description="NFC", boolean=True)
    def hat_nfc(self, obj):
        return bool(obj.nfc_code)

    @admin.display(description="Tag-Link")
    def nfc_anzeige(self, obj):
        if not obj.pk:
            return "Nach dem Speichern verfügbar."
        if not obj.nfc_code:
            return "Noch kein Code. Aktion „NFC-Code erzeugen“ in der Fahrzeugliste ausführen."
        return format_html(
            '<p><code style="font-size:1.1em">{}</code></p>'
            "<p>Diese Adresse mit einer NFC-App (z. B. NXP TagWriter) als URL auf den Tag schreiben.</p>"
            '<p><img src="{}" alt="QR-Code" style="width:180px;height:180px;background:#fff"></p>',
            obj.nfc_url,
            reverse("nfc-qr", args=[obj.pk]),
        )

    @admin.action(description="NFC-Code erzeugen bzw. erneuern (alter Tag wird ungültig)")
    def nfc_code_erzeugen(self, request, queryset):
        for f in queryset:
            f.nfc_code_erneuern()
        self.message_user(request, f"{queryset.count()} NFC-Code(s) erzeugt. Bitte die Tags neu beschreiben.")

    @admin.action(description="Aktuelle Zuordnung beenden")
    def zuordnung_beenden(self, request, queryset):
        n = 0
        for nutzung in Fahrzeugnutzung.objects.filter(fahrzeug__in=queryset, ende__isnull=True):
            nutzung.beenden(Fahrzeugnutzung.EndeGrund.VERWALTUNG)
            n += 1
        self.message_user(request, f"{n} Zuordnung(en) beendet.")


# ---------------------------------------------------------------------------
# Mitarbeiter
# ---------------------------------------------------------------------------


class KlasseInline(admin.TabularInline):
    model = MitarbeiterKlasse
    extra = 1
    verbose_name_plural = "Führerscheinklassen"


class FuehrerscheinInline(admin.TabularInline):
    model = Dokument
    fk_name = "mitarbeiter"
    fields = ["art", "seite", "datei", "ansehen"]
    readonly_fields = ["ansehen"]
    extra = 1
    verbose_name = "Führerschein-Scan"
    verbose_name_plural = "Führerschein-Scans (nur für Admins sichtbar)"

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        formset.form.base_fields["art"].initial = Dokument.Art.FUEHRERSCHEIN
        return formset

    @admin.display(description="")
    def ansehen(self, obj):
        return datei_link("dokument", obj.pk) if obj.pk else ""


class GeraetInline(admin.TabularInline):
    model = Geraet
    fields = ["beschreibung", "eingerichtet_am", "zuletzt_gesehen", "gesperrt"]
    readonly_fields = ["beschreibung", "eingerichtet_am", "zuletzt_gesehen"]
    extra = 0
    can_delete = True
    verbose_name_plural = "Gebundene Handys (Häkchen „gesperrt“ meldet das Handy ab)"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Mitarbeiter)
class MitarbeiterAdmin(admin.ModelAdmin):
    list_display = ["name", "vorname", "e_mail", "handy", "klassen", "anzahl_geraete", "aktiv"]
    list_filter = ["aktiv", "fuehrerscheinklassen"]
    search_fields = ["name", "vorname", "e_mail", "ad_benutzername"]
    inlines = [KlasseInline, FuehrerscheinInline, GeraetInline]
    fields = ["ad_benutzername", "vorname", "name", "e_mail", "handy", "aktiv", "letzte_fs_kontrolle", "notizen", "zuletzt_abgeglichen"]
    AD_FELDER = ["ad_benutzername", "vorname", "name", "e_mail", "handy", "aktiv"]

    def get_readonly_fields(self, request, obj=None):
        felder = ["zuletzt_abgeglichen"]
        if obj and obj.zuletzt_abgeglichen:
            felder += self.AD_FELDER  # kommen aus dem AD
        return felder

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("fuehrerscheinklassen", "geraete")

    @admin.display(description="Klassen")
    def klassen(self, obj):
        return ", ".join(k.kuerzel for k in obj.fuehrerscheinklassen.all())

    @admin.display(description="Handys")
    def anzahl_geraete(self, obj):
        return sum(1 for g in obj.geraete.all() if not g.gesperrt)


@admin.register(Fuehrerscheinklasse)
class FuehrerscheinklasseAdmin(admin.ModelAdmin):
    list_display = ["kuerzel", "bezeichnung", "reihenfolge"]
    list_editable = ["reihenfolge"]


# ---------------------------------------------------------------------------
# Aufträge
# ---------------------------------------------------------------------------


class FotoInline(admin.TabularInline):
    model = Auftragsfoto
    fields = ["vorschau", "aufgenommen_am"]
    readonly_fields = ["vorschau", "aufgenommen_am"]
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Foto")
    def vorschau(self, obj):
        url = reverse("verwaltung-datei", args=["foto", obj.pk])
        return format_html('<a href="{0}" target="_blank"><img src="{0}" style="max-height:220px"></a>', url)


class VerlaufInline(admin.TabularInline):
    model = Auftragsverlauf
    fields = ["zeitpunkt", "alter_status", "neuer_status", "notiz", "benutzer"]
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class MailInline(admin.TabularInline):
    model = Mailprotokoll
    fields = ["erstellt_am", "art", "empfaenger", "status", "versuche", "letzter_fehler"]
    readonly_fields = fields
    extra = 0
    can_delete = False
    verbose_name_plural = "Mails"

    def has_add_permission(self, request, obj=None):
        return False


class AuftragForm(forms.ModelForm):
    interne_notiz = forms.CharField(
        label="Notiz zum Verlauf", required=False, widget=forms.Textarea(attrs={"rows": 2})
    )

    class Meta:
        model = Auftrag
        fields = ["status", "bearbeiter", "abschlussnotiz"]


@admin.register(Auftrag)
class AuftragAdmin(admin.ModelAdmin):
    form = AuftragForm
    list_display = ["nummer", "art", "kennzeichen", "kurztext", "melder", "status", "dringend", "erstellt_am"]
    list_filter = ["status", "art", "dringend", "fahrzeug__typ", ("erstellt_am", admin.DateFieldListFilter)]
    search_fields = ["nummer", "fahrzeug__kennzeichen", "melder__name", "bemerkung"]
    date_hierarchy = "erstellt_am"
    inlines = [FotoInline, VerlaufInline, MailInline]
    actions = ["als_erledigt", "bericht_neu"]
    readonly_fields = [
        "nummer", "art", "fahrzeug", "melder", "defekt", "position", "fahrbereit", "dringend",
        "km_stand", "bemerkung", "wuensche", "erstellt_am", "erledigt_am", "bericht_link",
    ]
    fieldsets = [
        ("Meldung", {"fields": ["nummer", "art", "fahrzeug", "melder", "erstellt_am", "bericht_link"]}),
        ("Inhalt", {"fields": ["defekt", "position", "fahrbereit", "dringend", "km_stand", "wuensche", "bemerkung"]}),
        ("Bearbeitung", {"fields": ["status", "bearbeiter", "abschlussnotiz", "interne_notiz", "erledigt_am"]}),
    ]

    def has_add_permission(self, request):
        return False  # Aufträge entstehen über die App

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("fahrzeug", "melder", "defekt")

    @admin.display(description="Kennzeichen", ordering="fahrzeug__kennzeichen")
    def kennzeichen(self, obj):
        return obj.fahrzeug.kennzeichen

    @admin.display(description="Thema")
    def kurztext(self, obj):
        return obj.kurztext

    @admin.display(description="Kundendienst-Wünsche")
    def wuensche(self, obj):
        return format_html_join("", "{}<br>", ((w,) for w in obj.kd_wuensche)) or "–"

    @admin.display(description="Bericht")
    def bericht_link(self, obj):
        return datei_link("bericht", obj.pk, "PDF-Bericht öffnen") if obj.pk else ""

    def save_model(self, request, obj, form, change):
        alt = Auftrag.objects.get(pk=obj.pk).status if change else None
        notiz = form.cleaned_data.get("interne_notiz", "")
        benutzer = request.user.get_full_name() or request.user.get_username()
        with transaction.atomic():
            if obj.status == Auftrag.Status.ERLEDIGT and alt != Auftrag.Status.ERLEDIGT:
                obj.erledigt_am = timezone.now()
            elif obj.status != Auftrag.Status.ERLEDIGT:
                obj.erledigt_am = None
            super().save_model(request, obj, form, change)
            if alt != obj.status or notiz:
                Auftragsverlauf.objects.create(
                    auftrag=obj, alter_status=alt or "", neuer_status=obj.status, notiz=notiz, benutzer=benutzer
                )
        if obj.status == Auftrag.Status.ERLEDIGT and alt != Auftrag.Status.ERLEDIGT:
            self._erledigt_folgen(request, obj)

    def _erledigt_folgen(self, request, obj):
        from .tasks import erledigt_mail

        fahrzeug = obj.fahrzeug
        if fahrzeug.status == Fahrzeug.Status.GESPERRT and not fahrzeug.auftraege.filter(
            dringend=True
        ).exclude(status=Auftrag.Status.ERLEDIGT).exists():
            fahrzeug.status = Fahrzeug.Status.AKTIV
            fahrzeug.save(update_fields=["status"])
            messages.info(request, f"{fahrzeug.kennzeichen} ist wieder als aktiv markiert.")
        protokoll = mail_service.erledigt_protokoll(obj)
        if protokoll:
            transaction.on_commit(lambda: erledigt_mail(obj.pk, protokoll.pk))
            messages.info(request, f"{obj.melder.anzeigename} bekommt eine Info-Mail.")

    @admin.action(description="Als erledigt markieren (mit Info-Mail an den Melder)")
    def als_erledigt(self, request, queryset):
        benutzer = request.user.get_full_name() or request.user.get_username()
        for obj in queryset.exclude(status=Auftrag.Status.ERLEDIGT):
            alt = obj.status
            obj.status = Auftrag.Status.ERLEDIGT
            obj.erledigt_am = timezone.now()
            obj.save(update_fields=["status", "erledigt_am"])
            Auftragsverlauf.objects.create(
                auftrag=obj, alter_status=alt, neuer_status=obj.status, benutzer=benutzer
            )
            self._erledigt_folgen(request, obj)

    @admin.action(description="PDF-Bericht neu erzeugen")
    def bericht_neu(self, request, queryset):
        from .services.pdf import bericht_speichern

        for obj in queryset:
            bericht_speichern(obj)
        self.message_user(request, f"{queryset.count()} Bericht(e) neu erzeugt.")


# ---------------------------------------------------------------------------
# Defektkategorien, Nutzungen, Mails, Einstellungen
# ---------------------------------------------------------------------------


class DefektInline(admin.TabularInline):
    model = Defekt
    fields = ["name", "position_abfragen", "bemerkung_pflicht", "reihenfolge", "aktiv"]
    extra = 1


@admin.register(Defektgruppe)
class DefektgruppeAdmin(admin.ModelAdmin):
    list_display = ["name", "fahrzeugtyp", "reihenfolge", "aktiv"]
    list_filter = ["fahrzeugtyp", "aktiv"]
    list_editable = ["reihenfolge", "aktiv"]
    inlines = [DefektInline]


@admin.register(Fahrzeugnutzung)
class FahrzeugnutzungAdmin(admin.ModelAdmin):
    list_display = ["fahrzeug", "mitarbeiter", "beginn", "ende", "ende_grund"]
    list_filter = ["ende_grund", ("beginn", admin.DateFieldListFilter), "fahrzeug__typ"]
    search_fields = ["fahrzeug__kennzeichen", "mitarbeiter__name", "mitarbeiter__vorname"]
    date_hierarchy = "beginn"
    readonly_fields = ["fahrzeug", "mitarbeiter", "beginn", "ende", "ende_grund"]

    def has_add_permission(self, request):
        return False


@admin.register(Mailprotokoll)
class MailprotokollAdmin(admin.ModelAdmin):
    list_display = ["erstellt_am", "art", "betreff", "empfaenger", "status", "versuche"]
    list_filter = ["status", "art"]
    readonly_fields = [f.name for f in Mailprotokoll._meta.fields]

    def has_add_permission(self, request):
        return False


class EinstellungenForm(forms.ModelForm):
    status_link_erneuern = forms.BooleanField(
        label="Status-Link neu erzeugen (alter Link wird sofort ungültig)", required=False
    )

    class Meta:
        model = Einstellungen
        fields = "__all__"


@admin.register(Einstellungen)
class EinstellungenAdmin(admin.ModelAdmin):
    form = EinstellungenForm
    readonly_fields = ["status_link"]
    fieldsets = [
        ("Empfänger der Meldungen", {"fields": ["empfaenger_1", "empfaenger_2", "empfaenger_3", "kopie_an_melder"]}),
        ("Fahrzeugzuordnung", {"fields": ["aufloesung_uhrzeit", "aufloesung_wochenende", "info_bei_uebernahme"]}),
        ("Statusseite (nur für Disponenten, Büro, Geschäftsführung)", {"fields": ["status_link", "status_link_erneuern"]}),
        ("PDF-Bericht", {"fields": ["firmenname", "firmenadresse"]}),
    ]

    @admin.display(description="Status-Link")
    def status_link(self, obj):
        return format_html('<a href="{0}" target="_blank">{0}</a>', obj.status_url)

    def has_add_permission(self, request):
        return not Einstellungen.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        from django.shortcuts import redirect

        return redirect(reverse("admin:fuhrpark_einstellungen_change", args=[Einstellungen.laden().pk]))

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if form.cleaned_data.get("status_link_erneuern"):
            obj.status_token_erneuern()
            messages.warning(request, "Neuer Status-Link erzeugt. Bitte an Disponenten, Büro und GF weitergeben.")


