# Open questions

All values with status `ASSUMPTION` and other points that need a decision, grouped by
who must confirm them. When a value is confirmed: change its `status` to `CONFIRMED`,
add the source in `source_note`, load the rules, and remove the line here.

Current list of values and their status in the database:
`SELECT rule_table, rule_code, value, value_status FROM ref.v_rules_current WHERE value_status = 'ASSUMPTION';`

## Pricing

| Item | Current value | Question |
|---|---|---|
| `CBM_TO_KG` | 250 kg/m3 | Volume weight factor for our groupage tariffs? |
| `LDM_TO_KG` | 1,500 kg/ldm | Loading-metre weight factor (market range 1,500-1,850)? |
| `GROUPAGE_ROUND_KG` | 100 kg | Round groupage weight up to 100 kg steps? |
| `LDM_DIVISOR` (with operations) | 2.4 m | Inner width of our trailers? |
| `STACKABLE_LDM_FACTOR` (with operations) | 0.5 | Floor space of stackable goods (two layers)? |
| `TRUCK_LDM`, `TRUCK_MAX_KG` (with operations) | 13.6 ldm, 24,000 kg | Standard trailer and payload? |
| Service type limits | GROUPAGE 3,000 kg / 6 ldm; PART_LOAD 15,000 kg / 11 ldm; FTL 24,000 kg / 13.6 ldm | Limits between groupage, part load and FTL? |
| History rule | 12 months, min 5 shipments, p10/p90, base per 100 kg | Comparison settings for the price check? |
| Charge alias "Hebebühne", "Ladebordwand", "Tail lift" | TAIL_LIFT_DELIVERY | Without detail, count as delivery tail lift? |
| Packaging alias "Colli" | CARTON | Treat a "Colli" as a carton? |
| Packaging max height and tare (with operations) | 220 cm; EUP 25 kg, HALF_PAL 10, IND_PAL 30, GITTERBOX 85 (97 cm), ONE_WAY 15 | Correct for our network? |
| Transit days (with operations) | STANDARD 2, EXPRESS 1, FIXED_DAY 2, FIXED_TIME 2 | Planned working days? |

## Finance / tax

| Item | Current value | Question |
|---|---|---|
| VAT on `INSURANCE` (`ref.charge_type.vat_applicable`) | true (ancillary service to the transport) | Is cargo insurance charged to customers subject to VAT, or exempt? **Tax advisor.** |
| VAT rates DE | 19 % / 16 % (2020-07-01 to 2021-01-01) / 19 % | Confirmed by law; review on every legal change. |

## Legal

| Item | Current value | Question |
|---|---|---|
| Quote terms (`config/quote_terms.yaml`) | 8 terms DE/EN, draft | Wording, completeness, reference to ADSp (latest version), liability and insurance wording. |
| Company register data, managing director | empty | Mandatory information for business letters (para. 35a GmbHG) before quotes go to customers. |

## Management

| Item | Current value | Question |
|---|---|---|
| Minimum margins | GROUPAGE 12 %, PART_LOAD 10 %, FTL 8 % | Targets per service type? |
| Auto-quote limit and approver | 5,000 EUR net, ANALYST | Amount above which a person must approve, and who? |
| `validity_days` | 14 | How long quotes are valid? |
| `auto_quote_enabled` | true | Show prices automatically when inside the policy? |
| `guest_price_mode` | STANDARD_TARIFF_ONLY | What do visitors without customer account see? |
| Company data | placeholder company in `config/company.yaml`, empty phone, bank, website | Real company data before going live. |

## Technical decisions for later

| Item | Current state | Question |
|---|---|---|
| dbt generation | dbt Core 1.12.6 (v1 line); dbt announces a separate "v2" | Evaluate v2 (features, licence, migration effort) before phase 6 or 12. |

## Geography (phase 4)

