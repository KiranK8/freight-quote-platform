-- V017: Damerau-Levenshtein distance for customer name matching (phase 6 review).
--
-- Number of single-letter edits that turn one text into the other: a letter inserted,
-- deleted, replaced, or two neighbouring letters swapped ("Vrepackung" -> "Verpackung" = 1).
-- This is the "optimal string alignment" variant (each part of the text is edited at most
-- once), which is what typing errors look like. Plain Levenshtein (extension fuzzystrmatch)
-- would count a swap as 2. Used by the dbt model silver.customer_match_decision (TYPO rule,
-- decision 61).

CREATE FUNCTION ref.damerau_levenshtein(a text, b text)
RETURNS integer
LANGUAGE plpgsql
IMMUTABLE
STRICT
PARALLEL SAFE
AS $$
DECLARE
    la integer := length(a);
    lb integer := length(b);
    d integer[][];
    i integer;
    j integer;
    cost integer;
BEGIN
    IF la = 0 THEN RETURN lb; END IF;
    IF lb = 0 THEN RETURN la; END IF;
    d := array_fill(0, ARRAY[la + 1, lb + 1], ARRAY[0, 0]);
    FOR i IN 0..la LOOP d[i][0] := i; END LOOP;
    FOR j IN 0..lb LOOP d[0][j] := j; END LOOP;
    FOR i IN 1..la LOOP
        FOR j IN 1..lb LOOP
            cost := CASE WHEN substr(a, i, 1) = substr(b, j, 1) THEN 0 ELSE 1 END;
            d[i][j] := least(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
            IF i > 1 AND j > 1
               AND substr(a, i, 1) = substr(b, j - 1, 1)
               AND substr(a, i - 1, 1) = substr(b, j, 1) THEN
                d[i][j] := least(d[i][j], d[i - 2][j - 2] + 1);
            END IF;
        END LOOP;
    END LOOP;
    RETURN d[la][lb];
END
$$;

COMMENT ON FUNCTION ref.damerau_levenshtein(text, text) IS
    'Edits (insert, delete, replace, swap of two neighbouring letters) between two texts; used for the TYPO customer match';

GRANT EXECUTE ON FUNCTION ref.damerau_levenshtein(text, text) TO role_transform, role_api;
