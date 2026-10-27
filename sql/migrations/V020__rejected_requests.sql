-- V020: requests with input errors are stored (phase 7 review, decision 82).
--
-- Every request is kept: the raw body in bronze.raw_rfq_request, and a quote.rfq row with
-- status REJECTED_INPUT and the error codes (no quotes). A request that could not even be
-- read (e.g. no pickup date, no contact) still gets its rfq row, so pickup postcode,
-- delivery postcode, pickup date and contact may be empty - but only for REJECTED_INPUT.

ALTER TABLE quote.rfq ADD COLUMN input_errors jsonb NOT NULL DEFAULT '[]';

ALTER TABLE quote.rfq
    ALTER COLUMN pickup_plz DROP NOT NULL,
    ALTER COLUMN delivery_plz DROP NOT NULL,
    ALTER COLUMN pickup_date DROP NOT NULL;

ALTER TABLE quote.rfq ADD CONSTRAINT rfq_complete_unless_rejected CHECK (
    status = 'REJECTED_INPUT'
    OR (pickup_plz IS NOT NULL AND delivery_plz IS NOT NULL AND pickup_date IS NOT NULL));

ALTER TABLE quote.rfq DROP CONSTRAINT rfq_contact_present;
ALTER TABLE quote.rfq ADD CONSTRAINT rfq_contact_present CHECK (
    status = 'REJECTED_INPUT'
    OR user_id IS NOT NULL OR guest_email IS NOT NULL OR customer_id IS NOT NULL);

ALTER TABLE quote.rfq ADD CONSTRAINT rfq_rejected_has_errors CHECK (
    (status = 'REJECTED_INPUT') = (jsonb_array_length(input_errors) > 0));

COMMENT ON COLUMN quote.rfq.input_errors IS
    'Input errors of a REJECTED_INPUT request: list of {code, message, step, field}; empty otherwise';
COMMENT ON CONSTRAINT rfq_complete_unless_rejected ON quote.rfq IS
    'Postcodes and pickup date are required, except for requests rejected because of input errors';
COMMENT ON CONSTRAINT rfq_contact_present ON quote.rfq IS
    'Somebody to answer (web user, guest e-mail or customer number), except for rejected requests';
COMMENT ON CONSTRAINT rfq_rejected_has_errors ON quote.rfq IS
    'A rejected request names its errors; any other request has none';
