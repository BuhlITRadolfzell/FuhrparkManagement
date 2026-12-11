#!/bin/sh
# Wartet auf das Zertifikat von lego, startet Caddy und lädt es alle 6 Stunden neu,
# damit ein erneuertes Zertifikat ohne Neustart greift.
set -eu
ZERT="/certs/certificates/${APP_DOMAIN}.crt"

until [ -s "$ZERT" ]; do
    echo "Warte auf Zertifikat ${ZERT} (Container lego) …"
    sleep 10
done

caddy run --config /etc/caddy/Caddyfile --adapter caddyfile &
CADDY=$!
trap 'kill $CADDY' TERM INT

while kill -0 $CADDY 2>/dev/null; do
    sleep 21600 &
    wait $! || true
    caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force || true
done
wait $CADDY
