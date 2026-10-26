-- V001: extensions and the seven schemas of the data platform.

-- Similarity search on text (fuzzy matching of customer and place names).
CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- Case-insensitive text type (e-mail addresses and domains).
CREATE EXTENSION IF NOT EXISTS citext;
-- Hash and random functions (SHA-256, random tokens).
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ops already exists (created by scripts/migrate.py for ops.schema_migration).
CREATE SCHEMA IF NOT EXISTS ops;
CREATE SCHEMA bronze;
CREATE SCHEMA silver;
CREATE SCHEMA ref;
CREATE SCHEMA quote;
CREATE SCHEMA app;
CREATE SCHEMA gold;

COMMENT ON SCHEMA ops IS
    'Operations: migration history, load audit, scheduled run summaries, watermarks and items waiting for human review.';
COMMENT ON SCHEMA bronze IS
    'Raw data exactly as received, all source columns as text, append-only. Owned by SQL migrations; filled by ingestion.';
COMMENT ON SCHEMA silver IS
    'Cleaned, typed and de-duplicated data built from bronze. Owned by dbt models (phase 6).';
COMMENT ON SCHEMA ref IS
    'Reference data and business rules used by the pricing engine. Settings tables owned by SQL migrations, the rest by dbt seeds and models.';
COMMENT ON SCHEMA quote IS
    'Freight requests (RFQ), quotes, quote lines, events and outcomes. Owned by SQL migrations; written by the quote API.';
COMMENT ON SCHEMA app IS
    'Website users, customer e-mail domains and saved addresses. Owned by SQL migrations; written by the quote API.';
COMMENT ON SCHEMA gold IS
    'Reporting tables (facts and dimensions) for Power BI. Owned by dbt models (phase 12).';
