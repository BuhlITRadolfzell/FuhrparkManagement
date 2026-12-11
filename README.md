# FuhrparkManagement

Webapp für den Fuhrpark: Mitarbeiter melden Mängel an KFZ und Anhängern, fordern Kundendienst an und übernehmen Fahrzeuge per NFC-Tag am Schlüssel. Die Verwaltung pflegt Fahrzeuge, Mitarbeiter und Aufträge.

## Überblick

| Teil | Technik | Wo |
| --- | --- | --- |
| Handy-App (PWA) | Vue 3, Vite | `frontend/` |
| Backend, API, Verwaltung | Django 5.2 LTS, Django REST Framework | `backend/` |
| Datenbank | PostgreSQL 17 | Docker |
| Hintergrundjobs (PDF, Mails, 17-Uhr-Auflösung, AD-Abgleich) | Huey mit Redis | Docker |
| HTTPS auf Port 8443 | Caddy, Zertifikat von Let's Encrypt über lego und die United-Domains-API | `deploy/caddy/`, `deploy/lego/` |

Adressen nach dem Start (Beispiel `fuhrpark.firma.de`):

- Handy-App: `https://fuhrpark.firma.de:8443/`
- Verwaltung (nur aus LAN/VPN): `https://fuhrpark.firma.de:8443/verwaltung/`
- Statusseite (ohne Login, geheimer Link): steht in der Verwaltung unter **Einstellungen**
- NFC-Tag eines Fahrzeugs: `https://fuhrpark.firma.de:8443/f/<CODE>`

## Funktionen

- **Anmeldung ohne Passwort:** Mitarbeiter wählen einmal ihren Namen (aus der AD-Gruppe *Fuhrpark Mitarbeiter*), bekommen einen Bestätigungslink an ihre Firmen-Mail und öffnen ihn auf dem Handy. Danach ist das Handy dauerhaft gebunden (Cookie, 1 Jahr, verlängert sich bei Nutzung). In der Verwaltung lassen sich Handys sperren.
- **Mängelmeldung:** KFZ oder Anhänger → Kennzeichen → Bereich → Defekt → ggf. Position → fahrbereit? → Pflichtfoto (1–5) → Bemerkung → Absenden. „Nicht fahrbereit“ markiert dringend und sperrt das Fahrzeug.
- **Kundendienst-Anforderung:** Kennzeichen → KM-Stand → Wünsche/Freitext → Absenden.
- **PDF und Mail:** Jeder Auftrag erzeugt einen PDF-Bericht mit Fotos und geht an die 3 Empfänger aus den Einstellungen (plus Kopie an den Melder, abschaltbar). Fehlgeschlagene Mails werden bis zu 5-mal wiederholt und im Mailprotokoll angezeigt.
- **Erledigt:** Setzt die Verwaltung einen Auftrag auf „Erledigt“, bekommt der Melder eine Info-Mail.
- **NFC-Zuordnung:** Scannen des Schlüssel-Tags ordnet das Fahrzeug dem Handy-Besitzer zu. Um 17:00 Uhr (einstellbar) werden alle Zuordnungen automatisch aufgelöst.
- **Statusseite:** Zeigt ohne Login, wer welches Fahrzeug hat. Aktualisiert sich alle 30 Sekunden.

## Installation auf der Hyper-V-VM

Voraussetzungen: Ubuntu Server 24.04 LTS (2 vCPU, 4 GB RAM, 50 GB), Docker mit Compose-Plugin, Portweiterleitung TCP 8443 aus dem Internet auf die VM.

1. Repository auf die VM holen und `.env` anlegen:
   ```bash
   git clone https://github.com/BuhlITRadolfzell/FuhrparkManagement.git
   cd FuhrparkManagement
   cp .env.example .env
   nano .env   # alle Werte ausfüllen
   ```
2. Im öffentlichen DNS einen A-Eintrag für `APP_DOMAIN` auf die öffentliche IP setzen. Im internen DNS kann derselbe Name auf die interne IP der VM zeigen.
3. Starten:
   ```bash
   docker compose up -d --build
   ```
4. Ersten AD-Abgleich anstoßen (läuft danach stündlich von selbst):
   ```bash
   docker compose exec web python manage.py ad_abgleich
   ```
5. Im Browser im LAN `https://<APP_DOMAIN>:8443/verwaltung/` öffnen und mit dem Windows-Konto eines Mitglieds der Gruppe *Fuhrpark Admin* anmelden.
6. Unter **Einstellungen** die 3 Empfänger und Firmendaten eintragen.

