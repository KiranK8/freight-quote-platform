# Phase 4 study notes: geography

## The big picture
Phase 4 teaches the platform where German postcodes are, how far apart they are and
which tariff zone a shipment belongs to. The flow is:

```
GeoNames DE.zip -> bronze.raw_postal_code (unchanged) -> silver.postal_code_place (typed)
               -> ref.postal_code (one row per postcode) -> zone map, distances, geo module
```

Example used throughout: **20457 Hamburg -> 80331 München**.

## Concepts in simple words
| Concept | Meaning |
|---|---|
| Distance and price | Truck cost grows with distance (diesel, toll per km, driver time), so prices depend on it. |
| Zone | A distance band (zone 1 = up to 100 km, ..., zone 8 = over 800 km). Price lists give one price per zone and weight band instead of one per postcode pair. |
| GeoNames | Free worldwide geography database; `DE.zip` lists every German postcode with places and coordinates. |
| CC BY 4.0 | Licence: free use, also commercial, but the source must be named (attribution). |
| Latitude / longitude | Position on Earth in degrees: latitude north-south (Hamburg 53.55), longitude east-west (Hamburg 10.0). |
| Haversine | Formula for the straight-line distance over the curved Earth between two points. |
| Detour factor | Roads are not straight: road km is about straight km x 1.25 (assumption). |
| Centroid | The middle point of an area: the average of its points. One postcode = average of its GeoNames rows. |
| PLZ2 / PLZ3 | First 2 / 3 digits of a postcode; regions (20457 -> PLZ2 20, PLZ3 204). |
| Depot / catchment | Our depot is in Hamburg (22113); its catchment are the PLZ2 areas 20-25 it serves directly. |
| Zone map | Fixed table "PLZ2 area -> zone", calculated once from the depot; part of the price list. |
| Relation rule | One end in the catchment: zone of the other end's area from the zone map. Both ends: zone 1. Neither: zone from the shipment's own road km. |
| Fallback | A real but unlisted postcode is placed at its PLZ3 (or PLZ2) area centroid and flagged. |

## How phase 7 uses this
`lookup_plz()` checks and locates both postcodes and flags islands, `distance_km()` gives
the road km, `zone_for()` gives the tariff zone. Quotes based on fallback locations can
be sent to manual review.

## Step 1: prerequisites
**What and why:** confirm phase 3 is merged and everything works before building on it.

| Command | Checks |
|---|---|
| `git branch --show-current`, `git log --oneline -4` | branch and commits |
| `docker compose ps` | database container healthy |
| `python scripts\migrate.py --status` | migrations V001-V010 applied |
| `python scripts\load_business_rules.py --dry-run` | rules in the database match the YAML |
| `.\scripts\dbt.ps1 debug` / `test` | dbt connection and seed tests |
| `pytest -q`, `ruff check .` | all tests and lint |

**Result:** all green (85 pytest, 38 dbt tests, 38 current rule values).

## Step 2: new rules through the official process
**What and why:** distance and zones need three new business values; like every rule
they live in `config/business_rules.yaml`, not in code. They are new codes (first
load), so a start date in the past (2026-01-01) is allowed.

| New value | Value | Meaning |
|---|---|---|
| `DETOUR_FACTOR` | 1.25 | road km = straight km x 1.25 |
| `MIN_DISTANCE_KM` | 5 | smallest distance charged (same or neighbouring postcodes) |
| `zone_bands.STANDARD` | zones 1-8 | 0-100, 100-200, ..., 650-800, 800-open km |

**Zone band edges:** a band means "over `km_from`, up to and including `km_to`".
Distances are whole km, so 100 km = zone 1 and 101 km = zone 2 (same rule as the weight
bands of phase 3).

**Process followed** (docs/how_to_change_a_rule.md): edit YAML -> validate -> migration
V011 (new table `ref.zone_band`, column `straight_km` in the distance cache, INSERT
right for the API, view extended) tested on a throwaway database -> dry run (10 new,
0 changed) -> backup -> load (logged SUCCESS) -> tests (89 passed).

**Why the cache stores straight km:** road km depends on the detour factor valid on the
price date. Straight km depends only on the coordinates, so it can be cached safely and
the road km recalculated with the right factor.

**Verify:** `SELECT rule_code, value FROM ref.v_rules_current WHERE rule_table = 'zone_band';`

**What could go wrong:** a gap or overlap between zones, zone numbers out of order or a
closed last zone are rejected by the validator with a clear message.

