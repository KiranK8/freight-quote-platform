-- Check queries: the same numbers as the Power BI measures, straight from the database.
-- Run them as report_reader (DBeaver or psql, database freight) and compare with the
-- report after a refresh (docs/powerbi_guide.md, step 8). Every query reads gold only.

-- 1. Overview: requests, instant share, win rate (all time)
SELECT
    count(*)                                                       AS requests,
    count(*) FILTER (WHERE options > 0)                            AS priced_requests,
    round(100.0 * count(*) FILTER (WHERE shown_instantly)
          / nullif(count(*) FILTER (WHERE options > 0), 0), 1)     AS instant_share_pct,
    count(*) FILTER (WHERE outcome = 'WON')                        AS won,
    count(*) FILTER (WHERE outcome = 'LOST')                       AS lost,
    round(100.0 * count(*) FILTER (WHERE outcome = 'WON')
          / nullif(count(*) FILTER (WHERE outcome IN ('WON', 'LOST')), 0), 1) AS win_rate_pct
FROM gold.fact_rfq;

-- 2. Requests per day (line chart "Requests per day")
SELECT date, requests, instant_share_pct FROM gold.kpi_daily_requests ORDER BY date;

-- 3. Money of the current quote versions (cards Net EUR, Margin %)
SELECT
    count(*)                                          AS quotes,
    sum(net_amount_eur)                               AS net_eur,
    sum(gross_amount_eur)                             AS gross_eur,
    sum(cost_estimate_eur)                            AS cost_eur,
    round(100 * (sum(net_amount_eur) - sum(cost_estimate_eur))
          / nullif(sum(net_amount_eur), 0), 1)        AS margin_pct
FROM gold.fact_quote
WHERE is_latest_version;

-- 4. Quote funnel (page 2)
SELECT
    (SELECT count(*) FROM gold.fact_rfq)                                     AS submitted,
    (SELECT count(*) FROM gold.fact_rfq WHERE options > 0)                   AS priced,
    (SELECT count(*) FROM gold.fact_rfq WHERE shown_instantly)               AS shown_instantly,
    (SELECT count(*) FROM gold.fact_rfq WHERE options > 0 AND NOT shown_instantly) AS checked,
    (SELECT count(*) FROM gold.fact_rfq WHERE outcome = 'WON')               AS accepted;
SELECT status, count(*) FROM gold.fact_quote WHERE is_latest_version GROUP BY status ORDER BY 2 DESC;

-- 5. Speed (cards p50 / p90)
SELECT
    percentile_cont(0.5) WITHIN GROUP (ORDER BY hours_to_quote)    AS hours_to_quote_p50,
    percentile_cont(0.9) WITHIN GROUP (ORDER BY hours_to_quote)    AS hours_to_quote_p90,
    percentile_cont(0.5) WITHIN GROUP (ORDER BY hours_to_decision) AS hours_to_decision_p50,
    percentile_cont(0.9) WITHIN GROUP (ORDER BY hours_to_decision) AS hours_to_decision_p90
FROM gold.fact_quote
WHERE version = 1;

-- 6. Pricing quality (page 3): margin by lane and service, history deviations, reasons
SELECT * FROM gold.kpi_margin_by_lane_service ORDER BY quotes DESC LIMIT 20;
SELECT * FROM gold.kpi_history_deviation ORDER BY year_month;
SELECT reason_code, count(*) AS items, count(*) FILTER (WHERE is_open) AS still_open
FROM gold.fact_review_item GROUP BY reason_code ORDER BY items DESC;

-- 7. Billing check (page 4)
SELECT * FROM gold.kpi_invoice_differences ORDER BY year_month;
SELECT c.customer_no, c.customer_name, count(*) AS lines, sum(i.difference) AS difference_eur
FROM gold.fact_invoice AS i JOIN gold.dim_customer AS c USING (customer_key)
WHERE i.has_difference
GROUP BY c.customer_no, c.customer_name ORDER BY abs(sum(i.difference)) DESC LIMIT 10;
