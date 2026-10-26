-- V003: operations tables in schema ops.
-- ops.schema_migration already exists (created by scripts/migrate.py); only comments here.

COMMENT ON TABLE ops.schema_migration IS
    'One row per migration file applied to this database. Written by scripts/migrate.py.';
COMMENT ON COLUMN ops.schema_migration.version IS 'Migration number from the file name (V007 = 7)';
COMMENT ON COLUMN ops.schema_migration.name IS 'Descriptive part of the file name, e.g. quote_tables';
COMMENT ON COLUMN ops.schema_migration.checksum IS 'SHA-256 of the file content; detects edits after applying';
COMMENT ON COLUMN ops.schema_migration.applied_at IS 'When the migration was applied';
COMMENT ON COLUMN ops.schema_migration.applied_by IS 'Database user that applied it';
COMMENT ON COLUMN ops.schema_migration.duration_ms IS 'How long the migration took, in milliseconds';

-- ---------------------------------------------------------------------------
CREATE TABLE ops.load_log (
    load_id     uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    file_name   text        NOT NULL,
    file_hash   char(64)    NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
    source_type text        NOT NULL CHECK (source_type IN (
                                'CUSTOMER', 'CONTRACT_TEXT', 'TARIFF_EXCEL', 'FTL_RATE',
                                'SURCHARGE', 'SHIPMENT_HISTORY', 'DIESEL_INDEX', 'TOLL_RATE',
                                'POSTAL_CODE')),
    rows_loaded integer     CHECK (rows_loaded >= 0),
    status      text        NOT NULL DEFAULT 'STARTED'
                            CHECK (status IN ('STARTED', 'SUCCESS', 'FAILED', 'SKIPPED_DUPLICATE')),
    message     text,
    load_ts     timestamptz NOT NULL DEFAULT now()
);
-- The same file content can be loaded successfully only once (idempotent loads).
CREATE UNIQUE INDEX ux_load_log_success_file_hash
    ON ops.load_log (file_hash) WHERE status = 'SUCCESS';

COMMENT ON TABLE ops.load_log IS
    'One attempt to load one source file into bronze. A file hash can have at most one SUCCESS row.';
COMMENT ON COLUMN ops.load_log.load_id IS 'Unique id of this load attempt; copied to every bronze row it writes';
COMMENT ON COLUMN ops.load_log.file_name IS 'Name of the source file';
COMMENT ON COLUMN ops.load_log.file_hash IS 'SHA-256 of the file content; identifies the same file under any name';
COMMENT ON COLUMN ops.load_log.source_type IS 'Kind of source; decides the target bronze table';
COMMENT ON COLUMN ops.load_log.rows_loaded IS 'Number of rows written; empty while the load is running';
COMMENT ON COLUMN ops.load_log.status IS 'Result of the load: STARTED, SUCCESS, FAILED, SKIPPED_DUPLICATE';
COMMENT ON COLUMN ops.load_log.message IS 'Error text or remark';
COMMENT ON COLUMN ops.load_log.load_ts IS 'When the load started';

GRANT SELECT, INSERT, UPDATE ON ops.load_log TO role_ingest;

-- ---------------------------------------------------------------------------
CREATE TABLE ops.review_queue (
    item_id     bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entity      text        NOT NULL
                            CHECK (entity IN ('RFQ', 'QUOTE', 'TARIFF', 'CUSTOMER', 'SHIPMENT', 'OTHER')),
    entity_id   text        NOT NULL,
    reason_code text        NOT NULL CHECK (reason_code ~ '^[A-Z][A-Z0-9_]*$'),
    detail      jsonb       NOT NULL DEFAULT '{}',
    created_at  timestamptz NOT NULL DEFAULT now(),
    assigned_to text,
    resolved_at timestamptz,
    resolution  text,
    CONSTRAINT review_queue_resolved_together CHECK ((resolved_at IS NULL) = (resolution IS NULL))
);

COMMENT ON TABLE ops.review_queue IS 'One item that needs a human decision.';
COMMENT ON COLUMN ops.review_queue.item_id IS 'Running number of the review item';
COMMENT ON COLUMN ops.review_queue.entity IS 'Kind of record that needs review';
COMMENT ON COLUMN ops.review_queue.entity_id IS 'Id of that record (e.g. rfq id or quote id)';
COMMENT ON COLUMN ops.review_queue.reason_code IS 'Why it needs review, e.g. ABOVE_AUTO_LIMIT, UNKNOWN_PLZ';
COMMENT ON COLUMN ops.review_queue.detail IS 'Additional facts for the reviewer';
COMMENT ON COLUMN ops.review_queue.created_at IS 'When the item was created';
COMMENT ON COLUMN ops.review_queue.assigned_to IS 'User id of the person handling it';
COMMENT ON COLUMN ops.review_queue.resolved_at IS 'When it was resolved; empty = open';
COMMENT ON COLUMN ops.review_queue.resolution IS 'What was decided';

GRANT INSERT ON ops.review_queue TO role_api;

-- ---------------------------------------------------------------------------
CREATE TABLE ops.watermark (
    source     text        PRIMARY KEY,
    last_value text        NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE ops.watermark IS 'One incremental data source and the last position processed.';
COMMENT ON COLUMN ops.watermark.source IS 'Name of the incremental source, e.g. rfq_request';
COMMENT ON COLUMN ops.watermark.last_value IS 'Last processed position (timestamp or id as text)';
COMMENT ON COLUMN ops.watermark.updated_at IS 'When the watermark was last moved';

-- ---------------------------------------------------------------------------
CREATE TABLE ops.run_summary (
    run_id   text        NOT NULL,
    dag      text        NOT NULL,
    started  timestamptz NOT NULL DEFAULT now(),
    finished timestamptz,
    files    integer     NOT NULL DEFAULT 0 CHECK (files >= 0),
    rfqs     integer     NOT NULL DEFAULT 0 CHECK (rfqs >= 0),
    quotes   integer     NOT NULL DEFAULT 0 CHECK (quotes >= 0),
    failures integer     NOT NULL DEFAULT 0 CHECK (failures >= 0),
    status   text        NOT NULL DEFAULT 'RUNNING'
                         CHECK (status IN ('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED')),
    PRIMARY KEY (dag, run_id),
    CONSTRAINT run_summary_finished_after_start CHECK (finished IS NULL OR finished >= started)
);

COMMENT ON TABLE ops.run_summary IS 'One run of one scheduled workflow (Airflow DAG).';
COMMENT ON COLUMN ops.run_summary.run_id IS 'Run id given by the scheduler (unique per DAG)';
COMMENT ON COLUMN ops.run_summary.dag IS 'Name of the workflow';
COMMENT ON COLUMN ops.run_summary.started IS 'Start time';
COMMENT ON COLUMN ops.run_summary.finished IS 'End time; empty while running';
COMMENT ON COLUMN ops.run_summary.files IS 'Files processed';
COMMENT ON COLUMN ops.run_summary.rfqs IS 'Freight requests processed';
COMMENT ON COLUMN ops.run_summary.quotes IS 'Quotes created';
COMMENT ON COLUMN ops.run_summary.failures IS 'Failed items';
COMMENT ON COLUMN ops.run_summary.status IS 'Overall result: RUNNING, SUCCESS, PARTIAL, FAILED';