### Zertifikat (Let's Encrypt über United Domains)

Weil nur Port 8443 offen ist, bestätigt Let's Encrypt die Domain über einen DNS-Eintrag (DNS-01). Das erledigt der Container `lego` mit der DNS-API von United Domains:

1. Im United-Domains-Portal einen API-Schlüssel für die DNS-API erzeugen ([Anleitung von United Domains](https://www.united-domains.de/help/faq-article/getting-started-with-the-united-domains-dns-api/)). Er hat die Form `<prefix>.<secret>`.
2. Den Schlüssel als `UNITEDDOMAINS_API_KEY` in die `.env` eintragen.
3. Beim ersten Start holt `lego` das Zertifikat (Log: `docker compose logs -f lego`). Caddy wartet so lange und startet danach von selbst.

`lego` prüft zweimal täglich und erneuert 30 Tage vor Ablauf. Caddy lädt das Zertifikat alle 6 Stunden neu, ein Neustart ist nicht nötig. Zertifikat und ACME-Konto liegen im Volume `zertifikate`.

### Active Directory

- Zwei Gruppen: **Fuhrpark Mitarbeiter** (erscheinen in der Namensauswahl) und **Fuhrpark Admin** (dürfen in die Verwaltung). Verschachtelte Gruppen werden berücksichtigt.
- Ein Dienstkonto mit Leserechten (`LDAP_BIND_DN`). Empfohlen ist `ldaps://`.
- Felder aus dem AD: `sAMAccountName`, `givenName`, `sn`, `mail`, `mobile`. Mitarbeiter ohne E-Mail-Adresse können ihr Handy nicht einrichten.
- Wer aus der Gruppe entfernt oder im AD deaktiviert wird, ist nach dem nächsten Abgleich gesperrt. Ist die Gruppe leer oder nicht lesbar, bricht der Abgleich ab, statt alle zu sperren.

### Fahrzeuge und NFC-Tags einrichten

1. In der Verwaltung Fahrzeug bzw. Anhänger anlegen, Fahrzeugschein-Scan hochladen (Pflicht).
2. In der Fahrzeugliste das Fahrzeug markieren → Aktion **NFC-Code erzeugen**.
3. Im Fahrzeug unter **NFC-Tag** steht die URL und ein QR-Code. Die URL mit einer App wie *NXP TagWriter* als „URL/URI“-Datensatz auf den NTAG215/216 schreiben. Den QR-Code kann man zusätzlich als Aufkleber nutzen.
4. Geht ein Tag verloren, Code neu erzeugen. Der alte Tag funktioniert dann nicht mehr.

### Hinweise für iPhones

Ein NFC-Tag öffnet den Link immer in Safari. Die Handy-Einrichtung (Bestätigungslink) deshalb ebenfalls in Safari öffnen. Wer die App zusätzlich auf dem Home-Bildschirm ablegt, muss sie dort einmal separat einrichten, weil iOS die Speicher trennt. Damit iPhones Tags ohne Tippen öffnen, kann man in der Kurzbefehle-App eine NFC-Automation mit „URL öffnen“ anlegen.

## Betrieb

- **Backup:** täglich die Datenbank und das Volume `medien` sichern, z. B.
  ```bash
  docker compose exec -T db pg_dump -U fuhrpark fuhrpark | gzip > backup-$(date +%F).sql.gz
  docker run --rm -v fuhrparkmanagement_medien:/m -v "$PWD":/b alpine tar czf /b/medien-$(date +%F).tgz -C /m .
  ```
- **Update:** `git pull && docker compose up -d --build` (Migrationen laufen beim Start automatisch).
- **Logs:** `docker compose logs -f web worker caddy lego`
- **Verwaltung von außen:** standardmäßig gesperrt (`VERWALTUNG_NETZE`). Von unterwegs per VPN.

## Entwicklung

```bash
# Backend
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DJANGO_DEBUG=1 HUEY_SOFORT=1 EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend \
       APP_BASIS_URL=http://localhost:5173 VERTRAUTE_PROXIES=0
python manage.py migrate
python manage.py demo_daten          # Beispiel-Fahrzeuge und Demo-Mitarbeiter
python manage.py createsuperuser     # lokaler Admin ohne AD
python manage.py runserver
pytest                               # Tests

# Handy-App (zweites Terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173, API wird an :8000 weitergereicht
```

Den Bestätigungslink für die Handy-Einrichtung findet man in der Entwicklung in der Konsole von `runserver`.
