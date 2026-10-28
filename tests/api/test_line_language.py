"""Price line texts in the page language (contract 1.3, Accept-Language)."""

from __future__ import annotations

import pytest

from quote_api.services.line_text import language, localize
from tests.api.conftest import CUSTOMER_4711, body, submit

pytestmark = pytest.mark.api

NAMES = {
    "BASE_FREIGHT": ("Grundfracht", "Base freight"),
    "DIESEL": ("Dieselzuschlag", "Diesel surcharge"),
    "TOLL": ("Mautzuschlag", "Toll surcharge"),
    "MIN_CHARGE": ("Mindestfracht", "Minimum charge"),
}


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, "de"),
        ("", "de"),
        ("en", "en"),
        ("en-GB,en;q=0.9", "en"),
        ("fr-FR,en;q=0.8,de;q=0.9", "de"),
        ("fr", "de"),
        ("de-DE", "de"),
        ("en;q=0", "de"),
    ],
)
def test_language_from_header(header, expected):
    assert language(header) == expected


@pytest.mark.parametrize(
    ("code", "english", "german"),
    [
        (
            "BASE_FREIGHT",
            "Base freight (zone 7, 2,001-2,500 kg)",
            "Grundfracht (Zone 7, 2.001–2.500 kg)",
        ),
        (
            "BASE_FREIGHT",
            "Base freight (zone 3, 1-30 kg, per shipment)",
            "Grundfracht (Zone 3, 1–30 kg, je Sendung)",
        ),
        (
            "BASE_FREIGHT",
            "Base freight (zone 7, break weight 2,600 kg)",
            "Grundfracht (Zone 7, Knickgewicht 2.600 kg)",
        ),
        (
            "BASE_FREIGHT",
            "Base freight (part load, 300-open km)",
            "Grundfracht (Teilladung, ab 300 km)",
        ),
        (
            "BASE_FREIGHT",
            "Base freight (full truck 40t, minimum price)",
            "Grundfracht (Komplettladung 40t, Mindestpreis)",
        ),
        (
            "BASE_FREIGHT",
            "Base freight (from price history, median 14.60 per 100 kg)",
            "Grundfracht (aus Preishistorie, Median 14,60 je 100 kg)",
        ),
        ("DIESEL", "Diesel surcharge 9.5 %", "Dieselzuschlag 9,5 %"),
        ("TOLL", "Toll surcharge 0.21 EUR/km (contract)", "Mautzuschlag 0,21 EUR/km (Vertrag)"),
        ("TOLL", "Toll surcharge (764 km x toll share)", "Mautzuschlag (764 km x Mautanteil)"),
        ("MIN_CHARGE", "Minimum charge 50.00 (top-up)", "Mindestfracht 50,00 (Auffüllung)"),
    ],
)
def test_german_line_texts(code, english, german):
    assert localize(english, code, NAMES, "de") == german
    assert localize(english, code, NAMES, "en") == english


def test_unknown_text_is_left_as_it_is():
    assert localize("Something else", "BASE_FREIGHT", NAMES, "de") == "Something else"


@pytest.mark.db
def test_quote_lines_follow_accept_language(client):
    answer = submit(client, body(), {**CUSTOMER_4711, "Accept-Language": "en-GB,en;q=0.9"})
    english = [line["description"] for line in answer["options"][0]["lines"]]
    assert english[0].startswith("Base freight (zone")
    quote = answer["options"][0]["quote_number"]

    german = client.get(f"/api/v1/quotes/{quote}", headers=CUSTOMER_4711).json()["lines"]
    # the bracket as the price list names it (2,001-2,500 kg; German 2.001-2.500 with en dash)
    assert english[0] == "Base freight (zone 7, 2,001-2,500 kg)"
    assert german[0]["description"] == "Grundfracht (Zone 7, 2.001–2.500 kg)"
    assert any(line["description"].startswith("Dieselzuschlag") for line in german)
    english_detail = client.get(
        f"/api/v1/quotes/{quote}", headers={**CUSTOMER_4711, "Accept-Language": "en"}
    ).json()["lines"]
    assert [line["description"] for line in english_detail] == english
    # same amounts in both languages; only the texts differ
    assert [line["amount"] for line in german] == [line["amount"] for line in english_detail]
