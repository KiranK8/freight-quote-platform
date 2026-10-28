-- V022: the quote API resolves the review item of a quote it approves or rejects.
--
-- api_user may only INSERT into ops.review_queue (V003); reading or changing other items
-- (pipeline problems, customer data) is not its business. Instead of a broad UPDATE grant
-- it gets one function that resolves the open QUOTE items of one quote version and nothing
-- else (SECURITY DEFINER: runs with the owner's rights, search_path fixed).

CREATE FUNCTION ops.resolve_quote_review(p_quote text, p_resolution text, p_user text)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, ops
AS $$
DECLARE
    n integer;
BEGIN
    IF p_quote !~ '^Q-[0-9]{4}-[0-9]{6}/[0-9]+$' THEN
        RAISE EXCEPTION 'not a quote version: %', p_quote USING ERRCODE = 'invalid_parameter_value';
    END IF;
    UPDATE ops.review_queue
       SET resolved_at = now(),
           resolution  = p_resolution,
           assigned_to = coalesce(assigned_to, p_user)
     WHERE entity = 'QUOTE' AND entity_id = p_quote AND resolved_at IS NULL;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END;
$$;

COMMENT ON FUNCTION ops.resolve_quote_review(text, text, text) IS
    'Resolves the open review items of one quote version ("Q-2026-000123/1"); called by the quote API on approve/reject.';

REVOKE ALL ON FUNCTION ops.resolve_quote_review(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ops.resolve_quote_review(text, text, text) TO role_api;
