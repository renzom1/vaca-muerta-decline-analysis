Exploration is done. The 14 Vaca Muerta `idpozo` with two fracture rows fall into four different patterns, and that drives the collapse-rule recommendation below. I haven't written any stage 2 code yet; this is the plan for your OK.

# Stage 2 plan: load

## Purpose
Load the 2026-10-31 snapshot into `data/processed/vaca_muerta.duckdb`:
- a raw layer stored exactly as published;
- typed and normalized views in `sql/`;
- a provisional one-row-per-well fracture view;
- saved diagnostics that measure problems without fixing them.

There is no universe filtering and no data-quality decision in this stage.

## 1. Snapshot selection
- **Default:** the most recent manifest row per source, by `downloaded_at`.
- **Override:** `--snapshot 2026-10-31` picks the row with that download date (the latest one if `--force` produced several on the same day).
- **Before loading:** Python recomputes size and SHA-256 for each file and compares them with the manifest. A mismatch, or a missing file, fails the run.
- The dictionary row is ignored; it isn't loaded.

## 2. Raw layer
- **Tables:** `raw_production` and `raw_fracture`.
- **Loading:** `read_csv` with `all_varchar=true` and an explicit dialect (`delim=','`, `quote='"'`, `escape='"'`, `header=true`, `strict_mode=true`), so DuckDB doesn't sniff anything.
- **One caveat:** DuckDB stores an empty unquoted field as NULL. That's the only transformation at this layer; in CSV an empty field and NULL can't be told apart anyway.
- **Verified in exploration:**
  - row counts match the manifest exactly (431,322 and 5,062);
  - the BOM is stripped (the first column comes through as `idempresa`, not `﻿idempresa`);
  - no field contains CR or LF, so embedded newlines can't inflate the count.
- **Checks in the script:**
  - the DuckDB column list equals the header that Python's `csv` module reads;
  - the raw row count equals the manifest `row_count`.
- **Provenance table** `snapshot_log`: source, file_name, sha256, size_bytes, source_last_modified, manifest_row_count, loaded_row_count, loaded_at, duckdb_version.

## 3. Typed views, with columns kept as published
Every view keeps every row and every original column name. New columns are added with a suffix.

**`production`, built on `raw_production`:**

| Type | Columns |
|---|---|
| `INTEGER` | `anio`, `mes`, `idpozo`, `idusuario` |
| `DOUBLE` | `prod_pet` (m³), `prod_gas` (thousand m³), `prod_agua` (m³), `iny_agua`, `iny_gas`, `iny_co2`, `iny_otro`, `tef` (days), `vida_util`, `profundidad`, `coordenadax`, `coordenaday` |
| `BOOLEAN` | `rectificado`, `habilitado` (`t`/`f`) |
| `TIMESTAMP` | `fechaingreso` (`YYYY-MM-DD HH:MM:SS.f`, 3–6 fractional digits) |
| `DATE` | `fecha_data` (`YYYY-MM-DD`; always the last day of `anio`/`mes`, checked on all rows) |
| `VARCHAR` | everything else, as published |
| Added | `period_month` = `make_date(anio, mes, 1)`; `*_norm` = `lower(trim(x))` for `formacion`, `sub_tipo_recurso`, `areapermisoconcesion`, `areayacimiento`, `empresa`, `tipopozo`, `tipoestado`, `tipoextraccion`, `cuenca` |

**`fracture_job`, built on `raw_fracture`:**

| Type | Columns |
|---|---|
| `INTEGER` | `id_base_fractura_adjiv`, `idpozo`, `cantidad_fracturas`, `anio_if`, `mes_if`, `anio_ff`, `mes_ff`, `anio_carga`, `mes_carga`, `anio`, `mes` |
| `DOUBLE` | `longitud_rama_horizontal_m`, `arena_bombeada_nacional_tn`, `arena_bombeada_importada_tn`, `agua_inyectada_m3`, `co2_inyectado_m3`, `presion_maxima_psi`, `potencia_equipos_fractura_hp` |
| `DATE` | `fecha_inicio_fractura`, `fecha_fin_fractura` (all 5,062 are ISO `YYYY-MM-DD` and all parse) |
| `TIMESTAMP` | `fecha_data` (`YYYY-MM-DD HH:MM:SS.f`, 4–6 fractional digits) |
| Added | `*_norm` for `formacion_productiva`, `tipo_reservorio`, `subtipo_reservorio`, `areapermisoconcesion`, `yacimiento`, `tipo_terminacion`, `cuenca` |

