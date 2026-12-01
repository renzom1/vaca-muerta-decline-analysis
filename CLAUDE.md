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

- **Stages 1–7 are done** (ingest, load, profile, fit, type curves, hindcast, report) on the **2026-10-31 snapshot**. Decisions 5.1–5.24 are recorded and every threshold is in [`config/analysis_params.csv`](config/analysis_params.csv). Results: [`reports/findings.md`](reports/findings.md).
- **Well universe** (table `well_universe`): **1,471 wells to fit**, **811** of them in the hindcast set.
- **Fits** (table `well_fit`, written by `src/fit.py`; re-run after every `load.py`):
  - **1,095 accepted, 376 rejected** (25.6%); rejected wells are kept with their reason;
  - rejection is uneven by area and by start year (`reports/fit/fit_rejection_by_*.csv`);
  - wells with 12–23 usable months have `b` fixed at 1.06 (5.11b).
- **EUR and type curves** (tables `well_eur`, `eur_percentiles`, `type_curves`, …, written by `src/type_curves.py`; re-run after every `fit.py`):
  - 9 areas have their own group (≥ 25 accepted wells, 5.16, its own parameter; 5.6 stays 20 for the stage 3–4 reports); the rest are pooled as "Other"; membership is fixed from the base population;
  - **`load.py` also builds `well_lateral_flag`** (sql/17), a post-fit table that leaves `well_universe` untouched;
  - **lateral unverified (5.19):** `well_lateral_flag` (`sql/17`) flags only `idpozo` 164941. It is excluded from every per-1,000 m statistic and type curve, kept in per-well results, named in the tables, and shown as the extra population `base_without_lateral_flag`. The thresholds come from that single case;
  - published type curve: A-local (5.17); four populations (accepted, all fitted, without the `b` = 0 flag, without the lateral flag);
  - EUR per 1,000 m is sub-linear in lateral (5.15), so state the measured elasticity next to normalized figures.
- **Committed sensitivities:**
  - stage 5 is done: `b` ≤ 1.5, `Dmin` 5% / 10%, a 20-year horizon, economic limits 0.5 / 2 m³/d, GOR 356 / 900, and the fixed-`b` propagation;
  - the 12-month long shut-in sensitivity (stage 4) is done;
  - stage 6 is done: an 18-month hindcast minimum, GOR 356 / 900, with and without rejected wells and the `b` = 0 flag.
- **Hindcast** (tables `well_hindcast`, `hindcast_summary`, …, written by `src/run_hindcast.py`; re-run after `type_curves.py`):
  - 811 wells; **633 accepted on the truncated fit** (the headline, 5.24);
  - **E** (actual holdout effective days) is primary, and **V** (full uptime) is always alongside (5.20);
  - pad bootstrap (5.22);
  - model E median ln(F/A) −0.046, i.e. a slight under-forecast concentrated in 24–47 months; V over-forecasts because of downtime;
  - the model beats the flat benchmark on bias, not on per-well scatter. Nothing was tuned on these errors;
  - **EUR revision** (5.25, tables `eur_revision_*`): with 12 more months the median EUR moves +0.6% (tail +1.3%), below the stage 5 horizon and `Dmin` effects. It moves more for 24–47 month wells and much more in the fixed-`b` 18–23 stratum. This is stability, not accuracy.
- **Independent code review (2026-11-30, [`docs/reviews/code-review.md`](docs/reviews/code-review.md)): addressed, no rule or result changed.**
  - F1: the re-frac cut is now the first job more than 180 days after the first one (`fracture_per_well.later_job_start`), as 5.1 says; it was the last job. No fit-universe well differs.
  - F3: earliest-month tie-breaker on the peak `arg_max` (`sql/13`, `sql/10`). F2: an explicit failure for non-converged truncated fits in the EUR revision; `aggregate_bias` / `pad_bootstrap` drop F and A together when F is NaN.
  - F4–F6: clarifications of existing behaviour, approved by the author, in 5.14, 5.18, 5.20/5.21 and 5.22.
  - F7: SQL rule tests on synthetic databases built by the real `sql/` files (`tests/sql_harness.py`, `test_sql_rules.py`), a leakage test through `well_history_asof` (`test_hindcast_pipeline.py`) and stage 5 group / population tests. F8: weak checks fixed or labelled "(sanity)"; the EUR-revision decomposition is now checked against an independent recomputation through `eur.eur_well`.
  - `reconcile_residual_m3` in `eur_revision_wells.csv` is written rounded to 1e-6 m³ (it was not reproducible: DuckDB float noise).
  - **Resolved (2026-12-01, accepted by the author):** the F1 fix also changes `reports/profile/universe_funnel.csv`, step 0 `rows_out_usable` (now 395,056). The usable history of three non-Vaca Muerta wells (136630, 160770, 162702) now ends before their first re-frac job. No step from 1 on, and no stage 4–6 output, changes. See the note under 5.1 rule 4 and the addendum in the review.
