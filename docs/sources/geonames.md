# Source: GeoNames postal codes (Germany)

## What
All German postcodes with place names, administrative areas and coordinates.
Used for: postcode validation, postcode centroids, PLZ2/PLZ3 area centroids, distances
and the tariff zone map.

## Where from
- Download: https://download.geonames.org/export/zip/DE.zip
- Stored as: `data/raw/geonames/<YYYY-MM-DD>/DE.zip` (not in Git)
- The zip contains `DE.txt` (data) and `readme.txt` (format and licence)
- Loaded by: `python -m ingestion.loaders.geonames` into `bronze.raw_postal_code`

## Licence
Creative Commons Attribution 4.0 (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/.
The data may be used, changed and used commercially, provided the source is credited.
The readme in the zip states: "you can use the dump as long as you give credit to
geonames (a link on your website to www.geonames.org is ok)".

**Attribution text** (README, documentation, and later the website footer and quote
documents that show place names):

> Postcode data © GeoNames (https://www.geonames.org), licensed under CC BY 4.0
> (https://creativecommons.org/licenses/by/4.0/). Changes: one centroid per postcode
> and per postcode area, zones and distances derived.

## Format of DE.txt
UTF-8, tab separated, no header row, 12 columns:

| # | Column | Example (20457) | Meaning |
|---|---|---|---|
| 1 | country_code | DE | ISO country code |
| 2 | postal_code | 20457 | Postcode |
| 3 | place_name | Hamburg Neustadt | Place or district |
| 4 | admin_name1 | Hamburg | State (Bundesland) |
| 5 | admin_code1 | HH | State code |
| 6 | admin_name2 | (empty) | Administrative district (Regierungsbezirk), partly English names |
| 7 | admin_code2 | 00 | District code |
| 8 | admin_name3 | Hamburg, Freie und Hansestadt | County or independent city (Kreis) |
| 9 | admin_code3 | 02000 | County code |
| 10 | latitude | 53.5497 | Latitude, WGS84 |
| 11 | longitude | 9.9794 | Longitude, WGS84 |
| 12 | accuracy | 4 | Accuracy of the coordinates (1 = estimated, 4 = place, 6 = centroid of addresses; empty = unknown) |

## Size (download of 2026-10-26)
23,300 rows, 10,815 distinct postcodes; 2,393 postcodes have more than one row
(several villages or districts share a postcode, up to 55 rows).

## Known problems
- **Several rows per postcode**: one row per place or district; we average them to one
  centroid (`ref.postal_code`).
- **Coordinates are place centres**, not delivery addresses; fine for zones, a few km
  off for single addresses.
- **Missing postcodes**: very new postcodes and PO-box / large-customer postcodes may be
  missing; the geo module falls back to the PLZ3 or PLZ2 area centroid and flags it.
- **Empty accuracy** on about a third of the rows.
- **Mixed languages**: `admin_name2` partly in English ("Upper Bavaria").
- **Place names with district**: "Hamburg Neustadt"; the main city is derived (see
  `docs/geography.md`).

## Refresh
Quarterly: download into a new date folder, load (the loader skips an unchanged file),
`.\scripts\dbt.ps1 build`, check the differences, and regenerate the zone map only if the
business agrees (see `docs/runbook.md`).

## How it is read (phase 6)
Since phase 6 GeoNames is loaded by the general load framework like every other source:
catalogue entry `geonames` (folder `data/raw/geonames`, recursive, `DE.zip`, reader
`geonames_zip`, locale iso), logical key `geonames:DE` (the phase 4 load became version
1). `python -m ingestion.loaders.geonames` still works and calls the framework. The
results did not change: same `bronze.raw_postal_code` rows, same `silver.postal_code_place`
(latest load), same `ref.postal_code`.
