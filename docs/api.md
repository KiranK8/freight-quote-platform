# Quote API (phase 9)

The quote API puts the pricing engine (phase 7) and the request contract (phase 8,
[api_contract.md](api_contract.md)) behind HTTP. The website (phase 10), the analysts and
later other systems use it; the browser never calculates a price.

- Base path `/api/v1`, JSON in and out, UTF-8, amounts as strings with 2 decimals (EUR).
- Code: `quote_api/` (FastAPI). Routers only speak HTTP; the work is done in
  `quote_api/services/` (submit, lifecycle, views, outbox), which call
  `common.contracts.service.submit`, the engine and the store.
- Contract version 1.1 (requests with 1.0 are accepted; changelog in
  [api_contract.md](api_contract.md)): models in `common/contracts/messages.py`, JSON Schemas in
  [contracts/](contracts/); a test checks that `/openapi.json` uses exactly these schemas.
- Design decisions 93-103 in [decisions.md](decisions.md); protection in
  [security.md](security.md).

## Starting it

| Mode | Command | Database |
|---|---|---|
| Local, reloads on every code change | `uvicorn quote_api.main:create_app --factory --reload --port 8000` (venv active) | `POSTGRES_DB` from `.env` (freight) |
| Docker container | `docker compose up -d api` (after `docker compose build api`) | freight, or freight_test with `$env:API_POSTGRES_DB = "freight_test"` |

Then: <http://127.0.0.1:8000/health>, <http://127.0.0.1:8000/ready> and the interactive
documentation <http://127.0.0.1:8000/docs> (only with `APP_ENV=dev`). Use `127.0.0.1`, not
`localhost`: on Windows `localhost` first tries IPv6 and every new connection waits
about 2 seconds.

## Authentication (development login now, Keycloak in phase 11)

| Caller | Phase 9 (APP_ENV=dev only) | Phase 11 |
|---|---|---|
| Customer, analyst, admin | header `X-Dev-User: <user_id>`; the user must exist in `app.web_user` with status ACTIVE | Keycloak token; only the dependency `get_auth` is replaced |
| Guest | no `X-Dev-User`; `X-Dev-Captcha: passed` marks a solved captcha | real captcha |

Development users (`python scripts/seed_dev_users.py`): `dev-customer-4711`,
`dev-customer-2250`, `dev-customer-blocked` (blocked: 403 `ACCOUNT_BLOCKED`),
`dev-analyst`, `dev-admin`; `--acceptance` adds `dev-customer-<no>` for every customer of
the acceptance cases. The API refuses to start when `auth_mode: dev` is configured and
`APP_ENV` is not `dev`.

Rules: 401 `LOGIN_REQUIRED` without (valid) login; 403 `FORBIDDEN` with the wrong role; a
customer sees only quotes of their own customer number - any other quote number gives
404 `NOT_FOUND` (never 403, so quote numbers cannot be probed). Guests reach their quotes
only through the private link (token, compared in constant time).

## Endpoints