| Item | Current value | Question | Who |
|---|---|---|---|
| `DETOUR_FACTOR` | 1.25 | Plausibility report: 0.99-1.09 x real road km; too high where a straight motorway exists. Keep, adjust, or plan real routing (OSRM)? | Pricing |
| `MIN_DISTANCE_KM` | 5 km | Smallest distance charged? | Pricing |
| Zone bands STANDARD | 0-100, 101-200, ..., 651-800, over 800 km | Are these the bands of our price list? | Pricing |
| Depot catchment HAM | PLZ2 20-25 | Which areas does the depot serve directly (affects the zone rule)? | Operations via pricing |
| Island list | 40 postcodes; 18569 (Rügen west) added after checking; Rügen recorded as BRIDGE | Complete? Surcharge only for ferry islands? | Operations via pricing |
| Postcode 17440 | not in the island list | Mixed postcode: Krummin, Lütow, Sauzin, Zemitz are on Usedom, Lassan and Kröslin on the mainland. How to treat? | Operations |
| PO-box and large customer postcodes | 2,642 postcodes have no located place (most are large customers, some ordinary, e.g. 24159 Kiel); they use the area centre with `location_accuracy` PLZ3/PLZ2_CENTROID and carry no names of their own (decision 39) | Freight cannot be delivered to a PO box: should these postcodes be refused, or reviewed like other fallback locations? A reliable list would be needed to tell them apart. | Pricing, operations |
| Main city of multi-village postcodes | first listed place (25938 -> Nieblum, not Wyk auf Föhr) | Is the city shown on quotes important enough to maintain manually? | Pricing |
| Fallback locations | PLZ2 centre always review, PLZ3 centre only within 15 km of a zone edge (decision 78) | Is 15 km (`REVIEW_ZONE_EDGE_KM`) right? | Pricing |

## Synthetic data (phase 5)

Rules the reference pricer uses (decisions 46-49). They make the synthetic data
consistent; each needs confirmation before phase 7 relies on it.

| Item | Current assumption | Question | Who |
|---|---|---|---|
| Diesel index | synthetic monthly price; floater uses the month before the ship date | Which real index (publisher, fuel type, gross or net) and which month counts? | Pricing |
| Floater bands | 0.05 EUR bands from 1.30, +0.75 points per band, 1.60-1.65 = 11.5 % | Our real floater table? | Pricing |
| Toll method | % of net freight (catalogue 9.5 %) or contract terms; full trucks without contract use the toll table (decision 73, phase 7) | Groupage and part load also by km? | Pricing |
| Part load pricing | EUR per ldm by distance band; cost from the 40t cost per km x ldm share x 1.15 | Is a per-ldm price list right, or km x share of a full truck? | Pricing |
| Groupage up to 100 kg | per shipment, chargeable weight in whole kg (no rounding to 100 kg) | Confirm; `GROUPAGE_ROUND_KG` says "rounded up to a multiple of 100" for all groupage | Pricing |
| Diesel and toll basis | net freight (base - discount), extras excluded | Confirm | Pricing |
| Customers without contract | standard list, no discount, floater, catalogue toll % | Confirm | Sales |
| Cost model | subcontractor by area; groupage cost = sell x factor; diesel/toll on cost at the sale percentages | Real purchase agreements? | Operations |
| Extras abbreviations | shipment files use "HB", "HB Abholung", "PT" | Add these to the charge alias list in phase 6 (`charge_alias` seed) | Phase 6 |

## Ingestion and data quality (phase 6)

| Item | Current state | Question | Who |
|---|---|---|---|
| Matching thresholds | TYPO: distance 1 (2 for long names), gap 2, confidence 0.90; fuzzy: automatic >= 0.85, review 0.60-0.85, gap 0.05 (dbt vars) | Confirm with real customer names (watch for TYPO matches between customers with very similar names) | Owner, sales |
| "Messezuschlag" | unknown charge, reviewed, not in the net total | Add it to the charge list (and to the price lists) or keep reviewing? | Pricing |
| Price check tolerance | `PRICE_DEVIATION` above 8 % from the list price | Right tolerance for real prices (manual discounts, special deals)? | Pricing |
| Outlier rule | 3 x MAD from the lane median, scopes CUSTOMER and ALL | Keep for real data? Minimum group size for outlier detection? | Pricing |
| History date | dbt var `history_as_of` = 2026-10-31 (synthetic reference date) | Switch to the current day when real data arrives (decision 63) | Owner |
| Cost file extras | the sheet names only a year ("Jahr 2024") | Ask the cost owner to state validity dates like the other sheets | Operations |
| Toll table end date | end of the year named in the title | Confirm, or keep the table open-ended until a new one arrives | Pricing |
| Missing loading metres | recalculated from pallets and packaging, halved when the chargeable weight shows stacked goods | Is the stacking guess acceptable, or should such shipments be reviewed? | Operations |
| Review queue: who and which tool | `ops.review_queue` filled by the pipeline; worked with SQL in DBeaver (`docs/data_quality.md`); `assigned_to` empty | Who works the queue (roles per entity: customers and contracts, shipments, invoices), how often, who may resolve which reasons, and in which tool: a review page in the website (phase 10) or the scheduler's alerts and a report (phase 12)? **To be decided in phase 10 / 12.** | Management, owner |

