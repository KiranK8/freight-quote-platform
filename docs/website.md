# Website (phase 10)

The customer and analyst website in `web/` (React + TypeScript, Vite). It shows what the
quote API returns ([api.md](api.md)) and never calculates a price, VAT, total or
chargeable weight. Decisions 105-116 in [decisions.md](decisions.md); the design system
(colours, type, spacing, motion, contrast table) in [design.md](design.md), decisions
125-131 (phase 11 design round).

## Sitemap

| Path | Page | Who | API calls |
|---|---|---|---|
| `/` | Start: "Request a quote", links to my quotes / queue | everyone | company |
| `/request` | Request form, 5 steps | customer, guest | form-options, pickup-dates, postcodes, terms, POST quotes |
| `/request?replaces=Q-...` | Change request (form pre-filled, sends `replaces_quote_no`) | customer | GET /quotes/{no}/request |
| `/request?from=Q-...` | New request pre-filled from an old (e.g. expired) quote | customer | GET /quotes/{no}/request |
| `/request/result` | Answer of a submission for guests (with their private links) and for requests without a price; customers go straight to the quote page | guest, customer | (answer kept in memory only) |
| `/quotes` | My quotes: filter, search, pages | customer | GET quotes |
| `/quotes/:quoteNo` | Quote page | customer (owner) | GET quote, accept, decline |
| `/quote/:token` | Guest quote page (same component) | guest link | GET guest quote, accept, decline |
| `/analyst` | Approval queue | analyst, admin | GET analyst/queue |
| `/analyst/quotes/:quoteNo` | Analyst quote page | analyst, admin | GET analyst/quotes, analyst/requests, approve, reject, reprice |
| `/analyst/requests/:requestId` | Unpriced request (NEEDS_APPROVAL) | analyst, admin | GET analyst/requests |
| `/impressum`, `/datenschutz`, `/agb` | Legal pages (placeholders, "to be provided by legal") | everyone | company, terms |
| `/no-access` | Not allowed for this role | - | - |
| `*` | Not found | - | - |

Header on every page: company name (from the API), navigation by role, language switch
DE/EN, "Anmelden" / "Registrieren" (Keycloak) or the user's name and "Abmelden" (phase
11). Footer: Impressum, Datenschutz, AGB, company address.

## States every page handles

