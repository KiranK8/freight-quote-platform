-- V028: one private guest link per REQUEST (phase 11 review, decision 123).
--
-- Until now every option of a guest request had its own link (quote.quote.public_token).
-- A guest now gets ONE link that shows all options of the request side by side. The
-- token lives on the request; the old per-option tokens stay valid and lead to the
-- request page. Existing guest requests get a token here (43 URL-safe characters, like
-- Python's secrets.token_urlsafe(32)). Looked up by its first 8 characters (selector)
-- and compared in full in constant time by the API (as in V024).

ALTER TABLE quote.rfq ADD COLUMN guest_token text UNIQUE
    CHECK (guest_token IS NULL OR length(guest_token) BETWEEN 32 AND 100);

UPDATE quote.rfq AS r
SET guest_token = rtrim(translate(encode(gen_random_bytes(32), 'base64'), '+/', '-_'), '=')
WHERE EXISTS (
    SELECT 1 FROM quote.quote AS q WHERE q.rfq_id = r.rfq_id AND q.public_token IS NOT NULL
);

CREATE INDEX ix_rfq_guest_token_selector ON quote.rfq (left(guest_token, 8))
    WHERE guest_token IS NOT NULL;

COMMENT ON COLUMN quote.rfq.guest_token IS
    'Private guest link of the request (all options); the per-option quote.public_token links lead here';
COMMENT ON INDEX quote.ix_rfq_guest_token_selector IS
    'Guest link lookup by the first 8 characters; the full token is compared in constant time by the API';
