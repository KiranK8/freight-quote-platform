"""Integration tests for the geo module on the real postcode data (marker db).

Runs as api_user, the user of the pricing engine and the API, inside a transaction that
is always rolled back (distance cache rows written here disappear again).
"""

import re
import subprocess

import pytest

from common.config import PROJECT_ROOT
from pricing_engine.geo import (
    ACCURACY_EXACT,
    METHOD_BAND,
    METHOD_BOTH,
    METHOD_MAP,
    DbGeoRepository,
    InvalidPostcode,
    UnknownPostcode,
    distance_km,
    lookup_plz,
    zone_for,
)

pytestmark = pytest.mark.db

BINARY_SUFFIXES = {".png", ".jpg", ".zip", ".xlsx", ".pdf", ".docx", ".dump", ".pbix"}


@pytest.fixture
def repo(user_db):
    return DbGeoRepository(user_db("api_user"))


def test_example_hamburg_to_munich(repo):
    result = zone_for(repo, "20457", "80331")
    assert 740 <= result.km <= 790
    assert (result.zone, result.method, result.decisive_plz2) == (7, METHOD_MAP, "80")


def test_example_reversed_gives_the_same_zone(repo):
    result = zone_for(repo, "80331", "20457")
    assert (result.zone, result.method, result.decisive_plz2) == (7, METHOD_MAP, "80")


def test_cologne_to_munich_uses_the_distance_band(repo):
    result = zone_for(repo, "50667", "80331")
    assert result.method == METHOD_BAND
    assert 520 <= result.km <= 620
    assert result.zone == 6


def test_hamburg_to_hamburg_is_zone_1(repo):
    result = zone_for(repo, "20457", "22113")
    assert (result.zone, result.method) == (1, METHOD_BOTH)
    assert result.km >= 5  # at least MIN_DISTANCE_KM


def test_island_flags(repo):
    sylt, fehmarn = lookup_plz(repo, "25980"), lookup_plz(repo, "23769")
    assert (sylt.is_island, sylt.island_surcharge) == (True, True)
    assert (fehmarn.is_island, fehmarn.island_surcharge) == (True, False)
    assert lookup_plz(repo, "20457").is_island is False


def test_unknown_well_formed_postcode_falls_back_to_its_area(repo):
    # A five-digit number whose PLZ3 area exists but which is not a postcode itself.
    missing = repo.conn.execute(
        """
        SELECT c.plz FROM (
            SELECT left(plz, 3) || lpad(n::text, 2, '0') AS plz
            FROM ref.postal_code, generate_series(0, 99) AS n
        ) AS c
        WHERE c.plz NOT IN (SELECT plz FROM ref.postal_code)
        ORDER BY c.plz LIMIT 1
        """
    ).fetchone()[0]
    info = lookup_plz(repo, missing)
    assert info.accuracy == "PLZ3_CENTROID"
    assert info.city


def test_impossible_postcode_is_rejected_with_suggestions(repo):
    with pytest.raises(UnknownPostcode) as exc_info:
        lookup_plz(repo, "05123")  # area 05 does not exist in Germany
    assert len(exc_info.value.suggestions) == 3


def test_malformed_postcode_is_rejected(repo):
    with pytest.raises(InvalidPostcode):
        lookup_plz(repo, "2045A")


def test_second_distance_call_comes_from_the_cache(repo):
    # api_user may not delete cache rows, so use a route that is not cached yet.
    candidates = [("20457", "01067"), ("01067", "99084"), ("99084", "24103"), ("24103", "66111")]
    load = repo.current_postcode_load()
    start, end = next((a, b) for a, b in candidates if repo.cached_straight_km(a, b, load) is None)
    first = distance_km(repo, start, end)
    second = distance_km(repo, start, end)
    assert (first.from_cache, second.from_cache) == (False, True)
    assert first.km == second.km
    assert lookup_plz(repo, "01067").accuracy == ACCURACY_EXACT


def test_api_user_can_insert_into_distance_cache(repo):
    repo.conn.execute(
        "INSERT INTO ref.distance_cache (from_plz, to_plz, road_km, straight_km, method) "
        "VALUES ('99998', '99999', 5, 0, 'HAVERSINE')"
    )
    count = repo.conn.execute(
        "SELECT count(*) FROM ref.distance_cache WHERE from_plz = '99998'"
    ).fetchone()[0]
    assert count == 1


