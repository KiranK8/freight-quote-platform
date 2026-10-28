# Security of the platform (phases 9-11)

What is protected, how, which risks remain. Decisions 94, 98, 100 and 118-122 in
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
| Who is calling | Keycloak access tokens (phase 11, decision 118): signature, issuer, audience, expiry checked by the API; PENDING and BLOCKED accounts get 403; the development login of phases 9-10 is removed | `quote_api/auth.py`, `deps.py` |
| Roles | customer / analyst / admin checked per endpoint (401 without login, 403 with the wrong role) | `deps.require_*` |
| Ownership | a customer reads and changes only quotes of their own customer number; anything else is 404 (no hint whether it exists); a changed request may only replace the customer's own quotes | `routers/quotes.py`, `services/submission.py` |
| Customer number | never taken from the request body (refused as `FIELD_NOT_ALLOWED`), always from the login | contract (phase 8) |
| Guest links | 43-character random tokens; looked up by an 8-character selector and compared in full with `hmac.compare_digest` (constant time); wrong token 404; guest rate limit slows guessing | `services/views.by_token`, V024 |
| Internal figures | separate response models for customers (`QuoteDetail`) and analysts (`AnalystQuoteDetail`); tests check every customer answer for forbidden keys and reason codes | `common/contracts`, tests |
| Database rights | the API connects as `api_user`: reads `ref`, writes `quote`/`app`, may only INSERT review items and raw requests, may resolve only QUOTE review items through one function | migrations V002, V022 |
| State machine | invalid status changes are refused by the service (409) and by a database trigger | V021 |
| Input size | bodies over 256 KB are refused with 413 before they are read | `middleware.BodySizeLimitMiddleware` |
| Rate limits | guests 10/hour per IP, customers 120/hour per user, postcode lookup 60/minute per IP; 429 with `Retry-After`; the IP comes from Caddy's `X-Forwarded-For` only when the connection comes from Caddy | `ratelimit.py`, `proxy.py`, `config/api.yaml` |
| Browser rules (CORS) | only `http://localhost:5173` (phase 10 dev site) may call the API from a browser; no credentials mode | `main.py`, `config/api.yaml` |
| Security headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, `Cache-Control: no-store` | `middleware.SecurityHeadersMiddleware` |
| Error answers | always the `ErrorResponse` format; unexpected errors only with an `error_id`, never a stack trace or SQL; database down: 503 | `errors.py`, `middleware.py` |
| Logs | JSON lines with request id, role, route template, status, duration; client IP only as salted hash (`API_LOG_SALT` in `.env`); never names, e-mail, addresses, tokens or bodies (tested) | `logs.py` |
| API documentation | `/docs`, `/redoc`, `/openapi.json` only in `dev` | `config/api.yaml` `docs_environments` |
| Secrets | passwords and the log salt only in `.env` (not committed, not in the image); `.dockerignore` keeps `.env`, data and `.git` out of the image | `.env.example`, `.dockerignore` |
| Container | runs as an unprivileged user, no port on the host (only through Caddy), health check | `Dockerfile`, `docker-compose.yml` |
| E-mails | the outbox stores recipient references (user id, request id, SALES), never addresses | V021 |

## Website (phase 10)

