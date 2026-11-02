"""Contract 1.7: the location search behind the website's "Postcode or city" field."""

from __future__ import annotations

import pytest

from quote_api.services.locations import normalize
from tests.api.conftest import open_test_db

pytestmark = [pytest.mark.api, pytest.mark.db]

SEARCH = "/api/v1/locations/search"


@pytest.fixture(scope="module")
def db():
    conn = open_test_db()
    yield conn
    conn.close()


def find(client, q: str) -> dict:
    r = client.get(SEARCH, params={"q": q})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["schema_version"] == "1.7"
    assert len(data["results"]) <= 8 and data["total"] >= len(data["results"])
    return data


def test_exact_postcode_gives_its_city(client):
    data = find(client, "01219")
    assert data["total"] == 1
    first = data["results"][0]
    assert (first["plz"], first["city"], first["matched_by"]) == ("01219", "Dresden", "PLZ")
    assert first["label"] == "01219 Dresden" and first["state"] == "Sachsen"


def test_postcode_prefix(client):
    data = find(client, "012")
    assert data["total"] > len(data["results"]) == 8
    assert all(
        r["plz"].startswith("012") and r["matched_by"] == "PLZ_PREFIX" for r in data["results"]
    )
    assert [r["plz"] for r in data["results"]] == sorted(r["plz"] for r in data["results"])


@pytest.mark.parametrize("typed", ["München", "münchen", "munchen", "muenchen", "MÜNCHEN"])
def test_umlaut_spellings_find_munich(client, typed):
    first = find(client, typed)["results"][0]
    assert first["city"] == "München" and first["state"] == "Bayern"
    assert first["matched_by"] == "NAME"
    assert first["postcode_count"] > 50  # "show all N postcodes"
    # the central postcode is offered first
    assert first["plz"].startswith("803")


def test_english_name(client):
    first = find(client, "munich")["results"][0]
    assert first["city"] == "München" and first["matched_by"] == "EXONYM"
    assert first["exonym"] == "Munich"


def test_typing_error(client):
    first = find(client, "Dresdn")["results"][0]
    assert first["city"] == "Dresden" and first["matched_by"] == "SIMILAR"


def test_a_district_name_gives_its_postcode(client):
    first = find(client, "Westerland")["results"][0]
    assert (first["plz"], first["label"]) == ("25980", "25980 Westerland")


def test_places_outside_germany_give_nothing(client):
    data = find(client, "Wien")
    assert data["results"] == [] and data["outside_germany"] is True
    # but a German place starting with the same letters is still found
    assert find(client, "Wienh")["results"][0]["city"] == "Wienhausen"


def test_both_frankfurts_with_their_state(client):
    results = find(client, "Frankfurt")["results"]
    pairs = {(r["city"], r["state"]) for r in results}
    assert ("Frankfurt am Main", "Hessen") in pairs
    assert ("Frankfurt (Oder)", "Brandenburg") in pairs
    assert results[0]["city"] == "Frankfurt am Main"  # more postcodes first


def test_all_postcodes_of_a_city(client):
    first = find(client, "München")["results"][0]
    r = client.get("/api/v1/locations/postcodes", params={"place": "München", "state": "Bayern"})
    data = r.json()
    assert data["total"] == first["postcode_count"] == len(data["results"])
    assert data["results"][0]["plz"] == "80331"  # by postcode
    assert all(x["city"] == "München" for x in data["results"])


def test_short_or_strange_text(client):
    assert find(client, "m")["results"] == []
    assert find(client, "%_%")["results"] == []
    assert find(client, "123456")["results"] == []
    assert client.get(SEARCH, params={"q": "x" * 61}).status_code == 422


def test_only_located_places(client, db):
    """Every suggested place is a located place of its postcode (organisation names are not
    located, decision 39; the dbt test assert_location_search_only_located checks the source)."""
    for typed in ("Ber", "Ham", "Sta", "Neu", "Bad"):
        for r in find(client, typed)["results"]:
            places = db.execute(
                "SELECT all_places FROM ref.postal_code WHERE plz = %s", (r["plz"],)
            ).fetchone()[0]
            assert r["label"].split(" ", 1)[1] in places


@pytest.mark.parametrize(
    "name", ["München", "Frankfurt (Oder)", "Groß-Gerau", "Neustadt/Weinstraße", "Köln"]
)
def test_python_and_sql_normalise_alike(db, name):
    row = db.execute(
        "SELECT name_ae, name_a FROM ref.location_search WHERE place = %s LIMIT 1", (name,)
    ).fetchone()
    if row is None:
        pytest.skip(f"{name} not in the data")
    assert row == (normalize(name, "ae"), normalize(name, "a"))
