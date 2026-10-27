-- Every successfully loaded file version with its logical identity (ops.v_file_version).
-- is_latest = the version silver uses; older versions stay in bronze.

select
    load_id,
    source_name,
    source_type,
    logical_key,
    file_version,
    file_name,
    file_hash,
    file_size,
    number_locale,
    reader,
    load_ts,
    is_latest
from {{ source('ops', 'v_file_version') }}