## Step 3: download and land the raw file
**What and why:** fetch the official GeoNames file and store it unchanged in
`bronze.raw_postal_code`, so we can always go back to exactly what the source said.

| Term | Meaning |
|---|---|
| Ingestion / loader | A program that brings outside data into the database. |
| File hash (SHA-256) | Fingerprint of the file; the same file always gives the same hash, so a second load is recognised and skipped. |
| COPY | PostgreSQL's fast bulk insert for many rows at once. |
| Tab separated | Columns separated by a tab character instead of commas. |

| Command | What it does |
|---|---|
| `curl -L --fail -o data\raw\geonames\<date>\DE.zip https://download.geonames.org/export/zip/DE.zip` | download (or save it with the browser to the same place) |
| `python -m ingestion.loaders.geonames` | load the newest download as `ingest_writer` |

**Result:** 23,300 rows, 10,815 postcodes, 12 columns. One postcode can have several
rows because several villages or city districts share it (25938 = 12 villages on Föhr,
20457 = 6 Hamburg districts). Second run: `SKIPPED_DUPLICATE`.

**Licence:** CC BY 4.0, attribution required: "Postcode data © GeoNames
(https://www.geonames.org), licensed under CC BY 4.0" (README, docs/sources/geonames.md).

**Verify:** `SELECT status, rows_loaded FROM ops.load_log WHERE source_type = 'POSTAL_CODE';`

**What could go wrong:** download blocked by a proxy or firewall (download in the browser
and save to `data\raw\geonames\<date>\DE.zip`); a changed file format (the loader stops
if a row does not have 12 columns); loading the same file twice (skipped on purpose).

## Step 4: seeds (islands, depot, catchment)
**What and why:** three small lists decided by people: island postcodes (a ferry costs
extra), the depot and the areas it serves directly. As dbt seeds they get tests.

| Seed | Rows | Content |
|---|---|---|
| `island_postcode` | 40 | island, sea (NORTH/BALTIC), connection (FERRY/BRIDGE/DAM), `surcharge_applies` (true only for FERRY; Sylt rail car shuttle counts as ferry), status ASSUMPTION, note |
| `depot` | 1 | HAM, Depot Hamburg, 22113 (no coordinates: they come from `ref.postal_code`) |
| `depot_catchment` | 6 | HAM serves PLZ2 20, 21, 22, 23, 24, 25 |

**Verification of the island list against GeoNames:** all 39 listed postcodes exist and
their places lie on the named island. Added: **18569** (Gingst, Schaprode, Ummanz: Rügen).
Not added: **17440** (mixed: Krummin and Zemitz on Usedom, Lassan and Kröslin on the
mainland). Rügen recorded as BRIDGE (Rügendamm and Rügenbrücke), Sylt as FERRY.

**Postcodes stay text:** `column_types: text` keeps `01067` from becoming the number 1067.

**Verify:** `SELECT island, count(*) FROM ref.island_postcode GROUP BY island;`

**What could go wrong:** a seed test refers to a model that does not exist yet (dbt checks
the whole project first); a postcode typed without the leading zero.

## Step 5: dbt models
**What and why:** turn the raw text into clean tables.

| Model | Rows | Content |
|---|---|---|
| `silver.postal_code_place` | 23,300 | one typed row per GeoNames row (latest load only); empty text -> NULL |
| `ref.postal_code` | 10,815 | one row per postcode: main city, all places, state, centroid (average lat/lon), PLZ2, PLZ3, island flags, accuracy |
| `ref.plz_area_centroid` | 772 | centroid of each PLZ3 (676) and PLZ2 (96) area from postcodes with located places, with its main city |
| `ref.depot_coverage` | 6 | PLZ2 area -> depot |

| Term | Meaning |
|---|---|
| dbt model | a `SELECT` in a `.sql` file that dbt turns into a table |
| `ref('x')` / `source('bronze', 'x')` | refer to another model or seed / to a table filled outside dbt; this gives dbt the build order and the lineage |
| `dbt build` | load seeds, build models and run their tests in the right order |
| warning test | `severity: warn` reports a problem without stopping the build |

**Main city rule:** the place name that starts the most other names (a city with its
districts: "Hamburg" for 20457 and 22113); otherwise the place listed first (25938 ->
Nieblum). All names stay in `all_places`.

**Findings:**
- **87491 Jungholz** has no German state: an Austrian village with a German postcode.
  The state check is a warning, the question is in `docs/open_questions.md`.
- **22113** is listed by GeoNames under Schleswig-Holstein (the postcode crosses the
  border between Hamburg and Oststeinbek); kept as in the source.
- PLZ2 areas that do not exist in Germany (computed): **00, 05, 43, 62**
  (`.\scripts\dbt.ps1 show --select missing_plz2_areas`).

**Verify:** `.\scripts\dbt.ps1 build` -> PASS 99, WARN 2 (Jungholz), ERROR 0.

**What could go wrong:** a failing test stops everything built on top of it (dbt skips
those nodes); fix the data or the rule, then build again.

## Step 6: zone map
**What and why:** the zone map ("PLZ2 area -> zone, counted from the Hamburg depot") is a
fixed appendix of the price list. A script calculates it once and stores it as the seed
`dbt_project/seeds/tariff_zone_map.csv`; it does not move by itself when data or factors
change.

**Calculation per area:** straight km = haversine(depot 22113, area centroid); road km =
straight km x 1.25, rounded half-up, at least 5; zone = the band that contains the road
km. One row per PLZ2 (96 rows) so the km of every area stays visible.

| Command | What it does |
|---|---|
| `python scripts\generate_zone_map.py --check` | print the map, write nothing |
| `python scripts\generate_zone_map.py` | write the CSV (review with `git diff` before loading) |
| `.\scripts\dbt.ps1 seed --select tariff_zone_map` | load it |

**Pure functions:** `haversine_km`, `road_km`, `zone_for_km` in `pricing_engine/geo.py`
only calculate (no database), so the script and the geo module share one formula.

**Finding: company names.** GeoNames also lists large customer postcodes under the
organisation's name. Those places never have a coordinate accuracy, so names and area
centroids are taken from located places; the committed CSV contains real place names only.
An empty accuracy alone does not prove a special postcode (24159 Kiel, 02748 Bernstadt are
ordinary), so no postcode is excluded.

**Tests:** zones 1-8 only; every existing PLZ2 has exactly one zone; no overlapping ranges;
a warning test recalculates every zone in SQL and lists differences (proved by changing
area 80 to zone 8 in a rolled-back transaction).

**Example:** area 80 (München) = 756 km from the depot = zone 7. Band edges: areas 52
(Aachen) and 97 (Würzburg) = exactly 500 km = zone 5 (the upper value belongs to the band).

**What could go wrong:** regenerating the map after a factor change moves areas between
zones: that changes prices, so it needs business approval first.

## Step 7: the geo module
**What and why:** `pricing_engine/geo.py` gives the pricing engine and the API three
questions to ask: where is a postcode, how far apart are two postcodes, which zone is a
shipment in.

| Function | Answer |
|---|---|
| `normalize_plz(text, strict=True)` | clean postcode; accepts "20457", " 20457 ", "D-20457", "DE-20457"; non-strict adds a lost leading zero ("1067" -> "01067") and says so; rejects everything else |
| `lookup_plz(repo, plz)` | city, state, coordinates, PLZ2, island flags, accuracy EXACT / PLZ3_CENTROID / PLZ2_CENTROID; `UnknownPostcode` with suggestions if even the PLZ2 area does not exist |
| `distance_km(repo, a, b, on_date)` | road km; straight km from the cache or calculated and stored (fallback-based distances are not stored); concurrent inserts are ignored |
| `zone_for(repo, a, b, tariff, on_date)` | zone, method MAP_FROM_DEPOT / BOTH_IN_CATCHMENT / DISTANCE_BAND, km, deciding area |

| Term | Meaning |
|---|---|
| dataclass | a small named bundle of values, e.g. `PostalInfo(plz, city, lat, ...)` |
| repository | the one place that talks to the database; unit tests pass a fake one |
| `ON CONFLICT DO NOTHING` | if the row already exists, skip the insert instead of failing |

**Example (as api_user):** 20457 -> 80331: straight 611.250 km x 1.25 = 764.06 -> **764 km**;
second call from the cache; **zone 7, MAP_FROM_DEPOT, decided by area 80**.

**What could go wrong:** a postcode typed with 4 digits in strict mode is rejected (the
message names the probable postcode); a postcode whose PLZ2 area does not exist raises
`UnknownPostcode` with the nearest real postcodes.

## Step 8: tests
**What and why:** unit tests check the formulas and the relation rule without a database
(a fake repository holds a few postcodes in memory); database tests check the real data as
`api_user` in a rolled-back transaction; a report compares our km with real road km.

| File | Tests |
|---|---|
| `tests/unit/test_geo.py` (34) | haversine (1 degree on the equator = 111.195 km), road km rounding and minimum, postcode cleaning, band edges read from the YAML (100 -> 1, 101 -> 2, 650 -> 6, 651 -> 7, 800 -> 7, 801 -> 8), relation rule with the fake repository |
| `tests/integration/test_geo_db.py` (10) | 20457 -> 80331 = 740-790 km, zone 7 MAP_FROM_DEPOT (also reversed); Köln -> München DISTANCE_BAND; Hamburg -> Hamburg zone 1; Sylt surcharge, Fehmarn none; fallback with accuracy flag; "05123" rejected with suggestions; "2045A" rejected; second distance from the cache; api_user may insert into the cache |
| `scripts/geo_plausibility_report.py` | report, not a test |

**Two problems found and fixed:** the cache test tried to delete a row as `api_user`, who
may only read and insert (the permission works, the test was wrong); two test files had
the same name (`test_geo.py`), which pytest cannot tell apart without package files, so
the database one became `test_geo_db.py`.

**Plausibility (detour factor 1.25):** Hamburg-München 765 vs 775 km (0.99), Köln-München
0.99, Frankfurt-Dresden 1.01, Hamburg-Köln 1.05, Berlin-München 1.08, Hamburg-Berlin 1.09.
Good for winding long routes; 5-9 % too high where a straight motorway exists. Fine for
zones, less exact for prices per km (reason for real routing later).

**Verify:** `pytest -q` (133 passed), `.\scripts\dbt.ps1 build` (110 passed, 2 warnings).

## Step 9: picture and documentation
**What and why:** a map shows the zones at a glance; the documents explain geography.

| Item | Content |
|---|---|
| matplotlib 3.11.2 (dev) | Python plotting library, only for documentation pictures (`requirements-dev.txt`); brings numpy, pillow, fonttools and small helpers |
| `scripts/plot_zone_map.py` | every postcode as a dot coloured by zone, depot as a red star, islands circled -> `docs/images/zone_map.png` |
| `docs/geography.md` | data flow, postcodes, distance, zones, relation rule, islands, fallbacks, usage |
| README, runbook, business rules, open questions, data dictionary, decisions 30-39, phases | updated |

![Zone map](../images/zone_map.png)

## The example calculated by hand: 20457 Hamburg -> 80331 München

**1. Centroids** (average of the places of each postcode):
20457: 5 located places -> lat 53.539500, lon 9.981040. 80331: 1 place -> lat 48.134500, lon 11.571000.

**2. Haversine** (angles in radians: degrees x pi / 180):

| Quantity | Value |
|---|---|
| lat1, lat2 | 0.934441, 0.840106 |
| delta lat = lat2 - lat1 | -5.405000 deg = -0.094335 |
| delta lon = lon2 - lon1 | 1.589960 deg = 0.027750 |
| sin^2(delta lat / 2) | sin(-0.047168)^2 = 0.0022231 |
| cos(lat1) x cos(lat2) x sin^2(delta lon / 2) | 0.5943 x 0.6674 x 0.00019250 = 0.0000763 |
| a = sum of the two | 0.0022995 |
| c = 2 x asin(sqrt(a)) | 2 x asin(0.047953) = 0.095942 |
| straight km = c x 6371.0088 | **611.25 km** |

**3. Road km:** 611.250 x 1.25 = 764.06 -> rounded half-up **764 km** (at least 5: yes).

**4. Zone (relation rule):** 20457 is in PLZ2 20 (catchment 20-25), 80331 in PLZ2 80 (not)
-> exactly one end in the catchment -> **MAP_FROM_DEPOT**: zone map entry of area 80.
The map was calculated from the depot 22113 (53.522867, 10.126956) to the centroid of
area 80: 756 km -> band 651-800 -> **zone 7**. (The shipment's own 764 km would also be
zone 7; the map decides.)

**5. Islands:** neither postcode is an island -> no island surcharge.

## Common errors and fixes
| Error | Fix |
|---|---|
| GeoNames download blocked | save the file by browser to `data\raw\geonames\<date>\DE.zip` |
| Loader: "Skipped: already loaded" | expected for the same file; a refresh needs a newer download |
| dbt test fails, later models are skipped | look at the failing rows; fix the rule or document the special case (Jungholz became a warning) |
| Seed test points to a model that does not exist yet | dbt checks the whole project first; create the model before seeding |
| Organisation names as city names | names come from located places (decision 39) |
| `InvalidPostcode` for "1067" | in strict mode 4 digits are refused; the message names 01067; non-strict mode adds the zero |
| `UnknownPostcode` for "05123" | area 05 does not exist; the error lists the nearest real postcodes |
| `permission denied` deleting from `ref.distance_cache` | `api_user` may only read and insert; delete as admin |
| pytest "import file mismatch" | two test files with the same name in different folders; rename one |
| Bash "unexpected EOF" | quotes inside a long shell command; write the file with an editor instead |

## 10 questions to answer about phase 4
1. Why do freight prices depend on distance, and why are distances grouped into zones?
2. What is GeoNames, what does CC BY 4.0 require, and where is the attribution?
3. Why can one postcode have several rows in GeoNames, and how do we get one point per postcode?
4. What are haversine, the detour factor and MIN_DISTANCE_KM? Calculate 20457 -> 80331.
5. Why is the zone band "upper value included", and which zone is 100 km, 101 km, 800 km?
6. Explain the relation rule with three examples (MAP_FROM_DEPOT, BOTH_IN_CATCHMENT, DISTANCE_BAND).
7. Why is the zone map a generated seed instead of being calculated on the fly?
8. Why does the distance cache store straight km instead of road km?
9. What happens with an unknown postcode, an impossible postcode and a 4-digit postcode?
10. Why are island surcharges only for ferry islands, and how was the island list checked?

## Follow-up after review (2026-10-26)
| Point | Change | Why |
|---|---|---|
| `distance_cache.road_km` | kept, documented as **informational, computed at the time** (V012 changes only the description) | never used for pricing; with real routing it will hold the routed km, which cannot be derived from `straight_km`; dropping a column cannot be undone |
| Postcodes without located places | new model `silver.postal_code_located`; `ref.postal_code` gives such postcodes the area centre, the area's main city, an empty `all_places` and `location_accuracy` PLZ3/PLZ2_CENTROID | no organisation name may reach `ref`, seeds or files; e.g. 01053 (source: an organisation) -> "Dresden", PLZ3_CENTROID |
| Tests | dbt: every stored name is a located place name; unlocated postcodes use an area centre. pytest: an organisation-only postcode resolves via the area centre; no organisation name (7,167 checked, whole words) appears in any committed file | the rule is enforced, not just written down |
| PART_LOAD bands | values already 0-8, 8-10, 10-11 ldm; decision recorded in the `source_note` of `HIST_2026` through the rule loader (1 changed, metadata only) | normal rule process |
| 87491 Jungholz | seed `ref.postcode_exception` (REVIEW_ALWAYS, OUT_OF_SCOPE_AUTO_QUOTE); `review_required` in `ref.postal_code` and `PostalInfo`; check in phase 7 | decision 40 |
| Side effects | 20457 centroid now from 5 located places (611.250 km, still 764 km and zone 7); zone map regenerated: no zone changed, the km information moved by 1-2 km; the cached distance was deleted because its coordinates changed | |

**Lesson:** two new tests failed first because `api_user` may not read `silver` (the test reads source names as admin now), and the file scan found village names and our own code `EXPRESS`; whole-word matching and a short list of allowed names fixed that.

## Follow-up 2: the distance cache follows the postcode load
**Problem:** a cached distance is based on the coordinates of one GeoNames load. After
a reload with changed coordinates, an old cache row would silently give the old distance.

**Solution (V013, decision 38):**
- `ref.distance_cache.postcode_load_id`: the load the row was computed from (foreign key
  to `ops.load_log`).
- dbt model `ref.postal_code_source`: one row with the load behind `ref.postal_code`;
  `dbt build` updates it after every reload.
- `distance_km()`: a cache row counts only if its load is the current one; otherwise the
  distance is recomputed and the row overwritten (`INSERT ... ON CONFLICT DO UPDATE ...
  WHERE` the stored load differs). `api_user` got UPDATE on the cache for this.
- Runbook: "the cache is refreshed automatically after a GeoNames reload"; the manual
  delete step is gone.

| Term | Meaning |
|---|---|
| Cache miss | the stored value cannot be used, so it is recalculated |
| `ON CONFLICT DO UPDATE ... WHERE` | if the row exists, update it, but only when the condition holds |

**Tests:** unit test with the fake repository (load 1 -> stored, hit; load 2 -> recomputed
and overwritten); database test as admin in a rolled-back transaction (switch
`ref.postal_code_source` to a new load -> next call recomputes, row carries the new load).

**Phase 7 note (to decide then):** review always for PLZ2_CENTROID and `review_required`;
for PLZ3_CENTROID only within 15 km of a zone band edge.
