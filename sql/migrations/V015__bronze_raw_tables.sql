-- V015: bronze level 1 ("faithful raw") for all phase 6 sources.
--
-- Row files (CSV, fixed width) keep one row per file row with one text column per field
-- (the source catalogue config/sources.yaml maps file columns to these names; raw_payload
-- keeps the original row). Excel files are stored cell by cell, Word and PDF files
-- paragraph by paragraph (or line by line) plus every table cell: the layout is not
-- interpreted on the way in. Everything stays text; append-only.
--
-- Five phase-2 tables do not fit this design and are replaced. They were never filled;
-- the drop refuses to run if any of them holds a row.

DO $$
DECLARE
    t text;
    n bigint;
BEGIN
    FOREACH t IN ARRAY ARRAY['raw_contract_text', 'raw_tariff_excel', 'raw_ftl_rate',
                             'raw_surcharge', 'raw_toll_rate'] LOOP
        EXECUTE format('SELECT count(*) FROM bronze.%I', t) INTO n;
        IF n > 0 THEN
            RAISE EXCEPTION 'bronze.% holds % row(s); not dropped', t, n;
        END IF;
    END LOOP;
END
$$;

DROP TABLE bronze.raw_contract_text;   -- -> bronze.raw_document_block
DROP TABLE bronze.raw_tariff_excel;    -- -> bronze.raw_excel_cell
DROP TABLE bronze.raw_ftl_rate;        -- -> bronze.raw_excel_cell
DROP TABLE bronze.raw_surcharge;       -- -> bronze.raw_excel_cell
DROP TABLE bronze.raw_toll_rate;       -- -> bronze.raw_document_block

-- ---------------------------------------------------------------------------
-- Row files: more columns found in the delivered files
ALTER TABLE bronze.raw_customer
    ADD COLUMN customer_group text,
    ADD COLUMN credit_limit   text,
    ADD COLUMN status         text;

ALTER TABLE bronze.raw_shipment_history
    ADD COLUMN service_level text,
    ADD COLUMN packaging     text,
    ADD COLUMN volume        text,
    ADD COLUMN chargeable_kg text,
    ADD COLUMN zone          text,
    ADD COLUMN discount      text,
    ADD COLUMN insurance     text;

