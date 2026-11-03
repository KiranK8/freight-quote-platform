# Presentation outline: the freight quote platform

About 20 minutes plus questions. Audience: management. Goal: show what the platform does,
that its prices can be trusted, and what is needed to go live.

## 1. The problem (2 min)
- A freight price request today takes a person: look up the customer's contract, the price
  list, the zone, diesel and toll, then write an offer. Hours to days; different answers
  from different people; no overview of what was offered and won.
- Customers expect a price in minutes, online, at any time.

## 2. What we built (3 min)
- A website where customers and guests enter route and goods and see the price at once -
  with every line explained ("why this price?"), as PDF and Excel.
- Prices calculated only on the server, from the company's real rules and price lists,
  in 16 traceable steps. Unusual prices (low margin, far from history) go to an analyst
  first.
- E-mails at every step, scheduled jobs every night, and a reporting layer for Power BI.
- One picture: [architecture.md](architecture.md) - the "two products": pricing data (ref)
  and reporting data (gold).

## 3. Demo (8 min)
Before: `scripts\smoke_test.ps1` green; stack in test mode (clock 2026-11-02, see runbook);
browser on https://localhost:8443, Mailpit (http://127.0.0.1:8025) and Airflow
(http://127.0.0.1:8081) in tabs.

1. **Worked example as customer 4711** (log in as `kunde4711`):
   - Home -> quick start: "20457" -> 20457 Hamburg, "munich" -> show all postcodes ->
     80331 München, pickup 10.11.2026.
   - Goods: 4 Euro pallets, 150 cm high, 1,450 kg; show the truck floor (1.6 of 13.6 loading
     metres) and the route map.
   - Service: Standard, Express, Fixed day 12.11.; Avis, tail lift, pallet exchange,
     insurance 18,000 EUR.
   - Result: **Standard 592,76 EUR**, Express 738,06, Fixed day 616,56; "Cheapest" and
     "Fastest"; open "Why this price?" (764 km, zone 7, chargeable weight); download the PDF.
   - Mailpit: "Ihre Frachtanfrage ... ist eingegangen".
2. **Case 4: the same request as customer 2250**:
   - The price is "being checked" - no amount shown (margin 10.53 % below the floor).
   - Analyst (second browser, `analyst`): approval queue with KPI tiles, margin gauge in red,
     history bar; approve.
   - Mailpit: "Ihr Angebot ... ist fertig" (523,21 EUR); the customer's page updates itself;
     accept -> Mailpit: "Angebot angenommen" to sales with the PDF attached.
3. **Behind the scenes**: Airflow - the nightly run (load, dbt with tests, gold, morning
   summary); a quote in `gold.fact_quote`; the morning summary e-mail.
4. **Reporting** (if the Power BI report is built): page Overview - requests, instant share,
   win rate.

## 4. Can we trust the prices? (3 min)
- 32 acceptance cases checked against an independent reference pricer and hand
  calculations, to the cent; 7,825 historical shipments re-priced with 0 unexplained
  differences.
- Every quote stores its full calculation trace; a quote can be recalculated and explained.
- Thousands of automated tests (unit, database, API, website in a real browser, dbt data
  tests, DAG tests) - numbers in [completeness.md](completeness.md#final-run).
- Security: HTTPS, logins with Keycloak, least-privilege database users, no personal data in
  reports or logs, guest data deleted after a year, secret scans clean.

## 5. Next steps and decisions needed (3 min)
| Step | Needs |
|---|---|
| Real data onboarding (customers, contracts, price lists, history) | sample files, pricing team time |
| Confirm the assumed rules (margin floors, factors, surcharges) | pricing team |
| Legal texts, captcha decision, retention periods | legal, data protection, management |
| Hosting (server, domain, certificate, mail server, backups off-site) | IT, budget |
| Road distances (OSRM) instead of straight line x factor | IT |
| Power BI publishing | management decides who sees margins |

Full list with owners: [handover.md](handover.md), [open_questions.md](open_questions.md).

## Backup slides
- How a price is made (16 steps): [pricing_rules.md](pricing_rules.md)
- Data quality and the review queue: [data_quality.md](data_quality.md)
- Decisions log (140 decisions with reasons): [decisions.md](decisions.md)
