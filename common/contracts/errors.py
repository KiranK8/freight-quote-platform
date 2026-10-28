"""Error and message catalogue of the request contract: every code with German and English text.

Codes are stable (the website and tests rely on them); texts may be improved. Placeholders
in braces are filled from the error's details.
"""

from __future__ import annotations

from typing import Any

# code -> (German, English)
ERRORS: dict[str, tuple[str, str]] = {
    # structure (the body does not fit the schema)
    "FIELD_REQUIRED": ("Pflichtfeld fehlt.", "This field is required."),
    "FIELD_INVALID": ("Ungültiger Wert ({detail}).", "Invalid value ({detail})."),
    "FIELD_NOT_ALLOWED": ("Dieses Feld ist nicht erlaubt.", "This field is not allowed."),
    "SCHEMA_VERSION_UNSUPPORTED": (
        "Schema-Version {detail} wird nicht unterstützt.",
        "Schema version {detail} is not supported.",
    ),
    # who is asking
    "LOGIN_REQUIRED": ("Bitte melden Sie sich an.", "Please log in."),
    "CAPTCHA_REQUIRED": (
        "Bitte bestätigen Sie die Sicherheitsabfrage.",
        "Please complete the captcha.",
    ),
    "GUEST_EMAIL_REQUIRED": (
        "Bitte geben Sie Ihre E-Mail-Adresse an.",
        "Please enter your e-mail address.",
    ),
    "GUEST_EMAIL_INVALID": ("Die E-Mail-Adresse ist ungültig.", "The e-mail address is invalid."),
    "GUEST_NOT_ALLOWED": (
        "Gastangaben sind bei angemeldeten Kunden nicht erlaubt.",
        "Guest details are not allowed for logged-in customers.",
    ),
    "TERMS_NOT_ACCEPTED": (
        "Bitte akzeptieren Sie die Geschäftsbedingungen.",
        "Please accept the terms and conditions.",
    ),
    # dates
    "PICKUP_IN_PAST": (
        "Das Abholdatum liegt in der Vergangenheit.",
        "The pickup date is in the past.",
    ),
    "PICKUP_TOO_EARLY": (
        "Frühestes Abholdatum ist der {detail}.",
        "The earliest pickup date is {detail}.",
    ),
    "PICKUP_TOO_FAR": (
        "Abholung ist höchstens bis zum {detail} möglich.",
        "Pickup is possible up to {detail} at the latest.",
    ),
    "PICKUP_NOT_WORKING_DAY": (
        "Das Abholdatum ist kein Werktag ({detail}).",
        "The pickup date is not a working day ({detail}).",
    ),
    "DELIVERY_BEFORE_PICKUP": (
        "Das Zustelldatum liegt vor dem Abholdatum.",
        "The delivery date is before the pickup date.",
    ),
    "FIXED_DATE_REQUIRED": (
        "Für einen Fixtermin bitte Datum (und Uhrzeit) angeben.",
        "For a fixed appointment please give the date (and time).",
    ),
    # places
    "POSTCODE_INVALID": (
        "Die Postleitzahl muss 5 Ziffern haben.",
        "The postcode must have 5 digits.",
    ),
    "POSTCODE_UNKNOWN": (
        "Diese Postleitzahl gibt es in Deutschland nicht.",
        "This postcode does not exist in Germany.",
    ),
    # goods
    "LINES_MISSING": (
        "Bitte mindestens eine Packstückzeile angeben.",
        "Please add at least one goods line.",
    ),
    "PACKAGING_UNKNOWN": ("Unbekannte Verpackungsart {detail}.", "Unknown packaging {detail}."),
    "QUANTITY_INVALID": ("Die Anzahl muss mindestens 1 sein.", "The quantity must be at least 1."),
    "DIMENSION_INVALID": (
        "Maße müssen größer als 0 cm sein.",
        "Dimensions must be greater than 0 cm.",
    ),
    "DIMENSIONS_REQUIRED": (
        "Für diese Verpackung bitte Länge, Breite und Höhe angeben.",
        "Please give length, width and height for this packaging.",
    ),
    "DIMENSION_TOO_LARGE": (
        "Das Maß ist größer als {detail} cm.",
        "The size is larger than {detail} cm.",
    ),
    "WEIGHT_INVALID": (
        "Bitte ein Gewicht größer als 0 kg angeben.",
        "Please give a weight above 0 kg.",
    ),
    "WEIGHT_TOO_HIGH": (
        "Das Gewicht ist größer als {detail} kg (eine Komplettladung).",
        "The weight is more than {detail} kg (one full truck).",
    ),
    "ADR_NEEDS_UN_NUMBERS": (
        "Gefahrgut braucht mindestens eine vierstellige UN-Nummer.",
        "Dangerous goods need at least one four-digit UN number.",
    ),
    "INSURANCE_NEEDS_GOODS_VALUE": (
        "Für die Versicherung bitte den Warenwert angeben.",
        "Please give the goods value for the insurance.",
    ),
    "SERVICE_LEVEL_UNKNOWN": ("Unbekannte Serviceart {detail}.", "Unknown service level {detail}."),
    "REQUEST_ID_REUSED": (
        "Diese Anfrage-ID wurde bereits mit anderem Inhalt verwendet.",
        "This request id was already used with other content.",
    ),
    "CUSTOMER_UNKNOWN": ("Kundennummer unbekannt.", "Unknown customer number."),
    "REQUEST_INVALID": (
        "Die Anfrage konnte nicht gelesen werden.",
        "The request could not be read.",
    ),
}

