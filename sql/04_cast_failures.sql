-- Cast failures per column: raw values that are NOT NULL but become NULL in the
-- typed view.
--
-- Why it can be computed from counts alone: the typed views keep every row
-- (src/load.py checks it) and the strict macros map NULL to NULL, so a cast can
-- only remove values, never create them. Therefore
--     failures = count(raw non-NULL) - count(typed non-NULL)
-- per column, with no row alignment needed. Deriving the column list from the
-- catalog (duckdb_columns) means a column added to a typed view is checked
-- without editing this file.
--
-- Materialized as a table: it is a snapshot diagnostic, cited by stage 3.

CREATE OR REPLACE TABLE cast_failures AS
WITH
raw_p AS (
    UNPIVOT (SELECT count(COLUMNS(*)) FROM raw_production)
    ON COLUMNS(*) INTO NAME column_name VALUE n_raw_non_null
),
typed_p AS (
    UNPIVOT (SELECT count(COLUMNS(*)) FROM production)
    ON COLUMNS(*) INTO NAME column_name VALUE n_typed_non_null
),
raw_f AS (
    UNPIVOT (SELECT count(COLUMNS(*)) FROM raw_fracture)
    ON COLUMNS(*) INTO NAME column_name VALUE n_raw_non_null
),
typed_f AS (
    UNPIVOT (SELECT count(COLUMNS(*)) FROM fracture_job)
    ON COLUMNS(*) INTO NAME column_name VALUE n_typed_non_null
),
cast_columns AS (
    -- Only columns that are cast; VARCHAR columns pass through unchanged.
    SELECT table_name, column_name, data_type
    FROM duckdb_columns()
    WHERE table_name IN ('production', 'fracture_job')
      AND data_type <> 'VARCHAR'
),
counts AS (
    SELECT 'production' AS table_name, column_name, n_raw_non_null, n_typed_non_null
    FROM raw_p JOIN typed_p USING (column_name)
    UNION ALL
    SELECT 'fracture_job', column_name, n_raw_non_null, n_typed_non_null
    FROM raw_f JOIN typed_f USING (column_name)
)
SELECT
    c.table_name,
    c.column_name,
    c.data_type,
    n.n_raw_non_null,
    n.n_typed_non_null,
    n.n_raw_non_null - n.n_typed_non_null AS n_cast_failures
FROM cast_columns AS c
JOIN counts AS n USING (table_name, column_name)  -- inner: derived columns (period_month) have no raw twin
ORDER BY c.table_name, c.column_name;
