-- V018: conversion rules may be 0 (phase 7).
--
-- Phase 7 adds switches to ref.conversion_rule, e.g. BREAK_WEIGHT_ENABLED (0 = off, 1 = on).
-- The phase 2 check "value > 0" would refuse the value 0. Plausibility ranges per rule code
-- stay in common/rules_schema.py (CONVERSION_RANGES), which every load checks first.

ALTER TABLE ref.conversion_rule DROP CONSTRAINT conversion_rule_value_check;
ALTER TABLE ref.conversion_rule ADD CONSTRAINT conversion_rule_value_check CHECK (value >= 0);

COMMENT ON CONSTRAINT conversion_rule_value_check ON ref.conversion_rule IS
    'Values are 0 or more (0 for switches such as BREAK_WEIGHT_ENABLED); ranges per code are checked by the loader';