**Cast failures.** A failure is a raw value that is not NULL but becomes NULL in the typed view. A view `cast_failures` counts them for every cast column, and the counts are saved.

**Trap found: `TRY_CAST('17.85' AS INTEGER)` returns 18; it rounds silently.** Integer casts therefore first require the string to match `^-?[0-9]+$`. A decimal string in an integer column becomes NULL and is counted as a failure; it is never rounded.

**Normalization.** Text is trimmed and lowercased, with accents kept. Trimming matters: `areapermisoconcesion` has trailing spaces in 47,562 rows. It's consistent per area, so the 117 distinct values stay 117 after trimming.

**Column meanings for Adjunto IV, inferred because there is no dictionary.** These are measured on all rows; I'll record them as pitfalls, not decisions:
- `anio`/`mes` = `anio_if`/`mes_if`, the month the fracture started;
- `anio_carga`/`mes_carga` = the month of `fecha_data`;
- `fecha_data` here is a load timestamp, not a period. The production column with the same name is the period's last day.

## 4. Fracture collapse to one row per `idpozo`
**(a) `fracture_job`:** all 5,062 rows, typed.

**(b) `fracture_well_diagnostics`, one row per `idpozo`, measurement only.** Columns:
- `n_rows`;
- `n_exact_duplicate_rows` (same lateral, stages, dates and water);
- `n_distinct_positive_laterals`, `lateral_min_pos`, `lateral_max`;
- `has_zero_lateral`;
- first and last fracture start;
- `days_first_to_last_start`;
- `has_end_before_start` and `has_date_after_snapshot`.

**(c) `fracture_per_well`: needs your choice.** In Vaca Muerta, 3,118 `idpozo` have one row and 14 have two. Those 14 split into four patterns:

| Pattern | Example | Wells |
|---|---|---|
| One fracture campaign reported as two jobs, same lateral | 160206: Dec 2018 (15 stages) + Jan 2019 (19 stages), lateral 2,516 both | 5 |
| Exact or near-duplicate resubmission | 161308 identical; 162599 / 162600 resubmitted in 2023; 162243 with 3,063 vs 3,053.3 m | 4 |
| Second job about 5 years later with a **different, shorter lateral** (re-frac or re-completion?) | 161998: 2020, 2,708 m / 56 stages → 2026, 1,951 m / 34 stages | 4 |
| Both rows with lateral 0 | 162357 | 1 |

The candidate rules:
- **A. Latest report wins** (max `fecha_data`). This gives the 2026 lateral to wells that have produced since 2021, and keeps only half of a split campaign. Wrong for the split-campaign and re-frac patterns.
- **B. Aggregate:** sum stages and volumes, take the maximum lateral. This double-counts resubmissions, and mixes the original completion with the re-frac.
- **C. Earliest job wins (recommended; approved):** take the lateral, stages and dates of the job with the earliest `fecha_inicio_fractura`. Ordering is explicit: a NULL `fecha_inicio_fractura` sorts last, and ties are broken by the lowest `id_base_fractura_adjiv`.
  - Production decline is driven by the original completion, and in every split-campaign or duplicate case the earliest row carries the right lateral.
  - It carries flags so stage 3 can see what was hidden: `n_rows`, `has_later_job` (a later start more than 180 days after the first), and `lateral_differs`.
  - Completion volumes (sand, water) are passed through from that same first job and documented as possibly partial for split campaigns. Only the lateral is used downstream.

The view and the SQL comment will say *"provisional until decision 5.x (stage 3)"*. Zero laterals are passed through unchanged; whether a lateral is valid is a stage 3 rule.

The re-frac pattern also matters beyond the lateral: a re-frac changes the decline shape. That's a stage 3 question, and I'll add it as a pitfall.

## 5. Grain and join diagnostics, saved
These go to a database table `load_diagnostics` (metric, value, note, snapshot sha256) and to `reports/stage2_load_diagnostics.csv`, which is versioned so findings can cite it. The table below shows what exploration found:

