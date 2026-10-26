-- V005: reference settings tables in schema ref, filled by Python (phases 3-4).
-- Versioned tables use half-open periods [valid_from, valid_to): start included, end excluded.

CREATE TABLE ref.company_profile (
    company_id        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name              text        NOT NULL,
    street            text        NOT NULL,
    plz               char(5)     NOT NULL CHECK (plz ~ '^[0-9]{5}$'),
    city              text        NOT NULL,
    country           char(2)     NOT NULL DEFAULT 'DE' CHECK (country ~ '^[A-Z]{2}$'),
    phone             text,
    email             citext      CHECK (email ~ '^[^@[:space:]]+@[^@[:space:]]+$'),
    website           text,
    vat_id            text        CHECK (vat_id ~ '^DE[0-9]{9}$'),
    register_court    text,
    register_no       text,
    managing_director text,
    iban              text        CHECK (iban ~ '^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$'),
    bic               text        CHECK (bic ~ '^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$'),
    bank_name         text,
    logo_path         text,
    valid_from        date        NOT NULL DEFAULT current_date UNIQUE
);

COMMENT ON TABLE ref.company_profile IS
    'One version of the company master data, valid from a date until the next version starts. Filled from config/company.yaml.';
COMMENT ON COLUMN ref.company_profile.company_id IS 'Running number of the version';
COMMENT ON COLUMN ref.company_profile.name IS 'Legal company name';
COMMENT ON COLUMN ref.company_profile.street IS 'Street and house number';
COMMENT ON COLUMN ref.company_profile.plz IS 'Postcode';
COMMENT ON COLUMN ref.company_profile.city IS 'City';
COMMENT ON COLUMN ref.company_profile.country IS 'Country (ISO code)';
COMMENT ON COLUMN ref.company_profile.phone IS 'Phone number';
COMMENT ON COLUMN ref.company_profile.email IS 'General e-mail address';
COMMENT ON COLUMN ref.company_profile.website IS 'Website address';
COMMENT ON COLUMN ref.company_profile.vat_id IS 'VAT identification number (USt-IdNr.)';
COMMENT ON COLUMN ref.company_profile.register_court IS 'Register court (Registergericht)';
COMMENT ON COLUMN ref.company_profile.register_no IS 'Commercial register number (HRB)';
COMMENT ON COLUMN ref.company_profile.managing_director IS 'Managing director(s) (Geschäftsführer)';
COMMENT ON COLUMN ref.company_profile.iban IS 'Bank account IBAN';
COMMENT ON COLUMN ref.company_profile.bic IS 'Bank BIC';
COMMENT ON COLUMN ref.company_profile.bank_name IS 'Bank name';
COMMENT ON COLUMN ref.company_profile.logo_path IS 'Path of the logo used on documents';
COMMENT ON COLUMN ref.company_profile.valid_from IS 'First day this version applies';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.conversion_rule (
    rule_code   text          NOT NULL CHECK (rule_code ~ '^[A-Z][A-Z0-9_]*$'),
    value       numeric(12,4) NOT NULL CHECK (value > 0),
    unit        text          NOT NULL,
    description text          NOT NULL,
    valid_from  date          NOT NULL DEFAULT current_date,
    valid_to    date,
    PRIMARY KEY (rule_code, valid_from),
    CONSTRAINT conversion_rule_valid_period CHECK (valid_to IS NULL OR valid_to > valid_from)
);

COMMENT ON TABLE ref.conversion_rule IS
    'One version of one conversion factor, valid for the period [valid_from, valid_to). Periods of the same code must not overlap.';
COMMENT ON COLUMN ref.conversion_rule.rule_code IS 'Code, e.g. KG_PER_M3, KG_PER_LDM, LDM_PER_EURO_PALLET';
COMMENT ON COLUMN ref.conversion_rule.value IS 'Factor value';
COMMENT ON COLUMN ref.conversion_rule.unit IS 'Unit of the factor, e.g. kg/m3';
COMMENT ON COLUMN ref.conversion_rule.description IS 'What the factor is used for';
COMMENT ON COLUMN ref.conversion_rule.valid_from IS 'First day the factor applies';
COMMENT ON COLUMN ref.conversion_rule.valid_to IS 'First day the factor no longer applies; empty = open-ended';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.margin_policy (
    service_type       text          NOT NULL CHECK (service_type IN ('GROUPAGE', 'PART_LOAD', 'FTL')),
    min_margin_pct     numeric(6,2)  NOT NULL CHECK (min_margin_pct BETWEEN -100 AND 100),
    max_auto_quote_eur numeric(12,2) NOT NULL CHECK (max_auto_quote_eur > 0),
    approval_role      text          NOT NULL DEFAULT 'ANALYST' CHECK (approval_role IN ('ANALYST', 'ADMIN')),
    valid_from         date          NOT NULL DEFAULT current_date,
    PRIMARY KEY (service_type, valid_from)
);

