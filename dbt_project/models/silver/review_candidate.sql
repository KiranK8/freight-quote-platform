-- Everything that needs a human decision, one row per entity, id and reason. Read by
-- scripts/sync_review_queue.py, which upserts it into ops.review_queue.
-- Sources: ERROR rows of every silver model, low-confidence or mismatched contract terms,
-- customer names for review, adjusted price list validity, invoice differences.

with items as (
    -- customer names the matching could not decide
    select 'CUSTOMER' as entity, raw_name as entity_id, review_reason as reason_code,
           jsonb_build_object('raw_name', raw_name, 'found_in', found_in,
                              'occurrences', occurrences, 'candidate_customer_no', candidate_customer_no,
                              'candidate_score', candidate_score, 'second_customer_no', second_customer_no,
                              'second_score', second_score) as detail
    from {{ ref('customer_match') }}
    where needs_review

    union all
    -- customer file rows with errors
    select 'CUSTOMER', source_file || '#' || row_number, r,
           jsonb_build_object('customer_no', customer_no, 'name', name, 'plz_raw', plz_raw)
    from {{ ref('customer_source') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    -- contracts: errors, low confidence, customer number mismatch
    select 'CONTRACT', coalesce(contract_id, source_file), r,
           jsonb_build_object('file', source_file, 'customer_no', customer_no,
                              'evidence', evidence, 'patterns', patterns)
    from {{ ref('contract') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR' or r like 'LOW_CONFIDENCE_%' or r = 'CUSTOMER_NO_MISMATCH'

    union all
    -- price lists: errors and adjusted validity
    select 'TARIFF', tariff_id, r,
           jsonb_build_object('file', source_file, 'sheet', sheet, 'validity_text', validity_text,
                              'stated_from', stated_from, 'used_from', valid_from)
    from {{ ref('tariff') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR' or r = 'VALIDITY_OVERLAP_ADJUSTED'

    union all
    select 'TARIFF', tariff_line_id, r,
           jsonb_build_object('file', source_file, 'sheet', sheet, 'cell', source_ref,
                              'bracket_text', bracket_text, 'price_text', price_text)
    from {{ ref('tariff_line') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    select 'SURCHARGE', coalesce(charge_code, name_de) || '-' || coalesce(valid_from::text, ''), r,
           jsonb_build_object('file', source_file, 'cell', source_ref, 'name', name_de)
    from {{ ref('surcharge') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    select 'RATE', 'FTL ' || coalesce(vehicle, '') || ' ' || coalesce(km_band_text, '') || ' ' || coalesce(valid_from::text, ''), r,
           jsonb_build_object('file', source_file, 'cell', source_ref)
    from {{ ref('ftl_rate') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    select 'RATE', 'PART_LOAD ' || coalesce(km_band_text, '') || ' ' || coalesce(valid_from::text, ''), r,
           jsonb_build_object('file', source_file, 'cell', source_ref)
    from {{ ref('part_load_rate') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    select 'COST', source_file || '#' || source_ref, r,
           jsonb_build_object('file', source_file, 'sheet', sheet, 'cell', source_ref)
    from {{ ref('cost_rate') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    select 'COST', source_file || '#' || source_ref || '#' || coalesce(charge_code, ''), r,
           jsonb_build_object('file', source_file, 'sheet', sheet, 'cell', source_ref, 'name', name_de)
    from {{ ref('cost_extra') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    -- shipments with errors (customer review is handled once per name above)
    select 'SHIPMENT', shipment_no, r,
           jsonb_build_object('file', source_file, 'row', source_row, 'ship_date', ship_date,
                              'customer', customer_raw)
    from {{ ref('shipment') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'
      and r not in ('CUSTOMER_REVIEW', 'CUSTOMER_AMBIGUOUS', 'CUSTOMER_UNMATCHED')
      and r not like '%PLZ_LEADING_ZERO_ADDED' and r not in ('DATE_EXCEL_SERIAL_CONVERTED',
          'LDM_RECALCULATED', 'DUPLICATE_SHIPMENT', 'PACKAGING_UNKNOWN', 'SERVICE_LEVEL_UNKNOWN')

    union all
    -- extras that are not in the charge list
    select 'SHIPMENT', shipment_no || '#' || position, r,
           jsonb_build_object('file', source_file, 'row', source_row, 'item', item_text)
    from {{ ref('shipment_extra') }}, unnest(dq_reasons) as r
    where dq_status = 'ERROR'

    union all
    -- invoices that differ from the agreed amount
    select 'INVOICE', invoice_no || '#' || shipment_no, r,
           jsonb_build_object('file', source_file, 'row', source_row, 'invoiced_net', invoiced_net,
                              'agreed_net', agreed_net, 'difference', difference)
    from {{ ref('invoice_check') }}, unnest(dq_reasons) as r
    where r like 'INVOICE_%' or r in ('SHIPMENT_UNKNOWN', 'GROSS_NOT_NET_PLUS_VAT', 'CUSTOMER_UNKNOWN')
)

select distinct on (entity, entity_id, reason_code)
    entity,
    entity_id,
    reason_code,
    detail
from items
order by entity, entity_id, reason_code
