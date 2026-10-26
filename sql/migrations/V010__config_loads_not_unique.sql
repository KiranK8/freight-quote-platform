-- V010: configuration loads may be repeated.
-- The rule "one SUCCESS row per file hash" keeps bronze loads idempotent: the same file is
-- never loaded twice. Configuration loads (source_type CONFIG) are synchronisations: the
-- same files may legitimately be applied again (e.g. after a change was reverted), so the
-- rule no longer applies to them.

DROP INDEX ops.ux_load_log_success_file_hash;
CREATE UNIQUE INDEX ux_load_log_success_file_hash
    ON ops.load_log (file_hash) WHERE status = 'SUCCESS' AND source_type <> 'CONFIG';

COMMENT ON INDEX ops.ux_load_log_success_file_hash IS
    'A source file can be loaded into bronze successfully only once; configuration loads (CONFIG) are excluded';
COMMENT ON TABLE ops.load_log IS
    'One attempt to load one source file into bronze, or one load of the configuration files into ref (source_type CONFIG). A bronze file hash can have at most one SUCCESS row.';
