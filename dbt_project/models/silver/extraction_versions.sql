-- The extractions of every loaded file version (not only the latest): per version and
-- extractor, the newest successful run. Sources with validity periods (price lists,
-- surcharges, rates, costs, toll) read all versions and keep per period the newest version
-- that contains it (macro newest_version_per_period, decision 92); all other sources read
-- extraction_latest.

select distinct on (e.load_id, e.extractor)
    e.extraction_id,
    e.load_id,
    e.extractor,
    e.extractor_version,
    e.extracted_at,
    f.source_name,
    f.logical_key,
    f.file_version,
    f.is_latest,
    f.file_name,
    f.number_locale
from {{ source('ops', 'extraction_log') }} as e
join {{ ref('file_version') }} as f on f.load_id = e.load_id
where e.status = 'SUCCESS'
order by e.load_id, e.extractor, e.extracted_at desc