| Metric | Exploration value |
|---|---|
| Duplicated `(idpozo, anio, mes)` | 0 |
| Distinct `idpozo` / `sigla` | 5,164 / 4,979 |
| `sigla` with more than one `idpozo` (several formations) | 167 |
| `idpozo` with more than one `empresa` (operator change) | 1,006 |
| `idpozo` with more than one `sigla`, formation or area | 0 / 0 / 0 |
| `tef` NULL / 0 / > days in month (max 79.34) | 0 / 83,657 / 71 |
| `prod_pet` NULL / negative; `prod_gas` negative | 0 / 1 / 2 |
| `sub_tipo_recurso` NULL (of which `vaca muerta`) | 460 (116) |
| Rows with x and y apparently swapped | 70 rows, 1 `idpozo` |
| `idpozo` in production not in Adjunto IV, and the reverse | computed per formation |
| Fracture: end before start / date after snapshot | 41 / 2 |
| Fracture: `formacion` or `sigla` disagreeing with production for the same `idpozo` | 0 / 0 |
| Join: matched / unmatched production rows and wells | computed |

## 6. Control totals (fail loudly; nothing hardcoded)
- **Raw row count equals manifest `row_count`.** That count comes from Python's `csv` module, so it's independent of DuckDB.
- **Typed view row count equals raw row count,** for both sources.
- **`fracture_per_well` has unique `idpozo`,** and its well count equals the distinct `idpozo` in `fracture_job`.
- **The `production` ⟷ `fracture_per_well` left join** (view `production_fracture`, on `idpozo`) has the same row count before and after. Matched and unmatched counts are reported.
- **Volume sums** (`prod_pet`, `prod_gas`, `prod_agua`): DuckDB's sum over the typed DOUBLE columns must equal an **independent** sum computed in Python by streaming the CSV with `csv` and adding exact `Decimal` values. The tolerance is a relative difference of 1e-9.

## 7. Script design
- **Command:** `src/load.py`, run as `.venv\Scripts\python src\load.py [--snapshot YYYY-MM-DD]`.
- **SQL files** in `sql/`, executed in this order:
  - `01_raw_tables.sql`: the file paths are passed as DuckDB variables, so the SQL holds no paths.
  - `02_production_typed.sql`
  - `03_fracture_job_typed.sql`
  - `04_cast_failures.sql`
  - `05_fracture_well_diagnostics.sql`
  - `06_fracture_per_well.sql`
  - `07_production_fracture.sql`
  - `08_load_diagnostics.sql`
- **Build and replace:** the database is built in `vaca_muerta.duckdb.tmp`. It replaces `vaca_muerta.duckdb` with `os.replace` only after every check passes. On failure the temporary file is removed and the run exits non-zero. Nothing in `data/raw/` is touched.
- **Storage:** the typed layers are views (cheap, always consistent with raw). `load_diagnostics` and `snapshot_log` are tables.

## 8. Housekeeping
- Add the command to the *Commands* section of `CLAUDE.md`.
- No new dependencies; `duckdb` is already pinned.

## Decisions for you
1. **Collapse rule C (earliest job wins, with flags)** for `fracture_per_well`, or A or B?
2. **Swapped coordinates (70 rows, 1 well):** measure only in stage 2 and fix in stage 3? That's my recommendation, per "measure, do not fix".
3. **Normalization keeps accents** (`formación improductiva`), only trim and lowercase. OK?

## Author's answers (2026-10-31)
1. **Rule C approved.** A NULL `fecha_inicio_fractura` sorts last, then the lowest `id_base_fractura_adjiv` wins.
2. **Swapped coordinates: measure only.** The diagnostics state the exact detection criterion and report that well's formation and area.
3. **Keep accents** (trim and lowercase only). Add a diagnostic with the distinct counts of `areapermisoconcesion_norm` and `empresa_norm`, with and without `strip_accents()`.
4. **Pitfalls to add, not decided in stage 2:**
   - `idpozo` with several `empresa` (1,006);
   - `tef` = 0 and `tef` > days in month;
   - the 460 rows with NULL `sub_tipo_recurso` (116 in Vaca Muerta).
