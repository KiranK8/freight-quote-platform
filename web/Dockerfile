# Website container (phase 10): build with Node, serve with Caddy.
# Build: docker compose build web        Start: docker compose up -d web
# Stage 1 builds the static files (dist/); stage 2 contains only Caddy and those files -
# no Node, no source code, no node_modules.

FROM node:24.19.0-bookworm-slim AS build
WORKDIR /app
# Packages first: this layer is reused while package-lock.json is unchanged.
COPY package.json package-lock.json ./
# the postinstall script (removes funding entries from the lock file)
COPY scripts/clean-lock.mjs scripts/
RUN npm ci --no-audit --no-fund
COPY . .
# dev: development login with the user switcher (phase 11 builds with prod + Keycloak)
ARG VITE_APP_ENV=dev
ENV VITE_APP_ENV=$VITE_APP_ENV
RUN npm run build

FROM caddy:2.10.2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
