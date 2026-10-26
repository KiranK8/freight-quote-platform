# Data model

Entity-relationship diagrams for the transactional schemas `app` and `quote`.
Full column definitions: [data_dictionary.md](data_dictionary.md).

Notation: `||` exactly one, `o|` zero or one, `|{` one or more, `o{` zero or more.
Columns ending in `_id` without a line (customer, contract, tariff) point to
dbt-owned `ref` tables and are validated in application code, not by foreign keys.

## Schema `app`

```mermaid
erDiagram
    web_user ||--o{ saved_address : "saves"
    web_user |o--o{ customer_domain : "approves"

    web_user {
        text user_id PK "from login system"
        citext email UK
        text name
        text customer_id "null = guest/prospect"
        text role "CUSTOMER / ANALYST / ADMIN"
        text status "ACTIVE / PENDING / BLOCKED"
        timestamptz created_at
        timestamptz last_login_at
    }
    customer_domain {
        citext email_domain PK
        text customer_id
        text approved_by FK
        timestamptz approved_at
    }
    saved_address {
        bigint address_id PK
        text user_id FK
        text label
        text company
        text street
        char plz
        text city
        text default_for "PICKUP / DELIVERY / NONE"
    }
```

## Schema `quote`

```mermaid
erDiagram
    web_user |o--o{ rfq : "submits"
    rfq ||--|{ rfq_line : "contains"
    rfq ||--o{ quote : "is answered by"
    quote ||--|{ quote_line : "is priced by"
    quote ||--o{ quote_event : "has"
    quote ||--o| quote_outcome : "ends with"
    web_user |o--o{ quote_event : "triggers"
    web_user |o--o{ quote : "approves"

    web_user {
        text user_id PK
    }
    rfq {
        bigint rfq_id PK
        text request_id UK
        timestamptz submitted_at
        text user_id FK "null for guests"
        text customer_id
        char pickup_plz
        date pickup_date
        char delivery_plz
        text service_level
        boolean adr
        text status
    }
    rfq_line {
        bigint rfq_id PK,FK
        smallint line_no PK
        integer quantity
        text packaging_code
        numeric total_weight_kg
        boolean stackable
    }
    quote {
        text quote_id PK "Q-2026-000123"
        smallint version PK
        bigint rfq_id FK
        text service_type
        date valid_until
        numeric chargeable_weight_kg
        numeric net_amount_eur
        numeric vat_eur
        numeric gross_amount_eur
        text status
        text approved_by FK
        text public_token UK
    }
    quote_line {
        text quote_id PK,FK
        smallint version PK,FK
        smallint line_no PK
        text charge_code
        text basis
        numeric rate
        numeric quantity
        numeric amount_eur
    }
    quote_event {
        bigint event_id PK
        text quote_id FK
        smallint version FK
        text event
        text user_id FK
        timestamptz at
    }
    quote_outcome {
        text quote_id PK,FK
        smallint version FK
        text outcome "WON / LOST"
        text reason
        numeric competitor_price_eur
    }
```

## Other foreign keys
- `bronze.*.load_id` -> `ops.load_log.load_id` (all file-based bronze tables; not `raw_rfq_request`)
- All foreign keys use `ON DELETE RESTRICT`: a referenced row cannot be deleted while it is in use.
