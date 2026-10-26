-- V008: indexes for the most frequent lookups.
-- Not repeated here (already indexed by a primary key or unique constraint):
--   bronze.*.load_id         leading column of the primary key (load_id, row_number)
--   quote.rfq_line.rfq_id    leading column of the primary key
--   quote.quote_line         leading columns (quote_id, version) of the primary key

-- Load audit: find loads of the same file (any status).
CREATE INDEX ix_load_log_file_hash ON ops.load_log (file_hash);
COMMENT ON INDEX ops.ix_load_log_file_hash IS 'Find all load attempts of the same file content';

-- Review queue: open items, oldest first.
CREATE INDEX ix_review_queue_open ON ops.review_queue (created_at) WHERE resolved_at IS NULL;
COMMENT ON INDEX ops.ix_review_queue_open IS 'Open review items (resolved_at empty), ordered by age';

-- Requests: by time and by customer; foreign key to the user.
CREATE INDEX ix_rfq_submitted_at ON quote.rfq (submitted_at);
CREATE INDEX ix_rfq_customer_id ON quote.rfq (customer_id);
CREATE INDEX ix_rfq_user_id ON quote.rfq (user_id);
COMMENT ON INDEX quote.ix_rfq_submitted_at IS 'Requests by submission time';
COMMENT ON INDEX quote.ix_rfq_customer_id IS 'Requests of one customer';
COMMENT ON INDEX quote.ix_rfq_user_id IS 'Requests of one user (foreign key lookup)';

-- Quotes: by status, customer, expiry; foreign key to the request.
CREATE INDEX ix_quote_status ON quote.quote (status);
CREATE INDEX ix_quote_customer_id ON quote.quote (customer_id);
CREATE INDEX ix_quote_valid_until ON quote.quote (valid_until);
CREATE INDEX ix_quote_rfq_id ON quote.quote (rfq_id);
COMMENT ON INDEX quote.ix_quote_status IS 'Quotes by status, e.g. all PENDING_APPROVAL';
COMMENT ON INDEX quote.ix_quote_customer_id IS 'Quotes of one customer';
COMMENT ON INDEX quote.ix_quote_valid_until IS 'Quotes that expire on or before a date';
COMMENT ON INDEX quote.ix_quote_rfq_id IS 'Quotes answering one request (foreign key lookup)';

-- Quote events: all events of one quote version.
CREATE INDEX ix_quote_event_quote ON quote.quote_event (quote_id, version);
COMMENT ON INDEX quote.ix_quote_event_quote IS 'Events of one quote version (foreign key lookup)';
