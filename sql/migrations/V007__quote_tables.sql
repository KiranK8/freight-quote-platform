-- V007: freight requests and quotes in schema quote.

-- Keeps updated_at current on every UPDATE.
CREATE FUNCTION quote.set_updated_at() RETURNS trigger
    LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END
$$;
COMMENT ON FUNCTION quote.set_updated_at() IS 'Trigger function: sets updated_at to the current time on UPDATE.';

-- ---------------------------------------------------------------------------
CREATE TABLE quote.rfq (
    rfq_id                 bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id             text          NOT NULL UNIQUE,
    channel                text          NOT NULL DEFAULT 'WEB' CHECK (channel IN ('WEB')),
    submitted_at           timestamptz   NOT NULL DEFAULT now(),
    user_id                text          REFERENCES app.web_user (user_id) ON DELETE RESTRICT,
    customer_id            text,
    guest_company          text,
    guest_email            citext        CHECK (guest_email ~ '^[^@[:space:]]+@[^@[:space:]]+$'),
    guest_phone            text,
    customer_reference     text,
    pickup_company         text,
    pickup_street          text,
    pickup_plz             char(5)       NOT NULL CHECK (pickup_plz ~ '^[0-9]{5}$'),
    pickup_city            text,
    pickup_date            date          NOT NULL,
    pickup_window          text          CHECK (pickup_window ~ '^([01][0-9]|2[0-3]):[0-5][0-9]-([01][0-9]|2[0-3]):[0-5][0-9]$'),
    delivery_company       text,
    delivery_street        text,
    delivery_plz           char(5)       NOT NULL CHECK (delivery_plz ~ '^[0-9]{5}$'),
    delivery_city          text,
    delivery_date          date,
    service_level          text          NOT NULL CHECK (service_level ~ '^[A-Z][A-Z0-9_]*$'),
    incoterm               text          CHECK (incoterm IN ('EXW', 'FCA', 'CPT', 'CIP', 'DAP', 'DPU',
                                                             'DDP', 'FAS', 'FOB', 'CFR', 'CIF')),
    goods_value_eur        numeric(12,2) CHECK (goods_value_eur >= 0),
    insurance_requested    boolean       NOT NULL DEFAULT false,
    adr                    boolean       NOT NULL DEFAULT false,
    adr_un_numbers         text[]        CHECK (array_to_string(adr_un_numbers, ',') ~ '^[0-9]{4}(,[0-9]{4})*$'),
    temperature_controlled boolean       NOT NULL DEFAULT false,
    tail_lift_pickup       boolean       NOT NULL DEFAULT false,
    tail_lift_delivery     boolean       NOT NULL DEFAULT false,
    avis                   boolean       NOT NULL DEFAULT false,
    pallet_exchange        boolean       NOT NULL DEFAULT false,
    notes                  text,
    status                 text          NOT NULL DEFAULT 'SUBMITTED'
                                         CHECK (status IN ('SUBMITTED', 'PRICED', 'NEEDS_APPROVAL', 'REJECTED_INPUT')),
    created_at             timestamptz   NOT NULL DEFAULT now(),
    updated_at             timestamptz   NOT NULL DEFAULT now(),
    CONSTRAINT rfq_contact_present CHECK (user_id IS NOT NULL OR guest_email IS NOT NULL),
    CONSTRAINT rfq_delivery_after_pickup CHECK (delivery_date IS NULL OR delivery_date >= pickup_date),
    CONSTRAINT rfq_insurance_needs_value CHECK (NOT insurance_requested OR goods_value_eur IS NOT NULL),
    CONSTRAINT rfq_adr_needs_un_numbers CHECK (NOT adr OR coalesce(cardinality(adr_un_numbers), 0) > 0)
);
CREATE TRIGGER trg_rfq_updated_at BEFORE UPDATE ON quote.rfq
    FOR EACH ROW EXECUTE FUNCTION quote.set_updated_at();

