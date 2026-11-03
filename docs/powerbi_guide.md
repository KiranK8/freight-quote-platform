# Power BI guide: the freight quote report

How to build the report on the gold layer (phase 12) in **Power BI Desktop** (Windows, free).
The data model, measures and colours are prepared; this guide gives every click.
Data: [data_dictionary.md](data_dictionary.md#schema-gold-reporting). Measures:
[powerbi/measures.dax](powerbi/measures.dax). Theme: [powerbi/theme.json](powerbi/theme.json).
Check numbers: [powerbi/check_queries.sql](powerbi/check_queries.sql).

## 1. Before you start

- The stack runs (`docker compose ps`: `freight-db` healthy) and gold is built
  (`python scripts\run_pipeline.py --only gold`, or the nightly run).
- You need: the port (`POSTGRES_PORT` in `.env`, usually 5432) and the password of the
  user **report_reader** (`REPORT_PASSWORD` in `.env`). report_reader can read the schema
  gold and nothing else - the report cannot see contact data or change anything.

## 2. Connect

1. Power BI Desktop > **Get data** > **More...** > **PostgreSQL database** > Connect.
2. Server: `127.0.0.1:5432` (your port). Database: `freight`.
   **Data Connectivity mode: Import.** (DirectQuery is not needed: the data changes once a night.)
3. Credentials: tab **Database**, user `report_reader`, the password. Encryption: the local
   database has no certificate; if Power BI asks, accept the unencrypted connection (only
   on this computer; a server installation needs SSL, see the runbook).
   - If Power BI asks for a component ("Npgsql"): Power BI Desktop from the Microsoft Store
     includes it; otherwise install the version Power BI names and restart.
4. Navigator: tick the tables below, then **Transform Data** (not Load).

| Tick these (schema gold) | Kind |
|---|---|
| dim_date, dim_customer, dim_lane, dim_service, dim_charge_type, dim_status, dim_channel | dimensions |
| fact_rfq, fact_quote, fact_quote_line, fact_review_item, fact_shipment, fact_invoice | facts |
| kpi_win_rate, kpi_time_to_quote (optional, for a check table) | KPI views |

## 3. Power Query (Transform Data)

1. Rename every query without the prefix: `gold fact_quote` -> `fact_quote` (double-click
   the name). The measures use these names.
2. Check the data types (column header icon): keys = Whole number; amounts
   (`*_eur`, `difference`, `net_total`, `cost`) = **Fixed decimal number** (money, never
   Decimal number); `margin_pct`, `hours_*` = Decimal number; `date` = Date;
   `created_at`, `shown_at` = Date/Time/Timezone; booleans = True/False.
3. Close & Apply.

## 4. Relationships (Model view)

Delete relationships Power BI guessed, then create these (drag the fact column onto the
dimension column). All: **many-to-one (*:1), single direction (dimension filters fact)**.

| From (many) | To (one) | Active |
|---|---|---|
| fact_rfq[date_key] | dim_date[date_key] | yes |
| fact_rfq[pickup_date_key] | dim_date[date_key] | **no** (use USERELATIONSHIP if needed) |
| fact_rfq[customer_key] | dim_customer[customer_key] | yes |
| fact_rfq[channel_key] | dim_channel[channel_key] | yes |
| fact_rfq[lane_key] | dim_lane[lane_key] | yes |
| fact_quote[date_key] | dim_date[date_key] | yes |
| fact_quote[customer_key] / [lane_key] / [service_key] / [status_key] / [channel_key] | dim_customer / dim_lane / dim_service / dim_status / dim_channel | yes |
| fact_quote_line[date_key], [customer_key], [lane_key], [service_key], [status_key], [charge_type_key] | the dimensions | yes |
| fact_review_item[created_date_key] | dim_date[date_key] | yes |
| fact_review_item[resolved_date_key] | dim_date[date_key] | **no** |
| fact_shipment[date_key], [customer_key], [lane_key], [service_key] | the dimensions | yes |
| fact_invoice[date_key], [customer_key] | dim_date, dim_customer | yes |

No relationship between two facts (fact_rfq - fact_quote): both are filtered through the
shared dimensions. Hide all key columns in report view (right-click > Hide in report view).

**Mark the date table:** select dim_date > Table tools > **Mark as date table** > column
`date`. (The unknown row has the date 2023-12-31, so the column has no blanks and no gaps.)
Sort `month_name_de` by `month` (Column tools > Sort by column).

## 5. Measures and theme

1. Home > Enter data > name `_Measures`, one column, Load. Delete the column after adding
   the first measure.
2. For each block in `docs/powerbi/measures.dax`: select `_Measures` > New measure > paste
   (name = expression). Format: amounts **Currency, €, 2 decimals**; `... %` measures
   **Percentage, 1 decimal**; hours **2 decimals**.
3. View > Themes > **Browse for themes** > `docs/powerbi/theme.json` (website colours).

## 6. The four pages

Add a slicer **dim_date[year_month]** (dropdown) and **dim_channel[channel_de]** to every
page (View > Sync slicers).

### Page 1 "Übersicht" (Overview)
| Visual | Fields |
|---|---|
| 5 Cards (top row) | [Requests], [Instant Share %], [Win Rate %], [Gross EUR], [Margin %] |
| Line chart "Anfragen pro Tag" | X: dim_date[date]; Y: [Requests]; secondary Y: [Instant Share %] |
| Clustered column "Anfragen je Kanal" | X: dim_date[year_month]; Y: [Requests]; Legend: dim_channel[channel_de] |
| Card | [Hours To Quote p50] (title "Median Stunden bis Preis") |
| Card | [Open Review Items] |

### Page 2 "Angebotstrichter" (Quote funnel)
| Visual | Fields |
|---|---|
| Funnel | Values in this order: [Requests] ("Eingegangen"), [Priced Requests] ("Bepreist"), [Instant Requests] ("Sofort gezeigt"), [Won Requests] ("Angenommen") - use a funnel with measures as separate values (Format > Data labels on) |
| Stacked bar "Ende der Angebote" | Y: dim_status[status_de]; X: [Quotes]; filter dim_status[status] not DRAFT |
| Cards | [Checked Requests], [Quotes Waiting], [Quotes Declined], [Quotes Expired] |
| Line chart "Zeit bis Preis" | X: dim_date[year_month]; Y: [Hours To Quote p50], [Hours To Quote p90] |
| Table | dim_service[service_level_de], [Quotes], [Accepted EUR], [Win Rate %] |

### Page 3 "Preisqualität" (Pricing quality)
| Visual | Fields |
|---|---|
| Matrix "Marge je Strecke" | Rows: dim_lane[lane]; Columns: dim_service[service_type_de]; Values: [Margin %], [Quotes]; conditional formatting background on [Margin %] (red < 12 %, green >= 20 %) |
| Clustered column "Abweichung von der Historie" | X: dim_date[year_month]; Y: [History Deviation %] |
| Bar "Prüfgründe" | Y: fact_review_item[reason_code]; X: count of item_id; filter fact_review_item[origin] |
| Cards | [Needed Approval], [Approval Rate %], [Hours To Decision p50] |
| Scatter | X: [Net EUR]; Y: [Margin %]; Details: dim_lane[lane]; Size: [Quotes] |

### Page 4 "Abrechnungsprüfung" (Billing check)
| Visual | Fields |
|---|---|
| Cards | [Invoice Lines], [Invoice Difference Share %], [Invoiced Too Much EUR], [Invoiced Too Little EUR] |
| Column "Differenzen je Monat" | X: dim_date[year_month]; Y: [Invoice Difference EUR] |
| Table "Kunden mit Differenzen" | dim_customer[customer_no], dim_customer[customer_name], [Invoice Lines With Difference], [Invoice Difference EUR]; sort by absolute difference |
| Table "Gründe" | fact_invoice[reason_guess], [Invoice Lines With Difference] |

## 7. Refresh

- Desktop: Home > **Refresh** after the nightly run (02:00, `reference_data_nightly`).
- Power BI Service (later): publish, then a **gateway** on a computer that reaches the
  database, scheduled refresh at 06:00 (after the nightly run). Credentials: report_reader.

## 8. Check the numbers

Run `docs/powerbi/check_queries.sql` (DBeaver as report_reader). Query 1 = page 1 cards,
query 4 = the funnel, query 7 = the billing page. Differences usually mean a missing or
active-instead-of-inactive relationship, or a slicer still set.

## 9. Common errors

| Message / symptom | Cause | Fix |
|---|---|---|
| "permission denied for schema quote" | a table outside gold was ticked | only gold tables (report_reader reads gold only) |
| "The remote certificate is invalid" / SSL error | local database without TLS | accept the unencrypted connection (local only) |
| Npgsql missing | old Power BI Desktop | install Power BI Desktop from the Microsoft Store |
| Totals far too high | relationship both directions or between facts | single direction, facts only to dimensions |
| A month shows "unknown" | rows with date_key -1 | expected for missing dates; filter dim_date[is_unknown] = False |
| "Mark as date table" refused | date column changed type | `date` must be Date type, unique, no blanks |
| Margin % differs from the database | average of percentages used | use the measure [Margin %] (weighted), not the column margin_pct |
| Empty report after refresh | gold rebuilt while refreshing | refresh again after the nightly run finished |