## Pricing engine (phase 7)

| Item | Current value | Question | Who |
|---|---|---|---|
| Toll values (decision 73, method confirmed) | `TOLL_KM_SHARE` 0.9, `TOLL_CO2_CLASS` 1 | Share of toll roads and CO2 class of our fleet? Should the cost side also use the toll table instead of the catalogue %? | Pricing, operations |
| Price data for 2027 | price lists, rates, surcharges, costs, toll table and contracts end 2027-01-01; quotes for 2027 pickups go to review or use the history (runbook: yearly price update) | Deliver all 2027 files before 1 December 2026 | Pricing, sales, operations |
| Break weight `BREAK_WEIGHT_ENABLED` | 0 (off) | Charge the next bracket's first weight when that is cheaper? | Pricing |
| Truck sizes `VEHICLE_*` | 7.5t up to 2,500 kg / 6 ldm, 12t up to 5,000 kg / 7.2 ldm, else 40t | Payloads and loading metres of our trucks? | Operations |
| Part load cost `PART_LOAD_COST_FACTOR` | 1.15 | Real purchase price for part loads? | Operations |
| Size limits `MAX_*` | 1,360 x 245 x 270 cm, 10,000 kg per package | Largest package we accept online? | Operations |

## Contract and acceptance tests (phase 8)

| Item | Current value | Question | Who |
|---|---|---|---|
| **Margin of customer 2250's own list** (case REQ-0004, after decision 90) | the worked-example shipment on KT-2250 (14 % below standard, toll included in the contract) has 10.5 % margin, below the 12 % floor; the history check is now WITHIN | Are KT-2250's prices and toll terms intended on long lanes, or should the list be raised? The quote correctly waits for approval | Sales, pricing |
| History for 751-1,000 kg (after decision 91) | only 3 lanes have 5 or more shipments in this band; most such quotes get `NO_HISTORY` (no review reason) | Accept, or lower `min_shipments` for this band? | Pricing |
| Withdrawing a whole price period (decision 92) | a period missing from a newer file stays from the older version | Is a database correction enough, or should a file be able to say "period withdrawn"? | Pricing, operations |
| `PICKUP_LEAD_WORKING_DAYS`, `PICKUP_MAX_DAYS_AHEAD` | 1 working day, 90 days | Earliest and latest pickup accepted online? | Operations, management |
| Default height of a pallet without height | the packaging's maximum height (220 cm for EUP) | Conservative default (higher volume weight) or ask the customer? | Pricing |
| BASELINE values of the acceptance set | 12 values in 6 cases (`docs/acceptance/baseline_review.md`) | Approved by the owner on 2026-10-28 (closed) | Owner |
| Delivery date / deadline | stored with the request, not used for the price | Should a deadline shorter than the transit days change the service level? | Operations |

## Quote API (phase 9)

| Item | Current value | Question | Who |
|---|---|---|---|
| What "accept" triggers | status ACCEPTED, outcome WON, e-mail order `QUOTE_ACCEPTED_SALES` to sales (not sent before phase 12); no booking, no pickup order | Who books the pickup, and should accepting create an order in the TMS? Is accepting binding without a written confirmation? | Operations, sales, management |
| Validity after approval | approval date + 14 days, not after the pickup date (decision 95) | Agreed, or keep the issue date? Should the customer get at least N days after approval? | Pricing, sales |
| Guest data retention | guest requests (company, e-mail, phone, addresses) stay in `quote.rfq` without limit; guest links never expire except with the quote | How long do we keep guest data (GDPR), and should links stop working after expiry plus N days? | Management, data protection |
| Who works the analyst queue | any user with role ANALYST or ADMIN; no assignment, no deadline | Who approves, within which time, and who may approve what amount? (also phase 6 review queue) | Pricing, management |
| Reprice with a closed option | a request with an accepted, declined or expired option cannot be repriced (409) | Should a single open option be repriceable alone? | Pricing |
| Client IP behind the HTTPS proxy (phase 11) | rate limits and log hashes use the direct connection | Which proxy, and trust only its `X-Forwarded-For` | IT |
| Rate limit values | guests 10/hour per IP, customers 120/hour per user, postcodes 60/minute per IP | Enough for real customers (e.g. a dispatcher entering 50 requests in an hour)? Office networks share one IP for guests | Sales, IT |
| Expiry job | quotes become EXPIRED on read or before an action; nothing runs at night | Nightly expiry and reminder e-mails in phase 12? | Operations |
| Repeated identical requests days later | a replay returns the stored answer, even after the quote expired | Should a replay of an expired request say "expired" instead? | Sales |

