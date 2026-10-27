# data_generator

Generates the synthetic source files of the company (customers, contracts, price lists,
rates, shipment history, invoices) with planted issues, and the ground truth.

- `config.yaml`: reference date, seed, counts, mixes, noise, planted issues
- `cli.py`: `python -m data_generator.cli generate | verify | update-manifest`
- `world.py`: builds everything in memory; one module per source (`customers.py`,
  `contracts.py`, `tariffs.py`, `rates.py`, `surcharges.py`, `diesel.py`, `toll.py`,
  `costs.py`, `shipments.py`, `invoices.py`), `ground_truth.py`
- `pricing_reference.py`: independent reference pricer
- `expected_manifest.json`: SHA-256, size and rows of every generated file

Details: `docs/synthetic_data.md`. Phase 5