| Topic | Measure |
|---|---|
| Prices | the browser never calculates; amounts are shown as the API returns them (decision 106) |
| Login | `src/auth` only: keycloak-js (PKCE, tokens in memory, silent refresh, re-login on expiry); logout clears all cached data and the form draft |
| Stored in the browser | localStorage: language and form draft without contact data; Keycloak's own session cookies under /auth (HttpOnly, Secure); no tracking, no analytics |
| Headers (Caddy) | `Content-Security-Policy: default-src 'self'; script-src 'self'` (no inline scripts; styles need `'unsafe-inline'` for Mantine), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` (no camera, microphone, location, payment), `X-Content-Type-Options: nosniff`, no `Server` header |
| Same origin | the site calls only `/api` on its own address (Caddy forwards); CORS stays limited to the Vite dev server |
| Guest links | the token is only in the path of the guest page and in the API call; the site sends no referrer |
| Errors | shown with the API's text and the X-Request-ID; never stack traces |
| Container | multi-stage build: the image holds Caddy and the built files only (no Node, no source, no node_modules) |

## Login, documents, HTTPS (phase 11)

### Threats and protections

| Threat | Protection |
|---|---|
| Someone pretends to be another user | only tokens signed by Keycloak count; iss, aud, exp checked; `X-Dev-User` removed; tests prove expired, foreign-key, wrong-audience, wrong-issuer and tampered tokens get 401 |
| Password guessing | Keycloak brute-force protection (5 failures -> growing wait up to 15 min), password policy (12+ characters, mixed, not the user name, history 3) |
| Stolen token | 5-minute lifetime, kept in memory only (not in localStorage), refresh tokens rotate; logout ends the Keycloak session |
| A new user grabs a customer's prices | new accounts are PENDING until an administrator links the customer; the e-mail domain only suggests; an unverified e-mail never takes over an existing account |
| Someone gives themselves more rights | the role must be in the account (only ADMIN changes it, never their own) AND in the token (granted in Keycloak) |
| Login code intercepted | authorization code flow with PKCE S256; redirect URIs fixed in the realm |
| Eavesdropping | HTTPS only (Caddy, TLS), HTTP redirects, HSTS 5 minutes |
| Clickjacking, injected scripts | CSP without inline scripts, `frame-ancestors 'none'` (only the login check frame may be framed by the site itself), `X-Frame-Options` |
| Forged client IP to escape rate limits | `X-Forwarded-For` believed only from the Caddy container; Caddy overwrites the client's header |
| Someone downloads another customer's quote | document endpoints use the same ownership check as the quote (404); guests only through their private link; documents only after the price was shown (409) |
| A stored document is changed on disk | SHA-256 in `quote.quote_document`, checked before every download; a changed file is generated again and logged |
| Secrets in Git | passwords only in `.env` (ignored); gitleaks scan of the history: clean (one checked false positive in `.gitleaksignore`) |
| Vulnerable libraries | pip-audit and npm audit (results below) |

### Review results (2026-10-28)

| Check | Result |
|---|---|
| gitleaks 8.30.1 (history + uncommitted files) | 1 finding = false positive (container address in a comment), reworded, fingerprint in `.gitleaksignore` |
| pip-audit (requirements, requirements-api, requirements-dev) | pycel 1.0b30: CVE-2024-53924 (formulas of a crafted workbook can run code), no fixed version. Accepted: test tool only, not in the API image, reads only workbooks this platform generated (`scripts/read_quote_document.py` says so) |
| npm audit (website) | 0 vulnerabilities |
| Containers | api (user app), web (user caddy), keycloak (user 1000): none runs as root; db is the official Postgres image |
| Images | no `.env`, no secrets (`.dockerignore`; settings come from the environment at start) |
| `.env.example` | every key with a placeholder, including the Keycloak keys |

### Remaining risks

- The certificate is from Caddy's local CA: fine on this computer, not for a public server
  (a real certificate and host name are needed before going live).
- Keycloak's admin console is reachable at https://localhost:8443/auth/admin (only from
  this computer). On a server it must be restricted (separate host name or IP rule).
- No e-mail verification and no password reset yet (phase 12 brings e-mail). Until then an
  administrator sets a new password in the admin console.
- Guests have no captcha (decision 119): automated guest requests are limited only by the
  per-IP rate limit.
- Rate limit counters live in one API process (memory); several processes would need a
  shared store.
- The test-runner client and the test users exist only through the dev import; the import
  must never run against a production Keycloak.

### Open questions

- Password reset and e-mail verification by e-mail (phase 12).
- How long guest requests, guest links and their documents are kept (data retention,
  GDPR) - legal and management.
- Legal texts (Impressum, Datenschutz, AGB) are placeholders; the privacy text must name
  Keycloak's session cookies.
- Whether a captcha is needed after all if guest spam appears.
