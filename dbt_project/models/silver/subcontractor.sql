-- Subcontractors of the cost file with the postcode areas (first digit) they serve:
-- "7xxxx, 8xxxx, 9xxxx" -> {7,8,9}.

with x as (
    select r.*, e.logical_key, e.file_version
    from {{ source('bronze', 'extracted_subcontractor') }} as r
    join {{ ref('extraction_latest') }} as e using (extraction_id)
),

typed as (
    select
        btrim(x.sub_id_text) as sub_id,
        btrim(x.name_text) as name,
        array(select (regexp_matches(x.areas_text, '(\d)x+', 'g'))[1] order by 1) as areas,
        x.areas_text,
        x.sheet,
        x.source_ref,
        x.refs,
        x.confidence,
        x.logical_key,
        x.file_version,
        x.source_file,
        x.load_id
    from x
)

select
    *,
    {{ dq_status(reasons(["case when cardinality(areas) = 0 then 'AREAS_UNREADABLE' end"]), "array[]::text[]") }}
        as dq_status,
    {{ reasons(["case when cardinality(areas) = 0 then 'AREAS_UNREADABLE' end"]) }} as dq_reasons
from typed
