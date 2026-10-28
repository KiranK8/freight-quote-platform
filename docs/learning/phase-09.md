# Phase 9 learning notes: the quote API

Phase 9 puts the pricing engine behind a web interface. Until now a price could only be
calculated from Python code or the command line; from now on the website (phase 10), the
analysts and later other systems ask over HTTP. Nothing in the pricing rules changes.

## The big picture

```
browser / curl / test  --HTTP-->  Uvicorn  -->  FastAPI app (quote_api)
                                                  middleware: request id, size limit,
                                                              security headers, timing
                                                  router  (only HTTP: paths, status codes)
                                                  service (business: submit, lifecycle)
                                                  engine + store (phase 7/8)
                                                  PostgreSQL (pool of api_user connections)
```

Worked example throughout: customer **4711** asks for 4 Euro pallets, 1,450 kg, Hamburg
20457 -> München 80331, pickup 2026-11-10 (clock 2026-11-02). The engine gives 498.12 net,
592.76 gross, status SHOWN. In phase 9 the same answer comes back from
`POST /api/v1/quotes` with status code 201.

## Concepts in simple words

**API (application programming interface).** A fixed set of questions one program can ask
another, with fixed answers. Our API answers questions like "price this request", "show me
quote Q-2026-000123", "accept it". The website never calculates; it only asks the API.

**Endpoint.** One address plus one method, e.g. `POST /api/v1/quotes` (submit a request)
or `GET /api/v1/quotes/Q-2026-000123` (read one quote). The `{quote_no}` part of a path is
a *path parameter*; `?status=SHOWN&limit=20` after a path are *query parameters*.

**HTTP methods.** The verb of a request. `GET` reads and changes nothing the caller can
see (we only mark overdue quotes EXPIRED on read); `POST` creates or triggers something
(submit, accept, approve). We do not need PUT or DELETE.

**Status codes.** A three-digit number in every answer:

| Code | Meaning | Example |
|---|---|---|
| 200 OK | it worked, here is the answer | quote read; a repeated submission (replay) |
| 201 Created | something new was stored | new quote for 4711 |
| 401 Unauthorized | we do not know who you are | no login header |
| 403 Forbidden | we know you, but you may not do this | customer opens the analyst queue |
| 404 Not Found | does not exist - or is not yours (we do not say which) | 2250 opens a 4711 quote |
| 409 Conflict | the request clashes with the current state | accept an already declined quote |
| 413 Payload Too Large | body bigger than 256 KB | |
| 422 Unprocessable Content | the body is wrong | pickup on a Sunday |
| 429 Too Many Requests | rate limit reached; `Retry-After` says when to try again | 11th guest request in an hour |
| 500 Internal Server Error | our fault; the answer only has an `error_id` | |
| 503 Service Unavailable | the database is not reachable | database stopped |

**FastAPI.** A Python framework: you write a normal function, decorate it with the path
and method, and declare its inputs with types. FastAPI reads the JSON body into our
Pydantic models (`QuoteRequestBody`), checks it, calls the function and turns the return
value into JSON. From the same type hints it writes the OpenAPI description, shown as an
interactive page at `/docs`.

**Uvicorn.** The server program: it opens port 8000, speaks HTTP and hands every request
to the FastAPI app (the standard for this hand-over is called ASGI). `--reload` restarts
it whenever a file changes (development only).

**Dependencies (FastAPI).** Small functions an endpoint asks for in its parameters, e.g.
"give me a database connection", "who is calling", "what is today". FastAPI runs them
before the endpoint and cleans up after it. Tests can replace a dependency (a fixed clock,
a connection that is rolled back) without touching the endpoint. The login is such a
dependency: in phase 11 only that one function is replaced by Keycloak.

**Connection pool.** Opening a database connection takes time (login, TLS, setup). A pool
keeps a few connections open and lends one to each request; afterwards it goes back to the
pool. Ours keeps 2-10 connections as `api_user`.

**Sync vs async.** An async endpoint must never block; every database call would have to
be async too. Our engine and store (phases 7/8) are ordinary blocking code with psycopg.
FastAPI runs ordinary (sync) endpoints in a thread pool, so several requests still run at
the same time. Sync is therefore the simple and correct choice; async would only pay off
with thousands of slow, waiting connections.

