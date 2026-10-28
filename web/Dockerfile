# Website container: build with Node, serve with Caddy (phase 11: HTTPS entry of the stack).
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
RUN npm run build

FROM caddy:2.10.2-alpine
# Caddy runs as an unprivileged user (phase 11); its data (local certificate authority)
# and config folders belong to that user. Ports above 1024, so no extra rights needed.
RUN addgroup -S caddy && adduser -S -G caddy -H -s /sbin/nologin caddy     && mkdir -p /data/caddy /config/caddy && chown -R caddy:caddy /data /config
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
USER caddy
EXPOSE 8443 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3     CMD wget -q --no-check-certificate -O /dev/null https://localhost:8443/ || exit 1
