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
    # quote API (phase 9)
    "ACCOUNT_BLOCKED": ("Ihr Konto ist gesperrt.", "Your account is blocked."),
    "FORBIDDEN": ("Dafür fehlt Ihnen die Berechtigung.", "You are not allowed to do this."),
    "NOT_FOUND": ("Nicht gefunden.", "Not found."),
    "INVALID_STATE": (
        "Im Status {detail} ist das nicht möglich.",
        "This is not possible in status {detail}.",
    ),
    "QUOTE_EXPIRED": ("Das Angebot ist abgelaufen.", "The quote has expired."),
    "OPTION_NOT_AVAILABLE": (
        "Diese Option gibt es für die Anfrage nicht (mehr).",
        "This option is not (or no longer) available for the request.",
    ),
    "REPLACED_QUOTE_UNKNOWN": (
        "Das zu ändernde Angebot wurde nicht gefunden.",
        "The quote to be changed was not found.",
    ),
    "REPLACE_TWICE": (
        "Bitte nur replaces_quote_no oder previous_request_id angeben.",
        "Please give either replaces_quote_no or previous_request_id, not both.",
    ),
    "QUOTE_CLOSED": (
        "Das Angebot ist abgeschlossen und kann nicht mehr geändert werden.",
        "The quote is closed and can no longer be changed.",
    ),
    "PREVIOUS_REQUEST_UNKNOWN": (
        "Die zu ändernde Anfrage wurde nicht gefunden.",
        "The request to be changed was not found.",
    ),
    "RATE_LIMITED": (
        "Zu viele Anfragen. Bitte in {detail} Sekunden erneut versuchen.",
        "Too many requests. Please try again in {detail} seconds.",
    ),
    "BODY_TOO_LARGE": (
        "Die Anfrage ist zu groß (höchstens {detail}).",
        "The request is too large (at most {detail}).",
    ),
    "BODY_INVALID_JSON": (
        "Der Inhalt ist kein gültiges JSON ({detail}).",
        "The body is not valid JSON ({detail}).",
    ),
    "METHOD_NOT_ALLOWED": ("Diese Methode ist hier nicht erlaubt.", "Method not allowed here."),
    "SERVICE_UNAVAILABLE": (
        "Der Dienst ist vorübergehend nicht erreichbar. Bitte später erneut versuchen.",
        "The service is temporarily unavailable. Please try again later.",
    ),
    "REPRICE_NOT_POSSIBLE": (
        "Neu berechnen ist nicht möglich: {detail}",
        "Repricing is not possible: {detail}",
    ),
    "INTERNAL_ERROR": (
        "Interner Fehler (Fehlernummer {detail}).",
        "Internal error (error id {detail}).",
    ),
    # login and documents (phase 11)
    "TOKEN_INVALID": (
        "Ihre Anmeldung ist ungültig. Bitte melden Sie sich erneut an.",
        "Your login is not valid. Please log in again.",
    ),
    "TOKEN_EXPIRED": (
        "Ihre Anmeldung ist abgelaufen. Bitte melden Sie sich erneut an.",
        "Your login has expired. Please log in again.",
    ),
    "ROLE_MISSING": (
        "Ihrer Anmeldung fehlt die Rolle {detail}.",
        "Your login does not have the role {detail}.",
    ),
    "ACCOUNT_PENDING": (
        "Ihr Konto wird geprüft. Sie können Angebote anfragen, sobald es freigeschaltet ist.",
        "Your account is being checked. You can request quotes once it has been activated.",
    ),
    "ACCOUNT_EMAIL_MISSING": (
        "Ihre Anmeldung enthält keine E-Mail-Adresse.",
        "Your login has no e-mail address.",
    ),
    "ACCOUNT_EMAIL_TAKEN": (
        "Diese E-Mail-Adresse gehört zu einem anderen Konto. Bitte bestätigen Sie Ihre E-Mail.",
        "This e-mail address belongs to another account. Please verify your e-mail.",
    ),
    "DOCUMENT_NOT_AVAILABLE": (
        "Das Dokument gibt es erst, wenn der Preis freigegeben ist (Status {detail}).",
        "The document is available once the price has been released (status {detail}).",
    ),
    "CUSTOMER_UNKNOWN_FOR_LINK": (
        "Kundennummer {detail} gibt es nicht.",
        "Customer number {detail} does not exist.",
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
    # status of a stored quote (quote API, phase 9)
    "QUOTE_ACCEPTED_INFO": (
        "Vielen Dank, Sie haben das Angebot angenommen. Wir melden uns zur Abholung.",
        "Thank you for accepting the quote. We will contact you about the pickup.",
    ),
    "QUOTE_DECLINED_INFO": ("Sie haben das Angebot abgelehnt.", "You declined the quote."),
    "QUOTE_EXPIRED_INFO": (
        "Das Angebot ist abgelaufen. Bitte fragen Sie neu an.",
        "The quote has expired. Please send a new request.",
    ),
    "QUOTE_WITHDRAWN_INFO": (
        "Dieses Angebot gilt nicht mehr (ersetzt oder eine andere Option angenommen).",
        "This quote is no longer valid (replaced, or another option was accepted).",
    ),
    "QUOTE_REJECTED_INFO": (
        "Wir können Ihnen für diese Anfrage leider kein Angebot machen.",
        "Unfortunately we cannot make you an offer for this request.",
    ),
}

# Reasons a customer can give when declining a quote (quote API, phase 9).
DECLINE_REASONS: dict[str, tuple[str, str]] = {
    "PRICE": ("Preis", "Price"),
    "TRANSIT_TIME": ("Laufzeit", "Transit time"),
    "SERVICE": ("Leistung", "Service"),
    "OTHER": ("Sonstiges", "Other"),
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
