-- V016: bronze level 2: values located by the layout extractors (ingestion/extractors).
-- Still text, nothing interpreted; every row carries its lineage (file, sheet, cell or
-- block, extractor run) and a confidence. Written by ingest_writer, read by dbt.
-- Append-only; a new extractor version writes new rows (ops.extraction_log).

CREATE TABLE bronze.extracted_tariff (
    extraction_id       uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no             integer NOT NULL CHECK (item_no >= 1),
    load_id             uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file         text NOT NULL,
    sheet               text,
    source_ref          text NOT NULL,
    table_no            integer NOT NULL CHECK (table_no >= 1),
    orientation         text NOT NULL CHECK (orientation IN ('ZONES_IN_COLUMNS', 'ZONES_IN_ROWS')),
    document_title_text text,
    table_title_text    text,
    validity_text       text,
    sheet_validity_text text,
    minimum_text        text,
    footnote_text       text,
    refs                jsonb NOT NULL DEFAULT '{}',
    confidence          numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_tariff_line (
    extraction_id    uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no          integer NOT NULL CHECK (item_no >= 1),
    load_id          uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file      text NOT NULL,
    sheet            text,
    source_ref       text NOT NULL,
    table_no         integer NOT NULL CHECK (table_no >= 1),
    zone_text        text NOT NULL,
    bracket_text     text NOT NULL,
    unit_text        text,
    price_text       text NOT NULL,
    price_value_type text NOT NULL,
    refs             jsonb NOT NULL DEFAULT '{}',
    confidence       numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_ftl_rate (
    extraction_id  uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no        integer NOT NULL CHECK (item_no >= 1),
    load_id        uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file    text NOT NULL,
    sheet          text,
    source_ref     text NOT NULL,
    validity_text  text,
    vehicle_text   text NOT NULL,
    km_band_text   text NOT NULL,
    price_text     text NOT NULL,
    min_price_text text,
    refs           jsonb NOT NULL DEFAULT '{}',
    confidence     numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_part_load_rate (
    extraction_id uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no       integer NOT NULL CHECK (item_no >= 1),
    load_id       uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file   text NOT NULL,
    sheet         text,
    source_ref    text NOT NULL,
    validity_text text,
    km_band_text  text NOT NULL,
    price_text    text NOT NULL,
    refs          jsonb NOT NULL DEFAULT '{}',
    confidence    numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_surcharge (
    extraction_id  uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no        integer NOT NULL CHECK (item_no >= 1),
    load_id        uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file    text NOT NULL,
    sheet          text,
    source_ref     text NOT NULL,
    validity_text  text,
    name_text      text NOT NULL,
    value_text     text NOT NULL,
    unit_text      text,
    basis_text     text,
    condition_text text,
    minimum_text   text,
    refs           jsonb NOT NULL DEFAULT '{}',
    confidence     numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_subcontractor (
    extraction_id uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no       integer NOT NULL CHECK (item_no >= 1),
    load_id       uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file   text NOT NULL,
    sheet         text,
    source_ref    text NOT NULL,
    sub_id_text   text NOT NULL,
    name_text     text NOT NULL,
    areas_text    text NOT NULL,
    refs          jsonb NOT NULL DEFAULT '{}',
    confidence    numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_cost_rate (
    extraction_id uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no       integer NOT NULL CHECK (item_no >= 1),
    load_id       uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file   text NOT NULL,
    sheet         text,
    source_ref    text NOT NULL,
    sub_id_text   text NOT NULL,
    validity_text text,
    zone_text     text NOT NULL,
    bracket_text  text NOT NULL,
    unit_text     text,
    cost_text     text NOT NULL,
    refs          jsonb NOT NULL DEFAULT '{}',
    confidence    numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_ftl_cost (
    extraction_id   uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no         integer NOT NULL CHECK (item_no >= 1),
    load_id         uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file     text NOT NULL,
    sheet           text,
    source_ref      text NOT NULL,
    valid_from_text text NOT NULL,
    valid_to_text   text NOT NULL,
    vehicle_text    text NOT NULL,
    km_band_text    text NOT NULL,
    cost_text       text NOT NULL,
    refs            jsonb NOT NULL DEFAULT '{}',
    confidence      numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_cost_extra (
    extraction_id uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no       integer NOT NULL CHECK (item_no >= 1),
    load_id       uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file   text NOT NULL,
    sheet         text,
    source_ref    text NOT NULL,
    year_text     text NOT NULL,
    name_text     text NOT NULL,
    value_text    text NOT NULL,
    unit_text     text,
    refs          jsonb NOT NULL DEFAULT '{}',
    confidence    numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_toll_rate (
    extraction_id       uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no             integer NOT NULL CHECK (item_no >= 1),
    load_id             uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file         text NOT NULL,
    sheet               text,
    source_ref          text NOT NULL,
    title_text          text,
    validity_text       text,
    weight_class_text   text NOT NULL,
    axles_text          text NOT NULL,
    emission_class_text text NOT NULL,
    co2_class_text      text NOT NULL,
    ct_per_km_text      text NOT NULL,
    refs                jsonb NOT NULL DEFAULT '{}',
    confidence          numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

CREATE TABLE bronze.extracted_contract_term (
    extraction_id uuid NOT NULL REFERENCES ops.extraction_log (extraction_id) ON DELETE RESTRICT,
    item_no       integer NOT NULL CHECK (item_no >= 1),
    load_id       uuid NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    source_file   text NOT NULL,
    sheet         text,
    source_ref    text NOT NULL,
    term          text NOT NULL CHECK (term IN ('CONTRACT_ID', 'CUSTOMER', 'VALIDITY', 'PRICE_BASIS', 'DISCOUNT', 'DIESEL', 'TOLL', 'PAYMENT_TERMS')),
    value_text    text,
    value2_text   text,
    detail_text   text,
    evidence_text text NOT NULL,
    pattern_id    text NOT NULL,
    block_no      integer,
    refs          jsonb NOT NULL DEFAULT '{}',
    confidence    numeric(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (extraction_id, item_no)
);

-- ---------------------------------------------------------------------------
-- Comments
COMMENT ON TABLE bronze.extracted_tariff IS 'One price table found in a price list (title, validity, minimum charge, footnotes).';
COMMENT ON COLUMN bronze.extracted_tariff.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_tariff.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_tariff.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_tariff.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_tariff.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_tariff.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_tariff.table_no IS 'Number of the price table on the sheet (1, 2, ...)';
COMMENT ON COLUMN bronze.extracted_tariff.orientation IS 'Where the zones are: column headers or row labels';
COMMENT ON COLUMN bronze.extracted_tariff.document_title_text IS 'Title of the sheet, e.g. Haustarif Stückgut 2026';
COMMENT ON COLUMN bronze.extracted_tariff.table_title_text IS 'Title right above the table, if any (e.g. Tabelle A – gültig ...)';
COMMENT ON COLUMN bronze.extracted_tariff.validity_text IS 'Validity text nearest above the table';
COMMENT ON COLUMN bronze.extracted_tariff.sheet_validity_text IS 'Validity text of the sheet header';
COMMENT ON COLUMN bronze.extracted_tariff.minimum_text IS 'Minimum charge as written in the footnotes';
COMMENT ON COLUMN bronze.extracted_tariff.footnote_text IS 'All footnotes of the sheet, joined with a vertical bar';
COMMENT ON COLUMN bronze.extracted_tariff.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_tariff.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_tariff_line IS 'One price of a price table: zone, weight bracket, unit hint, price.';
COMMENT ON COLUMN bronze.extracted_tariff_line.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_tariff_line.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_tariff_line.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_tariff_line.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_tariff_line.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_tariff_line.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_tariff_line.table_no IS 'Price table (extracted_tariff.table_no)';
COMMENT ON COLUMN bronze.extracted_tariff_line.zone_text IS 'Zone label, e.g. Zone 7 or Z7 or 7';
COMMENT ON COLUMN bronze.extracted_tariff_line.bracket_text IS 'Weight bracket label, e.g. 2001-2500 or 2.001-2.500 kg';
COMMENT ON COLUMN bronze.extracted_tariff_line.unit_text IS 'Unit hint from an Einheit column or the bracket label, e.g. EUR/100 kg';
COMMENT ON COLUMN bronze.extracted_tariff_line.price_text IS 'Price cell as text, e.g. 15.8, 15,02 or auf Anfrage';
COMMENT ON COLUMN bronze.extracted_tariff_line.price_value_type IS 'Excel value type of the price cell (n number, s text)';
COMMENT ON COLUMN bronze.extracted_tariff_line.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_tariff_line.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_ftl_rate IS 'One full truck load rate: vehicle, distance band, price per km, minimum.';
COMMENT ON COLUMN bronze.extracted_ftl_rate.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_ftl_rate.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_ftl_rate.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_ftl_rate.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_ftl_rate.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_ftl_rate.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_ftl_rate.validity_text IS 'Validity text of the sheet';
COMMENT ON COLUMN bronze.extracted_ftl_rate.vehicle_text IS 'Vehicle, e.g. 40t';
COMMENT ON COLUMN bronze.extracted_ftl_rate.km_band_text IS 'Distance band, e.g. 251-500 km';
COMMENT ON COLUMN bronze.extracted_ftl_rate.price_text IS 'EUR per km';
COMMENT ON COLUMN bronze.extracted_ftl_rate.min_price_text IS 'Minimum price';
COMMENT ON COLUMN bronze.extracted_ftl_rate.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_ftl_rate.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_part_load_rate IS 'One part load rate: distance band, price per loading metre.';
COMMENT ON COLUMN bronze.extracted_part_load_rate.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_part_load_rate.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_part_load_rate.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_part_load_rate.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_part_load_rate.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_part_load_rate.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_part_load_rate.validity_text IS 'Validity text of the sheet';
COMMENT ON COLUMN bronze.extracted_part_load_rate.km_band_text IS 'Distance band';
COMMENT ON COLUMN bronze.extracted_part_load_rate.price_text IS 'EUR per loading metre';
COMMENT ON COLUMN bronze.extracted_part_load_rate.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_part_load_rate.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_surcharge IS 'One row of the surcharge catalogue.';
COMMENT ON COLUMN bronze.extracted_surcharge.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_surcharge.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_surcharge.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_surcharge.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_surcharge.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_surcharge.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_surcharge.validity_text IS 'Validity text of the sheet';
COMMENT ON COLUMN bronze.extracted_surcharge.name_text IS 'Surcharge name, e.g. Hebebühne';
COMMENT ON COLUMN bronze.extracted_surcharge.value_text IS 'Amount or percentage';
COMMENT ON COLUMN bronze.extracted_surcharge.unit_text IS 'Unit, e.g. EUR/Sendung or %';
COMMENT ON COLUMN bronze.extracted_surcharge.basis_text IS 'Calculation basis, e.g. Nettofracht';
COMMENT ON COLUMN bronze.extracted_surcharge.condition_text IS 'Conditions';
COMMENT ON COLUMN bronze.extracted_surcharge.minimum_text IS 'Minimum amount';
COMMENT ON COLUMN bronze.extracted_surcharge.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_surcharge.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_subcontractor IS 'One subcontractor of the cost file.';
COMMENT ON COLUMN bronze.extracted_subcontractor.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_subcontractor.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_subcontractor.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_subcontractor.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_subcontractor.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_subcontractor.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_subcontractor.sub_id_text IS 'Subcontractor id, e.g. SUB1';
COMMENT ON COLUMN bronze.extracted_subcontractor.name_text IS 'Name';
COMMENT ON COLUMN bronze.extracted_subcontractor.areas_text IS 'Postcode areas served, e.g. 7xxxx, 8xxxx';
COMMENT ON COLUMN bronze.extracted_subcontractor.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_subcontractor.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_cost_rate IS 'One groupage purchase price of a subcontractor: zone, bracket, cost.';
COMMENT ON COLUMN bronze.extracted_cost_rate.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_cost_rate.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_cost_rate.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_cost_rate.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_cost_rate.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_cost_rate.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_cost_rate.sub_id_text IS 'Subcontractor id from the sheet name';
COMMENT ON COLUMN bronze.extracted_cost_rate.validity_text IS 'Validity text of the sheet';
COMMENT ON COLUMN bronze.extracted_cost_rate.zone_text IS 'Zone label';
COMMENT ON COLUMN bronze.extracted_cost_rate.bracket_text IS 'Weight bracket label';
COMMENT ON COLUMN bronze.extracted_cost_rate.unit_text IS 'Unit hint, e.g. EUR/100 kg';
COMMENT ON COLUMN bronze.extracted_cost_rate.cost_text IS 'Cost';
COMMENT ON COLUMN bronze.extracted_cost_rate.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_cost_rate.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_ftl_cost IS 'One full truck load purchase price per km.';
COMMENT ON COLUMN bronze.extracted_ftl_cost.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_ftl_cost.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_ftl_cost.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_ftl_cost.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_ftl_cost.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_ftl_cost.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_ftl_cost.valid_from_text IS 'Valid from as written';
COMMENT ON COLUMN bronze.extracted_ftl_cost.valid_to_text IS 'Valid until (end day included) as written';
COMMENT ON COLUMN bronze.extracted_ftl_cost.vehicle_text IS 'Vehicle';
COMMENT ON COLUMN bronze.extracted_ftl_cost.km_band_text IS 'Distance band';
COMMENT ON COLUMN bronze.extracted_ftl_cost.cost_text IS 'EUR per km';
COMMENT ON COLUMN bronze.extracted_ftl_cost.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_ftl_cost.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_cost_extra IS 'One extra cost of the subcontractors (Avis, tail lift, ...).';
COMMENT ON COLUMN bronze.extracted_cost_extra.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_cost_extra.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_cost_extra.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_cost_extra.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_cost_extra.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_cost_extra.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_cost_extra.year_text IS 'Year as written (the sheet gives a year only)';
COMMENT ON COLUMN bronze.extracted_cost_extra.name_text IS 'Service name';
COMMENT ON COLUMN bronze.extracted_cost_extra.value_text IS 'Amount or percentage';
COMMENT ON COLUMN bronze.extracted_cost_extra.unit_text IS 'Unit';
COMMENT ON COLUMN bronze.extracted_cost_extra.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_cost_extra.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_toll_rate IS 'One toll rate of the toll table (PDF).';
COMMENT ON COLUMN bronze.extracted_toll_rate.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_toll_rate.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_toll_rate.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_toll_rate.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_toll_rate.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_toll_rate.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_toll_rate.title_text IS 'Document title';
COMMENT ON COLUMN bronze.extracted_toll_rate.validity_text IS 'Validity sentence';
COMMENT ON COLUMN bronze.extracted_toll_rate.weight_class_text IS 'Weight class';
COMMENT ON COLUMN bronze.extracted_toll_rate.axles_text IS 'Axles';
COMMENT ON COLUMN bronze.extracted_toll_rate.emission_class_text IS 'Emission class';
COMMENT ON COLUMN bronze.extracted_toll_rate.co2_class_text IS 'CO2 class column header';
COMMENT ON COLUMN bronze.extracted_toll_rate.ct_per_km_text IS 'Cent per km';
COMMENT ON COLUMN bronze.extracted_toll_rate.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_toll_rate.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

COMMENT ON TABLE bronze.extracted_contract_term IS 'One term found in a contract by a text pattern, with the sentence as evidence.';
COMMENT ON COLUMN bronze.extracted_contract_term.extraction_id IS 'Extractor run that wrote this row (ops.extraction_log)';
COMMENT ON COLUMN bronze.extracted_contract_term.item_no IS 'Position of the row within this extraction';
COMMENT ON COLUMN bronze.extracted_contract_term.load_id IS 'Loaded file the values come from (ops.load_log)';
COMMENT ON COLUMN bronze.extracted_contract_term.source_file IS 'Source file name';
COMMENT ON COLUMN bronze.extracted_contract_term.sheet IS 'Worksheet (Excel) or page (PDF) of the main value';
COMMENT ON COLUMN bronze.extracted_contract_term.source_ref IS 'Cell address or block number of the main value, e.g. J18 or block 14';
COMMENT ON COLUMN bronze.extracted_contract_term.term IS 'Kind of term';
COMMENT ON COLUMN bronze.extracted_contract_term.value_text IS 'Main value as written, e.g. 8 or 01.01.2026';
COMMENT ON COLUMN bronze.extracted_contract_term.value2_text IS 'Second value, e.g. the validity end or the customer name';
COMMENT ON COLUMN bronze.extracted_contract_term.detail_text IS 'Further value, e.g. the mode FIXED or PERCENT, or the postcode';
COMMENT ON COLUMN bronze.extracted_contract_term.evidence_text IS 'The sentence (paragraph, table row) the value was found in';
COMMENT ON COLUMN bronze.extracted_contract_term.pattern_id IS 'Name of the text pattern that matched';
COMMENT ON COLUMN bronze.extracted_contract_term.block_no IS 'Block (paragraph, line) where the match starts';
COMMENT ON COLUMN bronze.extracted_contract_term.refs IS 'Where each value was found: field -> cell address or block';
COMMENT ON COLUMN bronze.extracted_contract_term.confidence IS 'How certain the extractor is (1 = exact layout or pattern match)';

-- Privileges: the default privileges of V002 apply (ingest_writer inserts, dbt reads).
