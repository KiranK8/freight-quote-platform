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
| PART_LOAD history bands | 0-8, 8-10, 10-11 ldm | First band from 0 (planned 6-8) so heavy short part loads have a band - agreed? |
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
| Company data | placeholder "Muster Logistik GmbH", empty phone, bank, website | Real company data before going live. |

## Technical decisions for later

| Item | Current state | Question |
|---|---|---|
| dbt generation | dbt Core 1.12.6 (v1 line); dbt announces a separate "v2" | Evaluate v2 (features, licence, migration effort) before phase 6 or 12. |