- **Stage 7 (report, 2026-12-01, [plan and record](docs/plans/stage-7-plan.md)): done.**
  - README rewritten for a public reader (answer first, caveats next to each number, four figures, limitations, verification, reproduce with measured run times); `LICENSE` (MIT, code only; data CC-BY 4.0);
  - summary figure `stage7_eur_per_well_vs_per_1000m.png` from saved CSVs only (`src/report_figures.py`, 5 tests; 87 in total);
  - [`docs/readme_numbers.md`](docs/readme_numbers.md) traces every README number to its file, column and findings sentence;
  - wording fixes only in `findings.md` (Headline block, Loma Campana GOR ratios quoted), decisions 1 and 5.16, and the footer of two stage 5 figures;
  - full rebuild from the raw files: 148 of 150 report files byte-identical, the two stage 5 PNGs differ only in the edited footer.
- **Next:** none committed. Extensions (gas window, cohorts, a later snapshot as a true out-of-sample test) need a new plan. Any model change suggested by the hindcast would be a new, labelled model version proposed to the author, never applied silently.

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

# Stage 4 gate 2 evidence (already run; re-run only to reproduce reports/fit/gate2_*.csv, ~3 min measured 2026-12-01).
.venv\Scripts\python src\fit_evidence.py

# Stage 5: EUR and type curves (after fit.py; ~6 min). Decisions 5.15-5.19. Writes tables well_eur,
# eur_percentiles, type_curves, type_curve_volumes, eur_sensitivity, eur_fixed_b, eur_groups, eur_funnel,
# well_fit_sens (never touches well_fit), reports/eur/*.csv and figures stage5_*.png.
.venv\Scripts\python src\type_curves.py

# Stage 5 gate 2 evidence (already run; reproduces reports/eur/gate2_*.csv, ~1 min). Pins the
# provisional area minimum of 20 that was in force at gate 2.
.venv\Scripts\python src\eur_evidence.py

# Lateral vs production data-quality check (report only, ~1 min): reports/eur/quality_*.csv.
.venv\Scripts\python src\lateral_quality.py

# Stage 6: hindcast (after type_curves.py; ~3 min). Decisions 5.9, 5.20-5.24. Refits the frozen model on
# history up to T-12 (well_history_asof), forecasts the 12 hidden months (E and V, model and flat benchmark),
# writes well_hindcast, hindcast_monthly, hindcast_summary, hindcast_funnel, hindcast_vs_eur_spread, the EUR
# revision tables eur_revision_wells / _summary / _vs_eur_spread / _yardsticks (5.25),
# reports/hindcast/*.csv and figures stage6_*.png. Never writes a stage 4-5 table.
.venv\Scripts\python src\run_hindcast.py

# Stage 6 gate 2 evidence (already run; holdout data quality and truncated-fit behaviour only, ~1 min).
.venv\Scripts\python src\hindcast_evidence.py

# Stage 7: summary figure for the README (after type_curves.py; seconds). Reads saved CSVs only
# (reports/eur/eur_percentiles.csv, eur_groups.csv, gate2_lateral_linearity.csv, reports/fit/well_fit.csv for the
# snapshot date, data/manifest.csv); opens no database. Writes reports/figures/stage7_eur_per_well_vs_per_1000m.png.
.venv\Scripts\python src\report_figures.py

# Unit tests (model, fitting, approved rules, EUR, type curves, hindcast, and the SQL rules on small
# synthetic databases built by the real sql/ files) on synthetic data.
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
- **Floating-point aggregates are not bit-stable in DuckDB.** Parallel `sum()` of doubles (e.g. the GOR window) can differ in the last bits between two evaluations of the same query. An `EXCEPT ALL` check on whole rows failed one run in three in stage 5. Compare rule outcomes exactly and floats with a tolerance.
- **Never write an algebraically-zero control residual raw to an output file.** Its value is pure last-bit noise from those sums, so the file changes bytes between identical runs (`eur_revision_wells.reconcile_residual_m3` did, found 2026-11-30). Round it (that column: 1e-6 m³, plus `0.0` to avoid `-0`) or write a pass/fail flag, and run the check on the unrounded value.
- **`arg_max` / `arg_min` pick an arbitrary row among ties.** Give them a tie-breaker, e.g. a struct key `{'rate': r, 'earlier': -n}`, wrapped in `CASE WHEN r IS NOT NULL` so NULL rates stay skipped (a struct with a NULL field is not NULL and would win). `sql/13` and `sql/10` do this for the peak month.
- Text case differs by column (`formacion` = `vaca muerta`, `sub_tipo_recurso` = `SHALE`): filter with normalized, case-insensitive comparisons. `areapermisoconcesion` has trailing spaces; group and filter on `areapermisoconcesion_norm`.
- `idpozo` is one id per well **and producing formation**, not per wellbore (`sigla`). One `sigla` can have several `idpozo`.
- The production file starts at **2006-01**: a well already producing then shows 2006-01 as its first month (left-censored). "First production from 2013" means "first producing month from 2013" (5.4).

