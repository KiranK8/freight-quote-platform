-- V009: business rule tables, value status and the current-rules view (phase 3).
-- Rule values are filled from config/*.yaml by scripts/load_business_rules.py.
-- Validity periods are half-open [valid_from, valid_to): start day included, end day excluded.

-- ---------------------------------------------------------------------------
-- ops.load_log also records configuration loads.
ALTER TABLE ops.load_log DROP CONSTRAINT load_log_source_type_check;
ALTER TABLE ops.load_log ADD CONSTRAINT load_log_source_type_check CHECK (source_type IN (
    'CUSTOMER', 'CONTRACT_TEXT', 'TARIFF_EXCEL', 'FTL_RATE', 'SURCHARGE', 'SHIPMENT_HISTORY',
    'DIESEL_INDEX', 'TOLL_RATE', 'POSTAL_CODE', 'CONFIG'));
COMMENT ON TABLE ops.load_log IS
    'One attempt to load one source file into bronze, or one load of the configuration files into ref (source_type CONFIG). A file hash can have at most one SUCCESS row.';
COMMENT ON COLUMN ops.load_log.source_type IS
    'Kind of source; decides the target bronze table (CONFIG = business rule YAML files)';

-- ---------------------------------------------------------------------------
-- Value status and source note on the existing rule tables.
ALTER TABLE ref.conversion_rule
    ADD COLUMN value_status text NOT NULL DEFAULT 'ASSUMPTION'
        CHECK (value_status IN ('ASSUMPTION', 'CONFIRMED')),
    ADD COLUMN source_note text;
ALTER TABLE ref.margin_policy
    ADD COLUMN valid_to date,
    ADD COLUMN value_status text NOT NULL DEFAULT 'ASSUMPTION'
        CHECK (value_status IN ('ASSUMPTION', 'CONFIRMED')),
    ADD COLUMN source_note text,
    ADD CONSTRAINT margin_policy_valid_period CHECK (valid_to IS NULL OR valid_to > valid_from);
ALTER TABLE ref.vat_rate
    ADD COLUMN valid_to date,
    ADD COLUMN value_status text NOT NULL DEFAULT 'ASSUMPTION'
        CHECK (value_status IN ('ASSUMPTION', 'CONFIRMED')),
    ADD COLUMN source_note text,
    ADD CONSTRAINT vat_rate_valid_period CHECK (valid_to IS NULL OR valid_to > valid_from);
ALTER TABLE ref.quote_settings
    ADD COLUMN value_status text NOT NULL DEFAULT 'ASSUMPTION'
        CHECK (value_status IN ('ASSUMPTION', 'CONFIRMED')),
    ADD COLUMN source_note text;

COMMENT ON COLUMN ref.conversion_rule.value_status IS 'ASSUMPTION (still to be confirmed) or CONFIRMED';
COMMENT ON COLUMN ref.conversion_rule.source_note IS 'Where the value comes from or who confirmed it';
COMMENT ON TABLE ref.margin_policy IS
    'One version of the margin policy of one service type, valid for the period [valid_from, valid_to).';
COMMENT ON COLUMN ref.margin_policy.valid_to IS 'First day the policy no longer applies; empty = open-ended';
COMMENT ON COLUMN ref.margin_policy.value_status IS 'ASSUMPTION (still to be confirmed) or CONFIRMED';
COMMENT ON COLUMN ref.margin_policy.source_note IS 'Where the value comes from or who confirmed it';
COMMENT ON TABLE ref.vat_rate IS
    'One VAT rate of one country, valid for the period [valid_from, valid_to).';
COMMENT ON COLUMN ref.vat_rate.valid_to IS 'First day the rate no longer applies; empty = open-ended';
COMMENT ON COLUMN ref.vat_rate.value_status IS 'ASSUMPTION (still to be confirmed) or CONFIRMED';
COMMENT ON COLUMN ref.vat_rate.source_note IS 'Where the value comes from or who confirmed it';
COMMENT ON COLUMN ref.quote_settings.value_status IS 'ASSUMPTION (still to be confirmed) or CONFIRMED';
COMMENT ON COLUMN ref.quote_settings.source_note IS 'Where the value comes from or who confirmed it';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.service_type_rule (
    service_type      text          NOT NULL CHECK (service_type IN ('GROUPAGE', 'PART_LOAD', 'FTL')),
    max_chargeable_kg numeric(12,3) NOT NULL CHECK (max_chargeable_kg > 0),
    max_ldm           numeric(12,3) NOT NULL CHECK (max_ldm > 0),
    priority          smallint      NOT NULL CHECK (priority > 0),
    valid_from        date          NOT NULL,
    valid_to          date,
    value_status      text          NOT NULL DEFAULT 'ASSUMPTION'
                                    CHECK (value_status IN ('ASSUMPTION', 'CONFIRMED')),
    source_note       text,
    PRIMARY KEY (service_type, valid_from),
    CONSTRAINT service_type_rule_valid_period CHECK (valid_to IS NULL OR valid_to > valid_from)
);

COMMENT ON TABLE ref.service_type_rule IS
    'One version of the limits of one service type. The engine picks the lowest priority whose limits the shipment fits.';
COMMENT ON COLUMN ref.service_type_rule.service_type IS 'GROUPAGE, PART_LOAD or FTL';
COMMENT ON COLUMN ref.service_type_rule.max_chargeable_kg IS 'Highest chargeable weight (kg) this service type accepts';
COMMENT ON COLUMN ref.service_type_rule.max_ldm IS 'Highest number of loading metres this service type accepts';
COMMENT ON COLUMN ref.service_type_rule.priority IS 'Order of testing: 1 is tried first';
COMMENT ON COLUMN ref.service_type_rule.valid_from IS 'First day the limits apply';
COMMENT ON COLUMN ref.service_type_rule.valid_to IS 'First day the limits no longer apply; empty = open-ended';
COMMENT ON COLUMN ref.service_type_rule.value_status IS 'ASSUMPTION (still to be confirmed) or CONFIRMED';
COMMENT ON COLUMN ref.service_type_rule.source_note IS 'Where the value comes from or who confirmed it';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.history_rule (
    rule_id         text         PRIMARY KEY CHECK (rule_id ~ '^[A-Z][A-Z0-9_]*$'),
    lookback_months smallint     NOT NULL CHECK (lookback_months BETWEEN 1 AND 60),
    min_shipments   integer      NOT NULL CHECK (min_shipments >= 1),
    low_percentile  numeric(5,2) NOT NULL,
    high_percentile numeric(5,2) NOT NULL,
    compare_measure text         NOT NULL
                                 CHECK (compare_measure IN ('NET_BASE_PER_100KG', 'NET_BASE_PER_LDM', 'NET_BASE_PER_KM')),
    valid_from      date         NOT NULL UNIQUE,
    valid_to        date,
    value_status    text         NOT NULL DEFAULT 'ASSUMPTION'
                                 CHECK (value_status IN ('ASSUMPTION', 'CONFIRMED')),
    source_note     text,
    CONSTRAINT history_rule_percentiles CHECK (0 < low_percentile AND low_percentile < high_percentile
                                               AND high_percentile < 100),
    CONSTRAINT history_rule_valid_period CHECK (valid_to IS NULL OR valid_to > valid_from)
);

COMMENT ON TABLE ref.history_rule IS
    'One version of the rules for comparing a new price with past shipments; one version is valid at a time.';
COMMENT ON COLUMN ref.history_rule.rule_id IS 'Id of this rule version, e.g. HIST_2026';
COMMENT ON COLUMN ref.history_rule.lookback_months IS 'How many months of past shipments are compared';
COMMENT ON COLUMN ref.history_rule.min_shipments IS 'Fewest comparable shipments needed; below this the check is NO_HISTORY';
COMMENT ON COLUMN ref.history_rule.low_percentile IS 'Lower percentile of the normal range, e.g. 10 (p10)';
COMMENT ON COLUMN ref.history_rule.high_percentile IS 'Upper percentile of the normal range, e.g. 90 (p90)';
COMMENT ON COLUMN ref.history_rule.compare_measure IS 'Price measure compared: NET_BASE_PER_100KG, NET_BASE_PER_LDM or NET_BASE_PER_KM';
COMMENT ON COLUMN ref.history_rule.valid_from IS 'First day the rule applies';
COMMENT ON COLUMN ref.history_rule.valid_to IS 'First day the rule no longer applies; empty = open-ended';
COMMENT ON COLUMN ref.history_rule.value_status IS 'ASSUMPTION (still to be confirmed) or CONFIRMED';
COMMENT ON COLUMN ref.history_rule.source_note IS 'Where the value comes from or who confirmed it';

CREATE TABLE ref.history_weight_band (
    rule_id      text          NOT NULL REFERENCES ref.history_rule (rule_id) ON DELETE RESTRICT,
    service_type text          NOT NULL CHECK (service_type IN ('GROUPAGE', 'PART_LOAD', 'FTL')),
    band_code    text          NOT NULL CHECK (band_code ~ '^[A-Z][A-Z0-9_]*$'),
    measure      text          NOT NULL CHECK (measure IN ('KG', 'LDM')),
    from_value   numeric(12,3) NOT NULL CHECK (from_value >= 0),
    to_value     numeric(12,3),
    PRIMARY KEY (rule_id, service_type, band_code),
    CONSTRAINT history_weight_band_range CHECK (to_value IS NULL OR to_value > from_value)
);

COMMENT ON TABLE ref.history_weight_band IS
    'One size band within which past shipments are compared. A band covers values over from_value up to and including to_value: (from_value, to_value].';
COMMENT ON COLUMN ref.history_weight_band.rule_id IS 'History rule version the band belongs to';
COMMENT ON COLUMN ref.history_weight_band.service_type IS 'GROUPAGE, PART_LOAD or FTL';
COMMENT ON COLUMN ref.history_weight_band.band_code IS 'Band name, e.g. KG_0500 or LDM_06_08';
COMMENT ON COLUMN ref.history_weight_band.measure IS 'KG (chargeable weight) or LDM (loading metres)';
COMMENT ON COLUMN ref.history_weight_band.from_value IS 'Lower limit, not included (band starts above it)';
COMMENT ON COLUMN ref.history_weight_band.to_value IS 'Upper limit, included; empty = no upper limit';

-- ---------------------------------------------------------------------------
-- Every rule value valid today, one row per rule code, with its status.
CREATE VIEW ref.v_rules_current AS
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
FROM ref.quote_settings q;

COMMENT ON VIEW ref.v_rules_current IS
    'Every business rule value valid today (Europe/Berlin), one row per rule_table and rule_code, with its status and source.';
COMMENT ON COLUMN ref.v_rules_current.rule_table IS 'Table the value comes from';
COMMENT ON COLUMN ref.v_rules_current.rule_code IS 'Code of the value, e.g. CBM_TO_KG or GROUPAGE.MAX_LDM';
COMMENT ON COLUMN ref.v_rules_current.value IS 'Value as text';
COMMENT ON COLUMN ref.v_rules_current.unit IS 'Unit of the value';
COMMENT ON COLUMN ref.v_rules_current.valid_from IS 'First day the value applies (empty for settings without validity)';
COMMENT ON COLUMN ref.v_rules_current.valid_to IS 'First day the value no longer applies; empty = open-ended';
COMMENT ON COLUMN ref.v_rules_current.value_status IS 'ASSUMPTION or CONFIRMED';
COMMENT ON COLUMN ref.v_rules_current.source_note IS 'Where the value comes from or who confirmed it';

-- role_api and role_transform read all ref tables and views through the default
-- privileges of V002; stated here explicitly for the new objects.
GRANT SELECT ON ref.service_type_rule, ref.history_rule, ref.history_weight_band,
               ref.v_rules_current TO role_api, role_transform;