# Messages shown to customers and guests (never reason codes).
MESSAGES: dict[str, tuple[str, str]] = {
    "PRICE_SHOWN": ("Ihr Preis ist sofort gültig.", "Your price is valid now."),
    "PRICE_IN_REVIEW": (
        "Ihr Preis wird geprüft. Sie erhalten das Angebot in Kürze.",
        "Your price is being checked. You will receive the quote shortly.",
    ),
    "REQUEST_IN_REVIEW": (
        "Ihre Anfrage wird von unserem Team geprüft; wir melden uns.",
        "Our team is checking your request and will get back to you.",
    ),
    "DIESEL_PROVISIONAL": (
        "Der Dieselzuschlag ist vorläufig (Dieselindex des Vormonats noch nicht veröffentlicht).",
        "The diesel surcharge is provisional (last month's diesel index is not published yet).",
    ),
    "WAITING_TIME_NOT_QUOTED": (
        "Wartezeiten sind nicht enthalten und werden je angefangene Stunde berechnet.",
        "Waiting time is not included; it is charged per started hour.",
    ),
    "BREAK_WEIGHT_APPLIED": (
        "Berechnet mit dem günstigeren Gewicht der nächsten Gewichtsstufe.",
        "Charged at the cheaper weight of the next weight bracket.",
    ),
    "DEFAULTS_APPLIED": (
        "Fehlende Maße wurden aus der Verpackungsart ergänzt.",
        "Missing dimensions were taken from the packaging type.",
    ),
}

# Engine warnings that customers may see (the rest stays internal).
CUSTOMER_WARNINGS = ("DIESEL_PROVISIONAL", "WAITING_TIME_NOT_QUOTED", "BREAK_WEIGHT_APPLIED")


def texts(code: str, detail: Any = None, catalogue: dict | None = None) -> tuple[str, str]:
    """German and English text; detail may be one value or a (German, English) pair."""
    de, en = (catalogue or ERRORS).get(code, ERRORS["FIELD_INVALID"])
    if isinstance(detail, tuple):
        de_detail, en_detail = (str(x) for x in detail)
    else:
        de_detail = en_detail = "" if detail is None else str(detail)
    return de.replace("{detail}", de_detail), en.replace("{detail}", en_detail)
