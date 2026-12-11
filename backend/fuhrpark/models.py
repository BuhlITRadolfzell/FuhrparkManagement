import hashlib
import secrets
import uuid
from datetime import datetime, time

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone


def neues_geheimnis(laenge=32):
    return secrets.token_urlsafe(laenge)


def hash_wert(wert: str) -> str:
    return hashlib.sha256(wert.encode()).hexdigest()


def neuer_nfc_code():
    # 8 Zeichen ohne verwechselbare Zeichen, z. B. 7KQ2X9MB
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))


def upload_pfad(prefix):
    def pfad(instance, filename):
        endung = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
        return f"{prefix}/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.{endung}"

    pfad.__name__ = f"upload_pfad_{prefix}"
    return pfad


# Django kann lokale Funktionen nicht für Migrationen serialisieren, daher feste Funktionen.
def pfad_dokument(instance, filename):
    return upload_pfad("dokumente")(instance, filename)


def pfad_foto(instance, filename):
    return upload_pfad("fotos")(instance, filename)


def pfad_bericht(instance, filename):
    return upload_pfad("berichte")(instance, filename)


# ---------------------------------------------------------------------------
# Mitarbeiter
# ---------------------------------------------------------------------------


class Fuehrerscheinklasse(models.Model):
    kuerzel = models.CharField(max_length=10, unique=True)
    bezeichnung = models.CharField(max_length=100, blank=True)
    reihenfolge = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["reihenfolge", "kuerzel"]
        verbose_name = "Führerscheinklasse"
        verbose_name_plural = "Führerscheinklassen"

    def __str__(self):
        return self.kuerzel


class Mitarbeiter(models.Model):
    """Mitarbeiter aus der AD-Gruppe "Fuhrpark Mitarbeiter" (per Abgleich gepflegt)."""

    ad_benutzername = models.CharField("AD-Benutzername", max_length=150, unique=True)
    vorname = models.CharField(max_length=100)
    name = models.CharField(max_length=100)
    e_mail = models.EmailField("E-Mail", blank=True)
    handy = models.CharField(max_length=50, blank=True)
    aktiv = models.BooleanField(default=True, help_text="Wird beim AD-Abgleich gesetzt.")
    fuehrerscheinklassen = models.ManyToManyField(
        Fuehrerscheinklasse, through="MitarbeiterKlasse", blank=True
    )
    letzte_fs_kontrolle = models.DateField("Letzte Führerscheinkontrolle", null=True, blank=True)
    notizen = models.TextField(blank=True)
    zuletzt_abgeglichen = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["name", "vorname"]
        verbose_name = "Mitarbeiter"
        verbose_name_plural = "Mitarbeiter"

    def __str__(self):
        return self.anzeigename

    @property
    def anzeigename(self):
        return f"{self.vorname} {self.name}".strip()


class MitarbeiterKlasse(models.Model):
    mitarbeiter = models.ForeignKey(Mitarbeiter, on_delete=models.CASCADE)
    klasse = models.ForeignKey(Fuehrerscheinklasse, on_delete=models.PROTECT)
    gueltig_bis = models.DateField(
        null=True, blank=True, help_text="Nur bei befristeten Klassen (C1, C, CE …)."
    )

    class Meta:
        unique_together = [("mitarbeiter", "klasse")]
        verbose_name = "Führerscheinklasse des Mitarbeiters"
        verbose_name_plural = "Führerscheinklassen des Mitarbeiters"

    def __str__(self):
        return f"{self.mitarbeiter}: {self.klasse}"


