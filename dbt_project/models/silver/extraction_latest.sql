-- The extraction silver uses: per latest file version and extractor, the newest successful
-- run (a new extractor version extracts again; the older rows stay in bronze).

select distinct on (e.load_id, e.extractor)
    e.extraction_id,
    e.load_id,
    e.extractor,
    e.extractor_version,
    e.extracted_at,
    f.source_name,
    f.logical_key,
    f.file_version,
    f.file_name,
    f.number_locale
from {{ source('ops', 'extraction_log') }} as e
join {{ ref('file_version') }} as f
    on f.load_id = e.load_id and f.is_latest
where e.status = 'SUCCESS'
order by e.load_id, e.extractor, e.extracted_at desc