**Idempotency.** Doing the same thing twice has the same effect as doing it once. The
browser creates a `request_id` for each submission. If the network breaks and the browser
sends the same request again, the API recognises the id and the body hash and answers 200
with the stored answer and the header `Idempotent-Replay: true` - no second quote. The
same id with a different body is refused (409 `REQUEST_ID_REUSED`). Two identical requests
at the same moment: the database's unique index on `quote.rfq.request_id` lets only one
insert win; the loser reads the winner's answer.

**Rate limiting.** A cap on requests per time window, e.g. 10 guest requests per hour per
IP address, so nobody can flood the engine or harvest prices. Above the cap: 429 with
`Retry-After` (seconds).

**CORS (cross-origin resource sharing).** A browser rule: a page from
`http://localhost:5173` (our phase 10 dev website) may call `http://localhost:8000` only
if the API says so in its answer headers. Other web pages get no such permission, so their
scripts cannot use a logged-in user's browser against our API.

**Transactional outbox.** E-mails must go out exactly when the database change happened:
not when the change was rolled back, and not lost when the mail server is down. So the API
writes an e-mail *order* into the table `ops.email_outbox` in the **same transaction** as
the quote change. Either both are saved or neither. A sender (phase 12) reads the table
and sends; until then the orders just wait with status PENDING.

## The quote state machine

```
                 submit
                   |
        +----------+-----------+
        v                      v
      SHOWN             PENDING_APPROVAL ----reject----> WITHDRAWN
        |                      |
        |                   approve
        |                      v
        |                  APPROVED
        |                      |
        +------+---------------+
               |
     accept / decline           (any open state: valid_until < today -> EXPIRED;
               |                 changed request or reprice -> old version WITHDRAWN;
        ACCEPTED / DECLINED      accepting one option -> the other options WITHDRAWN)
```

Open states are SHOWN, PENDING_APPROVAL and APPROVED. Only SHOWN and APPROVED can be
accepted or declined. Every change writes a row into `quote.quote_event`.

## How the website will use the API (phase 10)

1. Page load: `GET /api/v1/reference/form-options` (packaging types, service levels,
   earliest and latest pickup date) to build the form.
2. While typing a postcode: `GET /api/v1/postcodes/20457` -> "Hamburg".
3. Submit: `POST /api/v1/quotes` with a fresh `request_id`; show the options or the
   errors next to the fields (`field` = JSON path).
4. "My quotes": `GET /api/v1/quotes?status=SHOWN`, details with `GET /api/v1/quotes/{no}`,
   buttons "accept" and "decline".
5. Guests get a private link `/quote/{token}`; the page calls
   `GET /api/v1/guest/quotes/{token}`.

## Step 1: prerequisites

**What and why.** Before building we check that the base is sound: phase 8 merged
(commit 91ef1ee on main), branch `phase-09-quote-api`, database healthy, last pipeline run
SUCCESS, acceptance runner 52/52 with the EngineDriver, port 8000 free.
**New packages** (pinned in `requirements.txt` / `requirements-dev.txt`):

| Package | Version | Why |
|---|---|---|
| fastapi | 0.162.0 | the web framework (routing, validation, OpenAPI) |
| uvicorn[standard] | 0.54.0 | the ASGI server; "standard" adds a faster event loop, HTTP parser and file watching for `--reload` |
| pydantic-settings | 2.16.1 | reads and checks configuration from `.env` and environment variables |
| psycopg-pool | 3.3.3 | the connection pool for psycopg 3 |
| slowapi | 0.1.10 | rate limits for Starlette/FastAPI (uses the `limits` package) |
| httpx | 0.28.1 (dev) | HTTP client: FastAPI's TestClient and the acceptance HttpDriver |
| locust | 2.47.0 (dev) | load test: many simulated users, response time percentiles |

**How to verify.** `pip check` says "No broken requirements found";
`python -m tests.acceptance.runner` says "52 of 52 passed".

## Step 2: migrations and seeds

**What and why.** The API needs a few new database objects. Applied migrations are never
edited, so the changes are two new files (backup first, `migrate.py --dry-run`, then
`migrate.py`):