COMMENT ON TABLE quote.rfq IS 'One freight request (RFQ) submitted on the website.';
COMMENT ON COLUMN quote.rfq.rfq_id IS 'Running number of the request';
COMMENT ON COLUMN quote.rfq.request_id IS 'Submission id; same as in bronze.raw_rfq_request';
COMMENT ON COLUMN quote.rfq.channel IS 'Where the request came from';
COMMENT ON COLUMN quote.rfq.submitted_at IS 'When it was submitted';
COMMENT ON COLUMN quote.rfq.user_id IS 'Logged-in user; empty for guests';
COMMENT ON COLUMN quote.rfq.customer_id IS 'Customer, if known';
COMMENT ON COLUMN quote.rfq.guest_company IS 'Company name entered by a guest';
COMMENT ON COLUMN quote.rfq.guest_email IS 'Guest e-mail';
COMMENT ON COLUMN quote.rfq.guest_phone IS 'Guest phone';
COMMENT ON COLUMN quote.rfq.customer_reference IS 'Customer''s own reference';
COMMENT ON COLUMN quote.rfq.pickup_company IS 'Pickup company';
COMMENT ON COLUMN quote.rfq.pickup_street IS 'Pickup street';
COMMENT ON COLUMN quote.rfq.pickup_plz IS 'Pickup postcode';
COMMENT ON COLUMN quote.rfq.pickup_city IS 'Pickup city';
COMMENT ON COLUMN quote.rfq.pickup_date IS 'Requested pickup date';
COMMENT ON COLUMN quote.rfq.pickup_window IS 'Pickup time window, HH:MM-HH:MM';
COMMENT ON COLUMN quote.rfq.delivery_company IS 'Delivery company';
COMMENT ON COLUMN quote.rfq.delivery_street IS 'Delivery street';
COMMENT ON COLUMN quote.rfq.delivery_plz IS 'Delivery postcode';
COMMENT ON COLUMN quote.rfq.delivery_city IS 'Delivery city';
COMMENT ON COLUMN quote.rfq.delivery_date IS 'Requested delivery date';
COMMENT ON COLUMN quote.rfq.service_level IS 'Requested service level (code from ref.service_level)';
COMMENT ON COLUMN quote.rfq.incoterm IS 'Delivery terms (Incoterms 2020 code)';
COMMENT ON COLUMN quote.rfq.goods_value_eur IS 'Value of the goods';
COMMENT ON COLUMN quote.rfq.insurance_requested IS 'Transport insurance wanted';
COMMENT ON COLUMN quote.rfq.adr IS 'Dangerous goods';
COMMENT ON COLUMN quote.rfq.adr_un_numbers IS 'UN numbers of the dangerous goods (4 digits each)';
COMMENT ON COLUMN quote.rfq.temperature_controlled IS 'Temperature-controlled transport';
COMMENT ON COLUMN quote.rfq.tail_lift_pickup IS 'Tail-lift needed at pickup';
COMMENT ON COLUMN quote.rfq.tail_lift_delivery IS 'Tail-lift needed at delivery';
COMMENT ON COLUMN quote.rfq.avis IS 'Delivery notice (Avis) wanted';
COMMENT ON COLUMN quote.rfq.pallet_exchange IS 'Pallet exchange wanted';
COMMENT ON COLUMN quote.rfq.notes IS 'Free text from the customer';
COMMENT ON COLUMN quote.rfq.status IS 'Processing state: SUBMITTED, PRICED, NEEDS_APPROVAL, REJECTED_INPUT';
COMMENT ON COLUMN quote.rfq.created_at IS 'Row created';
COMMENT ON COLUMN quote.rfq.updated_at IS 'Row last changed (set by trigger)';

-- ---------------------------------------------------------------------------
CREATE TABLE quote.rfq_line (
    rfq_id             bigint        NOT NULL REFERENCES quote.rfq (rfq_id) ON DELETE RESTRICT,
    line_no            smallint      NOT NULL CHECK (line_no > 0),
    quantity           integer       NOT NULL CHECK (quantity > 0),
    packaging_code     text          NOT NULL CHECK (packaging_code ~ '^[A-Z][A-Z0-9_]*$'),
    description        text,
    length_cm          numeric(8,1)  CHECK (length_cm > 0),
    width_cm           numeric(8,1)  CHECK (width_cm > 0),
    height_cm          numeric(8,1)  CHECK (height_cm > 0),
    weight_per_unit_kg numeric(12,3) CHECK (weight_per_unit_kg > 0),
    total_weight_kg    numeric(12,3) NOT NULL CHECK (total_weight_kg > 0),
    stackable          boolean       NOT NULL DEFAULT false,
    adr_class          text          CHECK (adr_class ~ '^[1-9](\.[1-6])?$'),
    PRIMARY KEY (rfq_id, line_no)
);

