# Quote API (phases 9-11)

The quote API puts the pricing engine (phase 7) and the request contract (phase 8,
[api_contract.md](api_contract.md)) behind HTTP. The website (phase 10), the analysts and
later other systems use it; the browser never calculates a price.

- Base path `/api/v1`, JSON in and out, UTF-8, amounts as strings with 2 decimals (EUR).
- Code: `quote_api/` (FastAPI). Routers only speak HTTP; the work is done in
  `quote_api/services/` (submit, lifecycle, views, outbox), which call
  `common.contracts.service.submit`, the engine and the store.
- Contract version 1.5 (requests with 1.0-1.4 are accepted; changelog in
  [api_contract.md](api_contract.md)): models in `common/contracts/messages.py`, JSON Schemas in
  [contracts/](contracts/); a test checks that `/openapi.json` uses exactly these schemas.
- Design decisions 93-103 and 118-124 in [decisions.md](decisions.md); protection in
  [security.md](security.md).

## Starting it

| Mode | Command | Database |
|---|---|---|
| Docker stack (normal) | `docker compose up -d` (after `docker compose build api web`) | freight, or freight_test with `$env:API_POSTGRES_DB = "freight_test"` |
| Local, reloads on every code change | `uvicorn quote_api.main:create_app --factory --reload --port 8000` (venv active; set `API__AUTH__JWKS_URL=https://localhost:8443/auth/realms/freight/protocol/openid-connect/certs` and `SSL_CERT_FILE=certs\caddy-root.crt` so it can fetch Keycloak's keys) | `POSTGRES_DB` from `.env` |

Since phase 11 the API has no port on the host: it is reached through Caddy at
<https://localhost:8443/api/health>, <https://localhost:8443/api/ready> and the interactive
documentation <https://localhost:8443/api/docs> (only with `APP_ENV=dev`).

## Authentication (Keycloak, phase 11)

Every call of a logged-in user carries `Authorization: Bearer <access token>` from
Keycloak (realm `freight`, client `web`; tests: client `test-runner`). The API checks the
signature (Keycloak's public keys, cached), issuer `https://localhost:8443/auth/realms/freight`,
audience `quote-api`, expiry (decision 118). Without the header the caller is a guest.

| Situation | Answer |
|---|---|
| no token on a page that needs a login | 401 `LOGIN_REQUIRED` |
| expired token / any other invalid token | 401 `TOKEN_EXPIRED` / `TOKEN_INVALID` (header `WWW-Authenticate: Bearer`) |
| account role not in the token | 403 `ROLE_MISSING` |
| account PENDING (first login, no customer linked yet) | 403 `ACCOUNT_PENDING` (`GET /api/v1/me` still answers, with `status: PENDING`) |
| account BLOCKED | 403 `ACCOUNT_BLOCKED` |
| wrong role for the endpoint | 403 `FORBIDDEN` |

The first call with a new token creates the account (PENDING, customer suggested by the
e-mail domain); development accounts (`python scripts/seed_dev_users.py`) are linked once
by their verified e-mail. An administrator links the customer (`POST
/api/v1/admin/users/{id}/link`). Guests need no captcha (decision 119); they are limited
per IP. A customer sees only quotes of their own customer number - any other quote number
gives 404 `NOT_FOUND` (never 403, so quote numbers cannot be probed). Guests reach their
quotes only through the private link (token, compared in constant time).

## Endpoints

| Method and path | Who | Success | Purpose |
|---|---|---|---|
| `GET /health` (through Caddy: `/api/health`) | anyone | 200 | the process is alive (Docker health check) |
| `GET /ready` (through Caddy: `/api/ready`) | anyone | 200 / 503 | database and reference data reachable |
| `GET /api/v1/postcodes/{plz}` | anyone | 200 | town and state of a postcode (60/minute per IP) |
| `GET /api/v1/reference/form-options` | anyone | 200 | service levels (with transit days), packaging, extras, decline reasons, earliest and latest pickup date, shipment-type limits, quote validity days, review target hours (1.6) |
| `GET /api/v1/locations/search?q=&lang=&limit=` | anyone (60 per minute per IP) | 200, 422 | suggestions of the "Postcode or city" field: at most 8 postcodes/places in Germany plus the total; 1.7 |
| `GET /api/v1/locations/postcodes?place=&state=` | anyone (60 per minute per IP) | 200 | all postcodes of one place ("show all N postcodes"); 1.7 |
| `POST /api/v1/preview/measures` | anyone (60 per minute per IP) | 200, 422 | loading metres, chargeable weight, shipment type and route of goods being entered - never a price; 1.6 |
| `GET /api/v1/reference/pickup-dates?plz=` | anyone (60 per minute per IP) | 200, 404, 422 | every allowed pickup day (working days of the postcode's state, lead days, 90-day window); 1.2 |
| `GET /api/v1/reference/company` | anyone | 200 | public company profile (name, address, register, VAT id; never bank details); 1.2 |
| `GET /api/v1/reference/terms?lang=de\|en` | anyone | 200, 422 | quote terms in German or English; 1.2 |
| `GET /api/v1/me` | logged-in user | 200, 401, 403 | who is logged in (name, role, customer number and name); 1.2 |
| `POST /api/v1/quotes` | customer, guest | 201 new, 200 replay | submit a freight request, get the priced options |
| `GET /api/v1/quotes?status=&limit=&offset=` | customer | 200 | own quotes, newest first, paginated |
| `GET /api/v1/quotes/{quote_no}` | customer (owner) | 200 | one quote (latest version) |
| `GET /api/v1/quotes/{quote_no}/request` | customer (owner) | 200, 404 | the stored request as a request body, to pre-fill "change request" (send it with a new `request_id` and `replaces_quote_no`); 1.2 |
| `POST /api/v1/quotes/{quote_no}/accept` | customer (owner) | 200 | accept an option; the others are withdrawn |
| `POST /api/v1/quotes/{quote_no}/decline` | customer (owner) | 200 | decline with a reason |
| `GET /api/v1/guest/requests/{token}` | guest link | 200, 404 | the guest's request with all options side by side (`GuestRequest`); 1.5 |
| `POST /api/v1/guest/requests/{token}/quotes/{quote_no}/accept` / `decline` | guest link | 200, 404, 409 | accept or decline an option of the request; 1.5 |
| `GET /api/v1/guest/requests/{token}/quotes/{quote_no}/pdf` / `xlsx` | guest link | 200, 404, 409 | an option as PDF or Excel; 1.5 |
| `GET /api/v1/guest/quotes/{token}` | older per-option link | 200 | one option (before 1.5); `guest_request_link` names the request's link |
| `POST /api/v1/guest/quotes/{token}/accept` / `decline` | guest link | 200 | as for customers |
| `GET /api/v1/analyst/queue?limit=&offset=` | analyst, admin | 200 | quotes waiting for approval, oldest first |
| `GET /api/v1/analyst/summary` | analyst, admin | 200 | KPI tiles: waiting, oldest waiting (working hours), approved today, average margin of the waiting quotes; 1.6 |
| `GET /api/v1/analyst/quotes/{quote_no}` | analyst, admin | 200 | quote with cost, margin, history, reasons, events, versions |
| `GET /api/v1/analyst/requests/{request_id}` | analyst, admin | 200 | the request as priced at submission, also without any price (NEEDS_APPROVAL) |
| `POST /api/v1/analyst/quotes/{quote_no}/approve` | analyst, admin | 200 | approve a quote waiting for approval |
| `POST /api/v1/analyst/quotes/{quote_no}/reject` | analyst, admin | 200 | reject it with an internal reason and a message for the customer |
| `POST /api/v1/analyst/quotes/{quote_no}/reprice` | analyst, admin | 200 | price the request again with today's reference data (new version) |
| `GET /api/v1/quotes/{quote_no}/pdf` / `xlsx?lang=de\|en` | customer (owner) | 200, 404, 409 | the quote as PDF or Excel (once the price was shown, else 409 `DOCUMENT_NOT_AVAILABLE`); 1.4 |
| `GET /api/v1/guest/quotes/{token}/pdf` / `xlsx` | older per-option link | 200, 404, 409 | the same for guests; 1.4 |
| `GET /api/v1/admin/status` | admin | 200 | version, today, reference build, cache, pool, quotes and e-mail orders by status |
| `GET /api/v1/admin/users?status=` | admin | 200 | login accounts (PENDING first), with the suggested customer; 1.4 |
| `POST /api/v1/admin/users/{id}/link` | admin | 200, 404, 422 | link a customer and activate the account; 1.4 |
| `POST /api/v1/admin/users/{id}/role` / `block` | admin | 200, 403, 404 | set the role (the realm role must also be granted in Keycloak) / block; never the own account; 1.4 |
| `POST /api/v1/admin/cache/refresh` | admin | 200 | empty the snapshot cache and re-read the build id |

### Submit: `POST /api/v1/quotes`

Body: `QuoteRequestBody` ([contracts/quote_request.schema.json](contracts/quote_request.schema.json)),
e.g. `tests/acceptance/requests/REQ-0001.json` - customer 4711, 4 Euro pallets, 1,450 kg,
Hamburg 20457 -> München 80331, pickup 2026-11-10. The browser makes a new `request_id`
(UUID) for every submission. A changed request names the quote it replaces:
`"replaces_quote_no": "Q-2026-000905"` (or, as in phase 8, `previous_request_id`).

| Status | When | Body |
|---|---|---|
| 201 Created | new request; header `Location: /api/v1/quotes/<first quote>` | `QuoteResponse` |
| 200 OK + `Idempotent-Replay: true` | the same `request_id` and body again (double click, retry) | the stored answer, with the **current** `status`, `valid_until` and `allowed_actions` of each option (after the expiry check; amounts once the price has been shown, e.g. after approval) |
| 409 `REQUEST_ID_REUSED` | the same `request_id` with another body (or another customer) | `ErrorResponse` |
| 409 `QUOTE_CLOSED` | the replaced quote is already accepted, declined, expired or withdrawn | `ErrorResponse` |
| 422 | input errors (all at once, field = JSON path), stored as `REJECTED_INPUT`; a replay gives the same 422 | `ErrorResponse` |
| 403 `FORBIDDEN` | analysts and admins do not submit requests | `ErrorResponse` |

Answer for the worked example (shortened):

```json
{
  "schema_version": "1.1",
  "request_id": "2504f48a-d086-4b3b-b236-5d66ae3fdabc",
  "request_status": "PRICED",
  "price_date": "2026-11-10",
  "options": [{
    "quote_number": "Q-2026-002010", "version": 1, "service_level": "STANDARD",
    "status": "SHOWN", "valid_until": "2026-11-10",
    "lines": [{"charge_code": "BASE_FREIGHT", "description": "Base freight (zone 7, 2000-2500 kg)",
               "basis": "PER_100KG", "rate": "15.8000", "quantity": "24", "unit": "100 kg",
               "amount": "379.20", "vat_rate": "19.00"}, "..."],
    "net_eur": "498.12", "vat_eur": "94.64", "gross_eur": "592.76", "guest_link": null
  }],
  "defaults_applied": [],
  "warnings": [{"code": "WAITING_TIME_NOT_QUOTED", "message_de": "...", "message_en": "..."}],
  "messages": [{"code": "PRICE_SHOWN", "message_de": "Ihr Preis ist sofort gültig.",
                "message_en": "Your price is valid now."}]
}
```

A quote waiting for approval (case 4, customer 2250) has `"status": "PENDING_APPROVAL"`, no
lines and no amounts, and the message `PRICE_IN_REVIEW`. Customer and guest answers never
contain cost, margin, history or reason codes.

### My quotes: `GET /api/v1/quotes`

Query: `status` (one quote status, optional), `limit` 1-100 (default 20), `offset` (default
0). Overdue open quotes are marked EXPIRED before listing.

```json
{"schema_version": "1.1",
 "items": [{"quote_number": "Q-2026-000905", "version": 1, "status": "SHOWN",
            "service_level": "STANDARD", "customer_reference": "PO-2026-118",
            "price_date": "2026-11-10", "valid_until": "2026-11-10",
            "pickup_plz": "20457", "delivery_plz": "80331", "gross_eur": "592.76"}],
 "total": 691, "limit": 20, "offset": 0}
```

### One quote: `GET /api/v1/quotes/{quote_no}`

`QuoteDetail`: the latest version with request data, lines and amounts (only once the
price was shown), `allowed_actions` (`ACCEPT`, `DECLINE` while SHOWN or APPROVED and
valid), `other_options` (the other service levels of the request) and `messages` (e.g.
`QUOTE_EXPIRED_INFO`, or `QUOTE_REJECTED_INFO` plus the analyst's message
`MESSAGE_FROM_PRICING`). 404 if the quote does not exist or belongs to another customer.

**Language of price lines (contract 1.3):** `Accept-Language: en` gives English line texts
("Base freight (zone 7, 2000-2500 kg)"), anything else German ("Grundfracht (Zone 7,
2000-2500 kg)"); the same for `POST /api/v1/quotes`, guest and analyst quote pages
(decision 117). Amounts never change with the language.

### Accept and decline

```
POST /api/v1/quotes/Q-2026-002011/accept      {"option": "EXPRESS"}
POST /api/v1/quotes/Q-2026-002013/decline     {"reason": "PRICE", "text": "too expensive"}
```

`option` is the service level to accept; it may be any option of the same request, so
the website can send the number of the quote that is open on the page. Answer
`ActionResult`:

```json
{"schema_version": "1.1", "quote_number": "Q-2026-002012", "version": 1, "status": "ACCEPTED",
 "valid_until": "2026-11-10",
 "withdrawn": [{"quote_number": "Q-2026-002011", "version": 1, "service_level": "STANDARD", "status": "WITHDRAWN"},
               {"quote_number": "Q-2026-002013", "version": 1, "service_level": "FIXED_DAY", "status": "WITHDRAWN"}],
 "new_versions": []}
```

Decline reasons: `PRICE`, `TRANSIT_TIME`, `SERVICE`, `OTHER` (stored in
`quote.quote_outcome` as LOST; an accepted quote is WON). Errors: 409 `INVALID_STATE`
(e.g. accepting a declined quote), 409 `QUOTE_EXPIRED`, 422 `OPTION_NOT_AVAILABLE`.

### Analyst

- `GET /api/v1/analyst/queue`: `{"items": [{"quote_number": "Q-2026-000095", "customer_id": "2250", "gross_eur": "523.21", "margin_pct": "10.53", "decision_reasons": ["MARGIN_BELOW_FLOOR"], ...}], "total": 126, ...}`
- `GET /api/v1/analyst/summary` (1.6): `{"waiting": 3, "oldest_waiting_working_hours": "5.2",
  "review_target_hours": "4", "approved_today": 1, "average_margin_pct_waiting": "10.53"}` -
  the latest version of each quote, "today" in the office time zone.
- `GET /api/v1/analyst/quotes/{quote_no}`: `AnalystQuoteDetail` = `QuoteDetail` + customer,
  service type, contract, tariff, zone, km, cost, margin, minimum margin of the policy (1.6), history (verdict, scope,
  compared, band, value, p10/median/p90), decision reasons, approval, events, versions.
- `POST .../approve` `{"note": "..."}` (body optional): PENDING_APPROVAL -> APPROVED;
  `valid_until` = approval date + 14 days (`validity_days`), but not after the pickup date;
  the review item is resolved; e-mail order `QUOTE_READY` to the customer.
- `POST .../reject` `{"reason": "internal", "customer_message": "shown to the customer"}`:
  PENDING_APPROVAL -> WITHDRAWN (event REJECTED); e-mail order `QUOTE_REJECTED`.
- `POST .../reprice`: the whole request is priced again with today's reference data; every
  open option gets a new version, the old versions are WITHDRAWN; the answer lists both.

### Reference

- `GET /api/v1/postcodes/20457` -> `{"plz": "20457", "city": "Hamburg", "state": "Hamburg", "location_accuracy": "EXACT"}`;
  422 `POSTCODE_INVALID` (not 5 digits), 404 `POSTCODE_UNKNOWN`.
- `GET /api/v1/reference/form-options` -> today, earliest pickup (next working day),
  latest pickup (today + 90 days), service levels, packaging types with default sizes,
  extras and decline reasons, each with German and English names; 1.6 adds the
  shipment-type limits (`service_types`), `quote_validity_days`, `review_target_hours` and
  `transit_days` per service level - the website shows these numbers, it never knows them.
- `GET /api/v1/locations/search?q=munich` (1.7) -> `{"results": [{"plz": "80335", "city": "München",
  "place": null, "state": "Bayern", "label": "80335 München", "matched_by": "EXONYM", "exonym": "Munich",
  "postcode_count": 75}], "total": 1, "outside_germany": false}`. Order: exact postcode (5 digits, every
  German postcode; without a located place the area's main city), postcode prefix (2-4 digits), place
  names starting with the text ("münchen", "muenchen", "munchen" all match; one suggestion per place and
  state with its central postcode; exact names first, then places with more postcodes), English names
  (`ref.city_exonym`), and only when nothing matched and 4+ letters were typed, similar names for typing
  errors (pg_trgm, "Dresdn"). A known place outside Germany typed exactly (`ref.foreign_place`, "Wien")
  gives no suggestion and `outside_germany: true`. Only located GeoNames places, never organisation names.
- `POST /api/v1/preview/measures` (1.6) with `{"lines": [{"quantity": 4, "packaging": "EUP",
  "height_cm": "150", "total_weight_kg": "1450", "stackable": false}], "pickup_plz": "20457",
  "delivery_plz": "80331"}` -> loading metres per line, the chargeable weight with its German
  and English sentence, `service_type` GROUPAGE, `truck_ldm` 13.6 and the route (coordinates of
  both postcodes, 764 road km). The engine's own steps 3 and 4 with today's rules, so the
  website's truck graphic and map show what the quote will be based on. Goods are checked like
  a request (422, same codes); without lines only the route is answered; an unknown postcode
  gives `route: null` (the form shows its own message). No amount, ever.

## The quote state machine

```mermaid
stateDiagram-v2
    [*] --> SHOWN: submit (within margin policy)
    [*] --> PENDING_APPROVAL: submit (needs approval)
    PENDING_APPROVAL --> APPROVED: analyst approve
    PENDING_APPROVAL --> WITHDRAWN: analyst reject
    SHOWN --> ACCEPTED: customer accept
    SHOWN --> DECLINED: customer decline
    APPROVED --> ACCEPTED: customer accept
    APPROVED --> DECLINED: customer decline
    SHOWN --> EXPIRED: valid_until < today
    PENDING_APPROVAL --> EXPIRED: valid_until < today
    APPROVED --> EXPIRED: valid_until < today
    SHOWN --> WITHDRAWN: new version / other option accepted
    PENDING_APPROVAL --> WITHDRAWN: new version
    APPROVED --> WITHDRAWN: new version / other option accepted
    ACCEPTED --> [*]
    DECLINED --> [*]
    EXPIRED --> [*]
    WITHDRAWN --> [*]
```

- Expiry is checked on every read and before every action (no background job yet).
- Every change writes `quote.quote_event`; a database trigger (`quote_status_change`)
  refuses any change not in this diagram, whatever code tries it.
- Any other action: 409 `INVALID_STATE` (409 `QUOTE_EXPIRED` for an expired quote).

## E-mail orders (transactional outbox)

Written into `ops.email_outbox` in the same transaction as the change; nothing is sent in
phase 9 (sender: phase 12).

| Template | When | Recipient |
|---|---|---|
| `REQUEST_RECEIVED` | new request | the user (`USER`) or the request's contact (`GUEST_REQUEST`) |
| `QUOTE_READY` | approve; reprice that shows a price | the requester |
| `QUOTE_REJECTED` | reject (payload: the customer message) | the requester |
| `QUOTE_ACCEPTED_SALES` | accept | `SALES` |

## Errors

Every error has the phase 8 format: `{"schema_version": "1.1", "request_id": <body's id
or null>, "errors": [{"field", "code", "message_de", "message_en"}], "error_id": null}`.
The id of the HTTP call is in the response header `X-Request-ID` (send your own to follow
a request through the logs).

| Status | Codes |
|---|---|
| 401 | `LOGIN_REQUIRED` |
| 403 | `FORBIDDEN`, `ACCOUNT_BLOCKED` |
| 404 | `NOT_FOUND`, `POSTCODE_UNKNOWN` |
| 405 | `METHOD_NOT_ALLOWED` |
| 409 | `REQUEST_ID_REUSED`, `INVALID_STATE`, `QUOTE_EXPIRED`, `QUOTE_CLOSED`, `REPRICE_NOT_POSSIBLE` |
| 413 | `BODY_TOO_LARGE` (over 256 KB) |
| 422 | every input code of the contract ([api_contract.md](api_contract.md)), `BODY_INVALID_JSON`, `FIELD_INVALID` with `field` = `query.limit` / `path.plz` for wrong query or path values, `OPTION_NOT_AVAILABLE`, `REPLACED_QUOTE_UNKNOWN`, `PREVIOUS_REQUEST_UNKNOWN`, `REPLACE_TWICE` |
| 429 | `RATE_LIMITED` + header `Retry-After` (seconds) |
| 500 | `INTERNAL_ERROR` with `error_id` (details only in the log, never a stack trace) |
| 503 | `SERVICE_UNAVAILABLE` + `Retry-After: 30` (database unreachable) |

## Rate limits (config/api.yaml)

| Who | Limit | Counted per | Endpoints |
|---|---|---|---|
| Guests | 10 per hour | client IP | submit, guest link endpoints |
| Customers | 120 per hour | user | submit, my quotes, accept, decline |
| Everyone | 60 per minute | client IP | postcode lookup, location search (the website asks 250 ms after the last key), pickup dates, measures preview (the website asks 500 ms after the last change) |

Above the limit: 429 with `Retry-After`. The client IP is the one Caddy writes into
`X-Forwarded-For` (believed only from the Caddy container, decision 121). Test
containers raise the limits with `API_RATE_LIMIT_GUEST/CUSTOMER/POSTCODE`.

## Trying it yourself

1. **Swagger UI**: open <https://localhost:8443/api/docs> (dev only). Get a token first
   (block 3 below) and paste it under "Authorize" as `Bearer <token>`.
2. **VS Code REST Client**: open [../api_examples.http](../api_examples.http), send the
   "Login" blocks, then any other block ("Send Request", extension "REST Client").
3. **PowerShell** (trust Caddy's certificate first, runbook "Trust the local certificate"):

```powershell
$base = "https://localhost:8443"; $api = "$base/api/v1"
$pw = (Select-String -Path .env -Pattern '^KEYCLOAK_TEST_PASSWORD=(.*)$').Matches[0].Groups[1].Value
function Login($user) {
  $t = Invoke-RestMethod -Method Post "$base/auth/realms/freight/protocol/openid-connect/token" `
    -Body @{ grant_type = "password"; client_id = "test-runner"; username = $user; password = $pw }
  @{ Authorization = "Bearer $($t.access_token)" }
}
$h4711 = Login "kunde4711"; $analyst = Login "analyst"   # tokens live 5 minutes

# health and form data
Invoke-RestMethod "$base/api/ready"
Invoke-RestMethod "$api/postcodes/20457"
Invoke-RestMethod "$api/reference/form-options"

# submit the worked example with a new request id
$body = Get-Content tests\acceptance\requests\REQ-0001.json -Raw -Encoding utf8 | ConvertFrom-Json
$body.request_id = [guid]::NewGuid().ToString()
$json = $body | ConvertTo-Json -Depth 10
$answer = Invoke-RestMethod -Method Post "$api/quotes" -Headers $h4711 -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($json))
$quote = $answer.options[0].quote_number
$answer.options[0] | Select-Object quote_number, status, net_eur, gross_eur, allowed_actions

# the same again: 200 with header Idempotent-Replay
$r = Invoke-WebRequest -Method Post "$api/quotes" -Headers $h4711 -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($json))
$r.StatusCode; $r.Headers["Idempotent-Replay"]

# read, list, documents, accept
Invoke-RestMethod "$api/quotes/$quote" -Headers $h4711
Invoke-RestMethod "$api/quotes?status=SHOWN&limit=5" -Headers $h4711
Invoke-WebRequest "$api/quotes/$quote/pdf?lang=de" -Headers $h4711 -OutFile "$env:TEMP\$quote.pdf"
Invoke-WebRequest "$api/quotes/$quote/xlsx?lang=en" -Headers $h4711 -OutFile "$env:TEMP\$quote.xlsx"
Invoke-RestMethod -Method Post "$api/quotes/$quote/accept" -Headers $h4711 -ContentType "application/json" -Body '{"option":"STANDARD"}'

# case 4: customer 2250, waits for approval; the analyst approves
$b4 = Get-Content tests\acceptance\requests\REQ-0004.json -Raw -Encoding utf8 | ConvertFrom-Json
$b4.request_id = [guid]::NewGuid().ToString()
$a4 = Invoke-RestMethod -Method Post "$api/quotes" -Headers (Login "kunde2250") -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes(($b4 | ConvertTo-Json -Depth 10)))
$q4 = $a4.options[0].quote_number
Invoke-RestMethod "$api/analyst/queue" -Headers $analyst
Invoke-RestMethod -Method Post "$api/analyst/quotes/$q4/approve" -Headers $analyst -ContentType "application/json" -Body '{"note":"margin accepted"}'

# error answers: Invoke-RestMethod throws; read the body like this
try { Invoke-RestMethod "$api/quotes" } catch { $_.ErrorDetails.Message }
```

Send German text (umlauts) as UTF-8 bytes as above; a body in another encoding is answered
with 422 `BODY_INVALID_JSON`.

## Documents (phase 11, decision 120)

The PDF and the Excel file of a quote version are made on the first download and kept in
`quotes/<year>/<quote>-v<version>-<lang>.<pdf|xlsx>` (path and SHA-256 in
`quote.quote_document`); later downloads read the file. The Excel file calculates its
amounts with formulas (Amount = Rate x Quantity, VAT, total) and has a hidden sheet
`_meta` (quote number, version, language, content hash). Every download writes the event
`PDF_DOWNLOADED` or `XLSX_DOWNLOADED`. `python scripts/read_quote_document.py <file>`
prints number and totals of a file this platform generated.
