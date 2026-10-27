# Data quality

Every row in silver carries `dq_status` and `dq_reasons` (a list of reason codes).
Nothing is dropped: a problem is visible next to the data it concerns (decision 59).

| dq_status | Meaning | Reaches ref? | Review queue? |
|---|---|---|---|
| `OK` | No problem found | yes | no |
| `WARN` | A problem was found and corrected with a certain rule (e.g. `7389` -> `07389`), or the value is valid but unusual | yes | only when listed below as reviewed |
| `ERROR` | The row cannot be trusted (unreadable, unknown, implausible) | **no** | yes |

The price history uses `OK` shipments only (decision 63). Every reason below names the
model that sets it.

## Reasons

### Customers (`silver.customer_source`)
| Reason | Status | Meaning / rule |
|---|---|---|
| `PLZ_LEADING_ZERO_ADDED` | WARN | 4-digit postcode: a leading zero was lost (Excel), restored |
| `PLZ_COUNTRY_PREFIX_REMOVED` | WARN | "D-40476" -> "40476" |
| `NAME_SPACES_TRIMMED` | WARN | spaces around the name removed |
| `DUPLICATE_ROW` | WARN | same customer number twice in one file; the first row is used |
| `CUSTOMER_NO_MISSING` | ERROR | no customer number |
| `PLZ_UNKNOWN` | ERROR | postcode not in `ref.postal_code` |
| `CUSTOMER_GROUP_UNKNOWN`, `STATUS_UNKNOWN` | ERROR | code not in the seed `code_alias` |

### Customer names (`silver.customer_match`, decision 61)
Matching order: manual seed -> customer number -> normalised name -> **TYPO** (one edit
away from exactly one customer, two for names longer than 20 characters, every other
customer at least 2 edits further away; confidence 0.90, `OK`) -> fuzzy similarity.

| Reason | Status | Meaning |
|---|---|---|
| `CUSTOMER_REVIEW` | ERROR, reviewed | best candidate 0.60-0.85 similar: a person decides |
| `CUSTOMER_AMBIGUOUS` | ERROR, reviewed | two customers within 0.05 of each other, or one normalised name for two customers |
| `CUSTOMER_UNMATCHED` | ERROR, reviewed | no candidate at least 0.60 similar |

Shipments whose customer name is in review carry the same reason and stay `ERROR` until
the name is decided.

### Contracts (`silver.contract`, decision 62)
| Reason | Status | Meaning |
|---|---|---|
| `CUSTOMER_NO_MISMATCH` | WARN, reviewed | the customer number in the contract does not fit the name; the name decides |
| `VALIDITY_YEAR_ONLY` + `LOW_CONFIDENCE_VALIDITY_YEAR_ONLY` | WARN, reviewed | "für das Jahr 2026" -> 2026-01-01 to 2027-01-01 |
| `DISCOUNT_FROM_TABLE` + `LOW_CONFIDENCE_DISCOUNT_TABLE` | WARN, reviewed | the discount is only in a table |
| `LOW_CONFIDENCE_<pattern>` | WARN, reviewed | any term extracted with confidence below 0.90 |
| `PRICE_BASIS_YEAR_DIFFERS` | WARN | "Haustarif 2025" in a 2026 contract |
| `CONTRACT_ID_MISSING`, `CUSTOMER_UNKNOWN`, `VALIDITY_MISSING`, `VALIDITY_END_BEFORE_START`, `PRICE_BASIS_MISSING`, `DISCOUNT_INVALID`, `DIESEL_TERM_MISSING`, `TOLL_TERM_MISSING`, `PAYMENT_TERMS_MISSING`, `TERM_CONFLICT` | ERROR, reviewed | a term is missing, invalid or found twice with different values |

### Price lists (`silver.tariff`, `silver.tariff_line`, decision 65)
| Reason | Status | Meaning |
|---|---|---|
| `VALIDITY_OVERLAP_ADJUSTED` | WARN, reviewed | a later version started before the earlier one ended; moved to that end |
| `VALIDITY_OPEN_END`, `MINIMUM_CHARGE_MISSING` | WARN | no end date / no minimum found |
| `BRACKET_GAP_CLOSED` | WARN | "1501-1999" followed by "2001-2500": the lower bracket now ends at 2000 |
| `PRICE_ON_REQUEST` | WARN | "auf Anfrage": no price (`on_request`, phase 7 sends such quotes to review) |
| `PRICE_LIST_UNKNOWN`, `VALIDITY_MISSING`, `VALIDITY_END_BEFORE_START` | ERROR, reviewed | price list cannot be identified or dated |
| `ZONE_UNREADABLE`, `BRACKET_UNREADABLE`, `PRICE_UNREADABLE`, `PRICE_NEGATIVE`, `BRACKET_OVERLAP`, `PRICE_LIST_ERROR` | ERROR, reviewed | a price cannot be used |

