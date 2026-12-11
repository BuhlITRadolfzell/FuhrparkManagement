#!/bin/sh
# Holt das Zertifikat beim ersten Start und prüft danach zweimal täglich,
# ob es erneuert werden muss (30 Tage vor Ablauf).
set -u

: "${APP_DOMAIN:?APP_DOMAIN fehlt}"
: "${ACME_EMAIL:?ACME_EMAIL fehlt}"
: "${UNITEDDOMAINS_API_KEY:?UNITEDDOMAINS_API_KEY fehlt}"

PFAD=/lego
# Öffentliche Resolver verwenden, damit internes Split-DNS die Prüfung nicht stört
OPTIONEN="--accept-tos --email ${ACME_EMAIL} --dns uniteddomains --dns.resolvers 1.1.1.1:53 --dns.resolvers 9.9.9.9:53 --domains ${APP_DOMAIN} --path ${PFAD}"
ZERT="${PFAD}/certificates/${APP_DOMAIN}.crt"

while true; do
    if [ ! -s "$ZERT" ]; then
        echo "Hole neues Zertifikat für ${APP_DOMAIN} …"
        # shellcheck disable=SC2086
        lego $OPTIONEN run || { echo "Fehler, neuer Versuch in 10 Minuten."; sleep 600; continue; }
    else
        # shellcheck disable=SC2086
        lego $OPTIONEN renew --days 30 || echo "Erneuerung fehlgeschlagen, neuer Versuch in 12 Stunden."
    fi
    # Lesbar für den Caddy-Container
    chmod -R a+rX "${PFAD}/certificates" 2>/dev/null
    sleep 43200
done
