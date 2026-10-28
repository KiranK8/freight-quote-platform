-- V027: no captcha for guests (phase 11, decision 119).
--
-- V026 created app.captcha_used for single-use captcha solutions. The owner decided
-- against a captcha: guests are protected by the per-IP rate limit and the required
-- e-mail address. The table was never used and is removed again.

DROP TABLE app.captcha_used;
