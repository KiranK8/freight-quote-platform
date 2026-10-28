# Phase 9 load test

Written by `python -m tests.load.run_load_test` (locust, headless). 20 users, 2 minutes, against `http://127.0.0.1:8000` (API container on freight_test, test clock 2026-11-02, raised rate limits). Each user is a logged-in customer: submit 3, read a quote 3, list quotes 2, postcode lookup 4 (weights), 0.5-2 s pause.

Result: **target met** - p95 of POST /quotes 68.0 ms (target < 300 ms), 0 errors.

| Request | Count | Errors | Requests/s | p50 ms | p95 ms | p99 ms | Max ms |
|---|---|---|---|---|---|---|---|
| GET /postcodes/{plz} | 655 | 0 | 5.5 | 6 | 13 | 26 | 65 |
| GET /quotes | 300 | 0 | 2.5 | 32 | 69 | 90 | 102 |
| GET /quotes/{quote_no} | 419 | 0 | 3.5 | 9 | 17 | 32 | 89 |
| POST /quotes | 424 | 0 | 3.6 | 36 | 68 | 110 | 251 |
| Aggregated | 1798 | 0 | 15.1 | 10 | 53 | 87 | 251 |
