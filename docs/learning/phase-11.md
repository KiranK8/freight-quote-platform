# Phase 11 - Login, downloads, HTTPS, security (learning notes)

What was built, why, the new terms, every new file and command, and what can go wrong.
Decisions 118-122 in [../decisions.md](../decisions.md).

## The big picture

```
Browser ──https://localhost:8443──> Caddy (container "web", the ONLY entry)
                                     ├── /          the website (static files)
                                     ├── /api/...   -> api:8000       (quote API)
                                     └── /auth/...  -> keycloak:8080  (login server)
http://localhost:8080 ──> 308 redirect to https://localhost:8443
```

Before phase 11 the website sent a header `X-Dev-User: dev-customer-4711` and the API
believed it. Anybody could have typed that header. Now a person logs in at Keycloak with
a password, gets a signed **token**, and the API checks the signature. The API has no port
on the host any more: everything goes through Caddy, which also does HTTPS.

## New terms

| Term | Meaning here |
|---|---|
| **Keycloak** | an open-source login server. It stores users and passwords (hashed), shows the login page, and issues tokens. Our realm is "freight". |
| **Realm** | one separate world of users, roles and applications inside Keycloak. "master" is only for Keycloak's own administrator. |
| **Client** | an application that may ask Keycloak for logins: "web" (the website), "test-runner" (tests, dev only), "quote-api" (only a name for the audience). |
| **OpenID Connect (OIDC)** | the standard way a website lets a login server log people in; the result is a set of tokens. |
| **Access token / JWT** | a short text in three parts `header.payload.signature` (base64). The payload says who (sub, email), for whom (aud), from whom (iss), until when (exp) and the roles. Keycloak signs it with its private key; the API checks it with the public key. Lifetime here: 5 minutes. |
| **Refresh token** | a longer-lived token the website uses to get a new access token without asking for the password again (as long as the Keycloak session lives: 30 minutes idle, 10 hours at most). |
| **JWKS** | "JSON Web Key Set": the public keys of the realm at `/auth/realms/freight/protocol/openid-connect/certs`. The API fetches and caches them. |
| **PKCE (S256)** | protection for the login of a browser application: the website makes a random secret, sends only its SHA-256 at the start and the secret itself at the end, so a stolen login code is useless. |
| **check-sso** | at start, keycloak-js asks Keycloak in a hidden frame "is this browser still logged in?" - no login page unless the user clicks "Anmelden". |
| **Audience (aud)** | for whom a token is meant. The API accepts only tokens with aud `quote-api` (an audience mapper of the web client adds it). |
| **Issuer (iss)** | who issued the token: exactly `https://localhost:8443/auth/realms/freight`. |
| **Reverse proxy** | a server in front of others that forwards requests (Caddy). |
| **TLS / HTTPS** | encrypted HTTP. The server proves its identity with a certificate. |
| **tls internal** | Caddy creates its own small certificate authority (CA) and signs a certificate for `localhost` with it. Browsers trust it only after you import the CA's root certificate. |
| **HSTS** | header `Strict-Transport-Security: max-age=300`: the browser uses only HTTPS for this host for 5 minutes. Short on purpose (local certificate), no `preload`. |
| **CSP** | Content-Security-Policy: which sources the page may load scripts, styles, frames from. Ours allows only the own site; no inline scripts. |
| **X-Forwarded-For** | header in which a proxy tells the server the real client address. Only trustworthy when it comes from OUR proxy. |
| **Proof of work / captcha** | not used: the owner decided against a guest captcha (decision 119). |

## Step 1: Keycloak and the login in the API

**What and why.** The API must know who calls, without anybody being able to pretend.
Keycloak is the standard open-source choice; the API only checks tokens and never sees a
password.

New and changed files:

