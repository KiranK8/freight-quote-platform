-- V024: guest links are checked in constant time (quote API, phase 9, decision 94).
--
-- A database lookup "WHERE public_token = <token>" stops comparing at the first different
-- character, so its run time could in theory leak how much of a guessed token is right.
-- The API therefore looks quotes up by the first 8 characters of the token (the
-- "selector", useless on its own) and compares the whole token in Python with
-- hmac.compare_digest, which always takes the same time. This index makes the selector
-- lookup fast.

CREATE INDEX ix_quote_token_selector ON quote.quote (left(public_token, 8))
    WHERE public_token IS NOT NULL;

COMMENT ON INDEX quote.ix_quote_token_selector IS
    'Guest link lookup by the first 8 characters of the token; the full token is compared in constant time by the API';
