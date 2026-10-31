-- Raw layer: each CSV loaded exactly as published.
--
-- * all_varchar: no type inference, so loading can never lose or reinterpret a
--   value (e.g. leading zeros, '0.000' vs '0'). Typing happens in views (02, 03),
--   where every cast failure is counted.
-- * Explicit dialect (comma, double-quote quoting and escaping, header row,
--   strict mode): DuckDB does not sniff, so a format change in a new snapshot
--   fails here instead of being silently accommodated. Stage 1 verified both
--   files are UTF-8 with BOM; DuckDB strips the BOM from the first column name
--   (src/load.py checks the column list against Python's csv header).
-- * The only transformation: an empty unquoted field is stored as NULL. In CSV
--   an empty field and a missing value cannot be told apart anyway.
-- * File paths come from DuckDB variables set by src/load.py from the manifest
--   row of the snapshot being loaded, so no path or date is hardcoded here.
--   Variables are session-scoped, which is why these are tables, not views.

CREATE OR REPLACE TABLE raw_production AS
SELECT *
FROM read_csv(
    getvariable('production_csv'),
    all_varchar = true,
    header = true,
    delim = ',',
    quote = '"',
    escape = '"',
    strict_mode = true,
    encoding = 'utf-8'
);

CREATE OR REPLACE TABLE raw_fracture AS
SELECT *
FROM read_csv(
    getvariable('fracture_csv'),
    all_varchar = true,
    header = true,
    delim = ',',
    quote = '"',
    escape = '"',
    strict_mode = true,
    encoding = 'utf-8'
);