| File | What it does |
|---|---|
| `scripts/create_keycloak_db.py` | creates the database `keycloak` and the user `keycloak` in our Postgres (password `KEYCLOAK_DB_PASSWORD`); Keycloak can never read our data. Run again = only resets the password. |
| `infra/keycloak/realm-freight.json` | the realm, imported by Keycloak at its first start: roles customer/analyst/admin (every new user gets customer), the clients web and quote-api, 5-minute tokens, brute-force protection (5 wrong passwords -> waiting time), password policy (12+ characters, upper/lower case, digit, symbol, not the user name, not the last 3). Registration allowed, e-mail = user name; password reset by e-mail comes with phase 12. |
| `infra/keycloak/dev/freight-dev.json` | the test-runner client (password login for tests) - development only, never in the realm file. |
| `scripts/keycloak_dev_import.py` | adds test-runner and the test users (from `common/dev_users.py`, password `KEYCLOAK_TEST_PASSWORD`) through Keycloak's admin API ("partial import"). Existing users are skipped, so their ids never change. |
| `common/dev_users.py` | one list of development accounts for the seed script, the Keycloak import and the tests. |
| `quote_api/auth.py` | checks the token (PyJWT): signature with the cached JWKS, iss, aud, exp/nbf (30 s leeway), roles; finds the account by `sub`. |
| `quote_api/deps.py` | `Authorization: Bearer <token>` instead of `X-Dev-User`; PENDING and BLOCKED accounts. |
| `quote_api/routers/admin.py` | list accounts, link a customer, set the role, block. |
| `sql/migrations/V026` | `app.web_user.subject` (the token's sub), `suggested_customer_id`; table `quote.quote_document`. |

**How an account is created.** The first call with a new token finds no account for its
`sub`: the API creates one with status **PENDING** and role CUSTOMER, and suggests the
customer of the e-mail domain (`app.customer_domain`, e.g. maschinenbau-4711.example ->
4711). A pending user can log in and sees "Ihr Konto wird geprüft", but cannot request
quotes (403 `ACCOUNT_PENDING`). Only an administrator links the customer (then ACTIVE).
Development accounts that existed before (dev-customer-4711 ...) are linked once by their
**verified** e-mail. An unverified e-mail never takes over an existing account (403
`ACCOUNT_EMAIL_TAKEN`) - otherwise anybody could register with someone else's address.

**Roles in two places.** The account's role in `app.web_user` decides; the token must
carry the same role (403 `ROLE_MISSING` otherwise). To make someone an analyst: the
administrator sets the role in the website AND grants the realm role in Keycloak's admin
console (runbook). Two independent switches for more power - on purpose.

**How tests get tokens.** In-process tests (no Keycloak) make their own tokens with a
test key that exists only in memory (`tests/api/tokens.py`) and give the app a verifier
for that key. Tests against the containers ask Keycloak for real tokens with the
test-runner client.

**Verify.**
```powershell
python scripts/create_keycloak_db.py            # user/database keycloak
docker compose up -d                             # db, api, keycloak, web
powershell -File scripts\export_caddy_root.ps1   # certs\caddy-root.crt
python scripts/keycloak_dev_import.py            # "users: 13 added" (later: "already there")
pytest tests/api/test_login.py                   # 15 checks of tokens and accounts
```
**What can go wrong.**
| Symptom | Reason | Fix |
|---|---|---|
| `KEYCLOAK_DB_PASSWORD missing in .env` | .env from before phase 11 | copy the new lines from .env.example and fill them |
| Keycloak "unhealthy" for a minute | first start builds its database tables | wait (start_period 60 s) |
| 401 `TOKEN_INVALID` with a correct login | wrong `iss` (token from another address, e.g. http://127.0.0.1) | always use https://localhost:8443 |
| 403 `ROLE_MISSING` after a role change | the old token still has the old roles | log out and in again, or grant the realm role in Keycloak |
| `users: 0 added` but login fails | user existed with another password | change it in the admin console or delete the user and import again |

## Step 2: no captcha

The owner decided against a guest captcha (decision 119). Guests stay protected by the
per-IP rate limit (10 requests/hour, now with the real client IP from Caddy) and the
required e-mail address. Code, setting and database table of a first attempt were removed
again (V027 drops the unused table).

## Step 3: PDF and Excel quotes

**What and why.** Customers need a document to file or forward. Both are made from the
stored numbers - never recalculated - so page, PDF and Excel always agree.

| File | What it does |
|---|---|
| `quote_api/documents/data.py` | collects what a document shows (quote, customer, shipment, lines in the document's language, totals, notes, terms, company block from `ref.company_profile` = config/company.yaml) |
| `quote_api/documents/templates/quote.html.j2` + `quote.css` | the PDF layout: yellow header band, boxed blocks (customer, shipment, charges, totals, notes, terms), footer with company, register, VAT id and bank on every page |
| `quote_api/documents/pdf.py` | Jinja fills the template, WeasyPrint makes the PDF |
| `quote_api/documents/xlsx.py` | the Excel workbook: header, client, shipment details, charge table Description/Basis/Rate/Quantity/Unit/Currency/Amount with **formulas** (Amount = ROUND(Rate x Quantity, 2), percent lines ROUND(Rate/100 x Quantity, 2)), subtotal SUM, VAT ROUND(subtotal x 19 %, 2), total = subtotal + VAT; hidden sheet `_meta` with quote number, version, language, content hash |
| `quote_api/documents/store.py` | made on the first download, kept as file (`quotes/2026/Q-...-v1-de.pdf`) with path and SHA-256 in `quote.quote_document`; later downloads read the file (hash checked); a new version gets new files; event PDF_DOWNLOADED / XLSX_DOWNLOADED |
| `scripts/read_quote_document.py` | prints quote number and totals of a PDF or Excel file (used by the E2E tests) |

Endpoints: `GET /api/v1/quotes/{no}/pdf` and `/xlsx` (owner only; another customer's
quote = 404), `GET /api/v1/guest/quotes/{token}/pdf` and `/xlsx`; `?lang=de|en`. A quote
whose price is still being checked has no document: 409 `DOCUMENT_NOT_AVAILABLE`. The
website shows the buttons only when `allowed_actions` contains DOWNLOAD_PDF/DOWNLOAD_XLSX.

**Why WeasyPrint only in the container.** WeasyPrint lays out text with the Linux
libraries Pango and HarfBuzz. On Windows they would need a separate GTK installation
(outside the project, many DLLs, version conflicts). The API container (Debian) installs
them with one apt line. So PDFs are made by the container only; the Excel part and all
other API tests run on Windows too.

**Why formulas round like the engine.** Excel's ROUND rounds half away from zero, the
engine rounds half-up - for money (positive and negative) both give the same cents. The
tests calculate the formulas with pycel and compare with the page.

**Verify.** `pytest tests/api/test_documents.py` (Excel = page for 4 cases in de and en,
access rules, regeneration); `pytest -m live` (page = PDF = Excel over HTTPS).
**What can go wrong.** A changed or deleted file below `quotes/` is noticed by its hash
and made again (log line "document missing or changed"). `PermissionError` under
`quotes/`: the folder must be writable for the container user.

## Step 4: HTTPS with Caddy

**What and why.** Passwords and tokens must never travel unencrypted, and the browser
features of the login (secure cookies of Keycloak) need HTTPS. Caddy is the single entry.

| Setting | Why |
|---|---|
| `tls internal` | Caddy's own local CA (kept in volume `freight_caddy_data`, so a trusted root stays trusted) |
| ports 127.0.0.1:8443 and :8080 | only this computer; 8080 only redirects (308) to https://localhost:8443 |
| Caddy as user "caddy" | no root inside the container; ports above 1024 need no rights |
| `/auth/*` -> keycloak | Keycloak runs with `KC_HOSTNAME=https://localhost:8443/auth` and `KC_PROXY_HEADERS=xforwarded`, so the links it writes and the token issuer use the public address |
| CSP `frame-src 'self'` | the hidden login check frame `silent-check-sso.html` (its script is a file, because inline scripts are forbidden) |
| API `trusted_proxies: [web]` | the API believes `X-Forwarded-For` only from the Caddy container (proxy.py); everybody else's header is ignored |

**Trust the certificate (once, you do this).** See runbook "Trust the local certificate":
export with `scripts\export_caddy_root.ps1`, then
`Import-Certificate -FilePath certs\caddy-root.crt -CertStoreLocation Cert:\CurrentUser\Root`.
Windows asks for confirmation. Python tools use `certs\caddy-root.crt` directly.

**What can go wrong.**
| Symptom | Reason | Fix |
|---|---|---|
| browser "Ihre Verbindung ist nicht privat" | root not trusted yet | import it (above), restart the browser |
| curl: `CERT_TRUST_REVOCATION_STATUS_UNKNOWN` | Windows curl checks revocation lists, a private CA has none | `curl --ssl-no-revoke --cacert certs/caddy-root.crt ...` (still checks the certificate) |
| redirect to https://localhost/ without port | Caddy's automatic redirect | `auto_https disable_redirects` + own redirect block (done) |
| `npm run gen:api` needs the API | not any more: it reads the description from the code (`python -m quote_api.openapi`) |

## Step 5: security review

**What and why.** Before going further: are secrets in Git? Are libraries known to be
vulnerable? Do containers run with too many rights?

| Command | What it checks | Result |
|---|---|---|
| `docker run --rm -v "${PWD}:/repo:ro" zricethezav/gitleaks:v8.30.1 git /repo --redact` | every commit for passwords, keys, tokens (patterns) | 1 false positive (a container address in a comment) -> reworded, listed in `.gitleaksignore` |
| `python -m pip_audit -r requirements.txt -r requirements-api.txt -r requirements-dev.txt` | known vulnerabilities (CVE) of the pinned Python packages | pycel 1.0b30 (CVE-2024-53924): only a test tool, only for our own files -> accepted and documented |
| `npm audit` (in `web\`) | known vulnerabilities of the website packages | 0 |

**New terms.** *CVE*: a public number for a known security problem. *False positive*: a
scanner hit that is not a real problem - checked by a person and written down, never just
ignored. `--redact` hides what was found in the output (so a real secret is not printed).

Containers: api (user `app`), web (user `caddy`), keycloak (user 1000) run without root.
Images contain no `.env`: settings come from the environment when the container starts.

## Step 6: tests

| Level | Where | What |
|---|---|---|
| In-process API tests | `tests/api/test_login.py`, `test_documents.py` | tokens: valid, expired, wrong audience, wrong issuer, other key, tampered, garbage -> 401; role missing, blocked, pending -> 403; admin link flow; Excel total = page for 4 cases in de/en; owner/other customer (404)/pending (409)/guest link; new version -> new file |
| Against the stack (`pytest -m live`) | `tests/api/test_live.py` | real Keycloak tokens; page = PDF = Excel for 4 cases in de/en; HTTPS headers; HTTP redirect; two identical requests at once |
| Acceptance | `tests.acceptance.runner --driver http --base-url https://localhost:8443` | the 52 checks over HTTPS with real tokens |
| End-to-end (Playwright) | `web/e2e/` | login through Keycloak's page, PDF/Excel download with totals, logout, guest PDF, pending account -> admin links -> contract prices, session ends -> log in again with the draft kept, HTTP -> HTTPS, axe on the new pages |

**A real bug the tests found:** two identical first requests of the same person at the
same moment - the second one found the account just linked by the first and was refused.
Fix: look the account up once more before refusing (`quote_api/auth.py`).
**Another one:** the hidden login frame was blocked because the site-wide header
`frame-ancestors 'none'` also applied to `silent-check-sso.html`; the site hung on
"Wird geladen". Fix: the header block skips that file, and the start check gives up after
15 seconds instead of hanging.
**A mistake to learn from:** `docker compose up -d web` in a shell without the test
variables recreated the API container in normal mode, and one E2E run wrote 9 requests
into the development database. Now the E2E runner refuses to start unless the API uses
freight_test.

## Step 7: what to remember

- The token is the proof of identity; the API never trusts a header it cannot verify.
- New accounts are useless until an administrator links them - on purpose.
- Page, PDF and Excel show stored numbers; tests prove they are the same.
- Caddy is the only door; the certificate is local - a public server needs a real one.

## Review round (website fixes)

- **Avis**: the checkbox existed, but its label came from the charge list ("Avisierung")
  and did not say what it is. It now reads "Avisierung (telefonische Anmeldung)". Why the
  tests did not catch it: test (1) did tick the box by that label, but no test checked the
  AVIS line on the result, and most tests pre-filled a stored draft instead of using the
  form. Now the worked example (customer and guest) goes through the real form and checks
  the AVIS line (15,00 €).
- **Weight brackets** read like the price list: "2,001-2,500 kg" / "2.001–2.500 kg".
- **One guest link per request** (V028, decision 123): `/guest/<token>` shows all options;
  old per-option links forward there. The result page offers "Angebot öffnen" and "Link
  kopieren" instead of a raw address.
- **"← Zurück"** on every quote page is a real link (works after a reload, decision 124).
- **Two flaky tests fixed**: the date picker helper now waits until the calendar shows its
  days; the "API down" test accepts that the site may recover before the button is used.

## Design upgrade

The website got one design system and a professional look. Everything a reader needs to
redo or change it is in [design.md](../design.md) (the rules) and decisions 125-131.

### New terms

- **Design token**: a named value (a colour, a radius, a shadow) used everywhere instead of
  the raw value. Change it once in `web/src/styles/tokens.css` and `web/src/theme.ts`.
- **Contrast ratio**: how different two colours are in brightness, from 1:1 (same) to 21:1
  (black on white). WCAG AA asks 4.5:1 for normal text and 3:1 for large text, form borders
  and graphics that carry meaning. The ratio comes from the "relative luminance" of each
  colour: each channel is linearised (`c/12.92` for dark values, else
  `((c+0.055)/1.055)^2.4`), weighted `0.2126 R + 0.7152 G + 0.0722 B`, and the ratio is
  `(lighter + 0.05) / (darker + 0.05)`. The table in design.md was computed with this
  formula in a short Python snippet; three colours failed as text (teal, success, warning)
  and got darker text variants, two badge backgrounds were lightened.
- **Self-hosted font**: the font files are part of our build (`@fontsource/inter`) and come
  from our own server. Loading fonts from Google sends the visitor's IP address to Google
  before any consent; a German court counted that as a GDPR breach (LG München I,
  20.01.2022, 3 O 17493/20).
- **Skeleton loader**: grey blocks in the shape of the coming content instead of a spinner;
  the page does not jump when the content arrives.
- **Layout shift (CLS)**: content moving after it was painted, e.g. the footer pushed down
  by a late answer. Fixed by starting the footer below the first screen.
- **Debounce**: wait until the user stopped typing (here 500 ms) before asking the API.
- **Lighthouse**: Google's open-source page audit (npm CLI). It loads a page in a real
  Chromium and scores performance, accessibility and best practices from 0 to 100. Its
  default profile pretends to be a mid-range phone on slow 4G with a 4x slower CPU.

### Steps and why

1. **API first (contract 1.6)**: the website must never calculate, also not loading metres
   or the shipment type. So the API got `POST /preview/measures` (the engine's own steps,
   never an amount), `GET /analyst/summary` for the KPI tiles, and the form options now
   carry every number the pages show (limits, validity days, review hours, transit days).
   Verify: `pytest tests/api/test_preview_and_summary.py` (9 tests). What could go wrong:
   the preview is rate-limited like the postcode lookup - the website therefore waits
   500 ms after the last change and shares one answer between the summary and the goods step.
2. **design.md before code**: tokens, ratios, type scale, spacing, motion. Writing it first
   made the contrast problems visible before any page used the colours.
3. **Theme and frame**: Mantine theme with our palettes (main colour at index 6, light
   variants pinned to the checked pairs), sticky navy header with an account menu, footer
   with address, register and VAT id from the API, favicon, titles "<page> · <company>".
4. **Pages**: home (hero, quick start, steps, service levels, price factors, trust points,
   FAQ), request form (stepper, summary, prefilled Euro pallet, packaging cards, info box,
   exact-sizes hint, toggle cards), quote page (badges, timeline, "why this price?", print),
   guest result (login prompt, account request), my quotes, analyst (KPI tiles, gauge),
   admin. Our own SVG drawings; the Germany outline from Natural Earth via
   `scripts/make_germany_outline.py` (4.6 KB).
5. **Tests**: 349 component tests (a new one checks that every text key used in the code
   exists in German and English - a script had accidentally removed the `common` texts and
   pages showed "common.next"; the check makes that impossible to miss), E2E for every new
   part, screenshots of every page at 1280 and 360 px.

### Errors on the way, in plain words

- **A switch that never switched on**: the extras card was a `<label>` around a switch that
  has its own label, so one click toggled twice (on, then off). Now only the card's head
  reacts to clicks and the switch keeps its own label. The E2E helper clicks the visible
  track like a user (the real input is covered by it).
- **Buttons without a name on phones**: hiding the step names with `display: none` also
  hid them from screen readers; they are now hidden only visually.
- **Long German words**: "Datenschutzerklärung" at 32 px is wider than a 360 px phone; titles
  are smaller on phones and may hyphenate.
- **Performance on phones**: Lighthouse's phone profile gave 59-80 at first. Two attempts:
  only the Mantine CSS we use (CSS 42 -> 28 KB gzip) and rendering public pages before the
  login check finished, plus loading company and form options in parallel. Result: phone
  74-84, desktop 98-100. The rest is the size of React + Mantine (about 250 KB) on a
  simulated slow connection; going further needs a prerendered start page or server-side
  rendering - listed as an open question, not done on our own.

### Verify

```powershell
cd web; npm run check                      # types, lint, format, 349 tests, build, size
npm run e2e                                # stack in test mode (runbook)
npm run lighthouse; npm run lighthouse -- --desktop
```

### What to remember

- Every colour pair on the page has a checked ratio; new colours go into design.md first.
- The website shows numbers, it does not know them: limits, days and hours come from the API.
- Badges must be true: "Cheapest" only for one unique lowest price among two or more.

## Location field ("Postcode or city")

### New terms

- **Combobox**: a text field with a list of suggestions. Screen readers know it as
  `role="combobox"` with `aria-expanded` and a `listbox` of options; the arrow keys move
  through the options, Enter chooses, Esc closes.
- **Normalisation**: writing names in one comparable form. "München", "Muenchen" and
  "Munchen" become `muenchen` (ae variant) and `munchen` (a variant); the database stores
  both forms, the API turns the typed text into both and compares.
- **pg_trgm / trigram similarity**: PostgreSQL extension that cuts words into 3-letter
  pieces ("dre", "res", "esd", ...) and counts how many two words share. "Dresdn" and
  "Dresden" share enough (0.45) to be "similar"; a GIN index makes this fast.
- **Exonym**: the name another language uses for a place (Munich for München).

### Steps and why

1. **dbt model `ref.location_search`** from located places only (the same rule as phase 4:
   organisation names never have a coordinate accuracy). Two seeds: English names and
   well-known places abroad. Data tests: unique postcode/place, only located places, every
   English name points to a real place, no foreign name equals a German place. That last
   test failed at once - Salzburg is also a village in Rhineland-Palatinate (56479) - so it
   was removed from the list. Verify: `.\scripts\dbt.ps1 build --select ref_location_search+`.
2. **API** `GET /locations/search` and `/locations/postcodes` (contract 1.7) with the
   matching order exact postcode -> prefix -> name -> English name -> similar. Why "Wien"
   needs a list: German places start with "Wien" (Wiendorf, Wienhausen), so without
   knowing that Wien is Vienna the search would suggest them. Verify:
   `pytest tests/api/test_locations.py` (19 tests).
3. **Website** `LocationField` (Mantine Combobox) in the route step and the quick start.
   Choosing fills postcode and place; typing again clears the choice, so a stale postcode
   can never be sent with a different town.
4. **Tests**: component tests (keyboard, "only Germany"), E2E: "munich" -> show all ->
   80331 München -> the worked example still 592,76 € (also the guest: 636,45 €), "01219"
   -> Dresden, "Wien" -> hint and field error, "Dresdn" -> Dresden; screenshot of the open
   list `docs/images/website/location-suggestions.png`.

### Errors on the way, in plain words

- An index on a `char(5)` column cannot use `text_pattern_ops`: the postcode is cast to text.
- Typing after a choice erased the text: the field copied every outside value change back
  into the text, also the "cleared" one. Now only real values are copied.
- The suggestion list opened upwards over the label; it now always opens below.
- The highlighted option was dark with grey text (contrast 1.1:1); it is light primary now
  (5.0:1).

## 10 questions to answer about phase 11
1. Why does the API trust the role from its own account table and not only the token? *(The
   token proves who you are; what you may do and which customer you belong to is the
   company's decision, kept in `app.web_user`.)*
2. What is the difference between authentication and authorisation in this platform?
3. Why is Caddy the single entry, and why has the API no port of its own on the host?
4. Why is a new self-registered account PENDING, and who changes that?
5. Why are page, PDF and Excel guaranteed to show the same amounts?
6. Why does every option of a guest request share one private link, and why is it never
   shown as plain text?
7. Why is Inter served from our own server instead of Google Fonts?
8. Why is "Cheapest" only shown when exactly one option is the cheapest?
9. How does the "Postcode or city" field avoid organisation names from GeoNames?
10. Why did a click on the extras card toggle the switch twice, and how was it fixed?