class Geraet(models.Model):
    """Ein an einen Mitarbeiter gebundenes Handy (Geräteschlüssel im Cookie)."""

    mitarbeiter = models.ForeignKey(Mitarbeiter, on_delete=models.CASCADE, related_name="geraete")
    schluessel_hash = models.CharField(max_length=64, unique=True, editable=False)
    beschreibung = models.CharField(max_length=200, blank=True)
    eingerichtet_am = models.DateTimeField(auto_now_add=True)
    zuletzt_gesehen = models.DateTimeField(null=True, blank=True)
    gesperrt = models.BooleanField(default=False)

    class Meta:
        ordering = ["-eingerichtet_am"]
        verbose_name = "Gerät"
        verbose_name_plural = "Geräte"

    def __str__(self):
        return f"{self.mitarbeiter} – {self.beschreibung or 'Handy'}"

    @classmethod
    def anlegen(cls, mitarbeiter, beschreibung=""):
        schluessel = neues_geheimnis(32)
        geraet = cls.objects.create(
            mitarbeiter=mitarbeiter,
            schluessel_hash=hash_wert(schluessel),
            beschreibung=beschreibung[:200],
        )
        return geraet, schluessel


class Bindungsanfrage(models.Model):
    """Einmal-Link per E-Mail, um ein Handy an einen Mitarbeiter zu binden."""

    mitarbeiter = models.ForeignKey(Mitarbeiter, on_delete=models.CASCADE)
    token_hash = models.CharField(max_length=64, unique=True)
    beschreibung = models.CharField(max_length=200, blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)
    gueltig_bis = models.DateTimeField()
    eingeloest_am = models.DateTimeField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "Bindungsanfrage"
        verbose_name_plural = "Bindungsanfragen"

    @classmethod
    def anlegen(cls, mitarbeiter, beschreibung="", ip=None):
        token = neues_geheimnis(32)
        anfrage = cls.objects.create(
            mitarbeiter=mitarbeiter,
            token_hash=hash_wert(token),
            beschreibung=beschreibung[:200],
            gueltig_bis=timezone.now()
            + timezone.timedelta(minutes=settings.GERAET_BINDUNG_LINK_MINUTEN),
            ip=ip,
        )
        return anfrage, token

    @property
    def gueltig(self):
        return self.eingeloest_am is None and timezone.now() < self.gueltig_bis


# ---------------------------------------------------------------------------
# Fahrzeuge
# ---------------------------------------------------------------------------


class Fahrzeugtyp(models.TextChoices):
    KFZ = "kfz", "KFZ"
    ANHAENGER = "anhaenger", "Anhänger"


