# CLAUDE.md

## Project

Portfolio project: decline curve analysis of unconventional Vaca Muerta wells using public production data from Argentina's Secretaría de Energía. Fit a physical decline model per well, build P10/P50/P90 type curves and EUR distributions by area, and test how well the forecasts hold up by hiding the most recent months (hindcast).

Goal: show that a physical model can be fitted to messy real-world data with a defensible method and honest uncertainty. A smaller analysis with a clear question and sound method beats many superficial ones.

This is a production-data analysis, not a reservoir study: there is no pressure, PVT or completion-design detail beyond the fracture dataset. Never present results as reserves estimates.

### Analytical question

> How much oil does a typical horizontal Vaca Muerta oil-window well recover (EUR, P10/P50/P90, per 1,000 m of lateral), how does it vary by concession area, and how accurate is that EUR when the last 12 months of history are hidden and forecast?

Scope decisions are in [decision 1](docs/decisions.md#1-analytical-question-and-scope). Gas-window wells, gas forecasts and cohort-by-start-year comparisons are possible extensions, not commitments.

## Current status

Update this section at the end of every task, so the next session starts from here.

- **Planning: done (2026-10-30).** Question, scope, pipeline and deliverables agreed with the author ([decisions 1–4](docs/decisions.md)).
- **Stage 1 (ingest): done (2026-10-31).** [`src/ingest.py`](src/ingest.py) downloads production, Adjunto IV and the production field dictionary into `data/raw/` and records them in [`data/manifest.csv`](data/manifest.csv). First snapshot is 2026-10-31: production has 431,322 rows covering 2006-01 to 2026-09 (source last modified 2026-10-22); Adjunto IV has 5,062 rows. Both are UTF-8 with BOM and comma-delimited, and all key columns are present. Failure paths were tested (missing column, ragged row, non-UTF-8, same-day skip, `--force` naming).
- **Stage 2 (load): done (2026-10-31).** [`src/load.py`](src/load.py) builds `data/processed/vaca_muerta.duckdb` from the latest manifest snapshot by running [`sql/00–08`](sql/). Plan and the author's answers: [`docs/plans/stage-2-plan.md`](docs/plans/stage-2-plan.md). Diagnostics: [`reports/stage2_load_diagnostics.csv`](reports/stage2_load_diagnostics.csv), also the `load_diagnostics` table.
  - **Database contents:** raw tables `raw_production` and `raw_fracture` (all VARCHAR, as published); typed views `production` and `fracture_job`; `fracture_well_diagnostics`; `fracture_per_well`, a **provisional** collapse using rule C (earliest job wins, until decision 5.x); `production_fracture`, a left join with no filtering; tables `cast_failures` and `snapshot_log`.
  - **Checks, all passed:**
    - raw rows equal the manifest and the csv-module count (431,322 / 5,062);
    - typed rows equal raw rows;
    - 0 cast failures in 41 cast columns;
    - `fracture_per_well` has 4,818 rows with unique `idpozo`;
    - the join keeps 431,322 rows before and after;
    - `prod_pet`, `prod_gas` and `prod_agua` sums equal an independent Decimal sum (relative difference below 1e-13).
  - The second run gave identical diagnostics. A forced fan-out failure exited 1 and left the existing database untouched.
  - **Key numbers:**
    - 5,164 `idpozo` and 4,979 `sigla`; 0 duplicated `(idpozo, anio, mes)`;
    - 3,453 Vaca Muerta `idpozo` in production, 329 of them with no Adjunto IV record;
    - 4,015 of 5,164 production `idpozo` have a fracture record;
    - 457 Vaca Muerta wells have lateral 0 after rule C.
- **Stage 3 (profile): phase A done (2026-11-03); waiting at gate 2.** Plan with the author's adjustments: [`docs/plans/stage-3-plan.md`](docs/plans/stage-3-plan.md).
  - **Built by `load.py`:**
    - the parameter table `analysis_params` from [`config/analysis_params.csv`](config/analysis_params.csv), the single home of every rule threshold. Decision-1 values and the provisional 5.1 gap are in it; TBD rules are added after gate 2.
    - evidence views [`sql/09–11`](sql/): `well_month`, `well_summary`, `ev_*`.
  - **Read-only evidence and figures:** [`src/profile_data.py`](src/profile_data.py) writes 30 CSVs to [`reports/profile/`](reports/profile/) and 10 figures `reports/figures/stage3_*.png`. Both are reproducible byte for byte.
  - **Evidence population:** 3,116 candidate wells (Vaca Muerta, SHALE, first producing month from 2013).
  - **Proposed rules 5.1–5.8 with their evidence:** [`docs/plans/stage-3-gate2-proposals.md`](docs/plans/stage-3-gate2-proposals.md). **None is approved yet.**
  - **Stage 2 cleanup done:** `load.py` writes the diagnostics CSV from the temporary database before publishing, and promotes both files together.
- **Next: gate 2.** The author approves 5.1–5.8 item by item, plus the two hindcast definitions at the end of the proposals file. Then phase B:
  - write `docs/decisions.md` 5.1+ and the parameters;
  - add the SQL views `12+` (rules, `well_universe`, `universe_funnel`) and their control totals in `load.py`;
  - export the funnel and write `reports/findings.md`;
  - update this file and the README.

## Pipeline

| Stage | What it does | Output |
|---|---|---|
| 1. ingest | Download both CSVs and the production field dictionary into `data/raw/`, record URL, download date, size, SHA-256 and row count in [`data/manifest.csv`](data/manifest.csv) | raw CSVs (not versioned) + manifest (versioned) |
| 2. load | Load CSVs into DuckDB (`data/processed/vaca_muerta.duckdb`) as raw VARCHAR tables; SQL views in [`sql/`](sql/) type, normalize and join them; fracture data collapsed to one row per well (provisional rule C); grain/join diagnostics measured, nothing filtered | DuckDB file (not versioned) + [`reports/stage2_load_diagnostics.csv`](reports/stage2_load_diagnostics.csv) |
| 3. profile | Coverage, control totals, duplicates, zero laterals, shut-in / choked months, oil vs gas window | `reports/` profile + decisions |
| 4. fit | Modified hyperbolic Arps per well (`scipy`), with fit-quality metrics and a flag for rejected fits | per-well parameters table |
| 5. type curves | EUR per 1,000 m distribution and P10/P50/P90 type curves by area | figures + tables |
| 6. hindcast | Truncate history, refit, forecast the hidden months, compare with actuals | error / bias tables + figures |
| 7. report | Figures in [`reports/figures/`](reports/figures/), [`reports/findings.md`](reports/findings.md), README summary | |

Code layout: SQL for cleaning, filtering and aggregation ([`sql/`](sql/)); Python in [`src/`](src/) for fitting, statistics and plots; [`notebooks/`](notebooks/) only narrate and call `src/` (no logic that exists only in a notebook). Every stage must be re-runnable from the raw files.

## Commands

Run everything from the repository root. On this machine `python` is not on PATH; use the `py` launcher (Python 3.13) to create the environment, then the venv's interpreter.

```powershell
# Environment (once)
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# Stage 1: ingest (standard library only). Downloads today's snapshot of every source into
# data/raw/ and appends to data/manifest.csv. A source whose snapshot already exists today is skipped.
.venv\Scripts\python src\ingest.py
.venv\Scripts\python src\ingest.py --source production   # one source: production | fracture | dictionary
.venv\Scripts\python src\ingest.py --force               # extra same-day snapshot, file name gets a _HHMMSS suffix
```

```powershell
# Stage 2: load. Verifies the snapshot files against the manifest (size, SHA-256), rebuilds
# data/processed/vaca_muerta.duckdb from scratch by running sql/NN_*.sql in order, checks control
# totals, and writes reports/stage2_load_diagnostics.csv. Idempotent.
.venv\Scripts\python src\load.py                          # latest manifest snapshot
.venv\Scripts\python src\load.py --snapshot 2026-10-31    # a specific snapshot (download date)
```

```powershell
# Stage 3: profile (after load.py). Read-only: exports evidence to reports/profile/ and draws
# reports/figures/stage3_*.png. Rule thresholds are NOT here: they live in config/analysis_params.csv,
# which load.py loads into the table analysis_params (re-run load.py after editing it).
.venv\Scripts\python src\profile_data.py
```

The script is named `profile_data.py`, not `profile.py`: a `profile.py` in `src/` would shadow Python's standard-library `profile` module (imported by `cProfile`) when run from that folder.

`requirements.txt` pins the full decision-2 stack (direct and transitive dependencies) as frozen on 2026-10-31.

Load behaviour:
- The database is built in `vaca_muerta.duckdb.tmp` and replaces the existing file only after every check passes.
- On any failure the `.tmp` file is removed, the previous database is left untouched, and the exit code is non-zero.
- A SQL file in `sql/` is executed only if its name matches `NN_*.sql`; files run in name order.
- To query the database, open it read-only, e.g. `duckdb.connect('data/processed/vaca_muerta.duckdb', read_only=True)`. An open connection blocks the next `load.py` run from replacing the file.

Ingest behaviour:
- A network failure deletes the `.part` file, which is the only file the script ever deletes.
- A content failure (encoding, delimiter, key columns, ragged rows) leaves `<file>.rejected` in `data/raw/` for inspection and writes nothing to the manifest. The exit code is non-zero in both cases.

## Data sources

Secretaría de Energía, published on its own open-data portal **datos.energia.gob.ar** (the primary source, which hosts the files) and mirrored on datos.gob.ar, under **CC-BY 4.0** (attribution required in README and figures). `src/ingest.py` resolves each file through the upstream CKAN API by resource id. The exact download URL of every snapshot is in the manifest.

- **Production:** "Producción de Pozos de Gas y Petróleo No Convencional".
  - Dataset page: <https://datos.energia.gob.ar/dataset/produccion-de-petroleo-y-gas-por-pozo> (mirror: [datos.gob.ar](https://datos.gob.ar/dataset/produccion-de-petroleo-y-gas-por-pozo)).
  - Resource `b5b58cdc-9e07-41f9-b392-fb9ec68b0725`; download: `https://datos.energia.gob.ar/dataset/c846e79c-026c-4040-897f-1ad3543b407c/resource/b5b58cdc-9e07-41f9-b392-fb9ec68b0725/download/produccin-de-pozos-de-gas-y-petrleo-no-convencional.csv`.
  - Field dictionary: the README of [datosenergia/produccion-de-petroleo-y-gas-por-pozo](https://github.com/datosenergia/produccion-de-petroleo-y-gas-por-pozo), pinned at commit `595c090` and saved in `data/raw/`. It describes the yearly production files, which have the same columns as the unconventional file, except that the unconventional file adds `coordenadax`, `coordenaday` and `fecha_data`. Monthly, one row per well × month. Key columns: `idpozo`, `anio`, `mes`, `prod_pet` (m³), `prod_gas` (**thousand** m³), `prod_agua` (m³), `tef` (effective production days), `tipopozo`, `tipoestado`, `empresa`, `formacion`, `areapermisoconcesion`, `areayacimiento`, `sub_tipo_recurso` (SHALE / TIGHT), `coordenadax`, `coordenaday`.
- **Fracture data (Adjunto IV):** "Datos de fractura de pozos de hidrocarburos (Adjunto IV) – Actualización diaria".
  - Dataset page: <https://datos.energia.gob.ar/dataset/datos-de-fractura-de-pozos-adjunto-iv> (mirror: [datos.gob.ar](https://datos.gob.ar/dataset/datos-de-fractura-de-pozos-adjunto-iv)).
  - Resource `2280ad92-6ed3-403e-a095-50139863ab0d`; download: `https://datos.energia.gob.ar/dataset/71fa2e84-0316-4a1b-af68-7f35e41f58d7/resource/2280ad92-6ed3-403e-a095-50139863ab0d/download/datos-de-fractura-de-pozos-de-hidrocarburos-adjunto-iv-actualizacin-diaria.csv`.
  - Updated daily, flagged as **preliminary**. One row per fracture job. Key columns: `idpozo`, `formacion_productiva`, `longitud_rama_horizontal_m`, `cantidad_fracturas`, `arena_bombeada_*_tn`, `agua_inyectada_m3`, `fecha_inicio_fractura`, `fecha_fin_fractura`. Joined to production on `idpozo`.

Both sources change over time. Every result refers to the snapshot recorded in [`data/manifest.csv`](data/manifest.csv); a new download is a new snapshot and its control totals must be re-checked.

Third-party dashboards (e.g. [VacaData](https://vacadata.ar/tablero)) are only cross-checks (well counts by operator), never a data source.

## Analytical conventions (mandatory)

Recorded in [decision 5 of `docs/decisions.md`](docs/decisions.md#5-analytical-conventions). Items marked *TBD* are fixed during profiling (stage 3) and recorded there **before** they are used.

- **Well universe:** `formacion` = Vaca Muerta, `sub_tipo_recurso` = SHALE, horizontal wells with a valid lateral length in Adjunto IV, first production month from 2013 onward. Rule for "valid lateral" (zeros, duplicates, outliers): *TBD*.
- **Oil vs gas window:** classified by cumulative GOR over the first months of production. Threshold and window: *TBD*. GOR (m³/m³) = `prod_gas * 1000 / prod_pet` (gas is in thousand m³).
- **Time axis:** months on production, counted from the first month with `tef > 0` and `prod_pet > 0`. Calendar dates are context only.
- **Rate:** calendar-day rates mislead when a well was shut in part of the month. Use `prod_pet / tef` (m³ per effective day). Months with `tef = 0` are excluded from fits; how to treat low-`tef` or choked early months: *TBD*.
- **Model:** modified hyperbolic Arps — hyperbolic with bounded `b` and a switch to exponential at a terminal decline `Dmin`. Never report EUR from a pure hyperbolic with `b > 1` (it diverges). Bounds for `b`, `Dmin` value, EUR horizon and economic-limit rate: *TBD*, all recorded in decision 5.
- **Minimum history:** 12 producing months to fit; 36 to enter the hindcast. Wells below these thresholds are counted and reported, never silently dropped.
- **Normalization:** EUR per 1,000 m of lateral. This assumes EUR scales linearly with lateral length; state that assumption wherever normalized figures appear.
- **Percentiles:** petroleum convention — **P10 is the high case, P90 the low case** (P10 ≥ P50 ≥ P90). Label every chart and table explicitly.
- **Groups:** type curves by `areapermisoconcesion`; operator only as a secondary split when an area has several. Areas below the minimum well count (*TBD*) are pooled as "Other" and the count is reported.
- **Hindcast:** fit on history up to `T − 12` months, forecast months `T − 11 … T`, compare with actuals. Report cumulative-volume error and bias (signed), by history length and by group.

A new convention that affects how data is interpreted goes into decision 5 before it is used.

## Definition of done

### A stage or analysis is done when

1. Before starting, a short plan (purpose, inputs, method, outputs, checks) was presented and the author approved it. After approval, implement without stopping for small details.
2. It runs end to end from the repository root with the command documented in [Commands](#commands), from raw files or the previous stage's outputs.
3. It checks its control totals (row counts, wells, volumes) against the previous stage and fails loudly on a mismatch. Row counts are compared before and after every join.
4. Wells excluded at each filter are counted by reason (an exclusion funnel), so the final universe can be traced back to the raw data.
5. Figures are saved in [`reports/figures/`](reports/figures/) with units, percentile convention and source attribution.
6. Results go into [`reports/findings.md`](reports/findings.md) under **Observations / Inferences / Hypotheses / Uncertainty / Needs additional data**. Every number in it comes from a saved output (or is derived from one with the arithmetic shown).
7. New conventions are in [decision 5](docs/decisions.md#5-analytical-conventions), and [Current status](#current-status) and the README are updated.

## Known pitfalls

- `prod_gas` is in **thousand** m³; `prod_pet` and `prod_agua` are in m³.
- Adjunto IV can have several rows per well and lateral lengths of 0. Collapse to one row per `idpozo` with a documented rule before joining, or the join fans out production rows.
  - `fracture_per_well` does this with **provisional** rule C (earliest job wins), pending decision 5.x.
  - In the 2026-10-31 snapshot, 14 Vaca Muerta `idpozo` have two rows. They show four patterns: a split campaign, a resubmission, a second job about 5 years later with a different lateral, and both laterals 0.
  - 458 Vaca Muerta job rows have lateral 0.
- A later fracture job (`has_later_job`: start more than 180 days after the first job; 113 wells overall, 4 in Vaca Muerta) may be a re-frac. A re-frac resets the decline, so a single Arps fit across it would be wrong. Stage 3 decides how to treat these wells.
- A fracture job can postdate a well's first production. For example, `idpozo` 136085 has produced since 2011, but its only Adjunto IV job is from 2017, with lateral 0 and 3 stages. Old wells re-stimulated later appear in Adjunto IV with the later job, so compare the fracture date with the first production month before using a fracture record as the well's completion.
- `TRY_CAST('17.85' AS INTEGER)` in DuckDB returns 18: it **rounds** instead of failing. Integer casts must check that the value is integral first; `sql/00_macros.sql` (`strict_int`) does.
- DuckDB returns rows in **no guaranteed order** without `ORDER BY`, even from the same view twice. Seeded sampling, line plots and exported CSVs must sort explicitly, with a tie-breaker.
  - Stage 3 found this through a "random" sample that changed between runs, and line plots that jumped across months.
- **Reporting artefact in 2026-07:** about 150 non-Vaca Muerta gas `idpozo` that had reported zero oil for years report oil from 2026-07, almost all filed on 2026-08-14. Their oil-based first producing month (2026-07) is not a real start.
  - For gas wells the oil-based time axis can start years late. 54 Vaca Muerta candidate wells produced gas for more than 12 months before their first oil month (`ev_gas_before_oil`).
- **Operator names include renames of the same company** (e.g. Vista Energy Argentina SAU / Vista Oil & Gas Argentina SAU / SA). Counting distinct `empresa` overstates operator changes and operators per area; never treat two legal names as two operators without checking.
- **Adjunto IV dates contain typos:** 32 candidate wells have a job ending before it starts, some with day and month apparently swapped (two dated after the snapshot). Use fracture dates only as flags, never to include or exclude a well, unless a decision says otherwise.
- Early-life choke management, shut-ins and gas-takeaway limits distort decline shape; `tef` corrects shut-ins only partially. Inspect fits by eye for a sample of wells before trusting aggregates.
- Young wells have short histories and very uncertain forecasts; type curves dominated by young wells inherit that uncertainty. Report the history-length distribution of each group.
- Survivorship: wells with long histories are older wells and may differ systematically from new ones (completion design changed a lot after 2016).
- Coordinates: the dictionary documents WGS84 geographic coordinates in decimal degrees, but its axis labels are swapped. It calls `coordenadax` latitude and `coordenaday` longitude, while the data has `coordenadax ≈ -69` (longitude) and `coordenaday ≈ -39` (latitude).
  - Stage 2 measured the full range (`load_diagnostics`, section *coordinates*). 70 rows have x and y swapped, all of one well: `idpozo` 162058, formation `agrio`, area EL MANGRULLO, all 70 of its rows. The criterion is `coordenadax > -50 AND coordenaday < -50`.
  - No other row falls outside Argentina, and each `idpozo` has a single coordinate pair.
  - These rows were measured, not fixed; fix them in stage 3 before any map.
- `idpozo` is the "identificador del pozo por formación productiva" (dictionary): one id per well **and producing formation**, not per wellbore. The wellbore is `sigla`. Count wells and join fracture data with this in mind; one `sigla` can have several `idpozo`.
- Adjunto IV has **no published field dictionary**. Measured on all rows of the 2026-10-31 snapshot, with 0 exceptions (re-checked on every load):
  - `anio`/`mes` = `anio_if`/`mes_if` = the month the fracture **started**;
  - `anio_ff`/`mes_ff` = the month it ended;
  - `fecha_data` is a **load timestamp**, with `anio_carga`/`mes_carga` as its month.
  - Production's `fecha_data` means something else: the last day of the reported month. The two columns share a name, so never compare them.
  - Other anomalies: 41 jobs end before they start, and 2 have dates after the snapshot.
- `idpozo` with several `empresa`: 1,006 of 5,164 `idpozo` change operator during their history. An operator split must say which operator is used (first, last, or by month). This is not decided in stage 2.
- `tef` anomalies, measured in stage 2 and not decided:
  - `tef = 0` in 83,657 rows;
  - `tef` greater than the days in the month in 71 rows (maximum 79.34).
  - Rates `prod_pet / tef` need a rule for both cases; it belongs in decision 5.
- `sub_tipo_recurso` is NULL in 460 production rows; 116 of them are Vaca Muerta, all in 2 `idpozo`. The universe filter `sub_tipo_recurso = SHALE` would drop those rows silently, so stage 3 must decide whether these wells are SHALE (for example from their other rows or from Adjunto IV) and count them in the exclusion funnel. This is not decided in stage 2.
- `areapermisoconcesion` has trailing spaces in 47,562 rows. Group and filter on `areapermisoconcesion_norm` (trimmed, lowercased). Stripping accents changes no distinct count for areas (117) or operators (55).
- Files are hosted on **datos.energia.gob.ar**; datos.gob.ar only mirrors the metadata and its links point upstream. Cite the primary source (Secretaría de Energía, datos.energia.gob.ar) in attribution.
- Text values are lowercase in some columns (`formacion` = `vaca muerta`, `precuyo`; Adjunto IV `formacion_productiva` = `vaca muerta`) and mixed case in others (`sub_tipo_recurso` = `SHALE`). Filter with normalized, case-insensitive comparisons.
- The production file starts at **2006-01**. A well already producing then shows 2006-01 as its first month (left-censored); this applies to about 100 Vaca Muerta SHALE `idpozo` in the 2026-10-31 snapshot, a rough count to be redone in stage 3. "First production from 2013" must be read as "first month in the file from 2013", and that only holds for wells whose first month is after 2006-01.
- The unconventional production file is updated less often than the yearly all-wells files (2026-10-22 vs 2026-10-31 in the first snapshot). Check `source_last_modified` and the last `(anio, mes)` before treating the latest months as complete; the most recent months may also be missing late filings.
- The server does not always send `Content-Length` (it was absent for both CSVs on the first run and present on a later request). The truncation check in ingest therefore only fires sometimes; the SHA-256 and the row count in the manifest are the reliable integrity record.

## Where knowledge lives

| File | Contents | Update when |
|---|---|---|
| [`docs/decisions.md`](docs/decisions.md) | Scope, method and analytical decisions with justification | A decision affects scope, semantics, method or reproducibility |
| [`data/manifest.csv`](data/manifest.csv) | Snapshot of each downloaded source (URL, date, size, SHA-256) | Each download |
| [`reports/findings.md`](reports/findings.md) | Results and how far each can be taken | Each stage with results is completed |
| [`reports/figures/`](reports/figures/) | Saved figures (evidence for findings) | Each run that produces figures |
| This file, [Current status](#current-status) and [Known pitfalls](#known-pitfalls) | Where the project is, and traps worth remembering | End of every task / when a new trap is found |

When the author corrects a mistake, record the lesson where it will prevent a repeat: a pitfall here, a convention in decision 5, or a check in the code.

## Working rules

- Ask before decisions that change the analytical question, scope, data semantics, model choice, technology choices, or that are destructive or a large refactor. Otherwise act without asking about small details.
- Fix data problems at the stage where they originate; do not mask them downstream.
- Never edit, move or delete files in `data/raw/`; a new snapshot is a new download recorded in the manifest.
- Point out issues, inconsistencies or better alternatives, but do not expand scope without a reason.
- In results, separate what the data shows, what can be inferred, what is hypothesis, what is uncertain, and what needs more data. No unsupported claims about reservoir quality, operator performance or reserves.

## Conventions

- English for documentation, filenames and code. Source column names are kept as published (Spanish).
- SQL: readable, one logical responsibility per file, comments that explain why.
- Python: functions in `src/`, small and testable; physical units in variable names or docstrings (`rate_m3_per_day`, `d_min_per_year`).
- Language with the author: English in execution sessions (implementing a stage); Spanish (rioplatense) in planning and tracking sessions.
- Git: the author runs git from their own terminal (git is not on the PATH of Claude's shell). No commits or pushes unless asked. Keep changes focused; commit messages describe the actual change.
