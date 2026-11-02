"""Location search for the website's "Postcode or city" field (contract 1.7, decision 132).

Reads ref.location_search (dbt: one row per postcode and located GeoNames place, never
organisation names), the seeds ref.city_exonym and ref.foreign_place, and ref.postal_code
for postcodes typed as digits. Matching order:

1. digits: the exact postcode (5 digits) or the postcodes starting with 2-4 digits
2. a known place outside Germany typed exactly ("Wien"): no suggestion, outside_germany
3. place names starting with the text, in both normalised spellings (Muenchen / Munchen);
   one suggestion per place and state with its central postcode, exact names first, then
   places with more postcodes
4. English names (Munich -> München)
5. only when nothing matched and the text has 4+ letters: similar names (pg_trgm), for
   typing errors ("Dresdn")
"""

from __future__ import annotations

import re

import psycopg
from psycopg.rows import dict_row

from common.contracts.messages import LocationOption, LocationSearch

MIN_LENGTH = 2
FUZZY_MIN_LENGTH = 4
MIN_SIMILARITY = 0.35
ALL_POSTCODES_LIMIT = 500

_UMLAUTS_AE = {"ä": "ae", "ö": "oe", "ü": "ue"}
_UMLAUTS_A = {"ä": "a", "ö": "o", "ü": "u"}


def normalize(text: str, variant: str) -> str:
    """The same normalisation as the dbt macro normalize_place (a test compares both):
    lower case, umlauts as ae/oe/ue ('ae') or a/o/u ('a'), ß as ss, "-" and "/" as spaces,
    brackets removed, single spaces. LIKE wildcards are removed as well."""
    out = text.lower()
    for umlaut, plain in (_UMLAUTS_AE if variant == "ae" else _UMLAUTS_A).items():
        out = out.replace(umlaut, plain)
    out = out.replace("ß", "ss").replace("-", " ").replace("/", " ")
    out = out.replace("(", "").replace(")", "")
    out = re.sub(r"\s+", " ", out).strip()
    return re.sub(r"[%_\\]", "", out)


def _option(row: dict, matched_by: str, exonym: str | None = None) -> LocationOption:
    place = row["place"]
    return LocationOption(
        plz=row["plz"],
        city=row["city"],
        place=None if place == row["city"] else place,
        state=row["state"] or None,
        label=f"{row['plz']} {place}",
        matched_by=matched_by,
        exonym=exonym,
        postcode_count=row.get("city_postcodes") or 1,
    )


def _by_postcode(conn: psycopg.Connection, q: str, limit: int) -> LocationSearch:
    """Every German postcode (also those without a located place: their city is the area's
    main city, decision 39), exact or by prefix."""
    exact = len(q) == 5
    where = "plz = %(q)s" if exact else "plz LIKE %(q)s || '%%'"
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(f"SELECT count(*) AS n FROM ref.postal_code WHERE {where}", {"q": q})
        total = cur.fetchone()["n"]
        rows = cur.execute(
            "SELECT plz::text AS plz, primary_city AS city, primary_city AS place, state "
            f"FROM ref.postal_code WHERE {where} ORDER BY plz LIMIT %(l)s",
            {"q": q, "l": limit},
        ).fetchall()
    matched = "PLZ" if exact else "PLZ_PREFIX"
    return LocationSearch(query=q, results=[_option(r, matched) for r in rows], total=total)


def _outside_germany(conn: psycopg.Connection, qa: str, qb: str) -> bool:
    names = conn.execute("SELECT name FROM ref.foreign_place").fetchall()
    return any(normalize(n, "ae") == qa or normalize(n, "a") == qb for (n,) in names)


_PLACES = """
SELECT DISTINCT ON (place, state)
       plz, place, city, state, city_postcodes,
       (name_ae = %(qa)s OR name_a = %(qb)s) AS exact
FROM ref.location_search
WHERE name_ae LIKE %(qa)s || '%%' OR name_a LIKE %(qb)s || '%%'
ORDER BY place, state, city_rank
"""

_EXONYMS = """
SELECT e.exonym, s.plz, s.place, s.city, s.state, s.city_postcodes
FROM ref.city_exonym AS e
JOIN ref.location_search AS s ON s.place = e.city AND s.state = e.state AND s.city_rank = 1
WHERE lower(e.exonym) LIKE %(qa)s || '%%' OR lower(e.exonym) LIKE %(qb)s || '%%'
ORDER BY s.city_postcodes DESC, e.exonym
"""

_SIMILAR = """
SELECT * FROM (
    SELECT DISTINCT ON (place, state)
           plz, place, city, state, city_postcodes,
           greatest(similarity(name_ae, %(qa)s), similarity(name_a, %(qb)s)) AS score
    FROM ref.location_search
    WHERE name_ae %% %(qa)s OR name_a %% %(qb)s
    ORDER BY place, state, city_rank
) AS s
WHERE score >= %(min)s
ORDER BY score DESC, city_postcodes DESC, place
"""


def search(conn: psycopg.Connection, text: str, limit: int = 8) -> LocationSearch:
    q = text.strip()
    if len(q) < MIN_LENGTH:
        return LocationSearch(query=q, results=[], total=0)
    if q.isdigit():
        if len(q) > 5:
            return LocationSearch(query=q, results=[], total=0)
        return _by_postcode(conn, q, limit)
    qa, qb = normalize(q, "ae"), normalize(q, "a")
    if len(qa) < MIN_LENGTH:
        return LocationSearch(query=q, results=[], total=0)
    if _outside_germany(conn, qa, qb):
        return LocationSearch(query=q, results=[], total=0, outside_germany=True)
    params = {"qa": qa, "qb": qb, "min": MIN_SIMILARITY}
    with conn.cursor(row_factory=dict_row) as cur:
        places = cur.execute(_PLACES, params).fetchall()
        # exact names first, then places with more postcodes (larger towns), then by name
        places.sort(key=lambda r: (not r["exact"], -(r["city_postcodes"] or 0), r["place"]))
        found = [_option(r, "NAME") for r in places]
        seen = {(r["place"], r["state"]) for r in places}
        for r in cur.execute(_EXONYMS, params).fetchall():
            if (r["place"], r["state"]) not in seen:
                found.append(_option(r, "EXONYM", r["exonym"]))
                seen.add((r["place"], r["state"]))
        if not found and len(qa) >= FUZZY_MIN_LENGTH:
            found = [_option(r, "SIMILAR") for r in cur.execute(_SIMILAR, params).fetchall()]
    return LocationSearch(query=q, results=found[:limit], total=len(found))


def postcodes(conn: psycopg.Connection, place: str, state: str | None) -> LocationSearch:
    """All postcodes of one place ("show all N postcodes"), by postcode."""
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            "SELECT plz, place, city, state, city_postcodes FROM ref.location_search "
            "WHERE place = %(p)s AND state = coalesce(%(s)s, '') ORDER BY plz LIMIT %(l)s",
            {"p": place, "s": state, "l": ALL_POSTCODES_LIMIT},
        ).fetchall()
    return LocationSearch(query=place, results=[_option(r, "NAME") for r in rows], total=len(rows))
