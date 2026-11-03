-- V029 (phase 12): e-mail sending, automation and the reporting layer.
--   1. ops.email_outbox: more templates and recipients, next attempt time (retries with
--      backoff), the sender (mailer, api_user) may update the rows
--   2. quote.rfq.language: the requester's page language, for e-mails in de or en
--   3. quote.rfq.anonymised_at: guest contact data removed by the retention job
--   4. role_transform reads quote, app and ops.review_queue for the gold models (dbt)
--   5. quote events for the maintenance job

-- 1. E-mail outbox ----------------------------------------------------------------------
ALTER TABLE ops.email_outbox DROP CONSTRAINT email_outbox_template_check;
ALTER TABLE ops.email_outbox ADD CONSTRAINT email_outbox_template_check CHECK (template IN (
    'REQUEST_RECEIVED', 'QUOTE_READY', 'QUOTE_REJECTED', 'QUOTE_ACCEPTED_SALES',
    'ANALYST_REMINDER', 'MORNING_SUMMARY', 'JOB_FAILURE', 'PRICE_ALERT'));
ALTER TABLE ops.email_outbox DROP CONSTRAINT email_outbox_recipient_type_check;
ALTER TABLE ops.email_outbox ADD CONSTRAINT email_outbox_recipient_type_check
    CHECK (recipient_type IN ('USER', 'GUEST_REQUEST', 'SALES', 'ANALYST', 'ADMIN'));
ALTER TABLE ops.email_outbox ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT now();
DROP INDEX ops.ix_email_outbox_pending;
CREATE INDEX ix_email_outbox_due ON ops.email_outbox (next_attempt_at) WHERE status = 'PENDING';

COMMENT ON COLUMN ops.email_outbox.template IS
    'Which e-mail: REQUEST_RECEIVED, QUOTE_READY (after approval), QUOTE_REJECTED, QUOTE_ACCEPTED_SALES (with PDF), ANALYST_REMINDER, MORNING_SUMMARY, JOB_FAILURE, PRICE_ALERT';
COMMENT ON COLUMN ops.email_outbox.recipient_type IS
    'USER (app.web_user), GUEST_REQUEST (the guest of a request), SALES, ANALYST, ADMIN (team addresses from the environment)';
COMMENT ON COLUMN ops.email_outbox.next_attempt_at IS
    'Earliest time of the next sending attempt (retries wait longer each time)';

-- the mailer runs as api_user: it marks rows SENT or FAILED and plans the next attempt
GRANT UPDATE (status, sent_at, attempts, last_error, next_attempt_at) ON ops.email_outbox TO role_api;

-- 2. Language of the requester -----------------------------------------------------------
ALTER TABLE quote.rfq ADD COLUMN language text NOT NULL DEFAULT 'de'
    CHECK (language IN ('de', 'en'));
COMMENT ON COLUMN quote.rfq.language IS
    'Page language when the request was sent (Accept-Language): e-mails to the requester use it';

-- 3. Guest data retention ---------------------------------------------------------------
ALTER TABLE quote.rfq ADD COLUMN anonymised_at timestamptz;
COMMENT ON COLUMN quote.rfq.anonymised_at IS
    'When the guest contact data was removed (guest_data_retention job); amounts stay for reporting';

-- 4. Reading for the gold models (dbt runs as role_transform) -----------------------------
GRANT USAGE ON SCHEMA quote, app TO role_transform;
GRANT SELECT ON ALL TABLES IN SCHEMA quote TO role_transform;
GRANT SELECT ON ops.review_queue, ops.email_outbox TO role_transform;
GRANT SELECT (user_id, customer_id, role, status, created_at) ON app.web_user TO role_transform;
ALTER DEFAULT PRIVILEGES IN SCHEMA quote GRANT SELECT ON TABLES TO role_transform;

-- 5. Events of the maintenance jobs ----------------------------------------------------
ALTER TABLE quote.quote_event DROP CONSTRAINT quote_event_event_check;
ALTER TABLE quote.quote_event ADD CONSTRAINT quote_event_event_check CHECK (event IN (
    'SHOWN', 'PDF_DOWNLOADED', 'XLSX_DOWNLOADED', 'ACCEPTED', 'DECLINED', 'APPROVED',
    'EXPIRED', 'REMINDER_SENT', 'WITHDRAWN', 'REJECTED', 'ANONYMISED'));
