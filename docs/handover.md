# Handover

The freight quote platform, version 1.0.0 (2026-11-02): what is built, how to run it, how
well it is tested, what it cannot do yet, the open business questions and the next steps.
Written for the person who takes over operation or development.

## What is built

| Area | What | Where |
|---|---|---|
| Data platform | PostgreSQL 16 with `bronze` -> `silver` -> `ref` (pricing data) and `gold` (reporting); 30 migrations; one user per component | [architecture.md](architecture.md), [data_dictionary.md](data_dictionary.md) |
| Sources | synthetic company files (customers, contracts, 7 price lists, rates, surcharges, diesel, toll, costs, 24 months of shipments, invoices) with planted problems; GeoNames postcodes | [synthetic_data.md](synthetic_data.md), [sources/](sources/) |
| Pipeline | loaders, layout extractors, data quality, review queue, customer snapshot (SCD2), reconciliation with the ground truth | [pipeline.md](pipeline.md), [data_quality.md](data_quality.md) |
| Business rules | YAML with validity periods and assumption/confirmed status, loaded with history protection | [business_rules.md](business_rules.md), [how_to_change_a_rule.md](how_to_change_a_rule.md) |
| Pricing engine | 16 steps (zones, chargeable weight, tariff/contract, surcharges, history check, margin, decision), full trace | [pricing_rules.md](pricing_rules.md), [pricing_engine.md](pricing_engine.md) |
| Quote API | FastAPI: submit, lifecycle, guest links, analyst actions, documents, location search, outbox; contract 1.7 | [api.md](api.md), [api_contract.md](api_contract.md) |
| Website | React + TypeScript, German/English, request form, quotes, analyst and admin pages, design system | [website.md](website.md), [design.md](design.md) |
| Login and security | Keycloak 26.8 (accounts, password reset, e-mail verification), HTTPS via Caddy, least privilege, security reviews | [security.md](security.md) |
| Documents | PDF and Excel quotes in German and English | [api.md](api.md#documents-phase-11-decision-120) |
| E-mails | outbox + mailer (8 templates, de/en, retries), Mailpit locally | [runbook.md](runbook.md#mailer) |
| Automation | Airflow 3.3.2: nightly build, quote maintenance, backups, yearly price check, retention, postcode refresh | [runbook.md](runbook.md#airflow) |
| Reporting | gold star schema + KPI views; Power BI guide, measures, theme | [powerbi_guide.md](powerbi_guide.md) |
| Setup | `scripts/bootstrap.ps1`, `scripts/smoke_test.ps1` | [README.md](../README.md#quick-start) |

140 design decisions with reasons: [decisions.md](decisions.md). Completeness of every
planned item: [completeness.md](completeness.md).

## How to run it

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1     # everything, once
powershell -File scripts\smoke_test.ps1                            # check at any time
```
Daily operation, Airflow, mailer, backups, secrets, incidents: [runbook.md](runbook.md).

| Address (this computer only) | What | Login |
|---|---|---|
| https://localhost:8443 | website (+ `/api`, `/auth`) | test users, password `KEYCLOAK_TEST_PASSWORD` |
| https://localhost:8443/auth/admin | Keycloak admin console | `KEYCLOAK_ADMIN_USER` / `_PASSWORD` |
| http://127.0.0.1:8081 | Airflow | `AIRFLOW_ADMIN_USER` / `_PASSWORD` |
| http://127.0.0.1:8025 | Mailpit (all e-mails) | none |
| 127.0.0.1:5432 | PostgreSQL (DBeaver, Power BI) | users in `.env` |

## Test status

See the final run in [completeness.md](completeness.md#final-run).

## Known limitations

- **Local only.** Everything runs on one Windows computer behind 127.0.0.1 with a local
  certificate authority; no hosting, monitoring or public host name yet.
- **Synthetic data.** Prices, customers and history are generated; real data onboarding is
  the next big step (below). The business rules are partly ASSUMPTIONS (open questions).
- **No captcha** for guests (owner's decision 119); guests are rate-limited per IP.
- **Distances** are straight lines times a detour factor, not road routing (OSRM later).
- **Postcodes**: GeoNames changes over time; a refresh changes the synthetic data manifest
  and possibly zones (runbook "Refresh GeoNames"). The newest file (2026-11-02, tested with
  the `postcode_refresh` DAG on freight_test) writes some federal states in English
  ("Bavaria", "Lower Saxony"): before adopting it, the state names need a mapping to the
  German names (holidays per state, English place names of the location search - the dbt
  test `assert_city_exonym_targets_exist` caught it). The platform stays on the file of
  2026-10-26 until then.
- **E-mails** go to Mailpit only; a real mail server needs configuration and a domain.
- **Power BI report** is prepared (guide, measures, theme) but built by hand.
- **Lighthouse** on the phone profile: performance 74-84 (desktop 98-100); a prerendered
  start page would be needed for >= 90.
- **Legal texts** (Impressum, Datenschutz, AGB) are placeholders; the footer links are
  hidden (`show_legal_links`) and must be shown before go-live.
- **Fixed delivery time** is priced by the API but not offered on the website.
- **Backups** stay on the same computer.

## Open business questions

All of them, with current values: [open_questions.md](open_questions.md). Grouped by owner:

| Owner | Questions |
|---|---|
| Management | hosting and go-live; retention of guest and accepted-quote data (with data protection); guest captcha later; Power BI publishing and who may see margins |
| Pricing team | confirm the ASSUMPTION rules (factors, surcharges, margin floors, history bands); who works the review queue and how fast; second reminder or escalation; 2027 contracts for customers 3935, 4800, 5136, 5804 |
| Sales | website and e-mail wording; real team mailboxes; English names and foreign places of the location search; how new accounts are requested |
| Legal / data protection | Impressum, Datenschutz, AGB texts; privacy text must name the login cookies and documents; retention periods |
| IT | real mail server (SPF/DKIM), off-site encrypted backups, personal Airflow logins, server certificate, monitoring |

## Next steps

1. **Real data onboarding**
   1. Collect one sample of each real source (customer list, contracts, price lists,
      surcharges, shipments, invoices) and compare with `config/sources.yaml` layouts.
   2. Adjust the layouts/extractors per source; load into a copy (freight_test) first.
   3. Run the pipeline; work through `ops.review_queue` with the pricing team; the
      reconciliation step is skipped without ground truth - replace it by sample checks of
      100 real shipments re-priced (`scripts/crosscheck_pricing.py`).
   4. Confirm or correct every ASSUMPTION rule; then switch the synthetic data off.
2. **Captcha before go-live** for guest requests (decision 119 to revisit with management).
3. **Legal texts** from the legal department; switch `show_legal_links` on.
4. **Road distances (OSRM)** instead of straight line x detour factor: a self-hosted OSRM
   container with the Germany extract; compare zones on the shipment history first.
5. **Hosting**: a server or cloud VM, public host name with a real certificate, a real
   mail server, off-site backups, monitoring of the containers and Airflow alerts.
6. **Power BI**: build the report with the guide, publish with a gateway and a 06:00 refresh.
