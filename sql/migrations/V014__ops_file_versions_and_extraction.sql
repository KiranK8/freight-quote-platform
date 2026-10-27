-- V014: logical file identity and versions, extraction log, review queue keys (phase 6).
--
-- A source file has a logical identity (source + period or key, e.g. "shipments:2025-05").
-- The first load of a logical file is version 1; a file with new content (new SHA-256)
-- for the same logical file becomes version 2, and so on. Silver uses the latest version
-- only; older versions stay in bronze. Identical content under any name is skipped
-- (SKIPPED_DUPLICATE). Files that match no source are logged as UNKNOWN_FILE.

-- ---------------------------------------------------------------------------
-- ops.load_log: identity, version and how the file was read
ALTER TABLE ops.load_log
    ADD COLUMN source_name   text,
    ADD COLUMN logical_key   text,
    ADD COLUMN file_version  integer CHECK (file_version >= 1),
    ADD COLUMN file_size     bigint  CHECK (file_size >= 0),
    ADD COLUMN number_locale text    CHECK (number_locale IN ('de', 'iso')),
    ADD COLUMN reader        text,
    ADD COLUMN finished_ts   timestamptz;

ALTER TABLE ops.load_log DROP CONSTRAINT load_log_source_type_check;
ALTER TABLE ops.load_log ADD CONSTRAINT load_log_source_type_check CHECK (source_type IN (
    'CUSTOMER', 'CONTRACT', 'TARIFF', 'RATE', 'SURCHARGE', 'DIESEL_INDEX', 'DIESEL_FLOATER',
    'TOLL_RATE', 'COST_RATE', 'SHIPMENT_HISTORY', 'INVOICE', 'POSTAL_CODE', 'CONFIG', 'UNKNOWN'));

ALTER TABLE ops.load_log DROP CONSTRAINT load_log_status_check;
ALTER TABLE ops.load_log ADD CONSTRAINT load_log_status_check CHECK (status IN (
    'STARTED', 'SUCCESS', 'FAILED', 'SKIPPED_DUPLICATE', 'UNKNOWN_FILE'));

-- One successful load per version of a logical file.
CREATE UNIQUE INDEX ux_load_log_logical_version
    ON ops.load_log (logical_key, file_version) WHERE status = 'SUCCESS';

-- The GeoNames file loaded in phase 4 becomes version 1 of logical file "geonames:DE".
UPDATE ops.load_log
SET source_name = 'geonames', logical_key = 'geonames:DE', file_version = 1,
    number_locale = 'iso', reader = 'geonames_zip'
WHERE source_type = 'POSTAL_CODE' AND status = 'SUCCESS';
UPDATE ops.load_log
SET source_name = 'geonames', logical_key = 'geonames:DE'
WHERE source_type = 'POSTAL_CODE' AND status <> 'SUCCESS';

COMMENT ON COLUMN ops.load_log.source_name IS 'Source in config/sources.yaml, e.g. shipments_new; empty for CONFIG loads';
COMMENT ON COLUMN ops.load_log.logical_key IS 'Logical file identity: source and period or key, e.g. shipments:2025-05';
COMMENT ON COLUMN ops.load_log.file_version IS 'Version of the logical file (1, 2, ...); set for SUCCESS loads';
COMMENT ON COLUMN ops.load_log.file_size IS 'File size in bytes';
COMMENT ON COLUMN ops.load_log.number_locale IS 'How numbers in this file are written: de (1.500,50) or iso (1500.50); from config/sources.yaml';
COMMENT ON COLUMN ops.load_log.reader IS 'Reader used: csv, fixed_width, xlsx_cells, docx_text, pdf_text_tables, geonames_zip';
COMMENT ON COLUMN ops.load_log.finished_ts IS 'When the load ended';
COMMENT ON COLUMN ops.load_log.status IS
    'Result: STARTED, SUCCESS, FAILED, SKIPPED_DUPLICATE (same content loaded before), UNKNOWN_FILE (matches no source)';
COMMENT ON INDEX ops.ux_load_log_logical_version IS 'Each version of a logical file is loaded successfully once';

-- Every successful file version; is_latest marks the one silver uses.
CREATE VIEW ops.v_file_version AS
SELECT
    load_id,
    source_name,
    source_type,
    logical_key,
    file_version,
    file_name,
    file_hash,
    file_size,
    number_locale,
    reader,
    load_ts,
    file_version = max(file_version) OVER (PARTITION BY logical_key) AS is_latest
