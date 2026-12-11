# 1. Handy-App bauen
FROM node:22-alpine AS app
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2. Caddy mit dem DNS-Modul des eigenen DNS-Anbieters bauen (für Let's Encrypt per DNS-01)
FROM caddy:2-builder AS caddy
ARG DNS_PROVIDER=cloudflare
RUN xcaddy build --with github.com/caddy-dns/${DNS_PROVIDER}

FROM caddy:2-alpine
COPY --from=caddy /usr/bin/caddy /usr/bin/caddy
COPY --from=app /app/dist /srv/app
COPY deploy/caddy/Caddyfile /etc/caddy/Caddyfile
