# Data pipeline

From the source files to the reference data the pricing engine trusts, with a check
against the ground truth. One command runs everything:

```powershell
python scripts\run_pipeline.py                    # all steps, about 70 s
python scripts\run_pipeline.py --from-step dbt    # after a change in dbt or a seed
python scripts\run_pipeline.py --only review      # one step
```

## Flow

```mermaid
flowchart LR
    F["data/raw/<br/>91 synthetic files<br/>+ GeoNames"] -->|"1 load<br/>ingestion.cli load"| B1["bronze raw_*<br/>rows, Excel cells,<br/>paragraphs, table cells"]
    B1 -->|"2 extract<br/>ingestion.cli extract"| B2["bronze extracted_*<br/>located values (text),<br/>lineage, confidence"]
    B1 -->|"3 dbt build"| S["silver<br/>typed, checked, matched<br/>dq_status, dq_reasons"]
    B2 -->|"3 dbt build"| S
    SEED["seeds<br/>aliases, codes,<br/>manual decisions"] --> S
    S -->|"OK + WARN only<br/>dbt contracts"| R["ref<br/>customers, contracts,<br/>prices, surcharges,<br/>price history"]
    S -->|"4 review<br/>sync_review_queue.py"| Q["ops.review_queue"]
    R -->|"5 reconcile"| REP["docs/reports/<br/>phase-06-reconciliation.md"]
    GT["data/ground_truth"] --> REP
    R --> P7["phase 7<br/>pricing engine"]
```

Every step writes its log: `ops.load_log` (one row per file), `ops.extraction_log` (one
row per file and extractor), `ops.review_queue` (open problems), `ops.run_summary` (one
row per pipeline run, dag `data_pipeline`).

## Steps

| # | Step | Command | What it does | User | Time (synthetic data) |
|---|---|---|---|---|---|
| 1 | load | `python -m ingestion.cli load` | Finds the files of every source in `config/sources.yaml`, computes SHA-256 and the logical key, skips identical content, reads the file (csv, fixed width, Excel cells, Word/PDF blocks, GeoNames zip), writes one transaction per file with `COPY` | `ingest_writer` | 7.8 s first load (91 files, 16,126 rows); 1.3-2.5 s when nothing is new |
| 2 | extract | `python -m ingestion.cli extract` | Runs the layout extractors (tariff, rates, surcharge, cost, toll, contract) on every loaded file not yet extracted with the current extractor version | `ingest_writer` | 1.3 s first time (51 runs, 1,901 rows); 0.1 s when nothing is new |
| 3 | dbt | `dbt build` (or `.\scripts\dbt.ps1 build`) | Seeds, customer snapshot, 24 silver and 21 ref models, 351 data tests, 2 unit tests | `dbt_runner` | about 60 s |
| 4 | review | `python scripts\sync_review_queue.py` | Upserts `silver.review_candidate` into `ops.review_queue` | `dbt_runner` | 1 s |
| 5 | reconcile | `python scripts\reconcile_ground_truth.py` | Compares ref and silver with `data/ground_truth`, writes the report; skipped without ground truth | admin | 2.6 s |

Exit code: 0 when every step succeeded; 1 when a step failed (the next steps are not run)
or a file failed to load. Run twice without new files: nothing is loaded or extracted,
the review queue does not change, the results are identical.

## What the steps produce (synthetic data)

| Layer | Contents |
|---|---|
| bronze level 1 | 1,038 document blocks (contracts 984, toll 54), 2,884 Excel cells, 8,015 shipment rows, 4,083 invoice lines, 67 customer rows, 39 diesel rows, GeoNames |
| bronze level 2 | 9 price tables / 864 prices, 40 rates, 22 surcharge rows, 621 cost rows, 25 toll rates, 320 contract terms |
| silver | 24 models, every row with lineage and dq columns |
| ref | 40 customers (SCD2), 163 customer aliases (66 from the customer files, 71 normalised, 26 typing errors matched by the TYPO rule), 40 contracts, 9 price lists / 864 prices, 30 + 10 rates, 24 surcharge rules, 25 + 14 diesel rows, 25 toll rates, 3 subcontractors, 606 cost rates, 14 cost extras, 158 price history rows (65 per customer, 93 all customers) with 7,751 detail rows |

## Lineage examples (from the dbt manifest, `dbt docs generate`)

A contract document to `ref.customer_contract`:

```mermaid
flowchart LR
    D["contract_4711_2026.docx"] --> RB["bronze.raw_document_block"]
    RB -->|"contract extractor"| ET["bronze.extracted_contract_term"]
    ET --> CMD["silver.customer_match_decision"]
    CMD --> CM["silver.customer_match"]
    ET --> C["silver.contract"]
    CM --> C
    C --> RC["ref.customer_contract"]
```

A shipment file to `ref.lane_price_history`:

```mermaid
flowchart LR
    SF["shipments_2026-03.csv"] --> RS["bronze.raw_shipment_history"]
    RS --> CMD["silver.customer_match_decision"] --> CM["silver.customer_match"]
    RS --> S["silver.shipment"]
    CM --> S
    CM --> C["silver.contract"]
    S --> SE["silver.shipment_extra"]
    S --> SP["silver.shipment_priced"]
    SE --> SP
    C --> SP
    T["silver.tariff / tariff_line<br/>part_load_rate, ftl_rate"] --> SP
    SP --> D["ref.lane_price_history_detail"]
    D --> H["ref.lane_price_history"]
```

The full graph: `.\scripts\dbt.ps1 docs generate`, then `.\scripts\dbt.ps1 docs serve`
and open the lineage view (button bottom right) in the browser.

## Re-delivered and new files

- A corrected file with the same name pattern (e.g. `shipments_2025-05.csv`) is loaded as
  the next version of its logical file; silver uses it, the old version stays in bronze.
- The same file again (any name): skipped as `SKIPPED_DUPLICATE`.
- A file matching no pattern: `UNKNOWN_FILE`; add it to `config/sources.yaml` if it is a
  new source.
- An unreadable file: `FAILED` with the reason in `ops.load_log.message`; fix the file
  and run the load again.

## Real data instead of synthetic data

Put the files into the same folders (or adjust `config/sources.yaml`), set the dbt var
`history_as_of` to the current day (decision 63); the reconcile step is skipped when
`data/ground_truth` does not exist.