FROM ops.load_log
WHERE status = 'SUCCESS' AND logical_key IS NOT NULL;

COMMENT ON VIEW ops.v_file_version IS
    'One row per successfully loaded file version; is_latest = the version silver uses (older versions stay in bronze).';

-- ---------------------------------------------------------------------------
-- ops.extraction_log: one run of one layout extractor on one loaded file
CREATE TABLE ops.extraction_log (
    extraction_id     uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    load_id           uuid        NOT NULL REFERENCES ops.load_log (load_id) ON DELETE RESTRICT,
    extractor         text        NOT NULL,
    extractor_version text        NOT NULL,
    status            text        NOT NULL DEFAULT 'STARTED'
                                  CHECK (status IN ('STARTED', 'SUCCESS', 'FAILED')),
    rows_extracted    integer     CHECK (rows_extracted >= 0),
    message           text,
    extracted_at      timestamptz NOT NULL DEFAULT now()
);
-- An extractor version runs successfully once per loaded file (idempotent extraction).
CREATE UNIQUE INDEX ux_extraction_log_success
    ON ops.extraction_log (load_id, extractor, extractor_version) WHERE status = 'SUCCESS';

COMMENT ON TABLE ops.extraction_log IS
    'One run of one layout extractor (ingestion/extractors) on one loaded file. A new extractor version extracts again; silver uses the latest successful version.';
COMMENT ON COLUMN ops.extraction_log.extraction_id IS 'Unique id of this run; copied to every extracted row';
COMMENT ON COLUMN ops.extraction_log.load_id IS 'Loaded file the extractor read (ops.load_log)';
COMMENT ON COLUMN ops.extraction_log.extractor IS 'Extractor name, e.g. tariff, contract';
COMMENT ON COLUMN ops.extraction_log.extractor_version IS 'Version of the extractor code; a change extracts again';
COMMENT ON COLUMN ops.extraction_log.status IS 'STARTED, SUCCESS or FAILED';
COMMENT ON COLUMN ops.extraction_log.rows_extracted IS 'Number of extracted rows';
COMMENT ON COLUMN ops.extraction_log.message IS 'Error text or remark';
COMMENT ON COLUMN ops.extraction_log.extracted_at IS 'When the extraction ran';

-- ---------------------------------------------------------------------------
-- ops.review_queue: more entity kinds, one item per entity + id + reason
ALTER TABLE ops.review_queue DROP CONSTRAINT review_queue_entity_check;
ALTER TABLE ops.review_queue ADD CONSTRAINT review_queue_entity_check CHECK (entity IN (
    'RFQ', 'QUOTE', 'TARIFF', 'CUSTOMER', 'SHIPMENT', 'OTHER', 'CONTRACT', 'INVOICE',
    'SURCHARGE', 'RATE', 'COST', 'FILE'));
ALTER TABLE ops.review_queue ADD COLUMN last_seen_at timestamptz;
CREATE UNIQUE INDEX ux_review_queue_item ON ops.review_queue (entity, entity_id, reason_code);

COMMENT ON COLUMN ops.review_queue.last_seen_at IS
    'Last pipeline run that still found the problem (scripts/sync_review_queue.py)';
COMMENT ON INDEX ops.ux_review_queue_item IS
    'One review item per entity, entity id and reason; a repeated sync updates it instead of adding a duplicate';

-- ---------------------------------------------------------------------------
-- Privileges
-- Loaders and extractors (ingest_writer): file versions, extraction log, pipeline summary.
GRANT SELECT ON ops.v_file_version TO role_ingest, role_transform;
GRANT SELECT, INSERT, UPDATE ON ops.extraction_log TO role_ingest;
GRANT SELECT, INSERT, UPDATE ON ops.run_summary TO role_ingest;
-- dbt (dbt_runner) reads the logs for lineage; the review sync (also dbt_runner) writes the queue.
GRANT USAGE ON SCHEMA ops TO role_transform;
GRANT SELECT ON ops.load_log, ops.extraction_log TO role_transform;
GRANT SELECT, INSERT, UPDATE ON ops.review_queue TO role_transform;
DO $$
BEGIN
    EXECUTE format('GRANT USAGE ON SEQUENCE %s TO role_transform',
                   pg_get_serial_sequence('ops.review_queue', 'item_id'));
END
$$;