| Migration | Change | Why |
|---|---|---|
| V021 | `ops.email_outbox` | e-mail orders written in the same transaction as the quote change (transactional outbox); nothing is sent before phase 12. Recipients are references (`user_id`, request id, `SALES`), never e-mail addresses |
| V021 | `ref.build_info` (exactly one row) | id of the last successful reference build; the pipeline writes it after `dbt build` (as `dbt_runner`), the API compares it with its cache and reloads reference data when it changed |
| V021 | events `WITHDRAWN`, `REJECTED` in `quote.quote_event` | every status change writes an event; these two were missing |
| V021 | trigger `quote_status_change` | the state machine inside the database: an update from e.g. DECLINED to ACCEPTED is refused, whatever code tries it |
| V022 | function `ops.resolve_quote_review` | `api_user` may only insert into the review queue; this one function lets it close the review item of the quote it approves or rejects, nothing else |

**New term: trigger.** A small database program that runs automatically before or after a
change to a table. Ours checks every status change of `quote.quote` against the list of
allowed changes.
**New term: SECURITY DEFINER.** A function that runs with the rights of its owner, not of
the caller. It is the narrow door: `api_user` can resolve QUOTE review items through it but
cannot read or change other items.

**Seeds.** `scripts/seed_dev_users.py` creates the development users (invented names,
`.example` e-mail addresses): `dev-customer-4711`, `dev-customer-2250`,
`dev-customer-blocked` (account blocked), `dev-analyst`, `dev-admin`; with `--acceptance`
also one user per customer of the acceptance cases. It uses `INSERT ... ON CONFLICT DO
UPDATE ... WHERE ... IS DISTINCT FROM`, so a second run changes nothing ("12 checked,
0 created or changed").
**How to verify.** `SELECT user_id, role, status FROM app.web_user ORDER BY 1;`
`pytest tests/integration/test_database.py` (the expected schema includes both new tables).
**What could go wrong.** Running the seed against the wrong database - it takes
`--dbname freight_test` for the test database (step 7).

Two more migrations followed in later steps, for reasons found while building:
**V023** stores the answer to each request (`quote.rfq.response`, `response_status`), so a
replay returns exactly what was sent; **V024** indexes the first 8 characters of guest
tokens (constant-time check, step 3); **V025** stores the analyst view of each request
(`quote.rfq.analyst_view`), so analysts - and the HTTP acceptance run - can open requests
that have no quote.

## Step 3: the application skeleton (`quote_api/`)

**What and why.** One package, one file per concern, so each part can be read and tested
on its own:

| File | What it does |
|---|---|
| `main.py` | `create_app()`: reads the settings, creates the pool, cache, clock and rate limiter, adds middleware, error handlers and routers. Uvicorn calls it (`--factory`) |
| `config.py` | settings from `.env`, environment and `config/api.yaml`, checked at start (pydantic-settings); refuses dev login outside `APP_ENV=dev` |
| `deps.py` | dependencies: `get_db` (connection + transaction), `get_auth` (dev login -> AuthContext), `require_customer/analyst/admin`, clock, cache |
| `errors.py` | `ApiError` and the handlers that turn every problem into an ErrorResponse |
| `middleware.py` | request id + access log + last safety net; security headers; body size limit |
| `ratelimit.py` | slowapi limiter with the limits from the YAML |
| `cache.py` | snapshot cache keyed by price date, today and reference build id |
| `clock.py` | today in Europe/Berlin, or a fixed date |
| `logs.py` | JSON log lines, salted IP hash |
| `routers/*.py` | health, reference, quotes, guest, analyst, admin: only paths, status codes, roles |
| `services/*.py` | submission (idempotency), lifecycle (state machine), views (answers from the database), outbox, reference |

**New term: middleware.** Code that wraps every request like layers of an onion: the
outer layer starts a timer and gives the request an id, the next adds security headers,
the inner one refuses too large bodies; then the endpoint runs; on the way back each
layer can change the answer.
**New term: app factory.** A function that builds the app (`create_app`) instead of a
ready-made global object. Tests call it with their own settings, clock and connection.
**Started with** `uvicorn quote_api.main:create_app --factory --reload --port 8000`:
`/health` answered `{"status":"ok"}`, `/ready` `{"status":"ready","database":"ok",...,
"price_lists":7}`, `/docs` showed the interactive page; every answer carried
`X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options`, the CSP and `no-store`.
**What could go wrong.** A missing `API_LOG_SALT` in `.env` stops the start with a message
naming it (it was added to `.env` with a random value and to `.env.example` as a
placeholder).

## Step 4: the endpoints

All 19 endpoints and their answers are in `docs/api.md`, with `api_examples.http` (VS
Code REST Client) and PowerShell commands. The worked example over HTTP:
`POST /api/v1/quotes` as `dev-customer-4711` -> **201**, `Location:
/api/v1/quotes/Q-2026-002010`, STANDARD SHOWN, 498.12 net, 592.76 gross - the same as the
engine in phase 7. The same body again -> **200** with `Idempotent-Replay: true`; the same
id with 5 instead of 4 pallets -> **409 REQUEST_ID_REUSED**; 2250 opening the 4711 quote ->
**404**; no login -> **401**; `GET /api/v1/postcodes/20457` -> Hamburg.
**Two fixes found on the way.** (1) Error answers first put the call's id into
`request_id`; in the contract that field is the body's request id, so the call's id now
lives only in the `X-Request-ID` header. (2) Service levels came in the order of their
transit days; they now follow the form (STANDARD, EXPRESS, FIXED_DAY, FIXED_TIME).

## Step 5: lifecycle, outbox and expiry (demonstrated on the development database)

1. 4711 accepts Q-2026-002010 -> ACCEPTED; accepting or declining again -> 409
   INVALID_STATE; events SHOWN, ACCEPTED; outbox REQUEST_RECEIVED (USER) and
   QUOTE_ACCEPTED_SALES (SALES), both PENDING.
2. Three options (REQ-0002): accepting EXPRESS through the STANDARD quote's number ->
   EXPRESS ACCEPTED, STANDARD and FIXED_DAY WITHDRAWN.
3. Case 4 (2250): PENDING_APPROVAL without amounts ("Ihr Preis wird geprüft"); accept ->
   409; the customer opening the queue -> 403; the analyst sees margin 10.53 %, cost
   393.37, history WITHIN in standard-list terms, reason MARGIN_BELOW_FLOOR; approve ->
   APPROVED (valid until the pickup date 2026-11-10), review item resolved; the customer
   now sees 523.21 and accepts.
4. Reject with a German message: the customer sees WITHDRAWN, no amounts, the info text
   and the analyst's message; outbox QUOTE_REJECTED (recipient: the user id, no e-mail).
5. Reprice: version 2, version 1 WITHDRAWN. Changed request (`replaces_quote_no`, 5
   pallets) -> version 3, 692.32 gross. 2250 trying to replace a 4711 quote -> 422.
6. Expiry needs a later "today": shown in the tests with a fixed clock (2026-11-11 > valid
   until 2026-11-10): accept -> 409 QUOTE_EXPIRED, the quote stays EXPIRED with an event.
**Error explained.** The first reject came back as "REQUEST_INVALID": Git Bash sent the
German "ü" not as UTF-8, so the body could not be decoded and FastAPI answered 400. Such
a body is now a 422 `BODY_INVALID_JSON` (as the brief asks for malformed bodies); sending
UTF-8 bytes works. The state machine diagram is in `docs/api.md`.

## Step 6: Docker

**What and why.** The same API as a container, as it will run on a server: `Dockerfile`
(python 3.12.10 slim, only `requirements-api.txt`, a non-root user `app`, HEALTHCHECK on
`/health`), `.dockerignore` (no `.env`, data, backups, `.git`, tests, docs), compose
service `api` (waits for a healthy database, settings from `.env`, database host `db`,
port only on 127.0.0.1:8000, restart unless stopped).
**Local reload mode vs container mode.** Reload mode runs the code in your project folder
and restarts on every save - for development. The container runs the code copied into
the image at build time - after a change you must `docker compose build api` again. This
bit us once: the first HTTP acceptance run against the container used an image built
before the analyst endpoint existed, and almost everything failed.
**How to verify.** `docker ps` shows `freight-api ... (healthy)`; `curl.exe
http://127.0.0.1:8000/ready` answers from the container; `docker exec freight-api whoami`
says `app`; the image is 297 MB.

## Step 7: the test database

`python scripts/create_test_db.py` drops and creates `freight_test`, applies all
migrations, copies the reference data from freight with `pg_dump` (34 dbt tables and
views with owner and grants, the data of 12 rule tables and `ops.load_log`), creates the
development users and prints "0 quotes". The API tests, the HTTP acceptance run, the
live tests and the load test use it; the development database is never written by them.
**Error explained.** The first run stopped with `"v_rules_current" is not a table`: the
script tried to empty a view. Only tables are emptied and loaded now.
**Test mode:** start the container with `API_POSTGRES_DB=freight_test`,
`API_FIXED_TODAY=2026-11-02` and raised rate limits (runbook, "Quote API").

## Step 8: tests

| Test | Result |
|---|---|
| Acceptance, EngineDriver (phase 8) | 52 / 52 |
| Acceptance, HttpDriver in-process (TestClient, rolled back) | 52 / 52 |
| Acceptance, HttpDriver against the container (freight_test) | 52 / 52, and 52 / 52 again as replays |
| API tests `tests/api` (marker api, live) | access, ownership, guest token, idempotency, all 35 status transitions (7 states x 5 actions), expiry, approve/reject/reprice, outbox, 429, 413, malformed JSON, CORS, headers, 503, logs, OpenAPI = contract, start refused with dev login outside dev |
| Two identical requests at the same moment | one quote, answers 201 + 200 replay (10 times in a row) |
| Load test (20 users, 2 minutes) | 1,798 requests, 0 errors; POST /quotes p50 36 ms, p95 68 ms, p99 110 ms |
| pytest (all markers) | 493 passed |

**Bug found by the HTTP acceptance run.** Requests passed in-process but failed randomly
against the container: the client asked for the analyst view right after the 201 and
sometimes got 404. Cause: FastAPI by default runs the code after `yield` in a dependency
(our COMMIT) **after** the answer has been sent. So for a moment the client knew about a
quote the database had not saved yet - and if the commit had failed, the client would
have a 201 for nothing. Fix: `Depends(get_db, scope="function")` commits before the
answer leaves. **Lesson:** "201" must mean "saved".
**Bug in the measurement, not in the API.** The first load test showed p99 = 2,000 ms
for every endpoint, even the postcode lookup. The cause was the client: `localhost` on
Windows tries IPv6 first and waits 2 s per new connection (the same as the database in
phase 2). With `127.0.0.1` p99 dropped to about 100 ms.
**How to read the load test numbers.** p50 = half of the requests were faster than this;
p95 = 95 of 100 were faster (what most users feel on a busy day); p99 = the slow tail.
Submitting is the slowest (it validates, prices, writes about 20 rows and the outbox in
one transaction) but still far below the 300 ms target.

## The journey of one request through the code (worked example)

1. Uvicorn receives `POST /api/v1/quotes` and hands it to the app.
2. `RequestContextMiddleware` gives it an id (or takes `X-Request-ID`), starts the timer.
3. `SecurityHeadersMiddleware`, `CORSMiddleware` (no Origin header: nothing to do),
   `BodySizeLimitMiddleware` (reads the body, under 256 KB).
4. FastAPI finds the route `routers/quotes.create_quote` and resolves its dependencies:
   `get_db` lends a pooled connection and opens a transaction; `get_auth` reads
   `X-Dev-User: dev-customer-4711` from `app.web_user` -> AuthContext(CUSTOMER, 4711);
   the clock gives 2026-11-02 (test) or today.
5. slowapi counts the request for `user:dev-customer-4711` (120 per hour).
6. `services/submission.submit`: no stored answer for this request_id -> `service.submit`
   (phase 8): structure and business checks, mapping, `engine.prepare` (snapshot from the
   cache: same price date, today and build id -> no database load), `engine.price`,
   `store.save` (raw body, rfq, lines, quote, quote lines, SHOWN event).
7. The answer is stored in `quote.rfq.response`, the analyst view in `analyst_view`, and a
   REQUEST_RECEIVED order goes into `ops.email_outbox` - same transaction.
8. The router returns 201 with `Location`; `get_db` commits; the answer leaves; the
   middleware writes one access log line.

## How to read the logs

`docker logs freight-api --tail 20` shows one JSON object per line, e.g.

```json
{"ts": "2026-10-28T07:30:19.910+00:00", "level": "INFO", "logger": "quote_api.access",
 "msg": "request", "request_id": "efe940d3...", "role": "customer", "method": "POST",
 "endpoint": "/api/v1/quotes", "status": 201, "duration_ms": 169.4, "client": "60a826fb9b447e67"}
```

`endpoint` is the route template (a guest link shows as `/api/v1/guest/quotes/{token}`,
never with the token); `client` is a salted hash, the same for the same client, but not
the address. An error line has `level` ERROR and the `error_id` that the client got.
To follow one call: take `X-Request-ID` from the answer and search the log for it.

## How to try every endpoint yourself

1. Start the API locally: `uvicorn quote_api.main:create_app --factory --reload --port 8000`.
2. Open `http://127.0.0.1:8000/docs`, pick an endpoint, "Try it out", put
   `dev-customer-4711` into the `x-dev-user` field, execute.
3. Or open `api_examples.http` in VS Code and click "Send Request" over each block; copy
   quote numbers from the answers into the variables at the top.
4. Or run the PowerShell block in `docs/api.md` line by line and look at each answer.

## Common errors and fixes (phase 9)

| Error | Meaning | Fix |
|---|---|---|
| "The quote API cannot start, the settings are wrong" | a setting is missing or wrong (e.g. `API_LOG_SALT`) | the message names it; fix `.env` / `config/api.yaml` |
| 401 with `X-Dev-User` | the user is not in this database | `python scripts/seed_dev_users.py` (and `--dbname freight_test`) |
| 422 `BODY_INVALID_JSON` with umlauts | body not sent as UTF-8 | send UTF-8 bytes or a file |
| HTTP tests fail randomly right after a 201 | commit after sending (FastAPI default) | `Depends(get_db, scope="function")` |
| Container shows old behaviour | old image | `docker compose build api; docker compose up -d api` |
| Every call about 2 s slow | `localhost` on Windows | `127.0.0.1` |
| `permission denied for table review_queue` in a test | `api_user` may not read it (by design) | read it as admin |
| YAML expects 44.0, the database gives 44.00 | (phase 8 lesson) decimals in tests as strings | quote them |

## 10 questions to answer about phase 9

1. What is the difference between 401 and 403, and why does a foreign quote give 404?
   *(401: we do not know you; 403: we know you, but not allowed; 404 hides whether the
   quote exists.)*
2. What happens when the browser sends the same request twice? *(Same request_id and
   body: the stored answer, 200 + `Idempotent-Replay: true`, no new quote.)*
3. Two identical requests arrive at the same moment - why is there only one quote? *(The
   unique index on request_id lets one insert win; the other rolls back its savepoint and
   returns the winner's stored answer.)*
4. Why are e-mails written into a table instead of being sent? *(Transactional outbox: the
   e-mail exists exactly when the change was committed; sending comes in phase 12.)*
5. Which status changes are allowed, and who checks them? *(See the diagram; the service
   answers 409, and the database trigger refuses any other change.)*
6. When does a quote become EXPIRED? *(When valid_until is before today - checked on every
   read and before every action.)*
7. How does the API notice new reference data? *(The pipeline writes a new build id into
   ref.build_info; the cache compares it at most every 5 s and reloads.)*
8. Why are the endpoints sync and not async? *(The engine and store block on the
   database; FastAPI runs sync endpoints in a thread pool, which is simple and enough.)*
9. What does the customer never see, and how is it tested? *(Cost, margin, history,
   reason codes; every customer answer in the acceptance set and the API tests is
   searched for those keys and codes.)*
10. How do you run the acceptance set against the container, and why must it use
    freight_test? *(Test mode in the runbook; HTTP requests are committed, they must not
    mix with development data.)*

## Review changes (2026-10-28)

1. **Replays show the current state.** A replay used to return the answer exactly as it
   was sent. If the quote had expired or been accepted in the meantime, the website would
   still have offered "accept". Now the stored answer comes back with the current
   `status`, `valid_until` and `allowed_actions` of each option, after the expiry check,
   and with the amounts once the price has been shown (e.g. approved since). Tests: replay
   after expiry (EXPIRED, no actions), after acceptance (ACCEPTED, the other options
   WITHDRAWN), after approval (APPROVED with the price).
2. **Contract version 1.1.** Phase 9 only added optional fields and new models, so the
   version goes from 1.0 to 1.1 ("minor" change: old messages stay valid). Answers say
   1.1; requests may still say 1.0; anything else is `SCHEMA_VERSION_UNSUPPORTED`. The
   changelog is at the top of `docs/api_contract.md`.
   **New term: minor vs major version.** A minor version (1.0 -> 1.1) only adds things a
   reader may ignore; a major version (2.0) would change or remove something and break
   existing clients.
3. **Test made independent of the database size.** The queue test looked only at the
   first page; after the load test the test database held hundreds of pending quotes. It
   now pages through the whole queue.
