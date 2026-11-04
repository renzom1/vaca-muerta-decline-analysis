-- Strict cast helpers shared by the typed views (02, 03).
--
-- Why not plain TRY_CAST: DuckDB's TRY_CAST('17.85' AS INTEGER) returns 18 (it
-- rounds) instead of failing. A decimal value in a column we expect to be an
-- integer is a data problem to be counted, not something to round silently.
-- These macros return NULL for anything that is not an exact representation of
-- the target type; 04_cast_failures.sql counts every non-NULL raw value that
-- becomes NULL.

-- Integer: only an optional sign followed by digits.
CREATE OR REPLACE MACRO strict_int(x) AS
    CASE WHEN regexp_full_match(trim(x), '-?[0-9]+') THEN TRY_CAST(trim(x) AS INTEGER) END;

-- Double: TRY_CAST already rejects non-numeric strings. It also accepts 'inf'
-- and 'nan', which cast failures would not catch; 08_load_diagnostics.sql
-- counts non-finite values separately.
CREATE OR REPLACE MACRO strict_double(x) AS TRY_CAST(trim(x) AS DOUBLE);

-- Boolean: the sources use PostgreSQL-style 't' / 'f'. TRY_CAST(... AS BOOLEAN)
-- would also accept 'yes', '1', 'true', etc.; be strict about what we saw.
CREATE OR REPLACE MACRO strict_bool(x) AS
    CASE trim(x) WHEN 't' THEN TRUE WHEN 'f' THEN FALSE END;

-- Dates and timestamps: ISO strings. TRY_CAST rejects impossible dates
-- (e.g. 2019-02-30) instead of rolling them over.
CREATE OR REPLACE MACRO strict_date(x) AS TRY_CAST(trim(x) AS DATE);
CREATE OR REPLACE MACRO strict_timestamp(x) AS TRY_CAST(trim(x) AS TIMESTAMP);

-- Text normalized for filtering: trimmed and lowercased, accents kept
-- (author's decision, stage 2 plan). The original column stays alongside.
CREATE OR REPLACE MACRO norm_text(x) AS lower(trim(x));

-- Rule parameters. Every rule threshold lives once in config/analysis_params.csv
-- (keyed by decision number), loaded by src/load.py into analysis_params before
-- any SQL runs; SQL never hardcodes a rule threshold. A missing parameter is an
-- error, not a silent NULL that would make a filter drop or keep everything.
CREATE OR REPLACE MACRO param_text(p_decision, p_name) AS
    coalesce(
        (SELECT value FROM analysis_params WHERE decision = p_decision AND name = p_name),
        error('missing analysis parameter ' || p_decision || ' / ' || p_name)
    );
CREATE OR REPLACE MACRO param_num(p_decision, p_name) AS
    CAST(param_text(p_decision, p_name) AS DOUBLE);
