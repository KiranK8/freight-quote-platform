# Glossary

## Freight and pricing
| Term | Meaning |
|---|---|
| **RFQ** | Request for Quotation. A customer's request for a price for a specific transport (from, to, goods, dates). |
| **Quote** | The priced offer answering an RFQ, valid for a limited time (default 14 days, see `config/company.yaml`). |
| **Groupage** | German *Stückgut / Sammelgut*. Small consignments (often 1 to a few pallets) of many customers combined on one truck and routed via hubs. Priced by chargeable weight and zone. |
| **Part load** | German *Teilladung*. A larger consignment that uses part of a truck, usually transported directly without a hub. Priced by loading metres or weight and distance. |
| **FTL** | Full Truck Load (*Komplettladung*). One customer books the whole truck: 13.6 loading metres, about 24 t payload. Priced per trip and distance. |
| **PLZ** | *Postleitzahl*, the 5-digit German postcode. Stored as text so leading zeros (e.g. `01067`) are kept. |
| **Zone** | A group of postcode areas or distance bands that share a tariff. Price tables are defined per zone pair (from-zone to to-zone). |
| **Loading meter (ldm)** | One metre of truck floor length over the full width (about 2.4 m). A standard trailer has 13.6 ldm; a Euro pallet (1.2 x 0.8 m) uses 0.4 ldm when not stacked. |
| **Volumetric weight** | A weight calculated from volume, so that light but bulky goods pay for the space they use, e.g. 1 m³ = a fixed number of kg. The factor is a business rule in configuration. |
| **Chargeable weight** | The weight that is actually priced: the highest of actual weight, volumetric weight and loading-metre weight. |
| **Diesel floater** | A fuel surcharge in percent that is adjusted regularly (often monthly) according to a published diesel price index. |
| **Toll** | German *Lkw-Maut*: a road charge per kilometre on motorways and federal roads, depending on vehicle weight class and emission/CO2 class. Passed on as a surcharge. |
| **Avis** | Advance notice: the carrier calls or messages the consignee before delivery to agree a time slot. Charged as an extra. |
| **Tail-lift** | German *Ladebordwand / Hebebühne*. A lifting platform on the truck for delivery where no loading dock exists. Charged as an extra. |
| **ADR** | European agreement on the international carriage of dangerous goods by road. Dangerous goods need special handling, documents and a surcharge. |
| **Pallet exchange** | German *Palettentausch*. The carrier hands over the same number of empty exchangeable pallets (e.g. Euro pallets) as loaded pallets received. Often charged as a fee. |
| **Margin** | The share of the price above cost that covers overheads and profit. |
| **VAT** | Value-added tax, German *Umsatzsteuer*. Standard rate 19 % in Germany, added to the net price. |

## Data and software
| Term | Meaning |
|---|---|
| **Bronze / silver / gold** | Layers of a data platform. *Bronze*: raw data exactly as received. *Silver*: cleaned and typed. *Gold*: business-ready tables for reporting. |
| **Idempotent** | An operation that gives the same result no matter how often it runs. A load run twice must not create duplicate rows. |
| **dbt model** | A SQL `SELECT` statement in a `.sql` file that dbt turns into a table or view. Models can reference each other and be tested. |
| **DAG** | Directed Acyclic Graph. In Airflow, a workflow definition: tasks and the order they run in, without loops. |
| **API** | Application Programming Interface. Here: the HTTP endpoints of the quote service that the website calls. |
| **Decimal rounding** | Money is calculated with Python's `Decimal` type, never `float` (in `float`, 0.1 + 0.2 is not exactly 0.3). Amounts are rounded with `ROUND_HALF_UP` to two decimals: 2.345 becomes 2.35. |
| **Transactional outbox** | E-mails are written as order rows (`ops.email_outbox`) in the same database transaction as the change they report; a separate sender (the mailer) sends them. No change without its e-mail, no e-mail without its change. |
| **Mailpit** | A mail server for development that keeps every e-mail and shows it in a web page instead of delivering it. |
| **Backoff** | Waiting longer after each failed attempt (1, 2, 4, 8 minutes) before trying again. |
| **LocalExecutor** | Airflow runs tasks as processes on the same machine, without extra queue servers. |
| **Star schema** | Reporting model with facts (events with numbers: quotes, shipments) in the middle and dimensions (customer, lane, date, service) around them. |
| **SCD type 2** | Slowly changing dimension: a changed record gets a new row with its own validity period; the old row is kept, so old facts show old values. |
| **Surrogate key** | A plain number made for the report (customer_key) instead of the business key; -1 means "unknown". |
| **KPI** | Key performance indicator: a number management follows, e.g. win rate or time to quote. |
| **dbt exposure** | A note in dbt that something outside dbt (here the Power BI report) depends on certain models; shown at the end of the lineage. |
| **Smoke test** | A short end-to-end check that the most important things work at all (services answer, the worked example gives 592.76 EUR). |
| **Bootstrap** | Setting up everything from a fresh copy with one command (`scripts/bootstrap.ps1`). |
