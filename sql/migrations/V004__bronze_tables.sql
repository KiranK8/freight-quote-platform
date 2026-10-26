-- V004: raw landing tables in schema bronze.
-- All source columns are text (nothing is rejected on the way in); append-only.
-- Every table ends with the same metadata columns; key = (load_id, row_number).

CREATE TABLE bronze.raw_customer (
    customer_no   text,
    name          text,
    street        text,
    plz           text,
    city          text,
    contact       text,
    email         text,
    phone         text,
    payment_terms text,
    load_id       uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts       timestamptz NOT NULL DEFAULT now(),
    source_file   text        NOT NULL,
    file_hash     char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number    integer     NOT NULL CHECK (row_number >= 1),
    raw_payload   jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_contract_text (
    file_name      text,
    page           text,
    paragraph_text text,
    table_cells    text,
    load_id        uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts        timestamptz NOT NULL DEFAULT now(),
    source_file    text        NOT NULL,
    file_hash      char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number     integer     NOT NULL CHECK (row_number >= 1),
    raw_payload    jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_tariff_excel (
    sheet       text,
    header_row  text,
    cell_ref    text,
    cell_value  text,
    load_id     uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts     timestamptz NOT NULL DEFAULT now(),
    source_file text        NOT NULL,
    file_hash   char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number  integer     NOT NULL CHECK (row_number >= 1),
    raw_payload jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_ftl_rate (
    km_band      text,
    vehicle_type text,
    price        text,
    load_id      uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts      timestamptz NOT NULL DEFAULT now(),
    source_file  text        NOT NULL,
    file_hash    char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number   integer     NOT NULL CHECK (row_number >= 1),
    raw_payload  jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_surcharge (
    name        text,
    value       text,
    basis       text,
    load_id     uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts     timestamptz NOT NULL DEFAULT now(),
    source_file text        NOT NULL,
    file_hash   char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number  integer     NOT NULL CHECK (row_number >= 1),
    raw_payload jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_shipment_history (
    shipment_no  text,
    ship_date    text,
    customer     text,
    from_plz     text,
    to_plz       text,
    service      text,
    kg           text,
    ldm          text,
    pallets      text,
    base_freight text,
    diesel       text,
    toll         text,
    extras       text,
    net_total    text,
    cost         text,
    load_id      uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts      timestamptz NOT NULL DEFAULT now(),
    source_file  text        NOT NULL,
    file_hash    char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number   integer     NOT NULL CHECK (row_number >= 1),
    raw_payload  jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_diesel_index (
    period      text,
    price       text,
    unit        text,
    source_url  text,
    load_id     uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts     timestamptz NOT NULL DEFAULT now(),
    source_file text        NOT NULL,
    file_hash   char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number  integer     NOT NULL CHECK (row_number >= 1),
    raw_payload jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_toll_rate (
    weight_class   text,
    axles          text,
    emission_class text,
    co2_class      text,
    ct_per_km      text,
    load_id        uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts        timestamptz NOT NULL DEFAULT now(),
    source_file    text        NOT NULL,
    file_hash      char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number     integer     NOT NULL CHECK (row_number >= 1),
    raw_payload    jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_postal_code (
    country_code text,
    postal_code  text,
    place_name   text,
    admin_name1  text,
    admin_code1  text,
    admin_name2  text,
    admin_code2  text,
    admin_name3  text,
    admin_code3  text,
    latitude     text,
    longitude    text,
    accuracy     text,
    load_id      uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts      timestamptz NOT NULL DEFAULT now(),
    source_file  text        NOT NULL,
    file_hash    char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number   integer     NOT NULL CHECK (row_number >= 1),
    raw_payload  jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

-- Web requests are not file loads: no foreign key to ops.load_log, one load id per request.
CREATE TABLE bronze.raw_rfq_request (
    request_id     text        NOT NULL UNIQUE,
    received_at    text,
    user_id        text,
    is_guest       text,
    client_ip_hash text,
    user_agent     text,
    body           jsonb       NOT NULL,
    load_id        uuid        NOT NULL DEFAULT gen_random_uuid(),
    load_ts        timestamptz NOT NULL DEFAULT now(),
    source_file    text        NOT NULL DEFAULT 'web_api',
    file_hash      char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number     integer     NOT NULL DEFAULT 1 CHECK (row_number >= 1),
    raw_payload    jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

GRANT INSERT ON bronze.raw_rfq_request TO role_api;

-- ---------------------------------------------------------------------------
-- Comments: metadata columns (same text in every bronze table)
DO $$
DECLARE
    t text;
BEGIN
    FOR t IN SELECT table_name FROM information_schema.tables
             WHERE table_schema = 'bronze' AND table_type = 'BASE TABLE' LOOP
        EXECUTE format('COMMENT ON COLUMN bronze.%I.load_id IS %L', t,
                       'Load attempt that wrote this row (ops.load_log)');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.load_ts IS %L', t, 'When the row was written');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.source_file IS %L', t, 'Source file name');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.file_hash IS %L', t, 'SHA-256 of the source file');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.row_number IS %L', t,
                       'Position of the row in the source file');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.raw_payload IS %L', t,
                       'The complete original row as JSON');
    END LOOP;
END
$$;

COMMENT ON TABLE bronze.raw_customer IS 'Customer master data export; one row of one loaded file.';
COMMENT ON COLUMN bronze.raw_customer.customer_no IS 'Customer number in the source system';
COMMENT ON COLUMN bronze.raw_customer.name IS 'Company name';
COMMENT ON COLUMN bronze.raw_customer.street IS 'Street and house number';
COMMENT ON COLUMN bronze.raw_customer.plz IS 'Postcode as delivered';
COMMENT ON COLUMN bronze.raw_customer.city IS 'City';
COMMENT ON COLUMN bronze.raw_customer.contact IS 'Contact person';
COMMENT ON COLUMN bronze.raw_customer.email IS 'Contact e-mail';
COMMENT ON COLUMN bronze.raw_customer.phone IS 'Contact phone';
COMMENT ON COLUMN bronze.raw_customer.payment_terms IS 'Payment terms as text';

COMMENT ON TABLE bronze.raw_contract_text IS 'Text extracted from customer contract documents; one paragraph or table per row.';
COMMENT ON COLUMN bronze.raw_contract_text.file_name IS 'Contract document name';
COMMENT ON COLUMN bronze.raw_contract_text.page IS 'Page number';
COMMENT ON COLUMN bronze.raw_contract_text.paragraph_text IS 'Paragraph text';
COMMENT ON COLUMN bronze.raw_contract_text.table_cells IS 'Table content as text, if the row comes from a table';

COMMENT ON TABLE bronze.raw_tariff_excel IS 'Tariff workbooks; one cell per row.';
COMMENT ON COLUMN bronze.raw_tariff_excel.sheet IS 'Worksheet name';
COMMENT ON COLUMN bronze.raw_tariff_excel.header_row IS 'Row number of the header the cell belongs to';
COMMENT ON COLUMN bronze.raw_tariff_excel.cell_ref IS 'Cell address, e.g. C7';
COMMENT ON COLUMN bronze.raw_tariff_excel.cell_value IS 'Cell content as text';

COMMENT ON TABLE bronze.raw_ftl_rate IS 'Full truck load price list; one row of one loaded file.';
COMMENT ON COLUMN bronze.raw_ftl_rate.km_band IS 'Distance band, e.g. 0-100';
COMMENT ON COLUMN bronze.raw_ftl_rate.vehicle_type IS 'Vehicle type';
COMMENT ON COLUMN bronze.raw_ftl_rate.price IS 'Price as delivered';

COMMENT ON TABLE bronze.raw_surcharge IS 'Surcharge list; one row of one loaded file.';
COMMENT ON COLUMN bronze.raw_surcharge.name IS 'Surcharge name as delivered';
COMMENT ON COLUMN bronze.raw_surcharge.value IS 'Amount or percentage';
COMMENT ON COLUMN bronze.raw_surcharge.basis IS 'What the value applies to';

COMMENT ON TABLE bronze.raw_shipment_history IS 'Past shipments with invoiced amounts; one row of one loaded file.';
COMMENT ON COLUMN bronze.raw_shipment_history.shipment_no IS 'Shipment number';
COMMENT ON COLUMN bronze.raw_shipment_history.ship_date IS 'Shipping date';
COMMENT ON COLUMN bronze.raw_shipment_history.customer IS 'Customer number or name';
COMMENT ON COLUMN bronze.raw_shipment_history.from_plz IS 'Pickup postcode';
COMMENT ON COLUMN bronze.raw_shipment_history.to_plz IS 'Delivery postcode';
COMMENT ON COLUMN bronze.raw_shipment_history.service IS 'Service as delivered';
COMMENT ON COLUMN bronze.raw_shipment_history.kg IS 'Weight in kg';
COMMENT ON COLUMN bronze.raw_shipment_history.ldm IS 'Loading metres';
COMMENT ON COLUMN bronze.raw_shipment_history.pallets IS 'Number of pallets';
COMMENT ON COLUMN bronze.raw_shipment_history.base_freight IS 'Base freight amount';
COMMENT ON COLUMN bronze.raw_shipment_history.diesel IS 'Diesel surcharge amount';
COMMENT ON COLUMN bronze.raw_shipment_history.toll IS 'Toll amount';
COMMENT ON COLUMN bronze.raw_shipment_history.extras IS 'Other surcharges';
COMMENT ON COLUMN bronze.raw_shipment_history.net_total IS 'Net invoice total';
COMMENT ON COLUMN bronze.raw_shipment_history.cost IS 'Internal cost';

COMMENT ON TABLE bronze.raw_diesel_index IS 'Published diesel price index; one row of one loaded file.';
COMMENT ON COLUMN bronze.raw_diesel_index.period IS 'Period, e.g. 2026-09';
COMMENT ON COLUMN bronze.raw_diesel_index.price IS 'Index value or price';
COMMENT ON COLUMN bronze.raw_diesel_index.unit IS 'Unit, e.g. EUR/l';
COMMENT ON COLUMN bronze.raw_diesel_index.source_url IS 'Where the value was published';

COMMENT ON TABLE bronze.raw_toll_rate IS 'Road toll rates; one row of one loaded file.';
COMMENT ON COLUMN bronze.raw_toll_rate.weight_class IS 'Vehicle weight class';
COMMENT ON COLUMN bronze.raw_toll_rate.axles IS 'Number of axles';
COMMENT ON COLUMN bronze.raw_toll_rate.emission_class IS 'Euro emission class';
COMMENT ON COLUMN bronze.raw_toll_rate.co2_class IS 'CO2 class';
COMMENT ON COLUMN bronze.raw_toll_rate.ct_per_km IS 'Rate in cent per km';

COMMENT ON TABLE bronze.raw_postal_code IS 'German postcodes from the GeoNames postal code dump; one row of one loaded file.';
COMMENT ON COLUMN bronze.raw_postal_code.country_code IS 'ISO country code';
COMMENT ON COLUMN bronze.raw_postal_code.postal_code IS 'Postcode';
COMMENT ON COLUMN bronze.raw_postal_code.place_name IS 'Place name';
COMMENT ON COLUMN bronze.raw_postal_code.admin_name1 IS 'State (Bundesland) name';
COMMENT ON COLUMN bronze.raw_postal_code.admin_code1 IS 'State code';
COMMENT ON COLUMN bronze.raw_postal_code.admin_name2 IS 'District (Regierungsbezirk) name';
COMMENT ON COLUMN bronze.raw_postal_code.admin_code2 IS 'District code';
COMMENT ON COLUMN bronze.raw_postal_code.admin_name3 IS 'County (Kreis) name';
COMMENT ON COLUMN bronze.raw_postal_code.admin_code3 IS 'County code';
COMMENT ON COLUMN bronze.raw_postal_code.latitude IS 'Latitude (WGS84)';
COMMENT ON COLUMN bronze.raw_postal_code.longitude IS 'Longitude (WGS84)';
COMMENT ON COLUMN bronze.raw_postal_code.accuracy IS 'Accuracy of the coordinates (1 = estimated, 6 = centroid)';

COMMENT ON TABLE bronze.raw_rfq_request IS
    'Every freight request exactly as the website sent it to the API. Not a file load: one load id per request, no link to ops.load_log.';
COMMENT ON COLUMN bronze.raw_rfq_request.request_id IS 'Id the website gives each submission (unique)';
COMMENT ON COLUMN bronze.raw_rfq_request.received_at IS 'Time the API received it';
COMMENT ON COLUMN bronze.raw_rfq_request.user_id IS 'Logged-in user id, empty for guests';
COMMENT ON COLUMN bronze.raw_rfq_request.is_guest IS 'true if submitted without login';
COMMENT ON COLUMN bronze.raw_rfq_request.client_ip_hash IS 'Hash of the client IP address (no plain IP stored)';
COMMENT ON COLUMN bronze.raw_rfq_request.user_agent IS 'Browser identification';
COMMENT ON COLUMN bronze.raw_rfq_request.body IS 'The complete request as JSON';
COMMENT ON COLUMN bronze.raw_rfq_request.load_id IS 'Id created by the API for this request';
COMMENT ON COLUMN bronze.raw_rfq_request.source_file IS 'Always web_api';
COMMENT ON COLUMN bronze.raw_rfq_request.file_hash IS 'SHA-256 of the request body';
COMMENT ON COLUMN bronze.raw_rfq_request.row_number IS 'Always 1 (one request per load id)';
