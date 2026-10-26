# How to change a business rule

Rule values are never overwritten once they are in use: quotes store their price date
and must stay recalculable with the values valid on that date. A change is made by
ending the current version and adding a new one.

## The process

1. **Edit the YAML** (`config/business_rules.yaml`, `company.yaml` or `quote_terms.yaml`)
   - set `valid_to` of the current version to the first day of the new value
     (today or later),
   - add a new version with that day as `valid_from` and `valid_to: null`,
   - set `status` (`ASSUMPTION` or `CONFIRMED`) and a `source_note` saying where the
     value comes from or who confirmed it.
2. **Dry run**: `python scripts\load_business_rules.py --dry-run`
3. **Review the difference**: expect exactly one `CLOSED` and one `NEW` line per changed
   value. Lines marked `!!` mean a version in use would change: fix the YAML instead.
4. **Back up and load**: `.\scripts\backup_db.ps1`, then
   `python scripts\load_business_rules.py`
5. **Run the tests**: `pytest` (and `.\scripts\dbt.ps1 test` if a seed changed).
   Update tests or documents that state the old value.
6. **Update** `docs/business_rules.md` (and `docs/open_questions.md` if the status
   changed).
7. **Commit** the YAML and document changes with a message such as
   "Raise CBM_TO_KG to 300 kg/m3 from 2026-11-01".

Reference lists (dbt seeds): edit the CSV in VS Code (UTF-8, comma), then
`.\scripts\dbt.ps1 seed` and `.\scripts\dbt.ps1 test`.

## Worked example: CBM_TO_KG from 250 to 300 kg/m3 from next month

Today is 2026-10-26, the new value applies from **2026-11-01**.

**Before** (`config/business_rules.yaml`):
```yaml
  CBM_TO_KG:
    unit: kg/m3
    description: Volume weight - each cubic metre counts as this many kg
    versions:
      - valid_from: 2026-01-01
        valid_to: null
        value: 250
        status: ASSUMPTION
        source_note: Common groupage factor; to be confirmed by pricing
```

**After:**
```yaml
  CBM_TO_KG:
    unit: kg/m3
    description: Volume weight - each cubic metre counts as this many kg
    versions:
      - valid_from: 2026-01-01
        valid_to: 2026-11-01          # first day the old value no longer applies
        value: 250
        status: ASSUMPTION
        source_note: Common groupage factor; to be confirmed by pricing
      - valid_from: 2026-11-01        # same day: no gap, no overlap
        valid_to: null
        value: 300
        status: CONFIRMED
        source_note: Confirmed by pricing (meeting 2026-10-26)
```

**Dry run** (`python scripts\load_business_rules.py --dry-run`), relevant lines:
```
ref.conversion_rule        new 1  changed 0  closed 1  removed 0  unchanged 6
     CLOSED   CBM_TO_KG 2026-01-01: valid_to: open -> 2026-11-01
     NEW      CBM_TO_KG 2026-11-01: value=300, unit=kg/m3, valid_to=open, value_status=CONFIRMED
Total: 1 new, 0 changed, 1 closed, 0 removed, 49 unchanged
Dry run: nothing was written.
```

**Effect:** quotes with a price date up to 2026-10-31 use 250 kg/m3, from 2026-11-01
they use 300. The example shipment (5.76 m3) has a volume weight of 1,440 kg before
and 1,728 kg after; its chargeable weight stays 2,400 kg because the loading-metre
weight is higher.

## What the loader refuses, and why

| Attempt | Message | Do instead |
|---|---|---|
| Change `value: 250` to `300` in the version from 2026-01-01 | `value changed on a version in use` | end it and add a new version |
| New version starting yesterday | `a new version starting in the past ...` | start it today or later |
| Delete a version that started | `a version already in use would be deleted` | end it with `valid_to` |
| `valid_to` in the past | `the end date would move into the past` | today or later |
| Two versions overlap or leave a gap | validation error naming the dates | `valid_to` = next `valid_from` |

Only for a real correction (a value that was wrong from the start and should not have
been used): `--allow-history-change`, after agreement with pricing, with a note in the
commit message. Already created quotes keep their stored amounts either way.