## Website (phase 10)

| Item | Current value | Question | Who |
|---|---|---|---|
| Legal texts | Impressum, Datenschutz, AGB with placeholders "Text wird von der Rechtsabteilung geliefert"; company data from `config/company.yaml` | Final texts, responsible person, data protection officer, register entry | Legal, management |
| Cookies / consent | no tracking, no analytics; localStorage for language and form draft; Keycloak's session cookies under /auth (needed for the login) | If analytics are ever wanted, a consent banner and a privacy update are needed first | Management, legal |
| Guest data retention | guest requests and links have no end date (also phase 9) | Retention period; delete or anonymise guest contact data after N months | Management, data protection |
| Analyst office hours | 08:00-17:00, Monday-Friday, national holidays; target 4 working hours (`config/api.yaml`) | Real office hours and approval target | Pricing, management |
| Places of a postcode | only located places (decision 39) are offered | Enough for customers, or a free text field for the town? | Sales |
| Reference search in "My quotes" | searches the page shown (the API has no text search) | API search by reference when lists get long | Sales |
| Browser support | current Chrome, Edge, Firefox, Safari (tested: Chromium) | Older browsers needed? | IT |

## Login, documents, HTTPS (phase 11)

| Item | Current value | Question | Who |
|---|---|---|---|
| Password reset and e-mail verification | not active (no e-mail before phase 12); an administrator resets passwords in Keycloak | Switch on with the e-mail sender of phase 12 | IT |
| Who links new accounts | any administrator in "Konten"; suggestion by e-mail domain (`app.customer_domain`) | Which domains belong to which customers; who maintains them; how fast new accounts must be checked | Sales, management |
| Guest captcha | none (decision 119); guests limited to 10 requests/hour per IP | Add one if guest spam appears? | Management |
| Guest data and documents retention | guest requests, links and their PDF/Excel files have no end date | Retention period; delete files and contact data after N months | Management, data protection |
| Privacy text | placeholder | Must name the login (Keycloak session cookies) and document storage | Legal |
| Company data on documents | register court/number, managing director and bank are empty in config/company.yaml (placeholders) | Real values before the first document is sent | Management |
| Production certificate and host name | local CA (`tls internal`) on localhost | Public host name and a real certificate before going live; restrict Keycloak's admin console | IT |
| Document layout | own design (yellow header band, blocks) | Logo (config/assets/logo.png is a placeholder), wording of the terms | Sales, marketing |
| Lighthouse performance on phones | desktop profile 98-100; Lighthouse's default phone profile (slow 4G, 4x slower CPU) 74-84 on home, form and quote page; accessibility 98-100, best practices 96-100 (decision 130) | Is >= 90 required in the phone profile? Then: a prerendered start page or server-side rendering, or splitting Mantine/React so the first page loads less than ~150 KB JS | IT, management |
| English city names and foreign places | `ref.city_exonym` (10 English names) and `ref.foreign_place` (21 places abroad that give "only addresses in Germany") written by us (decision 132) | Which other names do customers type? Review the list after the first months (search terms are not stored yet) | Sales |
| Legal links in the footer | hidden (website setting `show_legal_links` false, decision 133); the pages /impressum, /datenschutz, /agb still exist | Impressum and Datenschutz links must be visible before go-live (legal requirement) | Legal, management |
| Fixed delivery time on the website | not offered (setting `offered_service_levels`: Standard, Express, Fixed delivery day); the API and engine still price FIXED_TIME | Offer it again? Then add FIXED_TIME to the setting | Sales |
| Website wording | design round texts (hero, FAQ, "how it works", service-level descriptions) written by us from the rules | Review by sales/marketing; FAQ answers must stay in line with the rules | Sales, marketing |
| Who answers "Request an account" | Keycloak self-registration; the account waits as PENDING until an administrator links it | Is self-registration wanted, or a contact form / e-mail instead? | Sales, IT |