| Method and path | Who | Success | Purpose |
|---|---|---|---|
| `GET /health` | anyone | 200 | the process is alive (Docker health check) |
| `GET /ready` | anyone | 200 / 503 | database and reference data reachable |
| `GET /api/v1/postcodes/{plz}` | anyone | 200 | town and state of a postcode (60/minute per IP) |
| `GET /api/v1/reference/form-options` | anyone | 200 | service levels, packaging, extras, decline reasons, earliest and latest pickup date |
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
| `GET /api/v1/guest/quotes/{token}` | guest link | 200 | the guest's quote |
| `POST /api/v1/guest/quotes/{token}/accept` / `decline` | guest link | 200 | as for customers |
| `GET /api/v1/analyst/queue?limit=&offset=` | analyst, admin | 200 | quotes waiting for approval, oldest first |
| `GET /api/v1/analyst/quotes/{quote_no}` | analyst, admin | 200 | quote with cost, margin, history, reasons, events, versions |
| `GET /api/v1/analyst/requests/{request_id}` | analyst, admin | 200 | the request as priced at submission, also without any price (NEEDS_APPROVAL) |
| `POST /api/v1/analyst/quotes/{quote_no}/approve` | analyst, admin | 200 | approve a quote waiting for approval |
| `POST /api/v1/analyst/quotes/{quote_no}/reject` | analyst, admin | 200 | reject it with an internal reason and a message for the customer |
| `POST /api/v1/analyst/quotes/{quote_no}/reprice` | analyst, admin | 200 | price the request again with today's reference data (new version) |
| `GET /api/v1/admin/status` | admin | 200 | version, today, reference build, cache, pool, quotes and e-mail orders by status |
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
- `GET /api/v1/analyst/quotes/{quote_no}`: `AnalystQuoteDetail` = `QuoteDetail` + customer,
  service type, contract, tariff, zone, km, cost, margin, history (verdict, scope,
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
  extras and decline reasons, each with German and English names.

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
| Everyone | 60 per minute | client IP | postcode lookup |

Above the limit: 429 with `Retry-After`. The client IP is the direct connection; behind
the HTTPS proxy of phase 11 the forwarded address must be used (open question). Test
containers raise the limits with `API_RATE_LIMIT_GUEST/CUSTOMER/POSTCODE`.

## Trying it yourself

1. **Swagger UI**: open <http://127.0.0.1:8000/docs>, "Authorize" is not needed: fill the
   header field `x-dev-user` of an endpoint with `dev-customer-4711`, click "Try it out".
2. **VS Code REST Client**: open [../api_examples.http](../api_examples.http) and click
   "Send Request" above each block (extension "REST Client").
3. **PowerShell**:

```powershell
$api = "http://127.0.0.1:8000/api/v1"
$h4711 = @{ "X-Dev-User" = "dev-customer-4711" }
$analyst = @{ "X-Dev-User" = "dev-analyst" }

# health and form data
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod "$api/postcodes/20457"
Invoke-RestMethod "$api/reference/form-options"

# submit the worked example with a new request id
$body = Get-Content tests\acceptance\requests\REQ-0001.json -Raw -Encoding utf8 | ConvertFrom-Json
$body.request_id = [guid]::NewGuid().ToString()
$json = $body | ConvertTo-Json -Depth 10
$answer = Invoke-RestMethod -Method Post "$api/quotes" -Headers $h4711 -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($json))
$quote = $answer.options[0].quote_number
$answer.options[0] | Select-Object quote_number, status, net_eur, gross_eur

# the same again: 200 with header Idempotent-Replay
$r = Invoke-WebRequest -Method Post "$api/quotes" -Headers $h4711 -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($json))
$r.StatusCode; $r.Headers["Idempotent-Replay"]

# read, list, accept
Invoke-RestMethod "$api/quotes/$quote" -Headers $h4711
Invoke-RestMethod "$api/quotes?status=SHOWN&limit=5" -Headers $h4711
Invoke-RestMethod -Method Post "$api/quotes/$quote/accept" -Headers $h4711 -ContentType "application/json" -Body '{"option":"STANDARD"}'

# case 4: customer 2250, waits for approval; the analyst approves
$b4 = Get-Content tests\acceptance\requests\REQ-0004.json -Raw -Encoding utf8 | ConvertFrom-Json
$b4.request_id = [guid]::NewGuid().ToString()
$a4 = Invoke-RestMethod -Method Post "$api/quotes" -Headers @{ "X-Dev-User" = "dev-customer-2250" } -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes(($b4 | ConvertTo-Json -Depth 10)))
$q4 = $a4.options[0].quote_number
Invoke-RestMethod "$api/analyst/queue" -Headers $analyst
Invoke-RestMethod "$api/analyst/quotes/$q4" -Headers $analyst
Invoke-RestMethod -Method Post "$api/analyst/quotes/$q4/approve" -Headers $analyst -ContentType "application/json" -Body '{"note":"margin accepted"}'

# error answers: Invoke-RestMethod throws; read the body like this
try { Invoke-RestMethod "$api/quotes" } catch { $_.ErrorDetails.Message }
```

Send German text (umlauts) as UTF-8 bytes as above; a body in another encoding is answered
with 422 `BODY_INVALID_JSON`.
