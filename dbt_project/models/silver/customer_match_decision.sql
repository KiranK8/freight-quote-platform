-- Matching decision: which customer a name found in a source file means (shipment files,
-- contracts). No array columns, so it can be unit-tested; customer_match adds dq columns.
-- Order (decision 61): 1. manual decision (seed customer_alias_manual), 2. the text is a
-- known customer number, 3. normalised name equals a known name of exactly one customer,
-- 4. TYPO: the normalised name is within Damerau-Levenshtein distance typo_max_distance (1;
--    typo_max_distance_long (2) for names longer than typo_long_name_chars (20)) of exactly
--    one customer, and every other customer is at least typo_min_gap (2) edits further away
--    -> automatic with confidence typo_confidence (0.90),
-- 5. fuzzy similarity (pg_trgm) of the normalised names:
--      >= match_auto (0.85) and clearly better than the second customer -> automatic,
--      match_review (0.60) .. match_auto, or two customers within match_gap (0.05) -> review,
--      below match_review -> unmatched.
-- Review and unmatched names get no customer_no; they go to the review queue.

with raw_names as (
    select btrim(s.customer) as raw_name, 'SHIPMENT' as found_in, count(*) as occurrences
    from {{ source('bronze', 'raw_shipment_history') }} as s
    join {{ ref('file_version') }} as f on f.load_id = s.load_id and f.is_latest
    group by 1
    union all
    select btrim(t.value2_text), 'CONTRACT', count(*)
    from {{ source('bronze', 'extracted_contract_term') }} as t
    join {{ ref('extraction_latest') }} as e using (extraction_id)
    where t.term = 'CUSTOMER'
    group by 1
),

names as (
    select
        raw_name,
        {{ normalize_name('raw_name') }} as normalized_name,
        string_agg(distinct found_in, ',' order by found_in) as found_in,
        sum(occurrences)::int as occurrences
    from raw_names
    where raw_name <> ''
    group by raw_name
),

known as (
    select distinct customer_no, normalized_name
    from {{ ref('customer_known_name') }}
),

master as (
    select distinct customer_no from {{ ref('customer_known_name') }}
),

manual as (
    select m.raw_name, m.customer_no, m.decided_by, m.decided_at, m.note
    from {{ ref('customer_alias_manual') }} as m
),

exact_name as (
    select n.raw_name, min(k.customer_no) as customer_no, count(distinct k.customer_no) as customers
    from names as n
    join known as k on k.normalized_name = n.normalized_name
    group by n.raw_name
),

typo_distance as (
    -- edits between the name and each customer's closest known name (lengths that differ
    -- by more than the long-name limit cannot be within the limit and are skipped)
    select
        n.raw_name,
        k.customer_no,
        min(ref.damerau_levenshtein(n.normalized_name, k.normalized_name)) as distance
    from names as n
    cross join known as k
    where abs(length(n.normalized_name) - length(k.normalized_name))
          <= {{ var('typo_max_distance_long') }}
    group by n.raw_name, k.customer_no
),

typo_ranked as (
    select
        raw_name,
        customer_no,
        distance,
        row_number() over (partition by raw_name order by distance, customer_no) as rank
    from typo_distance
),

typo as (
    select
        b.raw_name,
        b.customer_no as typo_customer_no,
        b.distance as typo_distance,
        s.distance as second_distance,
        case when length(n.normalized_name) > {{ var('typo_long_name_chars') }}
             then {{ var('typo_max_distance_long') }}
             else {{ var('typo_max_distance') }} end as distance_limit
    from typo_ranked as b
    join names as n on n.raw_name = b.raw_name
    left join typo_ranked as s on s.raw_name = b.raw_name and s.rank = 2
    where b.rank = 1
),

fuzzy as (
    select
        n.raw_name,
        k.customer_no,
        max(similarity(n.normalized_name, k.normalized_name)) as score
    from names as n
    cross join known as k
    group by n.raw_name, k.customer_no
),

ranked as (
    select
        raw_name,
        customer_no,
        score,
        row_number() over (partition by raw_name order by score desc, customer_no) as rank
    from fuzzy
),

best as (
    select
        b.raw_name,
        b.customer_no as best_customer_no,
        round(b.score::numeric, 3) as best_score,
        s.customer_no as second_customer_no,
        round(coalesce(s.score, 0)::numeric, 3) as second_score
    from ranked as b
    left join ranked as s on s.raw_name = b.raw_name and s.rank = 2
    where b.rank = 1
),

decided as (
    select
        n.raw_name,
        n.normalized_name,
        n.found_in,
        n.occurrences,
        b.best_customer_no,
        b.best_score,
        b.second_customer_no,
        b.second_score,
        case
            when m.raw_name is not null then 'MANUAL'
            when n.raw_name ~ '^\d+$' and n.raw_name in (select customer_no from master) then 'CUSTOMER_NO'
            when e.customers = 1 then 'NORMALIZED_NAME'
            when e.customers > 1 then 'AMBIGUOUS'
            when t.is_typo then 'TYPO'
            when b.best_score >= {{ var('match_auto') }}
                 and b.best_score - b.second_score >= {{ var('match_gap') }} then 'FUZZY'
            when b.best_score >= {{ var('match_review') }}
                 and b.best_score - b.second_score < {{ var('match_gap') }} then 'AMBIGUOUS'
            when b.best_score >= {{ var('match_review') }} then 'REVIEW'
            else 'UNMATCHED'
        end as match_method,
        case
            when m.raw_name is not null then m.customer_no
            when n.raw_name ~ '^\d+$' and n.raw_name in (select customer_no from master) then n.raw_name
            when e.customers = 1 then e.customer_no
            when t.is_typo then t.typo_customer_no
            when b.best_score >= {{ var('match_auto') }}
                 and b.best_score - b.second_score >= {{ var('match_gap') }} then b.best_customer_no
        end as customer_no,
        case
            when m.raw_name is not null or n.raw_name ~ '^\d+$' or e.customers = 1 then 1.000
            when t.is_typo then {{ var('typo_confidence') }}
            else b.best_score
        end as match_confidence,
        t.typo_distance,
        t.second_distance as typo_second_distance,
        m.decided_by,
        m.note as manual_note
    from names as n
    left join manual as m on m.raw_name = n.raw_name
    left join exact_name as e on e.raw_name = n.raw_name
    left join (
        select
            typo.*,
            typo.typo_distance <= typo.distance_limit
                and coalesce(typo.second_distance, 99) > typo.distance_limit
                and coalesce(typo.second_distance, 99) - typo.typo_distance >= {{ var('typo_min_gap') }}
                as is_typo
        from typo
    ) as t on t.raw_name = n.raw_name
    left join best as b on b.raw_name = n.raw_name
)

select
    raw_name,
    normalized_name,
    found_in,
    occurrences,
    match_method,
    customer_no,
    match_confidence,
    best_customer_no as candidate_customer_no,
    best_score as candidate_score,
    second_customer_no,
    second_score,
    typo_distance,
    typo_second_distance,
    decided_by,
    manual_note,
    match_method in ('REVIEW', 'AMBIGUOUS', 'UNMATCHED') as needs_review,
    case match_method
        when 'REVIEW' then 'CUSTOMER_REVIEW'
        when 'AMBIGUOUS' then 'CUSTOMER_AMBIGUOUS'
        when 'UNMATCHED' then 'CUSTOMER_UNMATCHED'
    end as review_reason
from decided