COMMENT ON TABLE quote.rfq_line IS 'One goods line (e.g. 3 Euro pallets, 450 kg each) of one request.';
COMMENT ON COLUMN quote.rfq_line.rfq_id IS 'Request the line belongs to';
COMMENT ON COLUMN quote.rfq_line.line_no IS 'Line number within the request';
COMMENT ON COLUMN quote.rfq_line.quantity IS 'Number of packages';
COMMENT ON COLUMN quote.rfq_line.packaging_code IS 'Packaging type (code from ref.packaging_type)';
COMMENT ON COLUMN quote.rfq_line.description IS 'Goods description';
COMMENT ON COLUMN quote.rfq_line.length_cm IS 'Length per package in cm';
COMMENT ON COLUMN quote.rfq_line.width_cm IS 'Width per package in cm';
COMMENT ON COLUMN quote.rfq_line.height_cm IS 'Height per package in cm';
COMMENT ON COLUMN quote.rfq_line.weight_per_unit_kg IS 'Weight per package';
COMMENT ON COLUMN quote.rfq_line.total_weight_kg IS 'Total weight of the line';
COMMENT ON COLUMN quote.rfq_line.stackable IS 'Packages can be stacked';
COMMENT ON COLUMN quote.rfq_line.adr_class IS 'ADR hazard class, e.g. 3 or 2.1';

-- ---------------------------------------------------------------------------
-- Quote numbers: continuous sequence, no yearly restart, gaps accepted (decision 20).
CREATE SEQUENCE quote.quote_no_seq AS integer MINVALUE 1 MAXVALUE 999999 NO CYCLE;
COMMENT ON SEQUENCE quote.quote_no_seq IS 'Running number for quote ids; continuous across years, gaps accepted.';

CREATE FUNCTION quote.next_quote_id() RETURNS text
    LANGUAGE sql VOLATILE
    SET search_path = pg_catalog, pg_temp
    AS $$
    SELECT 'Q-' || to_char(now() AT TIME ZONE 'Europe/Berlin', 'YYYY') || '-'
           || lpad(nextval('quote.quote_no_seq')::text, 6, '0')
$$;
COMMENT ON FUNCTION quote.next_quote_id() IS 'Returns the next quote id, format Q-<year>-<6 digits>, e.g. Q-2026-000123.';

GRANT USAGE ON SEQUENCE quote.quote_no_seq TO role_api;