**Fracture data (Adjunto IV)**
- It can have several rows per well and lateral lengths of 0. Collapse to one row per `idpozo` before joining (`fracture_per_well`, rule C in 5.1), or the join fans out production rows.
- **The re-frac date is the first job starting more than 180 days after the well's first job** (`fracture_per_well.later_job_start`, 5.1), **not the last job**: with three or more jobs they differ. `fracture_well_diagnostics.last_start` is descriptive only. `tests/test_sql_rules.py` covers it.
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
- **`load.py` drops the fit and EUR tables** (`well_fit`, `fit_funnel`, `well_fit_shutin12`, and every stage 5 table) when it rebuilds the database: re-run `src/fit.py`, then `src/type_curves.py`. `fit.read_well_fit()` refuses a table whose snapshot or `model_version` does not match.
- **`model_version` hashes every analysis parameter except the post-fit decisions** (`fit_rules.POST_FIT_DECISIONS`: 5.15–5.19; the explicit key list is in the 5.17 note). Editing any other row changes it, so `well_fit` must be refitted before stage 5 will read it. A new post-fit decision must be added to that tuple, or `well_fit.csv` stops being byte-identical to stage 4.
- **Never change a parameter that an earlier stage's reports read in order to serve a later stage.** Give the later stage its own key, as 5.16 did for the type-curve minimum, so earlier outputs stay byte-identical.

**EUR and type curves**
- **EUR per 1,000 m is not lateral-neutral.** Within areas EUR grows less than proportionally with lateral, and so does model-free first-year oil, mostly in 2021+ wells (5.15). Never compare normalized EUR across groups without the lateral mix (`eur_groups.median_lateral_m_base`).
- **First-year share vs EUR is mechanically coupled** (shared total volume). Don't read the `F12` correlation as evidence of shape differences; use the observed rate ratio check (5.17).
- **P90 type curves can end abruptly** where most of their local wells reach the economic limit; their volume is still exact.
- **Group membership is fixed from the base population.** Never recompute groups inside a variant, or variants stop comparing like with like (5.16).

**Hindcast**
- **E uses holdout information** (actual `tef` in the hidden months), so it isolates decline error but is not a forecast that could have been made at T − 12. Always show V next to it (5.20).
- **Mean relative errors explode** on wells with tiny holdout oil (V mean +530% against a median of +5%). Use the median log ratio and the aggregate bias (5.22).
- **Pads correlate errors:** 95% of hindcast wells share a pad. Bootstrap pads, not wells, and show pad counts. An area with 50 wells may have only 15 pads (5.22, 5.23).
- **The truncated fit is a new fit:** acceptance, `b` mode and the `b` = 0 flag are recomputed on history up to T − 12. Never join `well_fit.accepted` into stage 6 (5.9 rule 5).
- **Compare methods on the same wells.** The model and benchmark log ratios are defined for different wells (a model forecast can be zero past the economic limit). Use the "model-benchmark common set" rows of `hindcast_summary` for model-vs-benchmark statements.
- **EUR revision is stability, not accuracy.** Both fits share data up to T − 12, and wells with no holdout oil get an identical fit (revision 0 to floating-point precision). Read medians against the yardsticks of 5.25, never as a stable/unstable label.
- **Never tune on the hindcast.** It is a test of the frozen stage 4 model; a different model is a new, labelled version.

**Interpretation**
- Young wells have short histories and very uncertain forecasts; type curves dominated by young wells inherit that uncertainty. Report the history-length distribution of each group. The hindcast set has no wells from 2024–2025, so its accuracy cannot be assumed for them.
- Survivorship: wells with long histories are older and may differ systematically from new ones (completion design changed a lot after 2016).

**Infrastructure**
- **SQL rules have their own tests.** `tests/sql_harness.py` writes synthetic rows to CSVs with the published headers and builds an in-memory database through the real `sql/` files, as `load.py` does. A new or changed SQL rule gets an edge-case test there (`test_sql_rules.py`); stage 6 leakage is tested through `well_history_asof` (`test_hindcast_pipeline.py`), not through `fit_well(cutoff_months=…)`.
- **Each pipeline script imports `src/` when it starts.** Editing `src/` while a multi-script run is in progress changes the code of the scripts not yet started, so a "baseline" run is no longer a baseline. Edit only before or after the run.
- **Never edit tracked text with bulk PowerShell `.Replace()` loops.** In Windows PowerShell a one-element array of pairs flattens into a string, so `$pair[0]` becomes a single character. On 2026-11-30 that replaced every `d` in `findings.md` and every `(` in `type_curves.py`. Both were rebuilt from the session's own Edit history and checked byte for byte. Use the Edit tool, one edit per change.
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
