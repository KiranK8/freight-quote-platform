-- V011: tariff zone bands and distance cache changes (phase 4).

-- ---------------------------------------------------------------------------
-- Zone bands per tariff, filled from config/business_rules.yaml.
-- A zone covers road km over km_from up to and including km_to: (km_from, km_to].
CREATE TABLE ref.zone_band (
    tariff_id    text     NOT NULL CHECK (tariff_id ~ '^[A-Z][A-Z0-9_]*$'),
    zone         smallint NOT NULL CHECK (zone > 0),
    km_from      integer  NOT NULL CHECK (km_from >= 0),
    km_to        integer,
    valid_from   date     NOT NULL,
    valid_to     date,
    value_status text     NOT NULL DEFAULT 'ASSUMPTION'
                          CHECK (value_status IN ('ASSUMPTION', 'CONFIRMED')),
    source_note  text,
    PRIMARY KEY (tariff_id, zone, valid_from),
    CONSTRAINT zone_band_range CHECK (km_to IS NULL OR km_to > km_from),
    CONSTRAINT zone_band_valid_period CHECK (valid_to IS NULL OR valid_to > valid_from)
);

COMMENT ON TABLE ref.zone_band IS
    'One version of one tariff zone: road km over km_from up to and including km_to. Used when neither end of a shipment is in the depot catchment, and to build the zone map.';
COMMENT ON COLUMN ref.zone_band.tariff_id IS 'Tariff the zones belong to, e.g. STANDARD';
COMMENT ON COLUMN ref.zone_band.zone IS 'Zone number, 1 = shortest distances';
COMMENT ON COLUMN ref.zone_band.km_from IS 'Lower limit in road km, not included';
COMMENT ON COLUMN ref.zone_band.km_to IS 'Upper limit in road km, included; empty = no upper limit';
COMMENT ON COLUMN ref.zone_band.valid_from IS 'First day the band applies';
COMMENT ON COLUMN ref.zone_band.valid_to IS 'First day the band no longer applies; empty = open-ended';
COMMENT ON COLUMN ref.zone_band.value_status IS 'ASSUMPTION (still to be confirmed) or CONFIRMED';
COMMENT ON COLUMN ref.zone_band.source_note IS 'Where the value comes from or who confirmed it';

-- role_api and role_transform read it through the V002 default privileges; stated explicitly.
GRANT SELECT ON ref.zone_band TO role_api, role_transform;

-- ---------------------------------------------------------------------------
-- Distance cache: keep the straight-line km, which depends only on the coordinates.
-- Road km depends on the detour factor valid on the price date, so it is recalculated
-- from straight_km; road_km keeps the value calculated when the row was stored.
ALTER TABLE ref.distance_cache
    ADD COLUMN straight_km numeric(12,3) CHECK (straight_km >= 0);
COMMENT ON COLUMN ref.distance_cache.straight_km IS
    'Straight-line km between the postcode centroids (haversine); independent of business rules';
COMMENT ON COLUMN ref.distance_cache.road_km IS
    'Road km when the row was stored (straight km x detour factor valid then); quotes recalculate it from straight_km with the factor valid on their price date';

-- The quote API calculates new distances and stores them.
GRANT SELECT, INSERT ON ref.distance_cache TO role_api;

-- ---------------------------------------------------------------------------
-- Current-rules view: add the zone bands (same columns as V009).
CREATE OR REPLACE VIEW ref.v_rules_current AS
WITH today AS (SELECT current_date AS d)
SELECT 'conversion_rule' AS rule_table, c.rule_code, trim_scale(c.value)::text AS value, c.unit,
       c.valid_from, c.valid_to, c.value_status, c.source_note
FROM ref.conversion_rule c, today
WHERE c.valid_from <= today.d AND (c.valid_to IS NULL OR today.d < c.valid_to)
UNION ALL
SELECT 'service_type_rule', s.service_type || '.' || x.code, x.value, x.unit,
       s.valid_from, s.valid_to, s.value_status, s.source_note
FROM ref.service_type_rule s, today,
     LATERAL (VALUES ('MAX_CHARGEABLE_KG', trim_scale(s.max_chargeable_kg)::text, 'kg'),
                     ('MAX_LDM', trim_scale(s.max_ldm)::text, 'ldm'),
                     ('PRIORITY', s.priority::text, NULL)) AS x(code, value, unit)
WHERE s.valid_from <= today.d AND (s.valid_to IS NULL OR today.d < s.valid_to)
UNION ALL
SELECT 'margin_policy', m.service_type || '.' || x.code, x.value, x.unit,
       m.valid_from, m.valid_to, m.value_status, m.source_note
FROM ref.margin_policy m, today,
     LATERAL (VALUES ('MIN_MARGIN_PCT', trim_scale(m.min_margin_pct)::text, '%'),
                     ('MAX_AUTO_QUOTE_EUR', trim_scale(m.max_auto_quote_eur)::text, 'EUR'),
                     ('APPROVAL_ROLE', m.approval_role, NULL)) AS x(code, value, unit)
WHERE m.valid_from <= today.d AND (m.valid_to IS NULL OR today.d < m.valid_to)
UNION ALL
SELECT 'vat_rate', v.country, trim_scale(v.rate)::text, '%',
       v.valid_from, v.valid_to, v.value_status, v.source_note
FROM ref.vat_rate v, today
WHERE v.valid_from <= today.d AND (v.valid_to IS NULL OR today.d < v.valid_to)
UNION ALL
SELECT 'history_rule', x.code, x.value, x.unit,
       h.valid_from, h.valid_to, h.value_status, h.source_note
FROM ref.history_rule h, today,
     LATERAL (VALUES ('RULE_ID', h.rule_id, NULL),
                     ('LOOKBACK_MONTHS', h.lookback_months::text, 'months'),
                     ('MIN_SHIPMENTS', h.min_shipments::text, 'shipments'),
                     ('LOW_PERCENTILE', trim_scale(h.low_percentile)::text, 'percentile'),
                     ('HIGH_PERCENTILE', trim_scale(h.high_percentile)::text, 'percentile'),
                     ('COMPARE_MEASURE', h.compare_measure, NULL)) AS x(code, value, unit)
WHERE h.valid_from <= today.d AND (h.valid_to IS NULL OR today.d < h.valid_to)
UNION ALL
SELECT 'quote_settings', q.key, q.value, NULL,
       NULL::date, NULL::date, q.value_status, q.source_note
FROM ref.quote_settings q
UNION ALL
SELECT 'zone_band', z.tariff_id || '.ZONE_' || z.zone,
       z.km_from || '-' || coalesce(z.km_to::text, 'open'), 'km',
       z.valid_from, z.valid_to, z.value_status, z.source_note
FROM ref.zone_band z, today
WHERE z.valid_from <= today.d AND (z.valid_to IS NULL OR today.d < z.valid_to);

COMMENT ON VIEW ref.v_rules_current IS
    'Every business rule value valid today (Europe/Berlin), one row per rule_table and rule_code, with its status and source. Zone bands show (km_from, km_to].';