### Rates, surcharges, diesel, toll, costs
| Model | Reasons (all ERROR unless noted) |
|---|---|
| `ftl_rate`, `part_load_rate` | `VALIDITY_MISSING`, `KM_BAND_UNREADABLE`, `PRICE_UNREADABLE`; `MINIMUM_PRICE_MISSING` (WARN) |
| `surcharge` | `CHARGE_NAME_UNKNOWN`, `CALC_METHOD_UNKNOWN`, `VALUE_UNREADABLE`, `VALIDITY_MISSING`, `PERCENT_OUT_OF_RANGE` |
| `diesel_index` | `PERIOD_UNREADABLE`, `PRICE_UNREADABLE`, `PRICE_IMPLAUSIBLE` (outside 0.5-5 EUR/l), `MONTH_DUPLICATE`; `UNIT_NOT_EUR_PER_L` (WARN) |
| `diesel_floater_band` | `VALUE_UNREADABLE`, `BAND_END_BEFORE_START`, `PERCENT_OUT_OF_RANGE`, `BAND_OVERLAP`; `BAND_GAP` (WARN) |
| `toll_rate` | `VALIDITY_MISSING`, `CO2_CLASS_UNREADABLE`, `RATE_UNREADABLE`; `VALIDITY_END_FROM_TITLE_MISSING` (WARN) |
| `subcontractor` | `AREAS_UNREADABLE` |
| `cost_rate` | `VALIDITY_MISSING`, `COST_UNREADABLE`, `UNIT_UNKNOWN`, `BRACKET_UNREADABLE`, `KM_BAND_UNREADABLE` |
| `cost_extra` | `CHARGE_NAME_UNKNOWN`, `VALUE_UNREADABLE`, `VERSION_YEAR_UNKNOWN` |

### Shipments (`silver.shipment`, `silver.shipment_extra`, `silver.shipment_priced`)
| Reason | Status | Meaning / rule |
|---|---|---|
| `DUPLICATE_SHIPMENT` | WARN | shipment number already in an earlier file: kept, not counted |
| `DATE_EXCEL_SERIAL_CONVERTED` | WARN | "46083" (Excel day number) -> 2026-03-02 |
| `FROM_` / `TO_PLZ_LEADING_ZERO_ADDED`, `..._COUNTRY_PREFIX_REMOVED` | WARN | postcode repaired |
| `LDM_RECALCULATED` | WARN | missing loading metres = pallets x floor space / 2.4 (halved if the chargeable weight shows stacked goods) |
| `PACKAGING_UNKNOWN`, `SERVICE_LEVEL_UNKNOWN` | WARN | code not in the seeds |
| `SHIP_DATE_UNREADABLE` | ERROR, reviewed | |
| `FROM_PLZ_UNKNOWN`, `TO_PLZ_UNKNOWN` | ERROR, reviewed | postcode does not exist |
| `CUSTOMER_REVIEW` / `_AMBIGUOUS` / `_UNMATCHED` | ERROR | reviewed once per name (see Customer names) |
| `SERVICE_UNKNOWN` | ERROR, reviewed | |
| `WEIGHT_ZERO` | ERROR, reviewed | weight 0 |
| `WEIGHT_IMPLAUSIBLE` | ERROR, reviewed | weight above the chargeable weight, above a truck (24 t), over 1,000 kg per pallet or a carton heavier than 1,000 kg/m3 (typing error x10) |
| `WEIGHT_UNREADABLE`, `AMOUNT_UNREADABLE` | ERROR, reviewed | |
| extra item `NEGATIVE_AMOUNT_SIGN_CORRECTED` / shipment `EXTRA_SIGN_CORRECTED` | WARN | "Avis -15,00" -> 15.00 |
| extra item `CHARGE_UNKNOWN` (reviewed) / shipment `EXTRA_CHARGE_UNKNOWN` | ERROR / WARN | label not in `charge_alias` (e.g. "Messezuschlag") |
| `EXTRA_UNREADABLE` | ERROR / WARN | extras text cannot be split |
| `PRICE_DEVIATION` | WARN | base freight more than 8 % from the price list valid on the date (decision 68): halved, doubled, wrong zone |
| `ZONE_MISMATCH` | WARN | zone in the file differs from the zone recalculated from the postcodes |
| `LIST_PRICE_MISSING` | WARN | no price list price found for the shipment |

