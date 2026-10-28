-- V021: quote API (phase 9) - quote lifecycle, e-mail outbox, reference build id.
--
--   1. ops.email_outbox: e-mail orders written in the same transaction as the quote change
--      (transactional outbox, decision 97). Nothing is sent in phase 9; the sender comes in
--      phase 12. Recipients are references (user id, request id, "SALES"), never addresses.
--   2. ref.build_info: one row with the id of the last successful reference build, written
--      by the pipeline after dbt build; the API's snapshot cache is refreshed when it changes.
--   3. quote.quote_event: two more events - WITHDRAWN (other option accepted, replaced by a
--      new version, repriced) and REJECTED (analyst refused a quote waiting for approval).
--   4. quote.quote: allowed status changes enforced by a trigger (the state machine,
--      decision 95), so no code path can, e.g., accept a declined quote.

-- 1. E-mail outbox -----------------------------------------------------------------------
CREATE TABLE ops.email_outbox (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    template       text        NOT NULL CHECK (template IN (
                                   'REQUEST_RECEIVED', 'QUOTE_READY', 'QUOTE_REJECTED',
                                   'QUOTE_ACCEPTED_SALES')),
    recipient_type text        NOT NULL CHECK (recipient_type IN ('USER', 'GUEST_REQUEST', 'SALES')),
    recipient_ref  text        NOT NULL,
    quote_no       text        CHECK (quote_no ~ '^Q-[0-9]{4}-[0-9]{6}$'),
    payload        jsonb       NOT NULL DEFAULT '{}',
    status         text        NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'SENT', 'FAILED')),
    created_at     timestamptz NOT NULL DEFAULT now(),
    sent_at        timestamptz,
    attempts       integer     NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_error     text,
    CONSTRAINT email_outbox_sent_has_time CHECK ((status = 'SENT') = (sent_at IS NOT NULL))
);
CREATE INDEX ix_email_outbox_pending ON ops.email_outbox (created_at) WHERE status = 'PENDING';

COMMENT ON TABLE ops.email_outbox IS
    'One e-mail to send, written in the same transaction as the change it reports (transactional outbox); sent from phase 12.';
COMMENT ON COLUMN ops.email_outbox.id IS 'Running number';
COMMENT ON COLUMN ops.email_outbox.template IS 'Which e-mail: REQUEST_RECEIVED, QUOTE_READY (after approval), QUOTE_REJECTED, QUOTE_ACCEPTED_SALES';
COMMENT ON COLUMN ops.email_outbox.recipient_type IS 'USER (app.web_user), GUEST_REQUEST (the guest of a request) or SALES (the sales team)';
COMMENT ON COLUMN ops.email_outbox.recipient_ref IS 'user_id, request_id or SALES - never an e-mail address (looked up when sending)';
COMMENT ON COLUMN ops.email_outbox.quote_no IS 'Quote the e-mail is about, if any';
COMMENT ON COLUMN ops.email_outbox.payload IS 'Values for the template (quote numbers, status, customer message); no personal data';
COMMENT ON COLUMN ops.email_outbox.status IS 'PENDING (waiting), SENT, FAILED (after the last attempt)';
COMMENT ON COLUMN ops.email_outbox.created_at IS 'When the order was written';
COMMENT ON COLUMN ops.email_outbox.sent_at IS 'When it was sent';
COMMENT ON COLUMN ops.email_outbox.attempts IS 'Number of sending attempts';
COMMENT ON COLUMN ops.email_outbox.last_error IS 'Error of the last failed attempt';

-- The API writes orders and counts them (admin status); the phase 12 sender gets UPDATE.
GRANT SELECT, INSERT ON ops.email_outbox TO role_api;

-- 2. Reference build id ------------------------------------------------------------------
CREATE TABLE ref.build_info (
    singleton boolean     PRIMARY KEY DEFAULT true CHECK (singleton),
    build_id  text        NOT NULL,
    built_at  timestamptz NOT NULL DEFAULT now(),
    run_id    text
);

COMMENT ON TABLE ref.build_info IS
    'Exactly one row: the last successful reference build (pipeline after dbt build); a change refreshes the API snapshot cache.';
COMMENT ON COLUMN ref.build_info.singleton IS 'Always true: makes the table hold at most one row';
COMMENT ON COLUMN ref.build_info.build_id IS 'Id of the build (pipeline run id + time); new value = reference data changed';
COMMENT ON COLUMN ref.build_info.built_at IS 'When the build finished';
COMMENT ON COLUMN ref.build_info.run_id IS 'Pipeline run (ops.run_summary.run_id), if written by the pipeline';

GRANT SELECT, INSERT, UPDATE ON ref.build_info TO role_transform;
GRANT SELECT ON ref.build_info TO role_api;
INSERT INTO ref.build_info (build_id, run_id) VALUES ('initial', NULL);

-- 3. More quote events -------------------------------------------------------------------
ALTER TABLE quote.quote_event DROP CONSTRAINT quote_event_event_check;
ALTER TABLE quote.quote_event ADD CONSTRAINT quote_event_event_check CHECK (event IN (
    'SHOWN', 'PDF_DOWNLOADED', 'XLSX_DOWNLOADED', 'ACCEPTED', 'DECLINED', 'APPROVED',
    'EXPIRED', 'REMINDER_SENT', 'WITHDRAWN', 'REJECTED'));

-- 4. Allowed status changes --------------------------------------------------------------
CREATE FUNCTION quote.check_status_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF (OLD.status, NEW.status) IN (
        ('DRAFT', 'SHOWN'), ('DRAFT', 'PENDING_APPROVAL'), ('DRAFT', 'WITHDRAWN'),
        ('SHOWN', 'ACCEPTED'), ('SHOWN', 'DECLINED'), ('SHOWN', 'EXPIRED'), ('SHOWN', 'WITHDRAWN'),
        ('PENDING_APPROVAL', 'APPROVED'), ('PENDING_APPROVAL', 'WITHDRAWN'),
        ('PENDING_APPROVAL', 'EXPIRED'),
        ('APPROVED', 'ACCEPTED'), ('APPROVED', 'DECLINED'), ('APPROVED', 'EXPIRED'),
        ('APPROVED', 'WITHDRAWN'))
    THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'quote % version %: status change % -> % is not allowed',
        OLD.quote_id, OLD.version, OLD.status, NEW.status
        USING ERRCODE = 'check_violation';
END;
$$;

COMMENT ON FUNCTION quote.check_status_change() IS
    'Quote state machine (decision 95): refuses status changes that are not allowed, e.g. DECLINED -> ACCEPTED.';

CREATE TRIGGER quote_status_change
    BEFORE UPDATE OF status ON quote.quote
    FOR EACH ROW EXECUTE FUNCTION quote.check_status_change();