class Fahrzeug(models.Model):
    class Status(models.TextChoices):
        AKTIV = "aktiv", "Aktiv"
        WERKSTATT = "werkstatt", "In Werkstatt"
        GESPERRT = "gesperrt", "Gesperrt"
        AUSGEMUSTERT = "ausgemustert", "Ausgemustert"

    class Bremsart(models.TextChoices):
        GEBREMST = "gebremst", "Gebremst"
        UNGEBREMST = "ungebremst", "Ungebremst"

    typ = models.CharField(max_length=10, choices=Fahrzeugtyp.choices)
    kennzeichen = models.CharField(max_length=20, unique=True)
    kennzeichen_suche = models.CharField(max_length=20, editable=False, db_index=True)
    hersteller = models.CharField(max_length=100)
    modell = models.CharField("Modell/Typ", max_length=100)
    fin = models.CharField("Fahrzeug-Ident-Nr. (FIN)", max_length=17)
    erstzulassung = models.DateField()
    zul_gesamtmasse = models.PositiveIntegerField("Zulässige Gesamtmasse (kg)")
    leergewicht = models.PositiveIntegerField("Leergewicht (kg)", null=True, blank=True)
    naechste_hu = models.DateField("Nächste HU", help_text="Monat/Jahr, Tag beliebig (z. B. 1.)")
    fs_klasse = models.ForeignKey(
        Fuehrerscheinklasse,
        verbose_name="Benötigte Führerscheinklasse",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.AKTIV)
    standort = models.CharField("Standort/Abteilung", max_length=100, blank=True)

    # Nur KFZ
    sitzplaetze = models.PositiveSmallIntegerField(null=True, blank=True)
    anhaengerkupplung = models.BooleanField("Anhängerkupplung", default=False)
    anhaengelast_gebremst = models.PositiveIntegerField(
        "Anhängelast gebremst (kg)", null=True, blank=True
    )
    anhaengelast_ungebremst = models.PositiveIntegerField(
        "Anhängelast ungebremst (kg)", null=True, blank=True
    )
    kraftstoff = models.CharField("Kraftstoff/Antrieb", max_length=50, blank=True)
    km_stand = models.PositiveIntegerField("KM-Stand", null=True, blank=True)
    naechster_kd_km = models.PositiveIntegerField("Nächster Kundendienst bei KM", null=True, blank=True)
    naechster_kd_datum = models.DateField("Nächster Kundendienst am", null=True, blank=True)

    # Nur Anhänger
    bremsart = models.CharField(max_length=10, choices=Bremsart.choices, blank=True)
    achsen = models.PositiveSmallIntegerField(null=True, blank=True)
    ladeflaeche_laenge_cm = models.PositiveIntegerField("Ladefläche Länge (cm)", null=True, blank=True)
    ladeflaeche_breite_cm = models.PositiveIntegerField("Ladefläche Breite (cm)", null=True, blank=True)

    # Optional
    reifengroesse = models.CharField("Reifengröße", max_length=50, blank=True)
    versicherung = models.CharField(max_length=200, blank=True)
    eigentum = models.CharField("Leasing/Eigentum", max_length=200, blank=True)
    notizen = models.TextField(blank=True)

    nfc_code = models.CharField(
        "NFC-Tag-Code", max_length=16, unique=True, null=True, blank=True, editable=False
    )

    class Meta:
        ordering = ["typ", "kennzeichen"]
        verbose_name = "Fahrzeug / Anhänger"
        verbose_name_plural = "Fahrzeuge und Anhänger"

    def __str__(self):
        return f"{self.kennzeichen} ({self.hersteller} {self.modell})"

    @staticmethod
    def normalisiere_kennzeichen(wert: str) -> str:
        return "".join(ch for ch in wert.upper() if ch.isalnum())

    def clean(self):
        fehler = {}
        if self.typ == Fahrzeugtyp.KFZ:
            for feld in ("sitzplaetze", "km_stand"):
                if getattr(self, feld) in (None, ""):
                    fehler[feld] = "Pflichtfeld bei KFZ."
            if not self.kraftstoff:
                fehler["kraftstoff"] = "Pflichtfeld bei KFZ."
            if self.anhaengerkupplung and self.anhaengelast_gebremst is None:
                fehler["anhaengelast_gebremst"] = "Bitte Anhängelast angeben."
            if not self.naechster_kd_km and not self.naechster_kd_datum:
                fehler["naechster_kd_datum"] = "Bitte KM-Stand oder Datum für den nächsten Kundendienst angeben."
        elif self.typ == Fahrzeugtyp.ANHAENGER:
            if not self.bremsart:
                fehler["bremsart"] = "Pflichtfeld bei Anhängern."
            for feld in ("achsen", "leergewicht", "ladeflaeche_laenge_cm", "ladeflaeche_breite_cm"):
                if getattr(self, feld) in (None, ""):
                    fehler[feld] = "Pflichtfeld bei Anhängern."
        if self.fin and len(self.fin) != 17:
            fehler["fin"] = "Die FIN hat 17 Zeichen."
        if fehler:
            raise ValidationError(fehler)

    def save(self, *args, **kwargs):
        self.kennzeichen = self.kennzeichen.strip().upper()
        self.kennzeichen_suche = self.normalisiere_kennzeichen(self.kennzeichen)
        self.fin = self.fin.strip().upper()
        super().save(*args, **kwargs)

    def nfc_code_erneuern(self):
        while True:
            code = neuer_nfc_code()
            if not Fahrzeug.objects.filter(nfc_code=code).exists():
                break
        self.nfc_code = code
        self.save(update_fields=["nfc_code"])
        return code

    @property
    def nfc_url(self):
        if not self.nfc_code:
            return ""
        return f"{settings.APP_BASIS_URL}/f/{self.nfc_code}"

    @property
    def aktuelle_nutzung(self):
        return self.nutzungen.filter(ende__isnull=True).select_related("mitarbeiter").first()