CREATE TABLE quote.quote (
    quote_id             text          NOT NULL CHECK (quote_id ~ '^Q-[0-9]{4}-[0-9]{6}$'),
    version              smallint      NOT NULL DEFAULT 1 CHECK (version > 0),
    rfq_id               bigint        NOT NULL REFERENCES quote.rfq (rfq_id) ON DELETE RESTRICT,
    customer_id          text,
    contract_id          text,
    tariff_id            text,
    service_type         text          NOT NULL CHECK (service_type IN ('GROUPAGE', 'PART_LOAD', 'FTL')),
    service_level        text          NOT NULL CHECK (service_level ~ '^[A-Z][A-Z0-9_]*$'),
    price_date           date          NOT NULL DEFAULT current_date,
    valid_until          date          NOT NULL,
    actual_weight_kg     numeric(12,3) NOT NULL CHECK (actual_weight_kg > 0),
    volume_m3            numeric(12,3) CHECK (volume_m3 > 0),
    ldm                  numeric(12,3) CHECK (ldm > 0),
    chargeable_weight_kg numeric(12,3) NOT NULL CHECK (chargeable_weight_kg > 0),
    distance_km          numeric(12,3) NOT NULL CHECK (distance_km >= 0),
    zone                 text,
    net_amount_eur       numeric(12,2) NOT NULL CHECK (net_amount_eur >= 0),
    discount_eur         numeric(12,2) NOT NULL DEFAULT 0 CHECK (discount_eur >= 0),
    vat_eur              numeric(12,2) NOT NULL CHECK (vat_eur >= 0),
    gross_amount_eur     numeric(12,2) NOT NULL,
    cost_estimate_eur    numeric(12,2) CHECK (cost_estimate_eur >= 0),
    margin_pct           numeric(6,2)  CHECK (margin_pct BETWEEN -100 AND 100),
    base_per_100kg       numeric(12,4) CHECK (base_per_100kg >= 0),
    hist_n               integer       NOT NULL DEFAULT 0 CHECK (hist_n >= 0),
    hist_p10             numeric(12,2),
    hist_median          numeric(12,2),
    hist_p90             numeric(12,2),
    hist_check           text          NOT NULL DEFAULT 'NO_HISTORY'
                                       CHECK (hist_check IN ('WITHIN', 'ABOVE', 'BELOW', 'NO_HISTORY')),
    price_source         text          NOT NULL DEFAULT 'TARIFF'
                                       CHECK (price_source IN ('TARIFF', 'HISTORY_FALLBACK')),
    status               text          NOT NULL DEFAULT 'DRAFT'
                                       CHECK (status IN ('DRAFT', 'SHOWN', 'PENDING_APPROVAL', 'APPROVED',
                                                         'ACCEPTED', 'DECLINED', 'EXPIRED', 'WITHDRAWN')),
    decision_reasons     jsonb         NOT NULL DEFAULT '[]',
    approved_by          text          REFERENCES app.web_user (user_id) ON DELETE RESTRICT,
    approved_at          timestamptz,
    shown_at             timestamptz,
    accepted_at          timestamptz,
    xlsx_path            text,
    pdf_path             text,
    public_token         text          UNIQUE CHECK (length(public_token) >= 32),
    engine_version       text          NOT NULL,
    calc_trace           jsonb         NOT NULL DEFAULT '{}',
    created_at           timestamptz   NOT NULL DEFAULT now(),
    updated_at           timestamptz   NOT NULL DEFAULT now(),
    PRIMARY KEY (quote_id, version),
    CONSTRAINT quote_gross_is_net_plus_vat CHECK (gross_amount_eur = net_amount_eur + vat_eur),
    CONSTRAINT quote_chargeable_not_below_actual CHECK (chargeable_weight_kg >= actual_weight_kg),
    CONSTRAINT quote_valid_after_price_date CHECK (valid_until >= price_date),
    CONSTRAINT quote_hist_percentiles_ordered CHECK (
        (hist_p10 IS NULL OR hist_median IS NULL OR hist_p10 <= hist_median)
        AND (hist_median IS NULL OR hist_p90 IS NULL OR hist_median <= hist_p90)),
    CONSTRAINT quote_approved_together CHECK ((approved_by IS NULL) = (approved_at IS NULL)),
    CONSTRAINT quote_approved_has_time CHECK (status <> 'APPROVED' OR approved_at IS NOT NULL),
    CONSTRAINT quote_accepted_has_time CHECK (status <> 'ACCEPTED' OR accepted_at IS NOT NULL)
);
CREATE TRIGGER trg_quote_updated_at BEFORE UPDATE ON quote.quote
    FOR EACH ROW EXECUTE FUNCTION quote.set_updated_at();

