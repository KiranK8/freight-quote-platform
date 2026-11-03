-- depends_on: {{ ref('fact_rfq') }}
-- Reporting needs no contact data: no gold column may hold e-mail addresses, phone numbers,
-- streets, contact persons, guest contact data, tokens or free texts written by customers.
-- (Counts like guest_requests are fine; the depends_on line runs this test with gold.)
select table_name, column_name
from information_schema.columns
where table_schema = 'gold'
  and (column_name ~* '(email|phone|street|contact|guest_(company|email|phone|name)|token|notes|reference|ip_hash|user_agent|message)'
       or column_name in ('user_id', 'request_id'))
