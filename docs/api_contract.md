# API contract (schema version 1.7)

The agreement between the website (phase 10) and the quote API (phase 9): what the
browser sends, who is asking, what comes back and what errors look like. The models are in
`common/contracts/messages.py`; the JSON Schemas generated from them are in
[docs/contracts/](contracts/) (`python -m common.contracts.export`; a test fails if they are
out of date). The acceptance test set (`tests/acceptance/`) is written in this format.

| Message | Model | Schema file | Direction |
|---|---|---|---|
| Freight request | `QuoteRequestBody` | `quote_request.schema.json` | browser -> API |
| Who asks | `AuthContext` | `auth_context.schema.json` | login -> API (never from the body) |
| Answer for customers and guests | `QuoteResponse` | `quote_response.schema.json` | API -> browser |
| Answer for analysts | `AnalystQuoteView` | `analyst_quote_view.schema.json` | API -> internal page |
| Errors | `ErrorResponse` | `error_response.schema.json` | API -> browser |

## Rules of the contract
- **The customer is never in the body.** It comes from the login (`AuthContext.customer_id`);
  a `customer_no` in the body is refused with `FIELD_NOT_ALLOWED`. Unknown fields are refused.
- **`request_id`** is a UUID made by the browser for each submission attempt. Sending the
  same id with the same body again (double click, retry) returns the same quotes and
  writes nothing; the same id with another body is refused (`REQUEST_ID_REUSED`, HTTP 409).
  A corrected request after an error gets a new id.
- **Changed request:** `previous_request_id` names the request it replaces; its quotes get
  version 2, version 1 becomes WITHDRAWN.
