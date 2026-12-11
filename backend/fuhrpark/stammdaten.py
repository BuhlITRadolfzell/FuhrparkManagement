"""Start-Stammdaten: Defektkategorien und Führerscheinklassen.

Wird von der Datenmigration 0002 geladen. Danach pflegt man alles in der Verwaltung.
"""

# (Defektname, Position abfragen)
P = True

KFZ = [
    ("Reifen und Räder", [("Platt / Luftverlust", P), ("Reifen beschädigt (Schnitt, Beule)", P), ("Profil zu gering", P), ("Felge beschädigt", P), ("Radmutter lose", P), ("Reifendruck-Warnung", False)]),
    ("Bremsen", [("Bremswirkung schwach", False), ("Geräusche beim Bremsen", False), ("Warnung Bremsflüssigkeit", False), ("Handbremse defekt", False), ("ABS/ESP-Warnleuchte", False)]),
    ("Motor und Antrieb", [("Motorkontrollleuchte", False), ("Leistungsverlust", False), ("Startprobleme", False), ("Ungewöhnliche Geräusche", False), ("Öl- oder Kühlmittelverlust", False), ("Überhitzung", False), ("Kupplung / Getriebe", False)]),
    ("Elektrik und Batterie", [("Batterie leer", False), ("Ladekontrollleuchte", False), ("Anlasser", False), ("Sicherung defekt", False), ("Steckdose / USB defekt", False)]),
    ("Beleuchtung", [("Abblendlicht", P), ("Fernlicht", P), ("Blinker", P), ("Bremslicht", P), ("Rücklicht", P), ("Nebelleuchte", P), ("Rückfahrlicht", False), ("Kennzeichenleuchte", False), ("Innenbeleuchtung", False)]),
    ("Lenkung und Fahrwerk", [("Lenkung schwergängig / Spiel", False), ("Fahrzeug zieht zur Seite", False), ("Stoßdämpfer", P), ("Geräusche beim Federn", False)]),
    ("Scheiben und Sicht", [("Steinschlag", False), ("Riss in der Scheibe", False), ("Scheibenwischer", False), ("Scheibenwaschanlage", False), ("Spiegel defekt", P)]),
    ("Karosserie und Unfallschaden", [("Delle / Kratzer", P), ("Stoßfänger beschädigt", P), ("Tür / Klappe schließt nicht", P), ("Rost", P), ("Unfall mit Fremdbeteiligung (Unfallbericht ausfüllen)", False)]),
    ("Innenraum und Komfort", [("Klimaanlage / Heizung", False), ("Sitz", False), ("Sicherheitsgurt", False), ("Fensterheber", P), ("Zentralverriegelung", False), ("Schlüssel / Funkfernbedienung", False)]),
    ("Anhängerkupplung", [("Kugelkopf beschädigt", False), ("Steckdose 7/13-polig defekt", False), ("Abnehmbare AHK klemmt", False)]),
    ("Flüssigkeiten", [("AdBlue nachfüllen", False), ("Motoröl nachfüllen", False), ("Kühlmittel", False), ("Scheibenwaschwasser", False)]),
    ("Sicherheitsausstattung", [("Verbandkasten fehlt / abgelaufen", False), ("Warndreieck fehlt", False), ("Warnweste fehlt", False), ("Feuerlöscher", False), ("Ladungssicherung", False)]),
    ("Warnleuchten und Elektronik", [("Unbekannte Warnleuchte (Foto vom Tacho)", False), ("Infotainment / Navi", False), ("Kamera / Parksensoren", False), ("Tachograph", False)]),
]

ANHAENGER = [
    ("Reifen und Räder", [("Platt / Luftverlust", P), ("Reifen beschädigt", P), ("Profil zu gering", P), ("Felge beschädigt", P), ("Radmutter lose", P), ("Ersatzrad fehlt", False)]),
    ("Beleuchtung und Elektrik", [("Rücklicht", P), ("Bremslicht", P), ("Blinker", P), ("Kennzeichenleuchte", False), ("Begrenzungs- / Seitenmarkierungsleuchten", P), ("Stecker oder Kabel beschädigt", False)]),
    ("Achse und Fahrwerk", [("Achse verbogen", False), ("Radlager (Geräusche, Spiel)", P), ("Federung / Stoßdämpfer", P)]),
    ("Bremsen", [("Auflaufbremse ohne Wirkung", False), ("Bremsseil", False), ("Abreißseil fehlt / defekt", False), ("Handbremshebel", False)]),
    ("Zugeinrichtung", [("Kugelkopfkupplung schließt nicht", False), ("Verschleißanzeige", False), ("Deichsel beschädigt", False), ("Stützrad", False), ("Stützen", P)]),
    ("Schloss und Diebstahlsicherung", [("Kupplungsschloss", False), ("Radkralle", False), ("Schlüssel fehlt", False), ("Türschloss / Plane", False)]),
    ("Aufbau", [("Bordwand", P), ("Klappe / Rampe", False), ("Plane oder Spriegel", False), ("Boden beschädigt", False), ("Kofferaufbau", False)]),
    ("Ladungssicherung", [("Zurrpunkte", False), ("Zurrgurte fehlen / defekt", False), ("Netz", False)]),
    ("Karosserie und Unfallschaden", [("Delle / Kratzer", P), ("Kotflügel", P), ("Unfall mit Fremdbeteiligung (Unfallbericht ausfüllen)", False)]),
    ("Kennzeichen und Papiere", [("Kennzeichen fehlt / beschädigt", False), ("HU-Plakette abgelaufen", False), ("Fahrzeugschein fehlt", False)]),
]

FUEHRERSCHEINKLASSEN = [
    ("AM", "Kleinkrafträder"), ("A1", ""), ("A2", ""), ("A", "Krafträder"),
    ("B", "PKW bis 3,5 t"), ("B96", "B mit Anhänger bis 4,25 t"), ("BE", "B mit Anhänger"),
    ("C1", "bis 7,5 t"), ("C1E", "C1 mit Anhänger"), ("C", "über 3,5 t"), ("CE", "C mit Anhänger"),
    ("D1", ""), ("D", "Bus"), ("L", "Zugmaschinen"), ("T", "Land-/Forstwirtschaft"),
]


def laden(Defektgruppe, Defekt, Fuehrerscheinklasse):
    for typ, liste in (("kfz", KFZ), ("anhaenger", ANHAENGER)):
        for i, (gruppe, defekte) in enumerate(liste):
            g, _ = Defektgruppe.objects.get_or_create(fahrzeugtyp=typ, name=gruppe, defaults={"reihenfolge": i * 10})
            for j, (name, position) in enumerate(defekte):
                Defekt.objects.get_or_create(
                    gruppe=g, name=name, defaults={"position_abfragen": position, "reihenfolge": j * 10}
                )
            Defekt.objects.get_or_create(
                gruppe=g,
                name="Sonstiges (bitte beschreiben)",
                defaults={"bemerkung_pflicht": True, "reihenfolge": 999},
            )
    for i, (kuerzel, text) in enumerate(FUEHRERSCHEINKLASSEN):
        Fuehrerscheinklasse.objects.get_or_create(kuerzel=kuerzel, defaults={"bezeichnung": text, "reihenfolge": i})