class Dokument(models.Model):
    class Art(models.TextChoices):
        FAHRZEUGSCHEIN = "fahrzeugschein", "Fahrzeugschein"
        FUEHRERSCHEIN = "fuehrerschein", "Führerschein"
        SONSTIGES = "sonstiges", "Sonstiges"

    art = models.CharField(max_length=20, choices=Art.choices)
    datei = models.FileField(upload_to=pfad_dokument)
    seite = models.CharField(max_length=30, blank=True, help_text="z. B. Vorderseite, Rückseite")
    fahrzeug = models.ForeignKey(
        Fahrzeug, null=True, blank=True, on_delete=models.CASCADE, related_name="dokumente"
    )
    mitarbeiter = models.ForeignKey(
        Mitarbeiter, null=True, blank=True, on_delete=models.CASCADE, related_name="dokumente"
    )
    hochgeladen_am = models.DateTimeField(auto_now_add=True)
    hochgeladen_von = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["art", "seite"]
        verbose_name = "Dokument"
        verbose_name_plural = "Dokumente"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(fahrzeug__isnull=False, mitarbeiter__isnull=True)
                    | models.Q(fahrzeug__isnull=True, mitarbeiter__isnull=False)
                ),
                name="dokument_genau_ein_bezug",
            )
        ]

    def __str__(self):
        return f"{self.get_art_display()} {self.seite}".strip()


# ---------------------------------------------------------------------------
# Defektkategorien
# ---------------------------------------------------------------------------


class Defektgruppe(models.Model):
    fahrzeugtyp = models.CharField(max_length=10, choices=Fahrzeugtyp.choices)
    name = models.CharField(max_length=100)
    reihenfolge = models.PositiveSmallIntegerField(default=0)
    aktiv = models.BooleanField(default=True)

    class Meta:
        ordering = ["fahrzeugtyp", "reihenfolge", "name"]
        unique_together = [("fahrzeugtyp", "name")]
        verbose_name = "Defektgruppe"
        verbose_name_plural = "Defektgruppen"

    def __str__(self):
        return f"{self.get_fahrzeugtyp_display()}: {self.name}"


class Defekt(models.Model):
    gruppe = models.ForeignKey(Defektgruppe, on_delete=models.CASCADE, related_name="defekte")
    name = models.CharField(max_length=150)
    position_abfragen = models.BooleanField(
        default=False, help_text="Fragt z. B. vorne links / hinten rechts ab."
    )
    bemerkung_pflicht = models.BooleanField(default=False)
    reihenfolge = models.PositiveSmallIntegerField(default=0)
    aktiv = models.BooleanField(default=True)

    class Meta:
        ordering = ["gruppe", "reihenfolge", "name"]
        verbose_name = "Defekt"
        verbose_name_plural = "Defekte"

    def __str__(self):
        return f"{self.gruppe.name} – {self.name}"


# ---------------------------------------------------------------------------
# Aufträge
# ---------------------------------------------------------------------------


