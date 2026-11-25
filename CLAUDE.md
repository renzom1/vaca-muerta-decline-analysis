# CLAUDE.md

## Project

Portfolio project: decline curve analysis of unconventional Vaca Muerta wells using public production data from Argentina's Secretaría de Energía. Fit a physical decline model per well, build P10/P50/P90 type curves and EUR distributions by area, and test how well the forecasts hold up by hiding the most recent months (hindcast).

Goal: show that a physical model can be fitted to messy real-world data with a defensible method and honest uncertainty. A smaller analysis with a clear question and sound method beats many superficial ones.

This is a production-data analysis, not a reservoir study: there is no pressure, PVT or completion-design detail beyond the fracture dataset. Never present results as reserves estimates.

### Analytical question

> How much oil does a typical horizontal Vaca Muerta oil-window well recover (EUR, P10/P50/P90, per 1,000 m of lateral), how does it vary by concession area, and how accurate is that EUR when the last 12 months of history are hidden and forecast?

Scope decisions are in [decision 1](docs/decisions.md#1-analytical-question-and-scope). Gas-window wells, gas forecasts and cohort-by-start-year comparisons are possible extensions, not commitments.

## Current status

Update this section at the end of every task, so the next session starts from here. Detail per stage (what was built, checks, numbers) is in [`docs/status.md`](docs/status.md).

- **Stages 1–4 are done** (ingest, load, profile, fit) on the **2026-10-31 snapshot**. Decisions 5.1–5.14 are recorded and every threshold is in [`config/analysis_params.csv`](config/analysis_params.csv). Results: [`reports/findings.md`](reports/findings.md).
- **Well universe** (table `well_universe`): **1,471 wells to fit**, **811** of them in the hindcast set.
- **Fits** (table `well_fit`, written by `src/fit.py`; re-run after every `load.py`):
  - **1,095 accepted, 376 rejected** (25.6%); rejected wells are kept with their reason;
  - rejection is uneven by area and by start year (`reports/fit/fit_rejection_by_*.csv`);
  - wells with 12–23 usable months have `b` fixed at 1.06 (5.11b).
- **Committed sensitivities, not yet run:**
  - stage 5: `b` ≤ 1.5; `Dmin` 5% and 10%; a 20-year horizon; economic limits of 0.5 and 2 m³/d; GOR thresholds of 356 and 900;
  - stage 5: propagate the uncertainty of the fixed `b`;
  - stage 6: a hindcast minimum of 18 usable months; GOR thresholds of 356 and 900.
  - Stages 5–6 also report results with and without rejected wells and wells flagged "`b` = 0 with no terminal decline".
  - The 12-month long shut-in sensitivity (stage 4) is done.
- **Next: stage 5 (type curves).** Present a plan first. It reads `well_fit` through `fit.read_well_fit()`, which checks the snapshot date and `model_version`.

## Pipeline

| Stage | What it does | Output |
|---|---|---|
| 1. ingest | Download both CSVs and the production field dictionary into `data/raw/`, record URL, download date, size, SHA-256 and row count in [`data/manifest.csv`](data/manifest.csv) | raw CSVs (not versioned) + manifest (versioned) |
| 2. load | Load CSVs into DuckDB as raw VARCHAR tables; SQL views in [`sql/`](sql/) type, normalize and join them; grain and join diagnostics measured, nothing filtered | `data/processed/vaca_muerta.duckdb` (not versioned) + [`reports/stage2_load_diagnostics.csv`](reports/stage2_load_diagnostics.csv) |
| 3. profile | Evidence for the data-quality rules; builds usable history, fit-usable months, the well universe and the exclusion funnel | `reports/profile/`, figures, decisions 5.1–5.9 |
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
# Stage 2 and the stage 3 rule objects: load. Verifies the snapshot files against the manifest
# (size, SHA-256), rebuilds data/processed/vaca_muerta.duckdb from scratch by running sql/NN_*.sql
# in order, checks control totals, and writes reports/stage2_load_diagnostics.csv. Idempotent.
.venv\Scripts\python src\load.py                          # latest manifest snapshot
.venv\Scripts\python src\load.py --snapshot 2026-10-31    # a specific snapshot (download date)
```

```powershell
# Stage 3: profile (after load.py). Read-only: exports evidence to reports/profile/ and draws
# reports/figures/stage3_*.png. Rule thresholds are NOT here: they live in config/analysis_params.csv,
# which load.py loads into the table analysis_params (re-run load.py after editing it).
.venv\Scripts\python src\profile_data.py
```

```powershell
# Stage 4: fit (after load.py; re-run after EVERY load.py, which rebuilds the database and drops
# the fit tables). Fits the approved model (decisions 5.10-5.14) to every fit-universe well, writes
# tables well_fit, fit_funnel, well_fit_shutin12 and reports/fit/*.csv, figures stage4_fit_*.png.
.venv\Scripts\python src\fit.py

# Stage 4 gate 2 evidence (already run; re-run only to reproduce reports/fit/gate2_*.csv, ~15 min).
.venv\Scripts\python src\fit_evidence.py

# Unit tests (model, fitting, approved rules) on synthetic data.
.venv\Scripts\python -m unittest discover -s tests -v
```

The script is named `profile_data.py`, not `profile.py`: a `profile.py` in `src/` would shadow Python's standard-library `profile` module when run from that folder.

`requirements.txt` pins the full decision-2 stack (direct and transitive dependencies) as frozen on 2026-10-31.

Load behaviour:
- The database is built in `vaca_muerta.duckdb.tmp` and replaces the existing file only after every check passes. On any failure the `.tmp` file is removed, the previous database is left untouched, and the exit code is non-zero.
- A SQL file in `sql/` is executed only if its name matches `NN_*.sql`; files run in name order.
- To query the database, open it read-only, e.g. `duckdb.connect('data/processed/vaca_muerta.duckdb', read_only=True)`. An open connection blocks the next `load.py` run from replacing the file.

Ingest behaviour:
- A network failure deletes the `.part` file, which is the only file the script ever deletes.
- A content failure (encoding, delimiter, key columns, ragged rows) leaves `<file>.rejected` in `data/raw/` for inspection and writes nothing to the manifest. The exit code is non-zero in both cases.

## Data sources

Secretaría de Energía, published on its own open-data portal **datos.energia.gob.ar** (the primary source, which hosts the files) and mirrored on datos.gob.ar, under **CC-BY 4.0** (attribution required in README and figures). `src/ingest.py` resolves each file through the upstream CKAN API by resource id. The exact download URL of every snapshot is in the manifest.

- **Production:** "Producción de Pozos de Gas y Petróleo No Convencional".
  - Dataset page: <https://datos.energia.gob.ar/dataset/produccion-de-petroleo-y-gas-por-pozo>. Resource `b5b58cdc-9e07-41f9-b392-fb9ec68b0725`.
  - Field dictionary: the README of [datosenergia/produccion-de-petroleo-y-gas-por-pozo](https://github.com/datosenergia/produccion-de-petroleo-y-gas-por-pozo), pinned at commit `595c090` and saved in `data/raw/`. It describes the yearly production files, which have the same columns as the unconventional file, except that the unconventional file adds `coordenadax`, `coordenaday` and `fecha_data`.
  - Monthly, one row per well × month. Key columns: `idpozo`, `anio`, `mes`, `prod_pet` (m³), `prod_gas` (**thousand** m³), `prod_agua` (m³), `tef` (effective production days), `tipopozo`, `tipoestado`, `empresa`, `formacion`, `areapermisoconcesion`, `areayacimiento`, `sub_tipo_recurso` (SHALE / TIGHT), `coordenadax`, `coordenaday`.
- **Fracture data (Adjunto IV):** "Datos de fractura de pozos de hidrocarburos (Adjunto IV) – Actualización diaria".
  - Dataset page: <https://datos.energia.gob.ar/dataset/datos-de-fractura-de-pozos-adjunto-iv>. Resource `2280ad92-6ed3-403e-a095-50139863ab0d`.
  - Updated daily, flagged as **preliminary**. One row per fracture job. Key columns: `idpozo`, `formacion_productiva`, `longitud_rama_horizontal_m`, `cantidad_fracturas`, `arena_bombeada_*_tn`, `agua_inyectada_m3`, `fecha_inicio_fractura`, `fecha_fin_fractura`. Joined to production on `idpozo`.

Both sources change over time. Every result refers to the snapshot recorded in [`data/manifest.csv`](data/manifest.csv); a new download is a new snapshot and its control totals must be re-checked.

Third-party dashboards (e.g. [VacaData](https://vacadata.ar/tablero)) are only cross-checks (well counts by operator), never a data source.

## Analytical conventions (mandatory)

The rules, with their evidence and justification, are in [decision 5 of `docs/decisions.md`](docs/decisions.md#5-analytical-conventions). The values live in [`config/analysis_params.csv`](config/analysis_params.csv), keyed by decision; SQL reads them with `param_num` / `param_text`. **Never hardcode a rule value, and never restate one here**: read the decision. This section lists only what to remember when writing code or results.

| Topic | Where | Remember |
|---|---|---|
| Well universe, lateral, re-frac | 5.1, 5.4, 5.7 | Built in `well_universe`; funnel in `universe_funnel`. Fracture dates are flags only. |
| Oil vs gas window | 5.2 | GOR in m³/m³ = `prod_gas * 1000 / prod_pet`. Stages 5–6 repeat with the sensitivity thresholds and report Loma Campana first. |
| Time axis, rate, fit-usable months | 5.3 | Fit axis is cumulative effective time (`t_eff_months`), rate is `prod_pet / tef`. **Forecasts assume tef = days in the month** (no future shut-ins). Excluded months stay in cumulative volumes. |
| Usable history | 5.3, 5.5 | Ends at T, a re-frac or a long shut-in (table `well_history`). |
| Minimum history | 5.3, 5.9 | Counted in **usable** months, not producing months. Wells below it are counted and reported, never silently dropped. |
| Groups, operators | 5.6 | Type curves by `areapermisoconcesion_norm`; small areas pooled as "Other" and listed. Report each P10/P90 with its bootstrap interval; P90 is the less certain end. |
| Hindcast | 5.9 | Holdout `T − 11 … T`, fit on history up to `T − 12`; set in `well_universe.in_hindcast`. Report signed error and bias, by history length and by group, with and without wells shut in during the holdout. |
| Model, fitting | 5.10, 5.11, 5.11b | Modified hyperbolic Arps (`src/arps.py`), robust log-rate fit (`src/decline_fit.py`), rules from the parameter table (`src/fit_rules.py`). Never report EUR from a pure hyperbolic with `b > 1`. Short histories have `b` fixed, so their `b` uncertainty must be propagated or reported. |
| `Dmin`, horizon, economic limit | 5.12, 5.13 | Horizon counted from the first producing month on effective time (a volume convention, not a date). Report the committed sensitivities alongside. |
| Fit quality, rejection | 5.14 | Rejected wells are a selection (short histories, regime breaks, some areas): report the rejected share by area and start year, and results with and without them. |
| Normalization | 1 | EUR per 1,000 m of lateral. This assumes EUR scales linearly with lateral length; state it wherever normalized figures appear. |
| Percentiles | 1 | Petroleum convention: **P10 is the high case, P90 the low case** (P10 ≥ P50 ≥ P90). Label every chart and table explicitly. |

A new convention that affects how data is interpreted goes into decision 5 before it is used.

## Definition of done

### A stage or analysis is done when

1. Before starting, a short plan (purpose, inputs, method, outputs, checks) was presented and the author approved it. After approval, implement without stopping for small details.
2. It runs end to end from the repository root with the command documented in [Commands](#commands), from raw files or the previous stage's outputs.
3. It checks its control totals (row counts, wells, volumes) against the previous stage and fails loudly on a mismatch. Row counts are compared before and after every join.
4. Wells excluded at each filter are counted by reason (an exclusion funnel), so the final universe can be traced back to the raw data.
5. Figures are saved in [`reports/figures/`](reports/figures/) with units, percentile convention and source attribution.
6. Results go into [`reports/findings.md`](reports/findings.md) under **Observations / Inferences / Hypotheses / Uncertainty / Needs additional data**. Every number in it comes from a saved output (or is derived from one with the arithmetic shown).
7. New conventions are in [decision 5](docs/decisions.md#5-analytical-conventions), and [Current status](#current-status), [`docs/status.md`](docs/status.md) and the README are updated.

## Known pitfalls

Traps that still apply. Resolved questions live in the decision that settled them.

**SQL and data handling**
- `prod_gas` is in **thousand** m³; `prod_pet` and `prod_agua` are in m³.
- `TRY_CAST('17.85' AS INTEGER)` in DuckDB returns 18: it **rounds** instead of failing. Integer casts must check that the value is integral first; `sql/00_macros.sql` (`strict_int`) does.
- DuckDB returns rows in **no guaranteed order** without `ORDER BY`, even from the same view twice. Seeded sampling, line plots and exported CSVs must sort explicitly, with a tie-breaker.
- Text case differs by column (`formacion` = `vaca muerta`, `sub_tipo_recurso` = `SHALE`): filter with normalized, case-insensitive comparisons. `areapermisoconcesion` has trailing spaces; group and filter on `areapermisoconcesion_norm`.
- `idpozo` is one id per well **and producing formation**, not per wellbore (`sigla`). One `sigla` can have several `idpozo`.
- The production file starts at **2006-01**: a well already producing then shows 2006-01 as its first month (left-censored). "First production from 2013" means "first producing month from 2013" (5.4).

**Fracture data (Adjunto IV)**
- It can have several rows per well and lateral lengths of 0. Collapse to one row per `idpozo` before joining (`fracture_per_well`, rule C in 5.1), or the join fans out production rows.
- A fracture job can postdate a well's first production (e.g. `idpozo` 136085 has produced since 2011; its only job is from 2017): old wells re-stimulated later appear with the later job.
- Dates contain typos (a job ending before it starts, some with day and month swapped, a few after the snapshot). Use them only as flags, never to include or exclude a well, unless a decision says otherwise.
- There is **no published field dictionary**. Measured: `anio`/`mes` = the month the fracture **started**, `anio_ff`/`mes_ff` = the month it ended, `fecha_data` = a **load timestamp**. Production's `fecha_data` is the last day of the reported month; the two columns share a name, so never compare them.

**Production data**
- **Reporting artefact in 2026-07:** about 150 non-Vaca Muerta gas `idpozo` that had reported zero oil for years report oil from 2026-07, almost all filed on 2026-08-14. Their oil-based first producing month is not a real start. For gas wells the oil-based time axis can start years late (`ev_gas_before_oil`).
- **Producing months are not usable months.** 116 wells with 12 or more producing months have fewer than 12 usable ones (ramp-up, low `tef`). Count `well_month_fit.is_fit_usable` whenever a rule says "months for a fit".
- **Long shut-ins break the decline** (5.3): restarts after gaps of 24 or more months are dispersed and look like new regimes; gaps of 12–23 months are indistinguishable from short ones on the effective-time axis.
- **Operator names include renames of the same company** (e.g. Vista Energy / Vista Oil & Gas). Never treat two legal names as two operators without checking.
- Early-life choke management, shut-ins and gas-takeaway limits distort decline shape; `tef` corrects shut-ins only partially. Inspect fits by eye for a sample of wells before trusting aggregates.
- The unconventional production file is updated less often than the yearly all-wells files. Check `source_last_modified` and the last `(anio, mes)` before treating the latest months as complete.

**Fitting**
- **`b` and `di` trade off** (within-well correlation 0.84–0.91): from 12–23 months of data `b` cannot be determined, which is why 5.11b fixes it. Never read a short well's fitted `b` as information.
- **`b` = 0 fits never reach `Dmin`**: the curve declines at `di` forever. They come from regime breaks late in the fit window and are flagged (`flag_b0_no_terminal_decline`), not rejected.
- **About 20% of free-`b` fits sit at `b` = 2**: the cap binds often, and the `b` ≤ 1.5 sensitivity (stage 5) shows how much it matters.
- **`np.where` evaluates both branches**: in vectorized model code, guard the branch not taken (e.g. clamp exponents), or it overflows and produces warnings that hide real ones.
- **`load.py` drops the fit tables** (`well_fit`, `fit_funnel`, `well_fit_shutin12`) when it rebuilds the database: re-run `src/fit.py`. `fit.read_well_fit()` refuses a table whose snapshot or `model_version` does not match.

**Interpretation**
- Young wells have short histories and very uncertain forecasts; type curves dominated by young wells inherit that uncertainty. Report the history-length distribution of each group. The hindcast set has no wells from 2024–2025, so its accuracy cannot be assumed for them.
- Survivorship: wells with long histories are older and may differ systematically from new ones (completion design changed a lot after 2016).

**Infrastructure**
- Files are hosted on **datos.energia.gob.ar**; datos.gob.ar only mirrors the metadata. Cite the primary source in attribution.
- The server does not always send `Content-Length`, so the truncation check in ingest only fires sometimes; the SHA-256 and row count in the manifest are the reliable integrity record.

## Where knowledge lives

| File | Contents | Update when |
|---|---|---|
| [`docs/decisions.md`](docs/decisions.md) | Scope, method and analytical decisions with justification and evidence | A decision affects scope, semantics, method or reproducibility |
| [`config/analysis_params.csv`](config/analysis_params.csv) | Every rule threshold, keyed by decision | A decision sets or changes a value |
| [`docs/status.md`](docs/status.md) | What each finished stage built and measured | A stage closes |
| [`data/manifest.csv`](data/manifest.csv) | Snapshot of each downloaded source (URL, date, size, SHA-256) | Each download |
| [`reports/findings.md`](reports/findings.md) | Results and how far each can be taken | Each stage with results is completed |
| [`reports/figures/`](reports/figures/) | Saved figures (evidence for findings) | Each run that produces figures |
| This file, [Current status](#current-status) and [Known pitfalls](#known-pitfalls) | Where the project is, and traps worth remembering | End of every task / when a new trap is found |

When the author corrects a mistake, record the lesson where it will prevent a repeat: a pitfall here, a convention in decision 5, or a check in the code.

## Working rules

- Ask before decisions that change the analytical question, scope, data semantics, model choice, technology choices, or that are destructive or a large refactor. Otherwise act without asking about small details.
- Fix data problems at the stage where they originate; do not mask them downstream.
- Decide rules on data-quality evidence, never on fit, EUR or hindcast outcomes.
- Never edit, move or delete files in `data/raw/`; a new snapshot is a new download recorded in the manifest.
- Point out issues, inconsistencies or better alternatives, but do not expand scope without a reason.
- In results, separate what the data shows, what can be inferred, what is hypothesis, what is uncertain, and what needs more data. No unsupported claims about reservoir quality, operator performance or reserves.

## Conventions

- English for documentation, filenames and code. Source column names are kept as published (Spanish).
- SQL: readable, one logical responsibility per file, comments that explain why.
- Python: functions in `src/`, small and testable; physical units in variable names or docstrings (`rate_m3_per_day`, `d_min_per_year`).
- Language with the author: English in execution sessions (implementing a stage); Spanish (rioplatense) in planning and tracking sessions.
- Git: the author runs git from their own terminal (git is not on the PATH of Claude's shell). No commits or pushes unless asked. Keep changes focused; commit messages describe the actual change.