COMMENT ON TABLE quote.quote IS 'One version of one quote. Quote ids come from quote.next_quote_id().';
COMMENT ON COLUMN quote.quote.quote_id IS 'Quote number, e.g. Q-2026-000123';
COMMENT ON COLUMN quote.quote.version IS 'Version; a changed quote gets a new version';
COMMENT ON COLUMN quote.quote.rfq_id IS 'Request this quote answers';
COMMENT ON COLUMN quote.quote.customer_id IS 'Customer';
COMMENT ON COLUMN quote.quote.contract_id IS 'Customer contract used';
COMMENT ON COLUMN quote.quote.tariff_id IS 'Tariff used';
COMMENT ON COLUMN quote.quote.service_type IS 'Service type chosen by the engine: GROUPAGE, PART_LOAD, FTL';
COMMENT ON COLUMN quote.quote.service_level IS 'Service level (code from ref.service_level)';
COMMENT ON COLUMN quote.quote.price_date IS 'Date whose prices (diesel, toll, tariff) were used';
COMMENT ON COLUMN quote.quote.valid_until IS 'Last day the quote can be accepted';
COMMENT ON COLUMN quote.quote.actual_weight_kg IS 'Real total weight';
COMMENT ON COLUMN quote.quote.volume_m3 IS 'Total volume';
COMMENT ON COLUMN quote.quote.ldm IS 'Loading metres';
COMMENT ON COLUMN quote.quote.chargeable_weight_kg IS 'Weight that is priced';
COMMENT ON COLUMN quote.quote.distance_km IS 'Road distance';
COMMENT ON COLUMN quote.quote.zone IS 'Tariff zone or zone pair';
COMMENT ON COLUMN quote.quote.net_amount_eur IS 'Net price after discount';
COMMENT ON COLUMN quote.quote.discount_eur IS 'Discount already deducted from the net price';
COMMENT ON COLUMN quote.quote.vat_eur IS 'VAT amount';
COMMENT ON COLUMN quote.quote.gross_amount_eur IS 'Price including VAT (= net + VAT)';
COMMENT ON COLUMN quote.quote.cost_estimate_eur IS 'Estimated internal cost';
COMMENT ON COLUMN quote.quote.margin_pct IS 'Margin in percent of the net price';
COMMENT ON COLUMN quote.quote.base_per_100kg IS 'Base freight per 100 kg chargeable weight';
COMMENT ON COLUMN quote.quote.hist_n IS 'Number of comparable past shipments';
COMMENT ON COLUMN quote.quote.hist_p10 IS '10th percentile of past prices';
COMMENT ON COLUMN quote.quote.hist_median IS 'Median of past prices';
COMMENT ON COLUMN quote.quote.hist_p90 IS '90th percentile of past prices';
COMMENT ON COLUMN quote.quote.hist_check IS 'Price compared with history: WITHIN, ABOVE, BELOW, NO_HISTORY';
COMMENT ON COLUMN quote.quote.price_source IS 'Where the base price came from: TARIFF, HISTORY_FALLBACK';
COMMENT ON COLUMN quote.quote.status IS 'Quote state: DRAFT, SHOWN, PENDING_APPROVAL, APPROVED, ACCEPTED, DECLINED, EXPIRED, WITHDRAWN';
COMMENT ON COLUMN quote.quote.decision_reasons IS 'Reasons for approval or rejection decisions';
COMMENT ON COLUMN quote.quote.approved_by IS 'Who approved';
COMMENT ON COLUMN quote.quote.approved_at IS 'When approved';
COMMENT ON COLUMN quote.quote.shown_at IS 'First shown to the customer';
COMMENT ON COLUMN quote.quote.accepted_at IS 'When the customer accepted';
COMMENT ON COLUMN quote.quote.xlsx_path IS 'Path of the Excel file';
COMMENT ON COLUMN quote.quote.pdf_path IS 'Path of the PDF file';
COMMENT ON COLUMN quote.quote.public_token IS 'Secret token for the customer''s download link (at least 32 characters)';
COMMENT ON COLUMN quote.quote.engine_version IS 'Pricing engine version that calculated it';
COMMENT ON COLUMN quote.quote.calc_trace IS 'Step-by-step calculation record';
COMMENT ON COLUMN quote.quote.created_at IS 'Row created';
COMMENT ON COLUMN quote.quote.updated_at IS 'Row last changed (set by trigger)';

-- ---------------------------------------------------------------------------
CREATE TABLE quote.quote_line (
    quote_id              text          NOT NULL,
    version               smallint      NOT NULL,
    line_no               smallint      NOT NULL CHECK (line_no > 0),
    charge_code           text          NOT NULL CHECK (charge_code ~ '^[A-Z][A-Z0-9_]*$'),
    description           text          NOT NULL,
    basis                 text          NOT NULL CHECK (basis IN ('PER_100KG', 'PER_KG', 'PER_LDM',
                                                                  'PER_PALLET', 'PER_KM', 'PERCENT', 'FLAT')),
    rate                  numeric(12,4) NOT NULL,
    quantity              numeric(12,3) NOT NULL CHECK (quantity > 0),
    unit                  text          NOT NULL,
    amount_eur            numeric(12,2) NOT NULL,
    source_rule_id        text,
    source_tariff_line_id text,
    vat_rate              numeric(6,2)  NOT NULL CHECK (vat_rate BETWEEN 0 AND 100),
    PRIMARY KEY (quote_id, version, line_no),
    FOREIGN KEY (quote_id, version) REFERENCES quote.quote (quote_id, version) ON DELETE RESTRICT
);