class Auftrag(models.Model):
    class Art(models.TextChoices):
        MANGEL = "mangel", "Mängelmeldung"
        KUNDENDIENST = "kundendienst", "Kundendienst-Anforderung"

    class Status(models.TextChoices):
        NEU = "neu", "Neu"
        IN_BEARBEITUNG = "in_bearbeitung", "In Bearbeitung"
        DIENSTLEISTER = "dienstleister", "Beim Dienstleister"
        ERLEDIGT = "erledigt", "Erledigt"

    class Fahrbereit(models.TextChoices):
        JA = "ja", "Ja"
        EINGESCHRAENKT = "eingeschraenkt", "Eingeschränkt"
        NEIN = "nein", "Nein"

    class Position(models.TextChoices):
        VL = "vl", "Vorne links"
        VR = "vr", "Vorne rechts"
        HL = "hl", "Hinten links"
        HR = "hr", "Hinten rechts"
        VORNE = "vorne", "Vorne"
        HINTEN = "hinten", "Hinten"
        LINKS = "links", "Links"
        RECHTS = "rechts", "Rechts"
        INNEN = "innen", "Innen"

    nummer = models.CharField(max_length=20, unique=True, editable=False)
    art = models.CharField(max_length=15, choices=Art.choices)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.NEU)
    fahrzeug = models.ForeignKey(Fahrzeug, on_delete=models.PROTECT, related_name="auftraege")
    melder = models.ForeignKey(
        Mitarbeiter, on_delete=models.PROTECT, related_name="gemeldete_auftraege"
    )
    bearbeiter = models.CharField(max_length=150, blank=True)

    defekt = models.ForeignKey(Defekt, null=True, blank=True, on_delete=models.PROTECT)
    position = models.CharField(max_length=10, choices=Position.choices, blank=True)
    fahrbereit = models.CharField(max_length=15, choices=Fahrbereit.choices, blank=True)
    dringend = models.BooleanField(default=False)
    km_stand = models.PositiveIntegerField("KM-Stand", null=True, blank=True)
    bemerkung = models.TextField(blank=True)
    kd_wuensche = models.JSONField("Kundendienst-Wünsche", default=list, blank=True)

    erstellt_am = models.DateTimeField(auto_now_add=True)
    erledigt_am = models.DateTimeField(null=True, blank=True)
    abschlussnotiz = models.TextField(blank=True)
    bericht = models.FileField(upload_to=pfad_bericht, blank=True)

    class Meta:
        ordering = ["-erstellt_am"]
        verbose_name = "Auftrag"
        verbose_name_plural = "Aufträge"

    def __str__(self):
        return f"{self.nummer} {self.fahrzeug.kennzeichen}"

    @property
    def kurztext(self):
        if self.art == self.Art.MANGEL and self.defekt:
            text = self.defekt.name
            if self.position:
                text += f" ({self.get_position_display()})"
            return text
        if self.art == self.Art.KUNDENDIENST:
            return "Kundendienst"
        return self.get_art_display()

    def save(self, *args, **kwargs):
        if not self.nummer:
            with transaction.atomic():
                self.nummer = self._naechste_nummer()
                super().save(*args, **kwargs)
            return
        super().save(*args, **kwargs)

    def _naechste_nummer(self):
        praefix = "M" if self.art == self.Art.MANGEL else "K"
        jahr = timezone.localdate().year
        start = f"{praefix}-{jahr}-"
        letzte = (
            Auftrag.objects.select_for_update()
            .filter(nummer__startswith=start)
            .order_by("-nummer")
            .values_list("nummer", flat=True)
            .first()
        )
        lfd = int(letzte.rsplit("-", 1)[1]) + 1 if letzte else 1
        return f"{start}{lfd:04d}"


class Auftragsfoto(models.Model):
    auftrag = models.ForeignKey(Auftrag, on_delete=models.CASCADE, related_name="fotos")
    datei = models.ImageField(upload_to=pfad_foto)
    aufgenommen_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "Foto"
        verbose_name_plural = "Fotos"


class Auftragsverlauf(models.Model):
    auftrag = models.ForeignKey(Auftrag, on_delete=models.CASCADE, related_name="verlauf")
    zeitpunkt = models.DateTimeField(auto_now_add=True)
    alter_status = models.CharField(max_length=15, blank=True)
    neuer_status = models.CharField(max_length=15, blank=True)
    notiz = models.TextField(blank=True)
    benutzer = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["zeitpunkt"]
        verbose_name = "Verlaufseintrag"
        verbose_name_plural = "Verlauf"


class Mailprotokoll(models.Model):
    class Art(models.TextChoices):
        MELDUNG = "meldung", "Neue Meldung"
        ERLEDIGT = "erledigt", "Erledigt-Info"
        BINDUNG = "bindung", "Handy-Bestätigung"
        UEBERNAHME = "uebernahme", "Fahrzeug übernommen"

    class Status(models.TextChoices):
        AUSSTEHEND = "ausstehend", "Ausstehend"
        GESENDET = "gesendet", "Gesendet"
        FEHLER = "fehler", "Fehler"

    auftrag = models.ForeignKey(
        Auftrag, null=True, blank=True, on_delete=models.CASCADE, related_name="mails"
    )
    art = models.CharField(max_length=15, choices=Art.choices)
    empfaenger = models.TextField()
    betreff = models.CharField(max_length=250)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.AUSSTEHEND)
    versuche = models.PositiveSmallIntegerField(default=0)
    letzter_fehler = models.TextField(blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)
    gesendet_am = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-erstellt_am"]
        verbose_name = "Mailprotokoll"
        verbose_name_plural = "Mailprotokoll"