CREATE TABLE bronze.raw_invoice (
    invoice_no   text,
    invoice_date text,
    customer_no  text,
    shipment_no  text,
    net          text,
    vat          text,
    gross        text,
    load_id      uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts      timestamptz NOT NULL DEFAULT now(),
    source_file  text        NOT NULL,
    file_hash    char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number   integer     NOT NULL CHECK (row_number >= 1),
    raw_payload  jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

CREATE TABLE bronze.raw_diesel_floater_band (
    price_from    text,
    price_to      text,
    surcharge_pct text,
    load_id       uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts       timestamptz NOT NULL DEFAULT now(),
    source_file   text        NOT NULL,
    file_hash     char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number    integer     NOT NULL CHECK (row_number >= 1),
    raw_payload   jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

-- ---------------------------------------------------------------------------
-- Excel files: every non-empty cell
CREATE TABLE bronze.raw_excel_cell (
    sheet         text        NOT NULL,
    cell_ref      text        NOT NULL,
    row_idx       integer     NOT NULL CHECK (row_idx >= 1),
    col_idx       integer     NOT NULL CHECK (col_idx >= 1),
    raw_value     text        NOT NULL,
    value_type    text        NOT NULL CHECK (value_type IN ('n', 's', 'd', 'b', 'f')),
    number_format text,
    merged_range  text,
    load_id       uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts       timestamptz NOT NULL DEFAULT now(),
    source_file   text        NOT NULL,
    file_hash     char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number    integer     NOT NULL CHECK (row_number >= 1),
    raw_payload   jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number)
);

-- Word and PDF files: every paragraph, PDF text line and table cell
CREATE TABLE bronze.raw_document_block (
    page        integer     NOT NULL CHECK (page >= 1),
    block_no    integer     NOT NULL CHECK (block_no >= 1),
    block_type  text        NOT NULL CHECK (block_type IN ('HEADING', 'PARAGRAPH', 'LINE', 'TABLE_CELL')),
    style       text,
    text        text        NOT NULL,
    table_no    integer     CHECK (table_no >= 1),
    table_row   integer     CHECK (table_row >= 1),
    table_col   integer     CHECK (table_col >= 1),
    load_id     uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    load_ts     timestamptz NOT NULL DEFAULT now(),
    source_file text        NOT NULL,
    file_hash   char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    row_number  integer     NOT NULL CHECK (row_number >= 1),
    raw_payload jsonb       NOT NULL,
    PRIMARY KEY (load_id, row_number),
    CONSTRAINT raw_document_block_table_cell CHECK (
        (block_type = 'TABLE_CELL') = (table_no IS NOT NULL AND table_row IS NOT NULL AND table_col IS NOT NULL))
);

-- ---------------------------------------------------------------------------
-- Comments
COMMENT ON TABLE bronze.raw_customer IS
    'Customer master data exports (new ERP CSV and old system fixed width); one row per file row, all columns as text.';
COMMENT ON COLUMN bronze.raw_customer.customer_group IS 'Customer group as delivered (e.g. INDUSTRY, old code IND)';
COMMENT ON COLUMN bronze.raw_customer.credit_limit IS 'Credit limit as delivered';
COMMENT ON COLUMN bronze.raw_customer.status IS 'Status as delivered (aktiv, inaktiv, gesperrt; old A, I, S)';

COMMENT ON TABLE bronze.raw_shipment_history IS
    'Past shipments with the amounts charged (old fixed-width and new CSV layout); one row per file row.';
COMMENT ON COLUMN bronze.raw_shipment_history.service_level IS 'Service level as delivered (Standard, Express; old STD, EXP)';
COMMENT ON COLUMN bronze.raw_shipment_history.packaging IS 'Packaging as delivered (Europalette; old EP)';
COMMENT ON COLUMN bronze.raw_shipment_history.volume IS 'Volume in m3 as delivered';
COMMENT ON COLUMN bronze.raw_shipment_history.chargeable_kg IS 'Chargeable weight as delivered';
COMMENT ON COLUMN bronze.raw_shipment_history.zone IS 'Tariff zone as delivered';
COMMENT ON COLUMN bronze.raw_shipment_history.discount IS 'Discount amount as delivered (negative in the new layout)';
COMMENT ON COLUMN bronze.raw_shipment_history.insurance IS 'Insurance amount as delivered';

COMMENT ON TABLE bronze.raw_invoice IS 'Invoice lines (one per shipment); one row per file row, all columns as text.';
COMMENT ON COLUMN bronze.raw_invoice.invoice_no IS 'Invoice number';
COMMENT ON COLUMN bronze.raw_invoice.invoice_date IS 'Invoice date as delivered';
COMMENT ON COLUMN bronze.raw_invoice.customer_no IS 'Customer number';
COMMENT ON COLUMN bronze.raw_invoice.shipment_no IS 'Shipment number';
COMMENT ON COLUMN bronze.raw_invoice.net IS 'Net amount as delivered';
COMMENT ON COLUMN bronze.raw_invoice.vat IS 'VAT amount as delivered';
COMMENT ON COLUMN bronze.raw_invoice.gross IS 'Gross amount as delivered';

COMMENT ON TABLE bronze.raw_diesel_floater_band IS 'Diesel floater table: price band -> surcharge percentage; one row per file row.';
COMMENT ON COLUMN bronze.raw_diesel_floater_band.price_from IS 'Diesel price from (included), as delivered';
COMMENT ON COLUMN bronze.raw_diesel_floater_band.price_to IS 'Diesel price up to (excluded), as delivered';
COMMENT ON COLUMN bronze.raw_diesel_floater_band.surcharge_pct IS 'Surcharge in percent, as delivered';

COMMENT ON TABLE bronze.raw_excel_cell IS
    'Every non-empty cell of every loaded Excel file (price lists, rates, surcharges, costs). The layout is interpreted later by the extractors.';
COMMENT ON COLUMN bronze.raw_excel_cell.sheet IS 'Worksheet name';
COMMENT ON COLUMN bronze.raw_excel_cell.cell_ref IS 'Cell address, e.g. J18';
COMMENT ON COLUMN bronze.raw_excel_cell.row_idx IS 'Row number (1 = first row)';
COMMENT ON COLUMN bronze.raw_excel_cell.col_idx IS 'Column number (1 = column A)';
COMMENT ON COLUMN bronze.raw_excel_cell.raw_value IS 'Cell value as text exactly as stored (numbers with a dot, e.g. 15.8)';
COMMENT ON COLUMN bronze.raw_excel_cell.value_type IS 'n number, s text, d date, b true/false, f formula';
COMMENT ON COLUMN bronze.raw_excel_cell.number_format IS 'Excel number format of the cell, e.g. #,##0.00';
COMMENT ON COLUMN bronze.raw_excel_cell.merged_range IS 'Merged range the cell starts, e.g. A4:J4; empty if not merged';

COMMENT ON TABLE bronze.raw_document_block IS
    'Every paragraph (Word), text line (PDF) and table cell of every loaded document (contracts, toll table).';
COMMENT ON COLUMN bronze.raw_document_block.page IS 'Page (PDF); 1 for Word files';
COMMENT ON COLUMN bronze.raw_document_block.block_no IS 'Position of the paragraph, line or table in the document';
COMMENT ON COLUMN bronze.raw_document_block.block_type IS 'HEADING, PARAGRAPH (Word), LINE (PDF) or TABLE_CELL';
COMMENT ON COLUMN bronze.raw_document_block.style IS 'Word paragraph style, e.g. Heading 2';
COMMENT ON COLUMN bronze.raw_document_block.text IS 'Text exactly as extracted';
COMMENT ON COLUMN bronze.raw_document_block.table_no IS 'Table number in the document (table cells only)';
COMMENT ON COLUMN bronze.raw_document_block.table_row IS 'Row in the table (1 = first row)';
COMMENT ON COLUMN bronze.raw_document_block.table_col IS 'Column in the table (1 = first column)';

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['raw_invoice', 'raw_diesel_floater_band', 'raw_excel_cell',
                             'raw_document_block'] LOOP
        EXECUTE format('COMMENT ON COLUMN bronze.%I.load_id IS %L', t,
                       'Load attempt that wrote this row (ops.load_log)');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.load_ts IS %L', t, 'When the row was written');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.source_file IS %L', t, 'Source file name');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.file_hash IS %L', t, 'SHA-256 of the source file');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.row_number IS %L', t,
                       'Position of the row (cell, block) in the source file');
        EXECUTE format('COMMENT ON COLUMN bronze.%I.raw_payload IS %L', t,
                       'The complete original row, cell or block as JSON');
    END LOOP;
END
$$;
-- Privileges: the default privileges of V002 apply (ingest_writer inserts, dbt reads).
