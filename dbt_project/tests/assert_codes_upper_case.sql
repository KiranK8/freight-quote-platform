-- All codes must be upper-case codes (letters, digits, underscore), the format the
-- quote tables expect (CHECK on quote.quote_line.charge_code, quote.rfq_line.packaging_code,
-- quote.rfq.service_level). Returns the rows that break the rule.

select 'charge_type' as seed, charge_code as code from {{ ref('charge_type') }}
where charge_code !~ '^[A-Z][A-Z0-9_]*$'
union all
select 'packaging_type', code from {{ ref('packaging_type') }}
where code !~ '^[A-Z][A-Z0-9_]*$'
union all
select 'service_level', code from {{ ref('service_level') }}
where code !~ '^[A-Z][A-Z0-9_]*$'