- **Missing dimensions** are filled from the packaging type (`ref.packaging_type`: length,
  width; height = the packaging's maximum height; stackable = its default) and listed in
  `defaults_applied`. Packaging without a fixed size (CARTON, OTHER) needs all three sizes.
- **Customer answers never contain** cost, margin, price history or decision reason codes.
  A quote waiting for approval shows no amounts, only "Your price is being checked".
- **Errors:** every problem at once, each with `field` (JSON path such as
  `lines[0].height_cm`), a stable `code` and a German and English message.
- **Business checks** (`common/contracts/validation.py`, clock injectable for tests):

| Check | Code | Rule |
|---|---|---|
| Pickup not before today | `PICKUP_IN_PAST` | - |
| Pickup on a working day | `PICKUP_NOT_WORKING_DAY` | no weekend, no public holiday of the pickup's federal state |
| Earliest pickup | `PICKUP_TOO_EARLY` | `PICKUP_LEAD_WORKING_DAYS` (1) working days after today |
| Latest pickup | `PICKUP_TOO_FAR` | today + `PICKUP_MAX_DAYS_AHEAD` (90) days |
| Postcodes | `POSTCODE_INVALID`, `POSTCODE_UNKNOWN` | 5 digits; existing in Germany (other countries: priced as OUT_OF_SCOPE review) |
| Goods | `LINES_MISSING`, `PACKAGING_UNKNOWN`, `QUANTITY_INVALID`, `DIMENSION_INVALID`, `DIMENSIONS_REQUIRED`, `DIMENSION_TOO_LARGE`, `WEIGHT_INVALID`, `WEIGHT_TOO_HIGH` | sizes > 0 and within `MAX_*` and the packaging's maximum height; total weight <= `TRUCK_MAX_KG` |
| Dangerous goods | `ADR_NEEDS_UN_NUMBERS` | at least one 4-digit UN number |
| Insurance | `INSURANCE_NEEDS_GOODS_VALUE` | goods value > 0 |
| Fixed appointment | `FIXED_DATE_REQUIRED`, `DELIVERY_BEFORE_PICKUP` | FIXED_DAY needs `fixed_date`, FIXED_TIME also `fixed_time` |
| Who asks | `LOGIN_REQUIRED`, `GUEST_EMAIL_REQUIRED`, `GUEST_EMAIL_INVALID`, `GUEST_NOT_ALLOWED`, `TERMS_NOT_ACCEPTED` | customer from login; guest with e-mail; terms accepted |
| Structure | `FIELD_REQUIRED`, `FIELD_INVALID`, `FIELD_NOT_ALLOWED`, `SCHEMA_VERSION_UNSUPPORTED`, `SERVICE_LEVEL_UNKNOWN` | the JSON Schema |

Every rejected request is stored (decision 82): raw body in bronze, `quote.rfq` with status
REJECTED_INPUT and the error codes.

## Changelog

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-10-27 | First version (phase 8): request, login context, customer answer, analyst view, errors |
| 1.1 | 2026-10-28 | Quote API (phase 9): only optional fields and new models, listed below. Answers say `"schema_version": "1.1"`; requests may say `"1.0"` or `"1.1"` (a 1.0 body is a valid 1.1 body); other values: `SCHEMA_VERSION_UNSUPPORTED`. A replay returns the answer as stored (also its version), with the current state of each option |
| 1.2 | 2026-10-28 | Website (phase 10): only optional fields and new models. Answers say `"1.2"`; requests may say `"1.0"`, `"1.1"` or `"1.2"`. New models `CompanyProfile`, `QuoteTerms`, `PickupDates`, `Me`, `GoodsSummary`, `ChargeableWeight`; `QuoteDetail` gains `goods`, `chargeable_weight`, `defaults_applied`, `warnings`; `AnalystQueue` gains `review_target_hours`, its items `created_at` and `waiting_working_hours`. New endpoints `GET /api/v1/reference/company`, `/reference/terms`, `/reference/pickup-dates`, `/me`, `/quotes/{quote_no}/request` ([api.md](api.md)) |
| 1.3 | 2026-10-28 | Phase 10 review: price line texts (`Line.description`) in the language of the `Accept-Language` header (`de` default, `en`); German uses `name_de` of `ref.charge_type`. Answers say `"1.3"`; requests may say `"1.0"` to `"1.3"`. No field added or removed |
| 1.4 | 2026-10-28 | Login and documents (phase 11, decisions 118-120): `Option.allowed_actions` and `QuoteDetail.allowed_actions` may also contain `DOWNLOAD_PDF` and `DOWNLOAD_XLSX` (once the price was shown); `Me` gains `email` and `status` (ACTIVE/PENDING/BLOCKED); new models `AdminUser`, `AdminUserList`, `LinkCustomerBody`, `SetRoleBody`; `AuthContext.captcha_verified` and the code `CAPTCHA_REQUIRED` are removed (no captcha, decision 119). New error codes `TOKEN_INVALID`, `TOKEN_EXPIRED`, `ROLE_MISSING`, `ACCOUNT_PENDING`, `ACCOUNT_EMAIL_MISSING`, `ACCOUNT_EMAIL_TAKEN`, `DOCUMENT_NOT_AVAILABLE`, `CUSTOMER_UNKNOWN_FOR_LINK`. New endpoints: documents `GET /api/v1/quotes/{no}/pdf|xlsx`, `GET /api/v1/guest/quotes/{token}/pdf|xlsx`; accounts `GET /api/v1/admin/users`, `POST /api/v1/admin/users/{id}/link|role|block`. Answers say `"1.4"`; requests may say `"1.0"` to `"1.4"` |
| 1.5 | 2026-10-28 | Phase 11 review (decisions 123-124): one guest link per request - `QuoteResponse.guest_link` (new) and every `Option.guest_link` are `/guest/<token>`; new model `GuestRequest` and endpoints `GET /api/v1/guest/requests/{token}`, `POST .../quotes/{quote_no}/accept|decline`, `GET .../quotes/{quote_no}/pdf|xlsx`; `QuoteDetail.guest_request_link` (new) when a quote is opened with an older per-option link. Base freight line texts name the bracket as in the price list ("2,001-2,500 kg"). Answers say `"1.5"`; requests may say `"1.0"` to `"1.5"` |
| 1.6 | 2026-11-01 | Website design round (phase 11, decisions 125-131): only optional fields and new models, no price for the browser. New endpoint `POST /api/v1/preview/measures` (body `PreviewMeasuresBody`: goods lines as in a request, optional pickup/delivery postcode, `dedicated_truck`; answer `PreviewMeasures`: loading metres per line, `ChargeableWeight` (empty without lines), the shipment type the engine would choose, `truck_ldm` from the rule `TRUCK_LDM`, the `route` with coordinates and road km when both postcodes are known) - goods are checked like a request (422 with the same codes), rate limit as the postcode lookup (60/minute per IP). New endpoint `GET /api/v1/analyst/summary` (`AnalystSummary`: waiting, oldest waiting in working hours, review target, approved today, average margin of the waiting quotes; analyst/admin). `FormOptions` gains `service_types` (`ServiceTypeLimit`: limits of `ref.service_type_rule`), `quote_validity_days` (setting `validity_days`), `review_target_hours` (`config/api.yaml`); `service_levels` items gain `transit_days` (`ServiceLevelOption`). `AnalystQuoteDetail` gains `min_margin_pct` (`ref.margin_policy` on the price date). Answers say `"1.6"`; requests may say `"1.0"` to `"1.6"` |
| 1.7 | 2026-11-02 | Location field (decision 132): new models `LocationSearch` and `LocationOption`; new endpoints `GET /api/v1/locations/search?q=&lang=&limit=` (postcode 2-5 digits or place; at most 8 suggestions plus `total`; `outside_germany` for a known place abroad) and `GET /api/v1/locations/postcodes?place=&state=` (all postcodes of one place), both rate-limited like the postcode lookup. Matching order: exact postcode, postcode prefix, place name prefix (both umlaut spellings), English name, similar names. Answers say `"1.7"`; requests may say `"1.0"` to `"1.7"` |

### Additions in 1.1

All additions are optional fields or new models, so 1.0 bodies stay valid:

| Change | Why |
|---|---|
| `QuoteRequestBody.replaces_quote_no` | a changed request names the quote it replaces (alternative to `previous_request_id`; giving both is `REPLACE_TWICE`) |
| `AuthContext.role` | CUSTOMER, ANALYST or ADMIN from the login |
| `ErrorResponse.error_id` | unexpected errors (500) carry only this id |
| `Option.status` | every quote status (a stored quote can be APPROVED, ACCEPTED, ...) |
| `Option.allowed_actions` | `ACCEPT`, `DECLINE` while the option can be accepted; a replay shows the current value |
| new models | `QuoteDetail`, `QuoteList`, `AcceptBody`, `DeclineBody`, `ApproveBody`, `RejectBody`, `ActionResult`, `AnalystQueue`, `AnalystQuoteDetail`, `PostcodeInfo`, `FormOptions` - JSON Schemas in [contracts/](contracts/), endpoints in [api.md](api.md) |
| new error codes | `ACCOUNT_BLOCKED`, `FORBIDDEN`, `NOT_FOUND`, `INVALID_STATE`, `QUOTE_EXPIRED`, `QUOTE_CLOSED`, `OPTION_NOT_AVAILABLE`, `REPLACED_QUOTE_UNKNOWN`, `REPLACE_TWICE`, `PREVIOUS_REQUEST_UNKNOWN`, `RATE_LIMITED`, `BODY_TOO_LARGE`, `BODY_INVALID_JSON`, `METHOD_NOT_ALLOWED`, `REPRICE_NOT_POSSIBLE`, `SERVICE_UNAVAILABLE`, `INTERNAL_ERROR` |

A test (`tests/api/test_openapi_contract.py`) checks that the API's `/openapi.json` uses
exactly these JSON Schemas.

## Flow (what the API will do, `common/contracts/service.submit`)
1. Read the body (structure) -> errors: 422.
2. Business checks with today's date -> errors: 422.
3. Body + login -> engine request (defaults recorded).
4. Snapshot of the pickup date, price all options.
5. Save (idempotent) -> same id, other body: 409.
6. Answer: `QuoteResponse` (customer, guest) or `AnalystQuoteView` (analyst).

## Examples (the worked example, clock 2026-11-02)

### 1. Request body (browser -> API)
Customer 4711 is logged in, so the body has no customer. Length and width are missing: the API fills them from the Euro pallet (120 x 80 cm).

```json
{
  "schema_version": "1.7",
  "request_id": "3f8e2c1a-7b4d-4e59-a6f0-2d1c9b8e7a65",
  "customer_reference": "PO-2026-118",
  "pickup": {
    "company": "Elbkante Industrietechnik GmbH",
    "plz": "20457",
    "city": "Hamburg",
    "date": "2026-11-10",
    "time_window": "08:00-12:00"
  },
  "delivery": {
    "plz": "80331",
    "city": "München"
  },
  "service_levels": [
    "STANDARD",
    "EXPRESS"
  ],
  "extras": {
    "avis": true,
    "tail_lift_delivery": true,
    "pallet_exchange": true
  },
  "lines": [
    {
      "quantity": 4,
      "packaging": "EUP",
      "description": "Maschinenteile",
      "height_cm": 150,
      "total_weight_kg": 1450,
      "stackable": false
    }
  ],
  "goods_value_eur": 18000,
  "insurance_requested": true,
  "terms_accepted": true
}
```

### 2. AuthContext (from the login)
Set by the API from the Keycloak token (phase 11); without a token `kind` GUEST.

```json
{
  "kind": "CUSTOMER",
  "role": "CUSTOMER",
  "user_id": "dev-customer-4711",
  "customer_id": "4711"
}
```

### 3. QuoteResponse (API -> customer)
Two options, each its own quote with number, version and validity; no cost, margin, history or reasons.

```json
{
  "schema_version": "1.7",
  "request_id": "3f8e2c1a-7b4d-4e59-a6f0-2d1c9b8e7a65",
  "request_status": "PRICED",
  "price_date": "2026-11-10",
  "options": [
    {
      "quote_number": "Q-2026-000750",
      "version": 1,
      "service_level": "STANDARD",
      "status": "SHOWN",
      "valid_until": "2026-11-10",
      "lines": [
        {
          "charge_code": "BASE_FREIGHT",
          "description": "Base freight (zone 7, 2000-2500 kg)",
          "basis": "PER_100KG",
          "rate": "15.8000",
          "quantity": "24",
          "unit": "100 kg",
          "amount": "379.20",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "DISCOUNT",
          "description": "Discount 8 % (contract)",
          "basis": "PERCENT",
          "rate": "8.00",
          "quantity": "379.20",
          "unit": "EUR",
          "amount": "-30.34",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "DIESEL",
          "description": "Diesel surcharge 11.5 %",
          "basis": "PERCENT",
          "rate": "11.50",
          "quantity": "348.86",
          "unit": "EUR",
          "amount": "40.12",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "TOLL",
          "description": "Toll surcharge 9.5 % (contract)",
          "basis": "PERCENT",
          "rate": "9.5000",
          "quantity": "348.86",
          "unit": "EUR",
          "amount": "33.14",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "AVIS",
          "description": "Delivery notification",
          "basis": "FLAT",
          "rate": "15.0000",
          "quantity": "1",
          "unit": "shipment",
          "amount": "15.00",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "TAIL_LIFT_DELIVERY",
          "description": "Tail lift at delivery",
          "basis": "FLAT",
          "rate": "25.0000",
          "quantity": "1",
          "unit": "shipment",
          "amount": "25.00",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "PALLET_EXCHANGE",
          "description": "Pallet exchange",
          "basis": "PER_PALLET",
          "rate": "4.5000",
          "quantity": "4",
          "unit": "pallet",
          "amount": "18.00",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "INSURANCE",
          "description": "Cargo insurance",
          "basis": "PERCENT",
          "rate": "0.1000",
          "quantity": "18000",
          "unit": "EUR goods value",
          "amount": "18.00",
          "vat_rate": "19.00"
        }
      ],
      "net_eur": "498.12",
      "vat_eur": "94.64",
      "gross_eur": "592.76",
      "guest_link": null
    },
    {
      "quote_number": "Q-2026-000751",
      "version": 1,
      "service_level": "EXPRESS",
      "status": "SHOWN",
      "valid_until": "2026-11-10",
      "lines": [
        {
          "charge_code": "BASE_FREIGHT",
          "description": "Base freight (zone 7, 2000-2500 kg)",
          "basis": "PER_100KG",
          "rate": "15.8000",
          "quantity": "24",
          "unit": "100 kg",
          "amount": "379.20",
          "vat_rate": "19.00"
        },
        {
          "...": "7 more lines as above, plus EXPRESS 122.10"
        }
      ],
      "net_eur": "620.22",
      "vat_eur": "117.84",
      "gross_eur": "738.06",
      "guest_link": null
    }
  ],
  "defaults_applied": [
    {
      "field": "lines[0].length_cm",
      "value": "120",
      "source": "packaging EUP"
    },
    {
      "field": "lines[0].width_cm",
      "value": "80",
      "source": "packaging EUP"
    }
  ],
  "warnings": [
    {
      "code": "WAITING_TIME_NOT_QUOTED",
      "message_de": "Wartezeiten sind nicht enthalten und werden je angefangene Stunde berechnet.",
      "message_en": "Waiting time is not included; it is charged per started hour."
    }
  ],
  "messages": [
    {
      "code": "PRICE_SHOWN",
      "message_de": "Ihr Preis ist sofort gültig.",
      "message_en": "Your price is valid now."
    },
    {
      "code": "DEFAULTS_APPLIED",
      "message_de": "Fehlende Maße wurden aus der Verpackungsart ergänzt.",
      "message_en": "Missing dimensions were taken from the packaging type."
    }
  ]
}
```

### 4. AnalystQuoteView (API -> analyst)
Shortened (lines, trace). Adds service type, price source, cost, margin (4 decimals), history and decision reasons.

```json
{
  "schema_version": "1.7",
  "request_id": "3f8e2c1a-7b4d-4e59-a6f0-2d1c9b8e7a66",
  "request_status": "PRICED",
  "customer_id": "4711",
  "price_date": "2026-11-10",
  "options": [
    {
      "quote_number": "Q-2026-000752",
      "version": 1,
      "service_level": "STANDARD",
      "status": "SHOWN",
      "valid_until": "2026-11-10",
      "lines": [
        {
          "charge_code": "BASE_FREIGHT",
          "description": "Base freight (zone 7, 2000-2500 kg)",
          "basis": "PER_100KG",
          "rate": "15.8000",
          "quantity": "24",
          "unit": "100 kg",
          "amount": "379.20",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "DISCOUNT",
          "description": "Discount 8 % (contract)",
          "basis": "PERCENT",
          "rate": "8.00",
          "quantity": "379.20",
          "unit": "EUR",
          "amount": "-30.34",
          "vat_rate": "19.00"
        },
        {
          "...": "..."
        }
      ],
      "net_eur": "498.12",
      "vat_eur": "94.64",
      "gross_eur": "592.76",
      "guest_link": null,
      "service_type": "GROUPAGE",
      "vehicle": null,
      "price_source": "TARIFF",
      "contract_id": "RV-2026-4711",
      "tariff_id": "STD-20260101",
      "zone": 7,
      "road_km": 764,
      "cost_eur": "393.37",
      "margin_pct": "21.0291",
      "history": {
        "verdict": "WITHIN",
        "scope": "CUSTOMER",
        "compared": "NET_BASE",
        "band_code": "KG_2500",
        "value": "14.5358",
        "n": 14,
        "p10": "13.90",
        "median": "14.60",
        "p90": "15.40"
      },
      "decision_reasons": []
    },
    {
      "quote_number": "Q-2026-000753",
      "version": 1,
      "service_level": "EXPRESS",
      "status": "SHOWN",
      "valid_until": "2026-11-10",
      "lines": [
        {
          "charge_code": "BASE_FREIGHT",
          "description": "Base freight (zone 7, 2000-2500 kg)",
          "basis": "PER_100KG",
          "rate": "15.8000",
          "quantity": "24",
          "unit": "100 kg",
          "amount": "379.20",
          "vat_rate": "19.00"
        },
        {
          "charge_code": "DISCOUNT",
          "description": "Discount 8 % (contract)",
          "basis": "PERCENT",
          "rate": "8.00",
          "quantity": "379.20",
          "unit": "EUR",
          "amount": "-30.34",
          "vat_rate": "19.00"
        },
        {
          "...": "..."
        }
      ],
      "net_eur": "620.22",
      "vat_eur": "117.84",
      "gross_eur": "738.06",
      "guest_link": null,
      "service_type": "GROUPAGE",
      "vehicle": null,
      "price_source": "TARIFF",
      "contract_id": "RV-2026-4711",
      "tariff_id": "STD-20260101",
      "zone": 7,
      "road_km": 764,
      "cost_eur": "393.37",
      "margin_pct": "36.5757",
      "history": {
        "verdict": "WITHIN",
        "scope": "CUSTOMER",
        "compared": "NET_BASE",
        "band_code": "KG_2500",
        "value": "14.5358",
        "n": 14,
        "p10": "13.90",
        "median": "14.60",
        "p90": "15.40"
      },
      "decision_reasons": []
    }
  ],
  "unpriced_reasons": [],
  "defaults_applied": [
    {
      "field": "lines[0].length_cm",
      "value": "120",
      "source": "packaging EUP"
    },
    {
      "field": "lines[0].width_cm",
      "value": "80",
      "source": "packaging EUP"
    }
  ],
  "warnings": [
    {
      "code": "WAITING_TIME_NOT_QUOTED",
      "message_de": "Wartezeiten sind nicht enthalten und werden je angefangene Stunde berechnet.",
      "message_en": "Waiting time is not included; it is charged per started hour."
    }
  ],
  "trace_summary": [
    "Engine 1.0.0, price date 2026-11-10, issued 2026-11-02.",
    "Step 3: volume 5.760 m3 (1440.0 kg), 1.60 ldm (2400.0 kg), actual 1450 kg -> chargeable 2400 kg (highest, whole kg).",
    "Step 4: service type GROUPAGE.",
    "Step 5: 20457 -> 80331: 764 road km, zone 7 (MAP_FROM_DEPOT), island ends 0; review: none.",
    "..."
  ]
}
```

### 5. ErrorResponse (API -> browser)
Malformed postcode, Sunday pickup and height 0 in one request: all three errors at once.

```json
{
  "schema_version": "1.7",
  "request_id": "3f8e2c1a-7b4d-4e59-a6f0-2d1c9b8e7a67",
  "errors": [
    {
      "field": "pickup.plz",
      "code": "POSTCODE_INVALID",
      "message_de": "Die Postleitzahl muss 5 Ziffern haben.",
      "message_en": "The postcode must have 5 digits."
    },
    {
      "field": "pickup.date",
      "code": "PICKUP_NOT_WORKING_DAY",
      "message_de": "Das Abholdatum ist kein Werktag (Sonntag).",
      "message_en": "The pickup date is not a working day (Sunday)."
    },
    {
      "field": "lines[0].height_cm",
      "code": "DIMENSION_INVALID",
      "message_de": "Maße müssen größer als 0 cm sein.",
      "message_en": "Dimensions must be greater than 0 cm."
    }
  ]
}
```
