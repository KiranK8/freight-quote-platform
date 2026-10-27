-- V019: quote storage for the pricing engine (phase 7).
--
-- The phase 2 tables assumed a web login for every request and the issue day as price
-- date. The engine (docs/pricing_rules.md) needs:
--   1. requests of a customer without a web login yet (priced from the command line until
--      logins exist in phase 11): the customer number counts as contact;
--   2. all requested service levels, the request a changed request replaces, a dedicated
--      truck flag, the hash of the request body (same request_id twice = same request);
--   3. the country of both addresses, so a request with a foreign postcode can be stored
--      and reviewed (OUT_OF_SCOPE) instead of being lost;
--   4. the price date is the pickup date, so "valid until >= price date" is wrong for a
--      quote issued today for a pickup in three weeks: quotes get an issue date and must
--      be valid at least until it.
-- All tables are still empty when this runs.

-- 1. Contact: web user, guest e-mail or customer number.
ALTER TABLE quote.rfq DROP CONSTRAINT rfq_contact_present;
ALTER TABLE quote.rfq ADD CONSTRAINT rfq_contact_present
    CHECK (user_id IS NOT NULL OR guest_email IS NOT NULL OR customer_id IS NOT NULL);

-- 2. Service levels, replaced request, dedicated truck, body hash.
ALTER TABLE quote.rfq
    ADD COLUMN requested_service_levels text[]  NOT NULL DEFAULT ARRAY['STANDARD']
        CHECK (array_to_string(requested_service_levels, ',') ~ '^[A-Z][A-Z0-9_]*(,[A-Z][A-Z0-9_]*)*$'),
    ADD COLUMN previous_rfq_id          bigint  REFERENCES quote.rfq (rfq_id) ON DELETE RESTRICT,
    ADD COLUMN dedicated_truck          boolean NOT NULL DEFAULT false,
    ADD COLUMN body_hash                char(64) CHECK (body_hash ~ '^[0-9a-f]{64}$');

-- 3. Countries; German postcodes keep the 5-digit check.
ALTER TABLE quote.rfq
    ADD COLUMN pickup_country   char(2) NOT NULL DEFAULT 'DE' CHECK (pickup_country ~ '^[A-Z]{2}$'),
    ADD COLUMN delivery_country char(2) NOT NULL DEFAULT 'DE' CHECK (delivery_country ~ '^[A-Z]{2}$');
ALTER TABLE quote.rfq DROP CONSTRAINT rfq_pickup_plz_check;
ALTER TABLE quote.rfq DROP CONSTRAINT rfq_delivery_plz_check;
ALTER TABLE quote.rfq ALTER COLUMN pickup_plz TYPE text, ALTER COLUMN delivery_plz TYPE text;
ALTER TABLE quote.rfq ADD CONSTRAINT rfq_pickup_plz_check CHECK (
    pickup_plz ~ '^[A-Z0-9 -]{2,10}$' AND (pickup_country <> 'DE' OR pickup_plz ~ '^[0-9]{5}$'));
ALTER TABLE quote.rfq ADD CONSTRAINT rfq_delivery_plz_check CHECK (
    delivery_plz ~ '^[A-Z0-9 -]{2,10}$' AND (delivery_country <> 'DE' OR delivery_plz ~ '^[0-9]{5}$'));

-- 4. Issue date; valid until at least the issue date.
ALTER TABLE quote.quote ADD COLUMN issue_date date NOT NULL DEFAULT current_date;
ALTER TABLE quote.quote DROP CONSTRAINT quote_valid_after_price_date;
ALTER TABLE quote.quote ADD CONSTRAINT quote_valid_after_issue CHECK (valid_until >= issue_date);

COMMENT ON CONSTRAINT rfq_contact_present ON quote.rfq IS
    'Somebody to answer: a web user, a guest e-mail or a customer number';
COMMENT ON COLUMN quote.rfq.requested_service_levels IS
    'Service levels the request asks for; STANDARD is always priced as well';
COMMENT ON COLUMN quote.rfq.previous_rfq_id IS
    'The request this changed request replaces; its quotes get a new version';
COMMENT ON COLUMN quote.rfq.dedicated_truck IS 'A whole truck was requested (priced as FTL)';
COMMENT ON COLUMN quote.rfq.body_hash IS
    'SHA-256 of the request body as received; the same request_id with another body is refused';
COMMENT ON COLUMN quote.rfq.pickup_country IS 'Country of the pickup address (ISO 3166, DE)';
COMMENT ON COLUMN quote.rfq.delivery_country IS 'Country of the delivery address (ISO 3166, DE)';
COMMENT ON COLUMN quote.quote.issue_date IS 'Day the quote was issued (valid until counts from it)';
COMMENT ON CONSTRAINT quote_valid_after_issue ON quote.quote IS
    'A quote is valid at least on the day it is issued';
