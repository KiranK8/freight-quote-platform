-- V013: cached distances remember which postcode load they were computed from.
-- A cache row computed from an older GeoNames load (other coordinates) is treated as a
-- miss by pricing_engine/geo.py: recomputed and overwritten. The current load is published
-- by the dbt model ref.postal_code_source.

ALTER TABLE ref.distance_cache
    ADD COLUMN postcode_load_id uuid REFERENCES ops.load_log (load_id) ON DELETE RESTRICT;

COMMENT ON COLUMN ref.distance_cache.postcode_load_id IS
    'GeoNames load (ops.load_log) whose postcode coordinates were used; a row from an older load is recomputed and overwritten';

-- Overwriting a stale row is an UPDATE (INSERT ... ON CONFLICT DO UPDATE).
GRANT UPDATE ON ref.distance_cache TO role_api;
