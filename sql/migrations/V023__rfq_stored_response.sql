-- V023: the answer to a request is stored with it (quote API, phase 9, decision 96).
--
-- Idempotency: the same request_id with the same body must get the same answer again
-- (HTTP 200, header Idempotent-Replay: true) - even days later, when the pickup date may
-- already be in the past or the reference data changed. Re-calculating would give another
-- answer, so the API stores the JSON it sent and its status code, and a replay returns it.

ALTER TABLE quote.rfq
    ADD COLUMN response        jsonb,
    ADD COLUMN response_status smallint CHECK (response_status BETWEEN 200 AND 599),
    ADD CONSTRAINT rfq_response_with_status CHECK ((response IS NULL) = (response_status IS NULL));

COMMENT ON COLUMN quote.rfq.response IS
    'Answer sent for this request (QuoteResponse or ErrorResponse JSON); returned again for a replay of the same request_id and body';
COMMENT ON COLUMN quote.rfq.response_status IS
    'HTTP status of that answer (201 new quote, 422 input errors)';
