-- V025: the analyst view of a priced request is stored with it (quote API, phase 9).
--
-- A request that could not be priced (NEEDS_APPROVAL: price on request, over truck
-- capacity, address abroad) has no quote, so the analyst cannot open it by quote number.
-- The API stores the analyst view calculated at submission (options with cost, margin,
-- history and decision reasons, or the reasons why nothing could be priced, warnings and
-- the trace summary) and shows it at GET /api/v1/analyst/requests/{request_id}.
-- Customers never see it.

ALTER TABLE quote.rfq ADD COLUMN analyst_view jsonb;

COMMENT ON COLUMN quote.rfq.analyst_view IS
    'AnalystQuoteView calculated at submission (cost, margin, history, reasons, trace summary); analysts only';
