-- V026: login, captcha and quote documents (phase 11).
--
--   1. app.web_user: the Keycloak subject ("sub" of the token) and the customer suggested
--      from the e-mail domain at the first login (an administrator confirms the link).
--   2. app.captcha_used: every accepted captcha solution, kept until its challenge expires,
--      so that one solution can be used only once.
--   3. quote.quote_document: the PDF and Excel file of a quote version per language, with
--      path and SHA-256 hash; generated on the first download, regenerated only for a new
--      version.

-- 1. Login -------------------------------------------------------------------------------
ALTER TABLE app.web_user
    ADD COLUMN subject               text UNIQUE,
    ADD COLUMN suggested_customer_id text;

COMMENT ON COLUMN app.web_user.subject IS
    'Keycloak subject (token claim sub); set at the first login. Users created before phase 11 are linked by their verified e-mail';
COMMENT ON COLUMN app.web_user.suggested_customer_id IS
    'Customer found by the e-mail domain (app.customer_domain) at the first login; an administrator confirms it';

-- 2. Captcha -----------------------------------------------------------------------------
CREATE TABLE app.captcha_used (
    signature  text        PRIMARY KEY CHECK (length(signature) BETWEEN 16 AND 200),
    expires_at timestamptz NOT NULL,
    used_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_captcha_used_expires ON app.captcha_used (expires_at);

COMMENT ON TABLE app.captcha_used IS
    'Captcha solutions already used (one row per challenge signature); rows are deleted after the challenge expired.';
COMMENT ON COLUMN app.captcha_used.signature IS 'HMAC signature of the solved challenge';
COMMENT ON COLUMN app.captcha_used.expires_at IS 'Expiry of the challenge; afterwards the row is not needed';
COMMENT ON COLUMN app.captcha_used.used_at IS 'When the solution was accepted';

GRANT DELETE ON app.captcha_used TO role_api;

-- 3. Quote documents ----------------------------------------------------------------------
CREATE TABLE quote.quote_document (
    quote_id   text        NOT NULL,
    version    integer     NOT NULL,
    kind       text        NOT NULL CHECK (kind IN ('PDF', 'XLSX')),
    language   text        NOT NULL CHECK (language IN ('de', 'en')),
    path       text        NOT NULL CHECK (path ~ '^[A-Za-z0-9._/-]+$' AND path !~ '\.\.'),
    sha256     char(64)    NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    size_bytes integer     NOT NULL CHECK (size_bytes > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (quote_id, version, kind, language),
    FOREIGN KEY (quote_id, version) REFERENCES quote.quote (quote_id, version) ON DELETE RESTRICT
);

COMMENT ON TABLE quote.quote_document IS
    'One generated quote document (PDF or Excel) of one quote version in one language.';
COMMENT ON COLUMN quote.quote_document.quote_id IS 'Quote number';
COMMENT ON COLUMN quote.quote_document.version IS 'Quote version the document shows';
COMMENT ON COLUMN quote.quote_document.kind IS 'PDF or XLSX';
COMMENT ON COLUMN quote.quote_document.language IS 'de or en';
COMMENT ON COLUMN quote.quote_document.path IS 'Path below the quotes folder, e.g. 2026/Q-2026-000088-v1-de.pdf';
COMMENT ON COLUMN quote.quote_document.sha256 IS 'SHA-256 of the file; checked before every download';
COMMENT ON COLUMN quote.quote_document.size_bytes IS 'File size';
COMMENT ON COLUMN quote.quote_document.created_at IS 'When the file was generated (first download)';