# --- decision 39: organisation names stay out, decision 40: exception list -------------

# Names on unlocated GeoNames rows that may appear in project files because they are not
# organisations: real villages without an accuracy value that the documentation and the
# island list mention, and generic words that are also our own codes.
ALLOWED_UNLOCATED_NAMES = {
    "Jungholz",  # village in Tyrol with a German postcode (postcode_exception)
    "Dunsum",  # village on Föhr
    "Hamburg Klostertor",  # district of Hamburg
    "Langeneß",  # Hallig in the island list
    "EXPRESS",  # our service level and charge code
}


def test_postcode_with_only_organisation_rows_uses_the_area_centre(repo, admin_db):
    # The source names are in silver, which only the admin may read; the lookup runs as api_user.
    plz, names = admin_db.execute(
        r"""
        SELECT plz, array_agg(place) FROM silver.postal_code_place
        GROUP BY plz
        HAVING bool_and(accuracy IS NULL) AND bool_or(place ~ '(GmbH|\mAG\M)')
        ORDER BY plz LIMIT 1
        """
    ).fetchone()
    info = lookup_plz(repo, plz)
    assert info.accuracy in ("PLZ3_CENTROID", "PLZ2_CENTROID")
    assert info.city not in names
    row = repo.conn.execute(
        "SELECT primary_city, all_places FROM ref.postal_code WHERE plz = %s", (plz,)
    ).fetchone()
    assert row[0] not in names
    assert row[1] == []


def test_jungholz_is_always_reviewed(repo):
    info = lookup_plz(repo, "87491")
    assert info.review_required is True
    assert info.review_reason == "OUT_OF_SCOPE_AUTO_QUOTE"
    assert lookup_plz(repo, "20457").review_required is False


def test_no_organisation_name_in_committed_files(admin_db):
    # Names that occur only on GeoNames rows without a located place: organisation names
    # of large customer postcodes (plus a few unlocated villages and words, allowed above).
    names = {
        r[0]
        for r in admin_db.execute(
            """
            SELECT DISTINCT place FROM silver.postal_code_place WHERE accuracy IS NULL
            EXCEPT
            SELECT place FROM silver.postal_code_place WHERE accuracy IS NOT NULL
            """
        ).fetchall()
        if len(r[0]) >= 6
    } - ALLOWED_UNLOCATED_NAMES
    assert len(names) > 1000  # the check is meaningful only with the real data loaded

    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    hits = []
    for name in listed:
        path = PROJECT_ROOT / name
        if not path.is_file() or path.suffix.lower() in BINARY_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for org in names:
            # Whole words only: a village name must not match inside a longer word (a state name).
            if org in text and re.search(rf"(?<!\w){re.escape(org)}(?!\w)", text):
                hits.append(f"{name}: {org}")
    assert hits == []


# --- decision 38: cached distances follow the postcode load ------------------------------


def test_new_postcode_load_makes_cached_distances_stale(admin_db):
    # As admin: the test changes ref.postal_code_source, which api_user may only read.
    repo = DbGeoRepository(admin_db)
    distance_km(repo, "20457", "80331")
    assert distance_km(repo, "20457", "80331").from_cache is True

    # A new GeoNames load becomes current (as after a reload and dbt build).
    new_load = admin_db.execute(
        "INSERT INTO ops.load_log (file_name, file_hash, source_type, rows_loaded, status, "
        "message) VALUES ('test/DE.zip#DE.txt', repeat('f', 64), 'POSTAL_CODE', 0, 'SUCCESS', "
        "'test only, rolled back') RETURNING load_id"
    ).fetchone()[0]
    admin_db.execute("UPDATE ref.postal_code_source SET load_id = %s", (new_load,))

    recomputed = distance_km(repo, "20457", "80331")
    assert recomputed.from_cache is False
    stored = admin_db.execute(
        "SELECT postcode_load_id FROM ref.distance_cache "
        "WHERE from_plz = '20457' AND to_plz = '80331'"
    ).fetchone()[0]
    assert stored == new_load  # overwritten with the new load
    assert distance_km(repo, "20457", "80331").from_cache is True
