# 1. Handy-App bauen
FROM node:22-alpine AS app
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2. Caddy liefert die App aus und leitet API-Aufrufe an Django weiter.
#    Das Zertifikat kommt vom Container "lego".
FROM caddy:2-alpine
COPY --from=app /app/dist /srv/app
COPY deploy/caddy/Caddyfile /etc/caddy/Caddyfile
COPY deploy/caddy/start.sh /usr/local/bin/start.sh
RUN chmod +x /usr/local/bin/start.sh
CMD ["/usr/local/bin/start.sh"]
