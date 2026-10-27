# Phase 7 cross-check: pricing engine vs reference pricer

Written by `scripts/crosscheck_pricing.py`. Every clean historical shipment
(`silver.shipment_priced` dq OK) priced by the engine (reference data from the
database) and by the independent reference pricer of the synthetic data, both without
the generator's price noise; waiting time left out (never quoted).

Shipments compared: **7825** (skipped: dq not OK 175)

| Line | Compared | Equal to the cent | Equal % | Explained differences | Unexplained |
|---|---|---|---|---|---|
| base_net | 7825 | 7729 | 98.77 | 96 | 0 |
| discount | 7825 | 7825 | 100.00 | 0 | 0 |
| net_base | 7825 | 7728 | 98.76 | 97 | 0 |
| diesel | 7825 | 7728 | 98.76 | 97 | 0 |
| toll | 7825 | 7648 | 97.74 | 177 | 0 |
| extras | 7825 | 7820 | 99.94 | 5 | 0 |
| insurance | 7825 | 7825 | 100.00 | 0 | 0 |
| net_total | 7825 | 7648 | 97.74 | 177 | 0 |
| cost_freight | 7825 | 7825 | 100.00 | 0 | 0 |
| cost_diesel | 7825 | 7825 | 100.00 | 0 | 0 |
| cost_toll | 7825 | 7825 | 100.00 | 0 | 0 |
| cost_extras | 7825 | 7825 | 100.00 | 0 | 0 |
| cost_total | 7825 | 7825 | 100.00 | 0 | 0 |

## Explained differences (rules changed on purpose in phase 7)

| Reason | Shipments | Rule |
|---|---|---|
| MIN_AFTER_DISCOUNT | 1 | minimum charge after the discount (decision 72); the reference applies it to the base before the discount (decision 47) |
| FTL_TOLL_TABLE | 80 | full truck without contract: road km x toll share x toll rate (decision 73); the reference uses the catalogue 9.5 % |
| LIST_WITHOUT_CONTRACT | 96 | the customer's own or group price list applies also before its contract starts (decision 74); the reference uses the standard list without contract |

Of the FTL_TOLL_TABLE shipments, 70 lie before 2026: no toll table is valid on
their date, so the engine leaves the toll out and sends the quote to review
(REFERENCE_DATA_MISSING); the others differ by the toll amount only.

## Unexplained differences

None: every other line is identical to the cent.