## Automation, e-mails, reporting (phase 12)

| Item | Current value | Question | Who |
|---|---|---|---|
| Real mail server | Mailpit (nothing leaves the computer) | Which server, sender address and domain (SPF/DKIM) for go-live; TLS and credentials | IT |
| Team addresses | `sales@example.com`, `analysts@example.com`, `admin@example.com` | Real mailboxes or distribution lists | Sales, IT |
| E-mail wording | own German/English texts (`mailer/templates/`) | Review by sales; legal footer (Impressum data) needed in e-mails? | Sales, legal |
| Guest data retention | 365 days for non-accepted guest requests (`GUEST_RETENTION_DAYS`) | Confirm the period; retention of accepted quotes (commercial law: 6/10 years); delete generated documents of anonymised guests? | Data protection, management |
| Backups off-site | dumps only in the Docker volume on this computer | Encrypted copy to another place (NAS, cloud) and how long | IT |
| Analyst reminder | once per quote after the review target (4 working hours) | Second reminder or escalation to a team lead? | Pricing team |
| Price alert recipients | sales and admin | Should pricing (analysts) get it too? | Pricing team |
| Airflow login | one admin user from `.env` | Personal accounts for operators (Keycloak single sign-on)? | IT |
| Power BI publishing | Desktop only (report built by hand) | Power BI Service, gateway, who may see margins | Management, IT |
| GeoNames refresh | file of 2026-10-26 (hash 4b6ccb65...) | The file of 2026-11-02 names some states in English (Bavaria, Lower Saxony): map state names to German before adopting it (holidays, location search), then regenerate the synthetic data manifest | IT, data |
| Hosting | everything on one Windows computer | Server or cloud, public host name and certificate, monitoring | IT, management |

## Decided (kept for reference)

| Item | Decision | Date |
|---|---|---|
| Pricing engine rules | minimum after discount (72), full-truck toll from the toll table (73), own/group list before the contract (74), gross amount for the auto-quote limit, validity capped at pickup, old version WITHDRAWN, inactive customers priced with a warning, holidays of the pickup state, no zero toll line, guests compared before discount | 2026-10-27 |
| Requests with input errors | stored: bronze + `quote.rfq` REJECTED_INPUT with error codes (decision 82) | 2026-10-27 |
| Review rule for postcode locations | `review_required` always, PLZ2 centre always, PLZ3 centre only within `REVIEW_ZONE_EDGE_KM` of a zone edge (decision 78) | 2026-10-27 |
| Price history for all customers | compared in standard-list terms: base before discount x standard price / price of the list used (decision 90, replaces 77 for scope ALL) | 2026-10-28 |
| Groupage history bands | from 500 kg the price brackets 500-750, 750-1000, ... 2500-3000 (decision 91, rule `HIST_2026B`) | 2026-10-28 |
| Re-delivered price files | a newer version replaces only the validity periods it contains (decision 92) | 2026-10-28 |
| Customer names with typing errors | matched automatically by the TYPO rule (Damerau-Levenshtein, decision 61) instead of 26 manual decisions | 2026-10-27 |
| Price history measure for FTL | net base freight per road km (decision 63) | 2026-10-27 |
| Charge aliases of the old system | HB, HB Abholung, PT, FTG, FZT and others added to `charge_alias` (decision 60) | 2026-10-27 |
| PART_LOAD history bands | 0-8, 8-10, 10-11 ldm: a part load can be under 6 ldm when it is over 3000 kg (recorded in the `source_note` of `HIST_2026`) | 2026-10-26 |
| 87491 Jungholz | Out of scope for automatic quotes, always manual review (seed `ref.postcode_exception`, decision 40; the check follows in phase 7). Whether and on which terms we deliver stays a case-by-case review (customs, VAT). | 2026-10-26 |
| Express surcharge basis | 35 % of the net freight after discount, like diesel and toll (decision 48) | 2026-10-27 |
| Rule validity for the history | business rules valid from 2024-01-01 (decision 54); 2025 price files valid from 2024-11-01 (decision 46) | 2026-10-27 |
| Subcontractor choice | by the delivery area (decision 49) | 2026-10-27 |
| `ref.distance_cache.road_km` | Kept as informational, computed at the time (V012, decision 38) | 2026-10-26 |