| State | Shown as |
|---|---|
| loading | skeleton / "Wird geladen …" (aria-busy) |
| empty | friendly text and the next step ("Noch keine Angebote - jetzt anfragen") |
| error | message from the API (German or English), the X-Request-ID to quote to support, "Erneut versuchen" |
| API unreachable (network error, 503) | banner at the top with "Erneut versuchen", data already shown stays |
| 401 | "Bitte melden Sie sich an" with the button "Anmelden"; an expired login logs in again and returns to the page |
| 403 | no-access page |
| 404 | not-found page (also wrong guest token, other customer's quote) |
| 409 | "Der Stand hat sich geändert" + the current state is loaded again |
| 422 | errors at the fields + summary at the top, focus on the summary |
| 429 | "Zu viele Anfragen - bitte in N Sekunden erneut versuchen" (Retry-After) |
| 500 | "Interner Fehler" + error id |
| quote PENDING_APPROVAL | no amounts, "Ihr Preis wird geprüft", refresh every 60 s until the status changes |
| SHOWN / APPROVED | amounts, lines, valid until, buttons Accept / Decline (from allowed_actions) |
| ACCEPTED | success badge, "Vielen Dank", no buttons |
| DECLINED | grey badge, no buttons |
| EXPIRED | warning badge, "abgelaufen - neu anfragen", button "Neu anfragen" (new request, pre-filled) |
| WITHDRAWN | grey badge, info text (replaced, other option accepted, or the analyst's message) |

## The 5 form steps (text wireframes)

```
[1 Wer] [2 Strecke] [3 Ware] [4 Leistung] [5 Prüfen]          <- stepper, current step bold
-----------------------------------------------------------------------------------------
1 Wer      Customer: "Angemeldet als Lena Brandt, Kunde 4711" + Ihre Referenz [______]
           Guest:    Firma [____] Name [____] E-Mail* [____] Telefon [____]
                     (no captcha, decision 119)                            [Weiter >]
2 Strecke  Abholung  PLZ* [20457] -> Hamburg (Hamburg)   Firma/Straße (optional)
                     Abholdatum* [10.11.2026 v] (only allowed days)  Zeitfenster [08:00-12:00]
           Zustellung PLZ* [80331] -> München (Bayern)  Wunschtermin [__] oder spätestens [__]
                                                                 [< Zurück] [Weiter >]
3 Ware     # | Anzahl* | Verpackung* | L x B x H cm | Gewicht je Stück / gesamt | stapelbar | Beschreibung
           1 | 4       | Euro-Palette| 120 x 80 x 150 | gesamt 1450 kg      | [ ]      | Maschinenteile  [x]
           [+ Position]     ("Leere Maße: Standardmaß der Verpackung")    [< Zurück] [Weiter >]
4 Leistung Vergleichen: [x] Standard [x] Express [x] Fixtermin (Tag) [ ] Fixtermin (Uhrzeit)
           Fixtermin Datum [__] Uhrzeit [__]
           [ ] Hebebühne Abholung [x] Hebebühne Zustellung [x] Avis [x] Palettentausch
           [ ] Ganzer LKW [ ] Temperaturgeführt [ ] Gefahrgut -> UN-Nummern [____]
           Warenwert [18000] € [x] Versicherung                    [< Zurück] [Weiter >]
5 Prüfen   Summary of 1-4 with "Ändern" links per block
           Bedingungen (from the API, in the chosen language)
           [x] Ich akzeptiere die Bedingungen*            [< Zurück] [Angebot anfordern]
```

Errors of the API land on the step and field named by `field` (e.g. `pickup.date` ->
step 2, Abholdatum); a summary at the top lists all of them as links; focus goes to the
summary.

## Quote page (customer and guest)

```
Angebot Q-2026-000905 · Version 1   [Angezeigt]          gültig bis 10.11.2026
Hamburg 20457 -> München 80331 · Abholung 10.11.2026 · frachtpflichtig 2.400 kg
-----------------------------------------------------------------------------------
| Standard                         |
| Grundfracht (Zone 7, 2000-2500)    379,20 € |
| Rabatt 8 %                          -30,34 € |
| Dieselzuschlag 11,5 %                40,12 € |
| ...                                          |
| Netto 498,12 € · MwSt 94,64 € · Brutto 592,76 € |
| [Annehmen] [Ablehnen]                        |
-----------------------------------------------------------------------------------
Hinweise: Wartezeiten sind nicht enthalten ...
[Anfrage ändern]  [PDF herunterladen] [Excel herunterladen]   (from allowed_actions)
```

The other options of the request are linked under "Weitere Optionen"; the result page
after submitting shows all options side by side (cards stack below 768 px).
Pending: badge "In Prüfung", text "Ihr Preis wird geprüft …", no lines, no amounts;
the page asks the API again every 60 s and announces a change (aria-live).

## Buttons from allowed_actions

| allowed_actions | Buttons |
|---|---|
| `ACCEPT` | Annehmen (dialog: "Option Standard für 592,76 € verbindlich annehmen?") |
| `DECLINE` | Ablehnen (dialog: reason PRICE / TRANSIT_TIME / SERVICE / OTHER + text) |
| (customer, status open or EXPIRED) | Anfrage ändern / Neu anfragen (form pre-filled) |
| empty | no action buttons |

Buttons never appear because of the status alone: only `allowed_actions` from the API
decides.

## My quotes

```
Meine Angebote        Status [Alle v]   Referenz suchen [PO-2026____]
Nummer          | Status     | Leistung | Strecke         | Abholung   | Brutto    | gültig bis
Q-2026-000905   | Angezeigt  | Standard | 20457 -> 80331  | 10.11.2026 | 592,76 €  | 10.11.2026
...                                                       < 1 2 3 >   (20 per page)
```

The reference search filters the current page (the API has no text search yet). On
screens below 768 px the table becomes one card per quote.

## Analyst queue and quote page

```
Freigaben (126)   Grund [Alle v]
Nummer        | Kunde | Leistung | Brutto   | Marge  | Gründe              | Alter
Q-2026-000095 | 2250  | Standard | 523,21 € | 10,5 % | MARGIN_BELOW_FLOOR  | 6 h   <- over 4 working hours: highlighted
```

```
Q-2026-000095 · Kunde 2250 · GROUPAGE · Zone 7 · 764 km       [Freigeben] [Ablehnen] [Neu berechnen]
Kosten 393,37 € · Marge 10,53 % · Brutto 523,21 €
Gründe: MARGIN_BELOW_FLOOR - margin 10.53 % below 12 %
Preisvergleich (ALL, Standardliste, n = 14):
  13,0 |-----------[======|======]-----------| 17,5   € / 100 kg
                  p10 14,96  median 15,87  p90 16,74     ^ dieses Angebot 15,80
Berechnung: (trace summary lines)
Ereignisse: SHOWN ... APPROVED ...  Versionen: 1 (aktuell)
```

The history bar draws only the numbers the API returns (p10, median, p90, the quote's
value); its scale is the range of these numbers plus a margin - no price is calculated.
Reject needs a customer message (required). A 409 ("another analyst was faster") shows a
message and reloads the quote.

## Wording (key texts)

| Key | Deutsch | English |
|---|---|---|
| request a quote | Angebot anfordern | Request a quote |
| pending | Ihr Preis wird geprüft. Sie erhalten das Angebot in Kürze. | Your price is being checked. You will receive the quote shortly. |
| accept confirm | Option {{level}} für {{gross}} verbindlich annehmen? | Accept option {{level}} for {{gross}}? |
| accepted | Vielen Dank, Sie haben das Angebot angenommen. | Thank you, you accepted the quote. |
| expired | Das Angebot ist abgelaufen. Bitte fragen Sie neu an. | The quote has expired. Please send a new request. |
| api down | Der Dienst ist gerade nicht erreichbar. | The service cannot be reached right now. |
| rate limit | Zu viele Anfragen. Bitte in {{seconds}} Sekunden erneut versuchen. | Too many requests. Please try again in {{seconds}} seconds. |
| pdf / xlsx | PDF herunterladen / Excel herunterladen | Download PDF / Download Excel |

Messages that come from the API (errors, status texts, the analyst's message) are shown
in the API's German or English text; the website only translates its own labels.

## Accessibility goals (WCAG 2.1 AA)

- every field has a visible label; required fields marked with * and `aria-required`;
- everything works with the keyboard; visible focus outline; no keyboard traps;
- after a failed submit focus goes to the error summary; each error links to its field
  (`aria-describedby`, `aria-invalid`);
- status changes (pending -> approved, toast messages) announced with `aria-live`;
- colour is never the only signal (badges have text); contrast at least 4.5 : 1;
- `lang` attribute follows the chosen language;
- axe scans every page in the E2E tests: no serious or critical violations.

## Responsive

From 360 px width: one column, option cards stacked, tables become cards on small
screens, the stepper shows numbers and ticks with "Schritt 2 von 5" and a progress bar,
the navigation folds into a menu (burger) below 992 px, the request summary folds above
the form. Checked at 360, 768 and 1280 px (no horizontal scrolling, E2E).

## Design round (phase 11, decisions 125-131)

| Page / part | What it shows |
|---|---|
| Header (sticky, navy) | company name from the API with a truck mark, navigation by role, DE/EN, account menu (name, e-mail, customer number, "Abmelden") or "Anmelden"/"Registrieren"; burger menu on phones |
| Footer (navy) | address, phone, e-mail and register from `GET /reference/company` (no VAT id - it is on the Impressum page and the documents); links Impressum, Datenschutz, AGB only when `show_legal_links` is on (`web/src/siteConfig.ts`, decision 133, off for now) |
| Website settings | `web/src/siteConfig.ts`: `show_legal_links`, `offered_service_levels` (Standard, Express, Fixed delivery day; Fixed delivery time is priced by the API but not offered on the website) |
| Home | hero "Frachtpreise für Deutschland in unter einer Minute" with the quick start (pickup and delivery postcode, an allowed pickup day -> the form prefilled); "So funktioniert es" in 3 steps; the 4 service levels with transit times from `transit_days`; "Was Ihren Preis bestimmt" (route and zone, chargeable weight, service level, extras, diesel and toll); true trust points (price list, VAT separate, validity days and review hours from the API, free and non-binding, no online payment); FAQ from the rules (shipment-type limits from the API, quote term no. 2) |
| Request form | stepper with ticks; sticky summary (route, day, goods, shipment type, chargeable-weight bars, truck floor, route map, chosen service levels - no price); one Euro pallet line prefilled (120 x 80 from the packaging data, not stackable, quantity/height/weight required); packaging picture cards; info box with the shipment-type limits; exact-sizes hint = quote term no. 2; service-level cards; extras as toggle cards with icons (goods value inside the insurance card, UN numbers inside the ADR card); "Kostenlos und unverbindlich" next to submit |
| "Postcode or city" (decision 132) | one combobox each for pickup and delivery (also in the quick start): suggestions from `GET /locations/search` from 2 characters, 250 ms after the last key; "80335 München" with the state in muted text, "(Munich)" when found by the English name, "Alle 75 Postleitzahlen von München anzeigen" opens the place's full list; arrows, Enter and Esc (ARIA combobox with listbox); choosing fills postcode AND place; text that matches nothing: "Nur Adressen in Deutschland – bitte wählen Sie einen Vorschlag."; no value without a chosen suggestion (field error on "Weiter") |
| Route map | Germany outline (Natural Earth, bundled 4.6 KB), pickup and delivery from the API's coordinates, teal route line drawn once, road km from the API; loaded on demand |
| Truck floor | 13.6 m (rule `TRUCK_LDM`) with the loading metres of each line from `POST /preview/measures`, asked 500 ms after the last change |
| Quote page | quote number, status badge and timeline; option cards with the total, "netto + USt.", folded price lines, honest "Günstigste"/"Schnellste" badges; non-binding note; accept with a confirmation dialog, decline, change request, PDF/Excel, copy link (guests), print; "Warum dieser Preis?" with the five factors, the option's lines, chargeable weight, map and truck floor; the pending view with a drawing and auto-refresh |
| Guest result | open / copy the one private link, "Schon Kunde? Anmelden", "Konto beantragen" (Keycloak registration) |
| My quotes | table on desktop, cards on phones, status chips with icons, search, filter, drawing when empty |
| Analyst | KPI tiles (waiting, oldest waiting, approved today, average margin waiting) from `GET /analyst/summary`; queue with reason chips and waiting age coloured against the target (with text); quote page with margin gauge against the policy minimum, history bar (p10-p90, median, marker), reason chips, approve / reject / reprice dialogs |
| Admin "Konten" | the same surfaces and badges |

## How it is built

```
web/
  index.html, vite.config.ts, tsconfig.json, eslint.config.js, playwright.config.ts
  Dockerfile, Caddyfile          Docker image: Node build -> Caddy (HTTPS 8443, the stack's entry)
  public/                        silent-check-sso.html/.js (hidden login check frame)
  scripts/                       gen-api (API types), bundle-size, e2e wrapper, lighthouse
  src/
    api/        schema.ts (generated), types.ts, client.ts (fetch wrapper, ApiError),
                hooks.ts (TanStack Query), errors.ts (texts), status.ts (reachable?)
    auth/       keycloak.ts (the only keycloak-js user), adapter.ts, session.ts,
                AuthProvider (role and status from /me), context
    components/ Layout (header, footer), ApiStatusBanner, ErrorAlert, StatusBadge,
                RequireRole, Loading, not-found / no-access pages
    features/   request/ (5 steps, model, fieldMap, draft, ErrorSummary)
                quote/ (QuoteView, OptionCard, QuoteActions, pages)
                myquotes/, analyst/ (queue, quote page, history bar, unpriced), legal/
    i18n/       de.ts (default), en.ts, index.ts
    graphics/   RouteMap (lazy), germanyOutline.ts (generated), TruckFloor, PackagingIcon,
                Illustrations (own SVG drawings)
    lib/        dates.ts ("YYYY-MM-DD" strings), money.ts (formatting only)
    routes/     router.tsx, lazyPages.tsx (every feature loaded when opened), HomePage
    styles/     tokens.css (design tokens), mantine.css (only the Mantine styles used),
                global.css (frame, cards, print); theme.ts = the Mantine theme
    test/       setup, MSW server, fixtures, render helper
  e2e/          Playwright: customer, flows, guest, resilience, mobile, pages, auth, design
```

## Login, accounts and downloads (phase 11)

| Page / part | What it does |
|---|---|
| Header | "Anmelden" and "Registrieren" lead to Keycloak's page (German or English) and back; afterwards the name and "Abmelden" (clears cached data and the form draft) |
| Start-up | keycloak-js asks Keycloak in a hidden frame whether the browser is logged in (check-sso); after 15 s without answer the site goes on for guests |
| Expired login | the token is refreshed 30 s before it expires; when that fails (session ended) or the API answers 401, the login page opens and returns to the same page - the request form's draft (route, goods, services) is still there |
| `/admin/users` "Konten" (admin) | accounts by status (PENDING first), suggested customer from the e-mail domain, "Zuordnen und freischalten", role, "Sperren" |
| Pending account | "Ihr Konto wird geprüft" instead of the request form and my quotes |
| Quote page | "PDF herunterladen" / "Excel herunterladen" when `allowed_actions` contains them; the file comes with the login header and is saved under the API's name |

## Results

| Check | Result |
|---|---|
| `npm run check` | types, lint (0 warnings), format, 31 component tests, build, bundle budget |
| E2E (Playwright, Docker stack on freight_test) | 15 tests: worked example 592,76 / 738,06 / 616,56 € and accept, guest link, case 4 approval with auto-refresh, validation at the fields, decline, change request -> version 2, my quotes filter, reject with message, API down and back, 429 message, 360 px mobile, every page |
| Accessibility (axe, WCAG 2.1 AA rules) | no serious or critical violation on any page |
| First page | 180 KB JavaScript gzip (budget 300 KB) + 39 KB CSS; the request form (71 KB) and the analyst screens load when opened |
| Design round (2026-11-01) | `npm run check`: 349 component tests (incl. a check that every text key exists in DE and EN); E2E 25 (desktop + 360 px) incl. quick start, prefilled Euro pallet, info boxes, map and truck floor, badges, "why this price", KPI tiles, guest login prompt, back links, worked example 592,76 € (4711) and 636,45 € (guest with Avis); axe clean; first page 243 KB JavaScript gzip + 28 KB CSS; Lighthouse desktop performance 98-100 / accessibility 98-100 / best practices 96-100, phone profile performance 74-84 (open question) |
| Phase 11 (2026-10-28) | `npm run check`: 36 component tests; E2E 19 passed over https://localhost:8443 with Keycloak logins (PDF/Excel totals, logout, guest PDF, pending account -> admin link -> contract prices, session end with draft kept, HTTP -> HTTPS); axe clean on the new pages; first page 185 KB JavaScript gzip |

## Screenshots

Taken by the E2E tests (`docs/images/website/`): desktop 1280 px, and every page at
360 px as `mobile-*.png`.

| Page | File |
|---|---|
| Start | ![home](images/website/home.png) |
| Request step 1 (customer) / guest | ![step 1](images/website/request-step-who.png) ![guest](images/website/request-step1-guest.png) |
| Request step 2 route | ![step 2](images/website/request-step-route.png) |
| Request step 3 goods | ![step 3](images/website/request-step-goods.png) |
| Request step 4 service | ![step 4](images/website/request-step-service.png) |
| Request step 5 review | ![step 5](images/website/request-step-review.png) |
| Errors from the API at the fields | ![errors](images/website/request-errors.png) |
| Quote with three options (worked example) | ![quote](images/website/quote-three-options.png) |
| Quote accepted | ![accepted](images/website/quote-accepted.png) |
| Quote waiting for approval (no amounts) | ![pending](images/website/quote-pending.png) |
| Guest result with private link / guest quote | ![guest result](images/website/guest-result.png) ![guest quote](images/website/guest-quote.png) |
| My quotes | ![my quotes](images/website/my-quotes.png) |
| Analyst queue | ![queue](images/website/analyst-queue.png) |
| Analyst quote page with history bar | ![analyst quote](images/website/analyst-quote.png) |
| Analyst: request without a price | ![unpriced](images/website/analyst-unpriced.png) |
| Account waiting for approval (phase 11) | ![pending account](images/website/account-pending.png) |
| Admin: accounts, link a customer (phase 11) | ![accounts](images/website/admin-users.png) |
| Impressum / Datenschutz / AGB | ![impressum](images/website/impressum.png) ![privacy](images/website/datenschutz.png) ![terms](images/website/agb.png) |
| Goods step with truck floor and summary | ![goods](images/website/request-goods-truck.png) |
| "Postcode or city" with suggestions open ("munich") | ![location](images/website/location-suggestions.png) |
| Quote: "Warum dieser Preis?" | ![why](images/website/quote-why-price.png) |
| Mobile 360 px: start, menu, legal pages | ![home](images/website/mobile-home.png) ![menu](images/website/mobile-menu.png) ![impressum](images/website/mobile-impressum.png) ![privacy](images/website/mobile-datenschutz.png) ![terms](images/website/mobile-agb.png) |
| Mobile 360 px: request steps | ![who](images/website/mobile-request-who.png) ![route](images/website/mobile-request-route.png) ![goods](images/website/mobile-request-goods.png) ![service](images/website/mobile-request-service.png) ![review](images/website/mobile-request-review.png) |
| Mobile 360 px: quote, guest result and guest quote | ![quote](images/website/mobile-quote.png) ![guest result](images/website/mobile-guest-result.png) ![guest quote](images/website/mobile-guest-quote.png) |
| Mobile 360 px: my quotes, analyst, admin | ![my quotes](images/website/mobile-my-quotes.png) ![queue](images/website/mobile-analyst-queue.png) ![analyst quote](images/website/mobile-analyst-quote.png) ![accounts](images/website/mobile-admin-users.png) |