COMMENT ON TABLE quote.quote_line IS 'One charge line of one quote version.';
COMMENT ON COLUMN quote.quote_line.quote_id IS 'Quote number';
COMMENT ON COLUMN quote.quote_line.version IS 'Quote version';
COMMENT ON COLUMN quote.quote_line.line_no IS 'Line number';
COMMENT ON COLUMN quote.quote_line.charge_code IS 'Kind of charge (code from ref.charge_type), e.g. BASE_FREIGHT, DIESEL';
COMMENT ON COLUMN quote.quote_line.description IS 'Text printed on the quote';
COMMENT ON COLUMN quote.quote_line.basis IS 'How the amount is calculated: PER_100KG, PER_KG, PER_LDM, PER_PALLET, PER_KM, PERCENT, FLAT';
COMMENT ON COLUMN quote.quote_line.rate IS 'Rate applied';
COMMENT ON COLUMN quote.quote_line.quantity IS 'Quantity the rate is applied to';
COMMENT ON COLUMN quote.quote_line.unit IS 'Unit of the quantity, e.g. 100kg, km, %';
COMMENT ON COLUMN quote.quote_line.amount_eur IS 'Line amount (negative for a discount)';
COMMENT ON COLUMN quote.quote_line.source_rule_id IS 'Surcharge rule used';
COMMENT ON COLUMN quote.quote_line.source_tariff_line_id IS 'Tariff line used';
COMMENT ON COLUMN quote.quote_line.vat_rate IS 'VAT rate for this line';

-- ---------------------------------------------------------------------------
CREATE TABLE quote.quote_event (
    event_id bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    quote_id text        NOT NULL,
    version  smallint    NOT NULL,
    event    text        NOT NULL CHECK (event IN ('SHOWN', 'PDF_DOWNLOADED', 'XLSX_DOWNLOADED', 'ACCEPTED',
                                                   'DECLINED', 'APPROVED', 'EXPIRED', 'REMINDER_SENT')),
    user_id  text        REFERENCES app.web_user (user_id) ON DELETE RESTRICT,
    at       timestamptz NOT NULL DEFAULT now(),
    detail   jsonb       NOT NULL DEFAULT '{}',
    FOREIGN KEY (quote_id, version) REFERENCES quote.quote (quote_id, version) ON DELETE RESTRICT
);

COMMENT ON TABLE quote.quote_event IS 'One thing that happened to one quote version.';
COMMENT ON COLUMN quote.quote_event.event_id IS 'Running number';
COMMENT ON COLUMN quote.quote_event.quote_id IS 'Quote number';
COMMENT ON COLUMN quote.quote_event.version IS 'Quote version';
COMMENT ON COLUMN quote.quote_event.event IS 'What happened';
COMMENT ON COLUMN quote.quote_event.user_id IS 'Who did it; empty for guests or the system';
COMMENT ON COLUMN quote.quote_event.at IS 'When it happened';
COMMENT ON COLUMN quote.quote_event.detail IS 'Additional facts';

-- ---------------------------------------------------------------------------
CREATE TABLE quote.quote_outcome (
    quote_id             text          PRIMARY KEY,
    version              smallint      NOT NULL,
    outcome              text          NOT NULL CHECK (outcome IN ('WON', 'LOST')),
    reason               text          CHECK (reason IN ('PRICE', 'TRANSIT_TIME', 'SERVICE', 'OTHER')),
    reason_text          text,
    competitor_price_eur numeric(12,2) CHECK (competitor_price_eur > 0),
    decided_at           timestamptz   NOT NULL DEFAULT now(),
    FOREIGN KEY (quote_id, version) REFERENCES quote.quote (quote_id, version) ON DELETE RESTRICT,
    CONSTRAINT quote_outcome_lost_needs_reason CHECK (outcome = 'WON' OR reason IS NOT NULL)
);

COMMENT ON TABLE quote.quote_outcome IS 'The final business result of one quote.';
COMMENT ON COLUMN quote.quote_outcome.quote_id IS 'Quote number';
COMMENT ON COLUMN quote.quote_outcome.version IS 'Version that was decided';
COMMENT ON COLUMN quote.quote_outcome.outcome IS 'Result: WON, LOST';
COMMENT ON COLUMN quote.quote_outcome.reason IS 'Main reason: PRICE, TRANSIT_TIME, SERVICE, OTHER; required when LOST';
COMMENT ON COLUMN quote.quote_outcome.reason_text IS 'Explanation';
COMMENT ON COLUMN quote.quote_outcome.competitor_price_eur IS 'Competitor''s price, if known';
COMMENT ON COLUMN quote.quote_outcome.decided_at IS 'When the result was recorded';
