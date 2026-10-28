# Phase 10 learning notes: the website

Phase 10 builds the website in `web/`: customers enter a freight request and see the
priced quote; guests get a private link; analysts work the approval queue. The website
only shows what the quote API (phase 9) answers - it never calculates a price.

Worked example throughout: customer **4711** enters 4 Euro pallets, 1,450 kg, Hamburg
20457 -> München 80331, pickup 10.11.2026, and compares Standard, Express and Fixtermin.
The website shows 592,76 € / 738,06 € / 616,56 € - exactly the amounts the API returns.

## Concepts in simple words

**Front end.** The part of a system that runs in the user's browser: pages, forms,
buttons. The back end (our API, database, engine) runs on the server. The front end asks
the back end over HTTP and shows the answers.

**React.** A library for building user interfaces from **components**: small functions
that return what should be on the screen, e.g. `<OptionCard option={...} />` shows one
price option. React redraws a component whenever its data changes.

**State.** Data that can change while the page is open: the text typed into the postcode
field, the current form step, whether the "accept" dialog is open. When state changes,
React redraws the parts that use it. Data from the server (quotes, form options) is
"server state"; TanStack Query keeps it, refreshes it and shares it between components.

**Routing.** The browser's address decides which page is shown: `/request` shows the
request form, `/quotes/Q-2026-000905` a quote, `/quote/<token>` a guest quote. React
Router maps addresses to page components without reloading the whole site (a "single page
application", SPA).

**TypeScript.** JavaScript with types: `gross_eur: string | null` says what a value may
be; the compiler finds mistakes (e.g. using a number where a string is expected) before
the browser does. "Strict" mode switches on all checks.

**Vite.** The development server and build tool. `npm run dev` starts it on port 5173: it
serves the source files and reloads the page on every save. `npm run build` packs
everything into a few optimised files in `web/dist/` for production.

**npm, package.json, package-lock.json.** npm installs JavaScript packages (like pip for
Python). `package.json` lists the packages we use (exact versions) and the scripts
(`npm run check`). `package-lock.json` records the exact version of every package and of
every package *they* use, so every installation gets the same files. It is committed;
the installed files in `node_modules/` are not.

**How the website talks to the API.** With `fetch` (the browser's HTTP function) through
one small wrapper (`src/api/client.ts`) that adds the login headers, reads the JSON, and
turns error answers into the ErrorResponse format we know from phase 8. The address is
always `/api/...`: in development Vite forwards it to `127.0.0.1:8000`, in Docker Caddy
forwards it to the API container. The browser therefore only talks to "its own" site.

**Why the browser never calculates prices.** Prices depend on contracts, price lists,
diesel, toll, rules and history that live in the database; the browser does not have
them and must not have them (confidential). Anything calculated in the browser can also
be changed by the user. So the website only shows the amounts as the API sends them,
formatted for the language (592.76 -> "592,76 €" in German), and never adds them up.

**How we test a website.**
- *Unit / component tests* (Vitest + Testing Library): render one component with fake
  data and check what a user would see ("the Accept button is there for SHOWN, not for
  PENDING"). MSW (Mock Service Worker) answers the API calls with prepared JSON, so no
  server is needed.
- *End-to-end tests* (Playwright): a real browser opens the real site against the real
  API and database (`freight_test`), clicks through the worked example and checks the
  amounts on the screen.
- *Accessibility tests* (axe): check every page for problems that block people using a
  keyboard or a screen reader (missing labels, low contrast).

## Step 1: prerequisites

Phase 9 merged (commit ed0e55d), branch `phase-10-website`, Node v24.19.0 (an LTS line)
and npm 11.17.0, database and API healthy, `/ready` OK, ports 5173 and 8080 free,
`freight_test` refreshed and the API container in test mode (clock 2026-11-02):
acceptance over HTTP **52 / 52**.
**How to verify.** `node -v`, `npm -v`, `curl.exe http://127.0.0.1:8000/ready`,
`python -m tests.acceptance.runner --driver http --base-url http://127.0.0.1:8000`.

## Step 2: the plan on paper (`docs/website.md`)

**What and why.** Before writing code: every page, who may see it, which API calls it
makes, every state (loading, empty, error, pending, expired, accepted, declined,
withdrawn, approved), text sketches of the 5 form steps, the quote page, my quotes, the
analyst queue and quote page (with the history bar), which `allowed_actions` show which
buttons, the key German and English texts and the accessibility goals. Changing a sketch
costs a minute; changing finished code costs an hour.
**One addition found while planning.** "Change request" must pre-fill the form with the
goods lines, and the quote detail does not contain them. A small owner-only endpoint
`GET /api/v1/quotes/{quote_no}/request` returns the original request (step 4).

## Step 3: scaffold and tooling (`web/`)

**What and why.** An empty but complete project: every tool configured and `npm run
check` green before the first real page, so later errors are always new errors.

**Packages** (exact versions in `web/package.json`, `npm install --save-exact`):

| Package | Version | What it does |
|---|---|---|
| react, react-dom | 19.3.1 | UI library and its browser renderer |
| react-router | 8.5.1 | routing: address -> page |
| @mantine/core, hooks, dates, notifications | 9.7.4 | ready, accessible components (inputs, buttons, cards, modals, date picker with German locale, toasts) |
| dayjs | 1.11.23 | date library Mantine's date picker needs (locale "de") |
| @tanstack/react-query | 5.105.0 | server state: loading, caching, refetching every 60 s |
| react-hook-form, zod, @hookform/resolvers | 7.91.0, 4.6.7, 6.0.2 | form state, validation rules as a schema |
| i18next, react-i18next | 26.5.11, 17.1.9 | German / English texts |
| typescript | 5.9.3 | types (see below why not 6 or 7) |
| vite, @vitejs/plugin-react | 8.3.5, 6.1.2 | dev server and build |
| openapi-typescript | 7.13.0 | API types from `/openapi.json` |
| vitest, jsdom | 5.0.5, 30.1.3 | test runner; a simulated browser for component tests |
| @testing-library/react, user-event, jest-dom, dom | 16.3.3, 14.6.8, 7.0.1, 10.4.2 | render components and click / type like a user; readable assertions |
| msw | 3.0.3 | fake API answers in component tests |
| @playwright/test, @axe-core/playwright | 1.64.1, 4.14.0 | real-browser tests; accessibility scans |
| eslint (+ @eslint/js, typescript-eslint, react-hooks, react-refresh, globals) | 10.13.0 ... | finds likely bugs |
| prettier, eslint-config-prettier | 3.9.10, 10.1.8 | one code layout; ESLint leaves layout to Prettier |
| postcss, postcss-preset-mantine, postcss-simple-vars | 8.5.32, 1.18.0, 7.0.1 | CSS processing Mantine needs |
| @types/react, @types/react-dom, @types/node | 19.3.0, 19.3.0, 26.6.5 | type descriptions of these libraries |

**Error explained: "ERESOLVE could not resolve".** npm refuses to install when two
packages demand different versions of a shared package (a *peer dependency*). The newest
TypeScript is 7.0.2, but `typescript-eslint` supports only up to 6.0.x, and
`openapi-typescript` only 5.x. TypeScript **5.9.3** satisfies all of them. Forcing the
installation (`--force`, `--legacy-peer-deps`) would have hidden the conflict and could
break the tools, so it was not used. `npm audit`: 0 vulnerabilities.

**Files.**

| File | Purpose |
|---|---|
| `package.json` | packages, Node version (`engines`), scripts |
| `package-lock.json` | exact versions of everything installed (committed) |
| `.nvmrc` | Node version for version managers (24.19.0, an LTS line) |
| `tsconfig.json` | TypeScript strict, plus `noUncheckedIndexedAccess` (an array item may be missing) |
| `vite.config.ts` | dev server 127.0.0.1:5173 with `/api` forwarded to 127.0.0.1:8000; build; test setup |
| `eslint.config.js` | lint rules; one extra rule forbids `toISOString()` (business dates, decision 107) |
| `.prettierrc.json`, `.prettierignore` | layout rules; the generated `schema.ts` is left alone |
| `postcss.config.cjs` | Mantine's CSS preset and breakpoints |
| `playwright.config.ts` | E2E against http://127.0.0.1:8080 (Docker), German locale, Berlin time zone, desktop and a 360 px mobile project |
| `index.html` | the one HTML page (`lang="de"`, no referrer) |
| `src/main.tsx`, `src/App.tsx` | entry point and the app |
| `src/test/setup.ts` | test helpers for Vitest |
| `scripts/gen-api.mjs` | `npm run gen:api` / `check:api` (step 4) |
| `scripts/bundle-size.mjs` | `npm run size`: gzip size per file and the 300 KB budget |
| root `.gitignore` | `web/node_modules`, `web/dist`, test reports are never committed |

**Scripts.** `dev` (Vite on 5173), `build` (type check + production files in `dist/`),
`preview` (serve `dist/` locally), `typecheck`, `lint`, `format` / `format:check`, `test`
(Vitest once), `test:watch`, `e2e` (Playwright), `gen:api` / `check:api`, `size`, and
`check` = typecheck + lint + format check + tests + build + size.
**How to verify.** `cd web; npm run check`. On the empty app: 1 test passed, first page
66.4 KB gzip (budget 300 KB).

## Step 4: API additions, types and the API client

**What and why.** The website needs a few answers the API did not give yet. They were
added to the API with tests (`tests/api/test_website_endpoints.py`) and the contract went
to **version 1.2** (only optional fields and new models; 1.0 and 1.1 requests still work;
changelog in `docs/api_contract.md`):

| Addition | Why |
|---|---|
| `GET /api/v1/reference/company` | company name and address for header, footer and Impressum - never written into the website (only public fields, never bank details) |
| `GET /api/v1/reference/terms?lang=` | the quote terms in German or English for step 5 and the AGB page |
| `GET /api/v1/reference/pickup-dates?plz=` | every allowed pickup day: working days of the postcode's state, at least one working day ahead, at most 90 days - the calendar offers only these |
| `GET /api/v1/me` | "Angemeldet als Lena Brandt, Kunde 4711" |
| `GET /api/v1/quotes/{no}/request` | the original request, to pre-fill "Anfrage ändern" |
| `PostcodeInfo.places` | a postcode with several places offers them as a choice |
| `QuoteDetail.goods`, `chargeable_weight`, `defaults_applied`, `warnings` | the quote page shows the goods, why 2,400 kg are charged (a sentence written by the API), filled sizes and notes |
| queue `created_at`, `waiting_working_hours`, `review_target_hours` | waiting time in working hours - office hours are business values (config/api.yaml), so the API computes it |

**New term: code generation.** `npm run gen:api` reads `/openapi.json` (the API's own
description) and writes `src/api/schema.ts`: a TypeScript type for every request and answer.
If the API changes a field, the website no longer compiles until it is adjusted.
`npm run check:api` compares the file with the running API (drift check).
**Two findings while generating.** (1) Fields with a default looked optional in answers
although the API always sends them; the answer models now say "every field is always
present" (`json_schema_serialization_defaults_required`). (2) The generator treated
"has a default" as "required" for requests; the option `defaultNonNullable: false` fixes it.
**The fetch wrapper** (`src/api/client.ts`) adds the login headers, reads the JSON, turns
every error into an `ApiError` (status, the API's error items, X-Request-ID, Retry-After)
and switches the "not reachable" banner on and off.

## Step 5: layout and shell

Header (company name from the API, navigation by role, DE/EN switch, development user
switcher only with `VITE_APP_ENV=dev`), footer (address, Impressum, Datenschutz, AGB),
skip link, not-found and no-access pages, the red banner "Der Dienst ist gerade nicht
erreichbar" with "Erneut verbinden", toast notifications, route guards (customer, analyst,
guest token). **New term: route guard** - a wrapper that shows a page only for certain
roles; it is convenience only, the API checks every call again.

## Step 6: the request form (5 steps)

**How React works here.** `RequestPage` holds the form state (React Hook Form) and the
current step (`useState`). Each step is a component (`StepWho`, `StepRoute`, ...) that reads
and writes the shared form through `useFormContext`. When a value changes, only the parts
that use it are drawn again. The rules are a Zod schema (`model.ts`); "Weiter" checks the
fields of the current step and puts the focus on the first error.
- Step 2 calls `GET /postcodes/20457` while you type (TanStack Query caches it) and fills
  "Hamburg"; the calendar asks `GET /reference/pickup-dates?plz=20457` and offers only
  those days.
- Step 3: choosing "Euro-Palette" fills 120 x 80 cm and "not stackable" from the packaging
  list; an empty height is sent empty - the API fills it and lists it under "Ergänzte
  Angaben".
- Step 5 shows the terms from the API; the button is disabled while sending.
- **request_id**: one per form session; kept for a retry after a network error (the API
  recognises it), renewed after the API answered with errors (a corrected request is new).
- **Draft**: route, goods and services are kept in localStorage (never names, e-mail,
  phone, companies or streets) and cleared after sending.
- **Errors from the API** (422) land on the step and field named in `field`
  (`pickup.date` -> step 2, Abholdatum), plus a summary at the top that takes the focus.

## Step 7: quote page and guest page

One component (`QuoteView`) for customers and guests. It shows the API's numbers as they
are (`592.76` -> "592,76 €"), the chargeable-weight sentence of the API, every option of
the request side by side (customers), notes and messages, and only the buttons listed in
`allowed_actions`. While the price is checked the page asks again every 60 seconds and a
screen reader hears "Neuer Status: Freigegeben" when it changes. PDF/Excel buttons are not
shown; a note says they follow in phase 11.

## Step 8: my quotes

Status filter (sent to the API), reference search (on the page shown), pages of 20, empty
state, links to the quotes; below 768 px a card per quote instead of a table.

## Step 9: analyst screens

Loaded only when an analyst opens them (lazy loading). Queue oldest first, waiting time in
working hours from the API, highlighted over 4 hours (colour and text), filter by reason.
Quote page: every option with cost, margin and the **history bar** (blue band p10-p90,
dark line median, red marker this quote - the numbers come from the API; only the drawing
scale is computed), decision reasons, calculation trace, events, versions, buttons approve
/ reject (customer message required) / reprice. A 409 ("someone else was faster") shows a
message and reloads.

## Step 10: quality

- **Accessibility**: axe found too-light texts (Mantine's grey and error red: 3.3:1), the
  light yellow status badge, the blue links on the red error box, unnamed pagination
  arrows and unnamed calendar arrows/days. All fixed: darker colours through Mantine's
  `cssVariablesResolver`, badges with light backgrounds and dark text, named controls.
  Calendar days are announced as "10.11.2026".
- **Keyboard**: every step works with Tab / Shift+Tab / Enter / Space; the focus outline is
  always visible; the skip link jumps to the content.
- **Responsive**: at 360 px one column, cards stacked, no horizontal scrolling (tested).
- **Bundle size**: the first version loaded 327 KB gzip on the first page (budget 300 KB).
  Every feature is now loaded when it is opened: the first page needs 180 KB JavaScript +
  39 KB CSS; the request form adds 71 KB when you open it. **Why the number matters:**
  gzip is what travels over the network; on a slow mobile connection 1 MB takes several
  seconds - 180 KB about one second.

## Step 11: Docker

`web/Dockerfile` builds in two stages: a Node image runs `npm ci` and `npm run build`; the
final image is Caddy with only the files of `dist/`. The `Caddyfile` serves the files,
answers unknown paths with `index.html` (the browser's router decides), forwards `/api`
to the API container and sets the security headers. `docker compose up -d web` ->
http://127.0.0.1:8080. **Lesson:** the container serves the build that was copied in -
after a change `docker compose build web` again (the first E2E run tested an old build).

## Step 12: tests

| Level | Tool | Result |
|---|---|---|
| Component tests | Vitest + Testing Library + MSW | 31 tests: dates (New York and Auckland), money, field mapping, form rules, request form with API errors, buttons from allowed_actions, pending view, user switch clears cache and draft |
| End-to-end | Playwright on the Docker stack (freight_test) | 15 tests, all passed (list in website.md) |
| Accessibility | axe in every E2E page | no serious or critical violation |
| API | pytest | the new endpoints with tests; full suite green |

**How to read a Playwright report.** `npm run e2e:report` opens it. Each test shows its
steps; a failure has a screenshot of that moment, the expected and received values, and a
trace: a timeline you can click through, with the page before and after each step, the
network calls and the console. Start with the screenshot, then the last steps of the trace.

## Review: price lines in the page language (contract 1.3)

**What and why.** The engine stores each price line once, in English. The English page was
fine, the German page showed "Base freight (zone 7, ...)". Now the website sends the header
**Accept-Language** (new term: the browser's standard way to say "I prefer this language")
with every call, and the API writes the line texts in that language: German takes the
charge name from `ref.charge_type.name_de` and translates the detail words
(`quote_api/services/line_text.py`). Switching DE/EN on the page reloads the data.
**Verify:** `curl -H "Accept-Language: en" ...` vs. without the header; the E2E test
"English page shows English line texts". **What could go wrong:** a new detail word in the
engine stays English on the German page - add it to `GERMAN` in `line_text.py` and to
`tests/api/test_line_language.py`.

## The journey of one click ("Annehmen" for Standard, 592,76 €)

1. The button exists because the API listed `ACCEPT` in `allowed_actions`.
2. Click -> confirmation dialog "Option Standard für 592,76 € verbindlich annehmen?".
3. "Annehmen" -> `useQuoteActions.accept` (TanStack mutation) -> `apiPost` -> browser
   `fetch('/api/v1/quotes/Q-.../accept', {"option":"STANDARD"})` with `X-Dev-User`.
4. Caddy (Docker) or Vite (dev) forwards to the API container.
5. FastAPI: middleware (request id, headers), dev login -> AuthContext, ownership check,
   `lifecycle.accept`: locks the rows, expiry check, status ACCEPTED, other options
   WITHDRAWN, events, outcome WON, e-mail order to sales - one transaction, committed
   before the answer is sent.
6. Answer 200 `ActionResult` -> the mutation tells TanStack Query that its data is old ->
   the quote is loaded again -> the badges show "Angenommen" / "Zurückgezogen" and the
   buttons disappear (allowed_actions is empty now).

## How to change a text or add a field

- **A text**: `web/src/i18n/de.ts` and `en.ts` (same key in both; TypeScript reports a
  missing English key). Texts from the API (errors, messages) are changed in the API.
- **A new field in the form** (e.g. "Ladestelle mit Rampe"): (1) the API contract field
  in `common/contracts/messages.py`, the API handling, tests, `python -m
  common.contracts.export`; (2) `npm run gen:api`; (3) in `web/src/features/request/model.ts`
  the form value, its rule, `toBody` and `fromBody`; (4) the input in the step component;
  (5) `fieldMap.ts` so API errors land on it; (6) texts in de.ts/en.ts; (7) a test;
  (8) `npm run check`.

## Common errors and fixes (phase 10)

| Error | Meaning | Fix |
|---|---|---|
| npm ERESOLVE | packages want different versions of a shared package | choose versions that fit (TypeScript 5.9.3), never `--force` |
| A date is one day off | a business date went through `new Date()` | keep "YYYY-MM-DD" strings (`src/lib/dates.ts`) |
| Test: `Cannot read properties of undefined (reading 'addEventListener')` | jsdom lacks `document.fonts` (Mantine's text area) | stub in `src/test/setup.ts` |
| Old behaviour at :8080 | old image | `docker compose build web` |
| axe: color-contrast | text too light | darker colour (theme / cssVariablesResolver) |
| Shell commands lose `\` or `$` | quoting through Git Bash | write files with the editor |
| Playwright filter with spaces or `\|` matches nothing | the wrapper passes arguments through the shell | one word per filter |
| Forbidden-word scan hits `package-lock.json` | npm writes sponsor links ("funding") of packages into the lock file | `scripts/clean-lock.mjs` removes them after every install (`postinstall`); they are not needed for installing |

## 10 questions to answer about phase 10

1. Why does the website never add up prices? *(The API owns prices; anything calculated in
   the browser can differ or be manipulated - we only format.)*
2. What goes wrong with `new Date("2026-11-10")` in New York? *(It means midnight UTC = 9
   November there; we keep "YYYY-MM-DD" strings.)*
3. What is a component, what is state? *(A function that returns part of the page; data
   that can change while the page is open, e.g. the current form step.)*
4. What does TanStack Query do for the quote page? *(Loads, caches and refreshes the quote,
   every 60 s while pending, and again after "Annehmen".)*
5. Why is the request_id renewed after a 422 but not after a network error? *(A corrected
   request is a new request; a network retry is the same request the API may already
   have.)*
6. Where do the buttons on a quote come from? *(Only from `allowed_actions` of the API.)*
7. What happens when you switch the development user? *(Cache and draft are cleared; the
   new header is sent; phase 11 replaces only src/auth.)*
8. How does an API error reach the right field? *(`field` = JSON path -> `fieldMap.ts` ->
   step and form field; a summary at the top takes the focus.)*
9. What is the difference between `npm run dev` and the Docker website? *(Dev serves the
   source with reload on 5173; Docker serves a fixed build through Caddy on 8080.)*
10. What does axe check and what is "serious"? *(Accessibility rules of WCAG 2.1 AA, e.g.
    contrast, names of buttons, labels; serious/critical block people, so they fail the
    test.)*
