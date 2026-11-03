-- V030 (phase 12): the scheduled jobs that run as api_user (quote_maintenance,
-- morning summary, yearly price check) read the run and load history for their reports.
GRANT SELECT ON ops.run_summary, ops.load_log TO role_api;