### Invoices (`silver.invoice_line`, `silver.invoice_check`)
| Reason | Status | Meaning |
|---|---|---|
| `INVOICE_FORGOTTEN_DISCOUNT` | WARN, reviewed | invoice - agreed = the shipment's discount |
| `INVOICE_DOUBLE_SURCHARGE` | WARN, reviewed | invoice - agreed = one extra, the diesel or the toll |
| `INVOICE_MANUAL_REDUCTION` | WARN, reviewed | invoice = agreed - 10 % |
| `INVOICE_UNEXPLAINED` | WARN, reviewed | any other difference |
| `VAT_NOT_19_PERCENT`, `SHIPMENT_INVOICED_TWICE`, `CUSTOMER_DIFFERS_FROM_SHIPMENT` | WARN | |
| `INVOICE_DATE_UNREADABLE`, `AMOUNT_UNREADABLE`, `GROSS_NOT_NET_PLUS_VAT`, `CUSTOMER_UNKNOWN`, `SHIPMENT_UNKNOWN` | ERROR | |

### Price history (`ref.lane_price_history_detail.exclude_reason`)
`DQ_NOT_OK` (shipment not `OK`), `PER_SHIPMENT_PRICE` (groupage up to 100 kg),
`NO_BAND`, `OUTLIER_MAD` (decision 71: in groups with at least 10 usable shipments, more
than 3 x MAD **and** more than 15 % from the group median).

## Other checks

- **Load:** `FAILED` (unreadable, header not as in the catalogue, file locked),
  `UNKNOWN_FILE`, `SKIPPED_DUPLICATE` in `ops.load_log`.
- **Extraction:** `FAILED` in `ops.extraction_log`; confidence per extracted value.
- **dbt tests** (`dbt build`): macro tests (`tests/macros/`), unit tests (customer matching,
  diesel parsing), not-null, unique, accepted values, relationships, and the ref rules in
  `tests/ref/` (brackets contiguous, percentages 0-100, exactly one price list per day,
  validity order, no overlapping versions, history consistent, contract price list exists).
- **Reconciliation** (synthetic data): `docs/reports/phase-06-reconciliation.md`.

## Working the review queue

Open items (DBeaver, connection `freight` as admin):
```sql
SELECT entity, reason_code, count(*)
FROM ops.review_queue
WHERE resolved_at IS NULL
GROUP BY 1, 2 ORDER BY 1, 2;

SELECT item_id, entity, entity_id, reason_code, detail, created_at, last_seen_at
FROM ops.review_queue
WHERE resolved_at IS NULL AND entity = 'CUSTOMER'
ORDER BY created_at;
```

Look at the row behind an item (`detail` names the file and row):
```sql
SELECT * FROM silver.shipment WHERE shipment_no = 'SN250502133';
SELECT * FROM silver.customer_match WHERE needs_review;
SELECT contract_id, dq_reasons, evidence FROM silver.contract WHERE needs_review;
```

### Decide a customer name (CUSTOMER_REVIEW, CUSTOMER_AMBIGUOUS, CUSTOMER_UNMATCHED)
Typing errors (one swapped, missing, extra or wrong letter) are matched automatically by
the TYPO rule; only names no rule decides come here.
1. `detail` shows the best candidate and the second one with their similarity.
2. Add one line to `dbt_project/seeds/customer_alias_manual.csv`, e.g. for an abbreviation
   no rule can resolve:
   `Schilfrand Verp.techn.,1004,<your name>,2026-11-02,"abbreviation used by dispatch"`
3. Run `python scripts\run_pipeline.py --from-step dbt`. The name is matched (method
   `MANUAL`), its shipments become `OK`, and the sync resolves the review item
   automatically ("No longer found by the data pipeline ...").
4. Commit the seed change.

### Close an item by hand (a decision that needs no data change)
```sql
UPDATE ops.review_queue
SET resolved_at = now(), resolution = 'Checked with the customer: invoice is correct', assigned_to = 'kiran'
WHERE item_id = 123;
```
A resolved item is never reopened by the sync (decision 59).

### Fix a source file
Correct the file (e.g. the weight in `shipments_2025-05.csv`) and run the pipeline: the
file is loaded as the next version, silver uses it, the problem disappears and its review
item is resolved automatically.
