# Security of the quote API (start, phase 9)

What is protected today, how, and what phase 11 adds. Decisions 94, 98 and 100 in
[decisions.md](decisions.md); endpoints in [api.md](api.md).

## What we protect

| Asset | Why it matters |
|---|---|
| Prices and conditions of a customer (contract discounts, own price lists) | confidential towards other customers and competitors |
| Cost, margin, history, decision reasons | internal; never in customer or guest answers (decision 87) |
| Personal data in requests (contact names, e-mail, phone, addresses) | GDPR |
| Guest links | whoever has the token sees and can accept the quote |
| Availability of pricing | flooding the engine would block real customers |

## How (phase 9)

| Topic | Measure | Where |
|---|---|---|
| Who is calling | development login `X-Dev-User` only with `APP_ENV=dev`; the API **refuses to start** when dev login is configured in any other environment; blocked users get 403 | `quote_api/config.py`, `deps.py` |
| Roles | customer / analyst / admin checked per endpoint (401 without login, 403 with the wrong role) | `deps.require_*` |
| Ownership | a customer reads and changes only quotes of their own customer number; anything else is 404 (no hint whether it exists); a changed request may only replace the customer's own quotes | `routers/quotes.py`, `services/submission.py` |
| Customer number | never taken from the request body (refused as `FIELD_NOT_ALLOWED`), always from the login | contract (phase 8) |
| Guest links | 43-character random tokens; looked up by an 8-character selector and compared in full with `hmac.compare_digest` (constant time); wrong token 404; guest rate limit slows guessing | `services/views.by_token`, V024 |
| Internal figures | separate response models for customers (`QuoteDetail`) and analysts (`AnalystQuoteDetail`); tests check every customer answer for forbidden keys and reason codes | `common/contracts`, tests |
| Database rights | the API connects as `api_user`: reads `ref`, writes `quote`/`app`, may only INSERT review items and raw requests, may resolve only QUOTE review items through one function | migrations V002, V022 |
| State machine | invalid status changes are refused by the service (409) and by a database trigger | V021 |
| Input size | bodies over 256 KB are refused with 413 before they are read | `middleware.BodySizeLimitMiddleware` |
| Rate limits | guests 10/hour per IP, customers 120/hour per user, postcode lookup 60/minute per IP; 429 with `Retry-After` | `ratelimit.py`, `config/api.yaml` |
| Browser rules (CORS) | only `http://localhost:5173` (phase 10 dev site) may call the API from a browser; no credentials mode | `main.py`, `config/api.yaml` |
| Security headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, `Cache-Control: no-store` | `middleware.SecurityHeadersMiddleware` |
| Error answers | always the `ErrorResponse` format; unexpected errors only with an `error_id`, never a stack trace or SQL; database down: 503 | `errors.py`, `middleware.py` |
| Logs | JSON lines with request id, role, route template, status, duration; client IP only as salted hash (`API_LOG_SALT` in `.env`); never names, e-mail, addresses, tokens or bodies (tested) | `logs.py` |
| API documentation | `/docs`, `/redoc`, `/openapi.json` only in `dev` | `config/api.yaml` `docs_environments` |
| Secrets | passwords and the log salt only in `.env` (not committed, not in the image); `.dockerignore` keeps `.env`, data and `.git` out of the image | `.env.example`, `.dockerignore` |
| Container | runs as an unprivileged user, port bound to 127.0.0.1, health check | `Dockerfile`, `docker-compose.yml` |
| E-mails | the outbox stores recipient references (user id, request id, SALES), never addresses | V021 |

## Website (phase 10)

| Topic | Measure |
|---|---|
| Prices | the browser never calculates; amounts are shown as the API returns them (decision 106) |
| Login | `src/auth` only; development switcher only in builds with `VITE_APP_ENV=dev`; switching the user clears all cached data and the form draft |
| Stored in the browser | only localStorage: language, development user, form draft without contact data; no cookies, no tracking, no analytics |
| Headers (Caddy) | `Content-Security-Policy: default-src 'self'; script-src 'self'` (no inline scripts; styles need `'unsafe-inline'` for Mantine), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` (no camera, microphone, location, payment), `X-Content-Type-Options: nosniff`, no `Server` header |
| Same origin | the site calls only `/api` on its own address (Caddy forwards); CORS stays limited to the Vite dev server |
| Guest links | the token is only in the path of the guest page and in the API call; the site sends no referrer |
| Errors | shown with the API's text and the X-Request-ID; never stack traces |
| Container | multi-stage build: the image holds Caddy and the built files only (no Node, no source, no node_modules) |

## Not yet - phase 11

- Real login with Keycloak (tokens instead of `X-Dev-User`); real captcha for guests.
- HTTPS with a reverse proxy; then the client IP for rate limits and logs must come from
  the proxy's `X-Forwarded-For` (only from the trusted proxy), and HSTS is added.
- Rate limit counters in a shared store (Redis) when more than one API process runs.
- Guest link lifetime and data retention for guest requests (open questions).
- PDF and Excel downloads with access checks.
- Security review and dependency scanning in the build.