COMMENT ON TABLE ref.margin_policy IS
    'One version of the margin policy of one service type, valid from a date until the next version starts.';
COMMENT ON COLUMN ref.margin_policy.service_type IS 'Service type the policy applies to';
COMMENT ON COLUMN ref.margin_policy.min_margin_pct IS 'Lowest margin allowed without approval';
COMMENT ON COLUMN ref.margin_policy.max_auto_quote_eur IS 'Net amount above which a quote needs approval';
COMMENT ON COLUMN ref.margin_policy.approval_role IS 'Role that may approve exceptions';
COMMENT ON COLUMN ref.margin_policy.valid_from IS 'First day the policy applies';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.vat_rate (
    country    char(2)      NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
    valid_from date         NOT NULL,
    rate       numeric(6,2) NOT NULL CHECK (rate BETWEEN 0 AND 100),
    PRIMARY KEY (country, valid_from)
);

COMMENT ON TABLE ref.vat_rate IS
    'One VAT rate of one country, valid from a date until the next version starts.';
COMMENT ON COLUMN ref.vat_rate.country IS 'Country (ISO code)';
COMMENT ON COLUMN ref.vat_rate.valid_from IS 'First day the rate applies';
COMMENT ON COLUMN ref.vat_rate.rate IS 'VAT rate in percent';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.quote_settings (
    key         text PRIMARY KEY CHECK (key ~ '^[a-z][a-z0-9_]*$'),
    value       text NOT NULL,
    description text NOT NULL
);

COMMENT ON TABLE ref.quote_settings IS 'One named setting for quote creation.';
COMMENT ON COLUMN ref.quote_settings.key IS 'Setting name, e.g. quote_validity_days';
COMMENT ON COLUMN ref.quote_settings.value IS 'Setting value as text';
COMMENT ON COLUMN ref.quote_settings.description IS 'What the setting controls';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.quote_terms (
    term_no  smallint NOT NULL CHECK (term_no > 0),
    language char(2)  NOT NULL CHECK (language IN ('de', 'en')),
    text     text     NOT NULL,
    PRIMARY KEY (term_no, language)
);

COMMENT ON TABLE ref.quote_terms IS 'One numbered term in one language, printed on quotes.';
COMMENT ON COLUMN ref.quote_terms.term_no IS 'Order of the term on the quote';
COMMENT ON COLUMN ref.quote_terms.language IS 'Language (de, en)';
COMMENT ON COLUMN ref.quote_terms.text IS 'Term text printed on quotes';

-- ---------------------------------------------------------------------------
CREATE TABLE ref.distance_cache (
    from_plz      char(5)       NOT NULL CHECK (from_plz ~ '^[0-9]{5}$'),
    to_plz        char(5)       NOT NULL CHECK (to_plz ~ '^[0-9]{5}$'),
    road_km       numeric(12,3) NOT NULL CHECK (road_km >= 0),
    toll_km_share numeric(6,2)  CHECK (toll_km_share BETWEEN 0 AND 100),
    method        text          NOT NULL CHECK (method IN ('HAVERSINE', 'OSRM')),
    computed_at   timestamptz   NOT NULL DEFAULT now(),
    PRIMARY KEY (from_plz, to_plz)
);

COMMENT ON TABLE ref.distance_cache IS 'One distance between two postcodes, in this direction.';
COMMENT ON COLUMN ref.distance_cache.from_plz IS 'Start postcode';
COMMENT ON COLUMN ref.distance_cache.to_plz IS 'Destination postcode';
COMMENT ON COLUMN ref.distance_cache.road_km IS 'Road distance in km';
COMMENT ON COLUMN ref.distance_cache.toll_km_share IS 'Share of the distance on toll roads, in percent';
COMMENT ON COLUMN ref.distance_cache.method IS 'How it was calculated: HAVERSINE (straight line with factor) or OSRM (road routing)';
COMMENT ON COLUMN ref.distance_cache.computed_at IS 'When it was calculated';