# ---------------------------------------------------------------------------
# NFC-Zuordnung
# ---------------------------------------------------------------------------


class Fahrzeugnutzung(models.Model):
    class EndeGrund(models.TextChoices):
        ZURUECKGEGEBEN = "zurueckgegeben", "Zurückgegeben"
        UEBERNOMMEN = "uebernommen", "Von Kollegen übernommen"
        AUTOMATISCH = "automatisch", "Automatisch aufgelöst"
        VERWALTUNG = "verwaltung", "Durch Verwaltung beendet"

    fahrzeug = models.ForeignKey(Fahrzeug, on_delete=models.CASCADE, related_name="nutzungen")
    mitarbeiter = models.ForeignKey(Mitarbeiter, on_delete=models.CASCADE, related_name="nutzungen")
    beginn = models.DateTimeField(default=timezone.now)
    ende = models.DateTimeField(null=True, blank=True)
    ende_grund = models.CharField(max_length=15, choices=EndeGrund.choices, blank=True)

    class Meta:
        ordering = ["-beginn"]
        verbose_name = "Fahrzeugnutzung"
        verbose_name_plural = "Fahrzeugnutzungen"
        constraints = [
            models.UniqueConstraint(
                fields=["fahrzeug"],
                condition=models.Q(ende__isnull=True),
                name="eine_offene_nutzung_je_fahrzeug",
            )
        ]

    def __str__(self):
        return f"{self.fahrzeug.kennzeichen}: {self.mitarbeiter}"

    def beenden(self, grund, zeitpunkt=None):
        self.ende = zeitpunkt or timezone.now()
        self.ende_grund = grund
        self.save(update_fields=["ende", "ende_grund"])


# ---------------------------------------------------------------------------
# Einstellungen (genau ein Datensatz)
# ---------------------------------------------------------------------------


class Einstellungen(models.Model):
    empfaenger_1 = models.EmailField("Empfänger 1", blank=True)
    empfaenger_2 = models.EmailField("Empfänger 2", blank=True)
    empfaenger_3 = models.EmailField("Empfänger 3", blank=True)
    kopie_an_melder = models.BooleanField(
        "Kopie der Meldung an den Melder", default=True
    )
    aufloesung_uhrzeit = models.TimeField(
        "Automatische Auflösung um", default=time(17, 0)
    )
    aufloesung_wochenende = models.BooleanField("Auflösung auch Sa/So", default=True)
    info_bei_uebernahme = models.BooleanField(
        "Vorherigen Nutzer bei Übernahme per Mail informieren", default=False
    )
    status_token = models.CharField(max_length=64, default=neues_geheimnis, editable=False)
    firmenname = models.CharField(max_length=200, blank=True)
    firmenadresse = models.TextField(blank=True)

    class Meta:
        verbose_name = "Einstellungen"
        verbose_name_plural = "Einstellungen"

    def __str__(self):
        return "Einstellungen"

    @classmethod
    def laden(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @property
    def empfaenger(self):
        return [e for e in (self.empfaenger_1, self.empfaenger_2, self.empfaenger_3) if e]

    @property
    def status_url(self):
        return f"{settings.APP_BASIS_URL}/status/{self.status_token}"

    def status_token_erneuern(self):
        self.status_token = neues_geheimnis()
        self.save(update_fields=["status_token"])

    def naechste_aufloesung(self, jetzt=None):
        """Zeitpunkt der heutigen Auflösung (lokale Zeit) oder None am Wochenende."""
        jetzt = timezone.localtime(jetzt or timezone.now())
        if not self.aufloesung_wochenende and jetzt.weekday() >= 5:
            return None
        return timezone.make_aware(
            datetime.combine(jetzt.date(), self.aufloesung_uhrzeit), jetzt.tzinfo
        )
