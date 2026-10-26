-- V002: group roles and privileges (least privilege per component).
--
-- Group roles cannot log in; login users (scripts/create_db_users.py) inherit them:
--   role_ingest    <- ingest_writer   Python loaders
--   role_transform <- dbt_runner      dbt (runs as role_transform, so dbt objects belong to it)
--   role_api       <- api_user        quote API
--   role_report    <- report_reader   Power BI
--
-- Schema-wide rules are set here with ALTER DEFAULT PRIVILEGES, so they also apply to
-- tables created by later migrations. Rights on single tables are granted in the
-- migration that creates the table (V003 ops.load_log, V003 ops.review_queue,
-- V004 bronze.raw_rfq_request, V006 app.saved_address, V007 quote.quote_no_seq).

-- Roles exist once per server, so create them only if they are missing.
DO $$
DECLARE
    r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['role_ingest', 'role_transform', 'role_api', 'role_report'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', r);
        END IF;
    END LOOP;
END
$$;

COMMENT ON ROLE role_ingest IS 'Group role for Python loaders: insert and read bronze, write ops.load_log.';
COMMENT ON ROLE role_transform IS 'Group role for dbt: read bronze and ref settings, create and replace tables in silver, ref and gold.';
COMMENT ON ROLE role_api IS 'Group role for the quote API: read ref, read and write quote and app, insert raw requests and review items.';
COMMENT ON ROLE role_report IS 'Group role for reporting: read gold only.';

-- Database level: nobody may connect unless granted.
DO $$
BEGIN
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format(
        'GRANT CONNECT ON DATABASE %I TO role_ingest, role_transform, role_api, role_report',
        current_database()
    );
    -- dbt uses temporary tables for incremental models.
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO role_transform', current_database());
END
$$;

-- Nobody except the admin may create objects in the public schema.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Schema access ("may look inside").
GRANT USAGE ON SCHEMA bronze, ops TO role_ingest;
GRANT USAGE ON SCHEMA bronze TO role_transform;
GRANT USAGE, CREATE ON SCHEMA silver, ref, gold TO role_transform;
GRANT USAGE ON SCHEMA ref, quote, app TO role_api;
GRANT USAGE ON SCHEMA bronze, ops TO role_api;  -- only for the two single-table grants
GRANT USAGE ON SCHEMA gold TO role_report;

-- Tables created by migrations (owned by the admin user running this file).
ALTER DEFAULT PRIVILEGES IN SCHEMA bronze GRANT SELECT, INSERT ON TABLES TO role_ingest;
ALTER DEFAULT PRIVILEGES IN SCHEMA bronze GRANT SELECT ON TABLES TO role_transform;
ALTER DEFAULT PRIVILEGES IN SCHEMA ref GRANT SELECT ON TABLES TO role_api, role_transform;
ALTER DEFAULT PRIVILEGES IN SCHEMA quote GRANT SELECT, INSERT, UPDATE ON TABLES TO role_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT SELECT, INSERT, UPDATE ON TABLES TO role_api;

-- Tables and views created later by dbt (owned by role_transform).
ALTER DEFAULT PRIVILEGES FOR ROLE role_transform IN SCHEMA ref
    GRANT SELECT ON TABLES TO role_api;
ALTER DEFAULT PRIVILEGES FOR ROLE role_transform IN SCHEMA gold
    GRANT SELECT ON TABLES TO role_report;
