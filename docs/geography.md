# Geography: postcodes, distances and zones

How the platform knows where a postcode is, how far apart two postcodes are and which
tariff zone a shipment belongs to. Example throughout: **20457 Hamburg -> 80331 München**.

![Tariff zones from the Hamburg depot](images/zone_map.png)

## Data flow

```
GeoNames DE.zip  (data/raw/geonames/<date>/, CC BY 4.0, docs/sources/geonames.md)
  -> bronze.raw_postal_code      unchanged text, file hash     ingestion/loaders/geonames.py
  -> silver.postal_code_place    one typed row per place       dbt
  -> ref.postal_code             one row per postcode          dbt
  -> ref.plz_area_centroid       PLZ3 and PLZ2 area centroids  dbt
  -> ref.tariff_zone_map         zone per PLZ2 from the depot  scripts/generate_zone_map.py (seed)
  -> pricing_engine/geo.py       lookup, distance, zone        used by the pricing engine and API
```

## Postcodes
- GeoNames lists 23,300 places for 10,815 German postcodes; one postcode often has
  several places (villages, city districts). `ref.postal_code` has one row per postcode
  with its **centroid** = average of its places.
- **Main city:** the place name that starts the most other names (a city with its
  districts: "Hamburg" for 20457 and 22113); otherwise the place listed first.
- **Located places (decision 39):** a GeoNames place with a coordinate accuracy.
  Large customer postcodes (companies, authorities) carry the organisation's name and
  never have one. Names and coordinates come only from located places
  (`silver.postal_code_located`, 8,173 postcodes). A postcode without any located place
  (2,642: mostly large customers, some ordinary like 24159 Kiel) stays in
  `ref.postal_code` but gets the PLZ3 (else PLZ2) area centre, the area's main city, an
  empty `all_places` and `location_accuracy` `PLZ3_CENTROID` / `PLZ2_CENTROID`.
  Example: 01053 (source name of an organisation) -> "Dresden", area centre of 010.
  Tests ensure no organisation name reaches `ref`, seeds or any committed file.
- **Areas:** PLZ2 = first two digits (96 areas), PLZ3 = first three (676 with located postcodes). Areas 00, 05,
  43 and 62 do not exist (`.\scripts\dbt.ps1 show --select missing_plz2_areas`).
- **87491 Jungholz** is an Austrian village with a German postcode (no German state). It
  is on the exception list (`ref.postcode_exception`, decision 40): never an automatic
  quote, always manual review (`review_required`, checked in phase 7).

## Distance
```
straight km = haversine(centroid A, centroid B)            great-circle distance, Earth radius 6371.0088 km
road km     = round_half_up(straight km x DETOUR_FACTOR)    DETOUR_FACTOR = 1.25 (rule, ASSUMPTION)
road km     = max(road km, MIN_DISTANCE_KM)                 MIN_DISTANCE_KM = 5 (rule, ASSUMPTION)
```
Example: 20457 (53.539500, 9.981040) -> 80331 (48.134500, 11.571000): straight 611.250 km
x 1.25 = 764.06 -> **764 km** (real road distance about 775 km).

The straight km is cached in `ref.distance_cache`; the road km is always recalculated
with the factor valid on the price date (decision 38). Each cache row remembers its
postcode load; after a GeoNames reload (`ref.postal_code_source` changes) rows from the
older load are recomputed and overwritten automatically. Accuracy of the factor:
`python scripts\geo_plausibility_report.py` (good on long winding routes, 5-9 % too high
where a straight motorway exists). Real road routing (OSRM) is a future option
(decision 32).

## Zones
Zone bands (`ref.zone_band`, tariff STANDARD, versioned, ASSUMPTION), road km, upper
value included:

| Zone | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| km | 0-100 | 101-200 | 201-300 | 301-400 | 401-500 | 501-650 | 651-800 | over 800 |

**Depot and catchment:** depot HAM at 22113; its coordinates come from `ref.postal_code`.
Catchment (served directly): PLZ2 20, 21, 22, 23, 24, 25 (ASSUMPTION).

**Zone map** (`ref.tariff_zone_map`): zone of every PLZ2 area, from the depot to the area
centroid, calculated once by `scripts/generate_zone_map.py`. It is a fixed appendix of the
price list; a dbt test warns when a fresh calculation would differ.

## Relation rule (which zone a shipment gets)
| Situation | Method | Zone |
|---|---|---|
| exactly one end in the catchment | `MAP_FROM_DEPOT` | zone map entry of the other end's PLZ2 |
| both ends in the catchment | `BOTH_IN_CATCHMENT` | 1 |
| neither end in the catchment | `DISTANCE_BAND` | band of the shipment's own road km |

Examples:
| Shipment | Method | Result |
|---|---|---|
| 20457 Hamburg -> 80331 München | MAP_FROM_DEPOT (area 80 = 756 km from the depot) | **zone 7**, 764 km |
| 80331 München -> 20457 Hamburg | MAP_FROM_DEPOT | zone 7 |
| 20457 Hamburg -> 22113 Hamburg | BOTH_IN_CATCHMENT | zone 1 |
| 50667 Köln -> 80331 München | DISTANCE_BAND (570 km) | zone 6 |

## Islands
`ref.island_postcode` (40 postcodes, ASSUMPTION): island, sea, connection. The island
surcharge applies only to islands reached by ferry (Sylt's rail car shuttle counts as
ferry); Fehmarn, Rügen, Usedom (bridges) and Poel (dam) have no surcharge.
`ref.postal_code.is_island` / `island_surcharge` carry the flags.

## Fallbacks for unknown postcodes
| Case | Result |
|---|---|
| postcode with located places | location of the postcode, accuracy `EXACT` |
| postcode in GeoNames without located places | PLZ3 (else PLZ2) area centre from `ref.postal_code`, accuracy `PLZ3_CENTROID` / `PLZ2_CENTROID` |
| unknown, PLZ3 area exists | PLZ3 area centroid, accuracy `PLZ3_CENTROID` |
| unknown, only PLZ2 area exists | PLZ2 area centroid, accuracy `PLZ2_CENTROID` |
| PLZ2 area does not exist (e.g. 05123) | `UnknownPostcode` with the nearest real postcodes |
| wrong format ("2045A") | `InvalidPostcode` |

Distances based on a fallback location are not cached. Phase 7 sends quotes with a
fallback accuracy, and every postcode with `review_required`, to review.

## Using the geo module
```python
from pricing_engine.geo import DbGeoRepository, connect_api, lookup_plz, distance_km, zone_for

with connect_api() as conn:  # connects as api_user
    repo = DbGeoRepository(conn)
    lookup_plz(repo, "20457")  # PostalInfo(city="Hamburg", accuracy="EXACT", ...)
    distance_km(repo, "20457", "80331")  # DistanceResult(km=764, from_cache=..., ...)
    zone_for(repo, "20457", "80331")  # ZoneResult(zone=7, method="MAP_FROM_DEPOT", ...)
```
