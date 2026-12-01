# Project status log

Detailed record of what each finished stage built and measured. [`CLAUDE.md`](../CLAUDE.md) keeps only the short current status; the numbers here belong to the **2026-10-31 snapshot** and come from saved outputs ([`reports/stage2_load_diagnostics.csv`](../reports/stage2_load_diagnostics.csv), [`reports/profile/`](../reports/profile/)). Update this file when a stage closes.

## Planning (done 2026-10-30)

Question, scope, pipeline and deliverables agreed with the author ([decisions 1–4](decisions.md)).

## Stage 1: ingest (done 2026-10-31)

- [`src/ingest.py`](../src/ingest.py) downloads production, Adjunto IV and the production field dictionary into `data/raw/` and records them in [`data/manifest.csv`](../data/manifest.csv).
- First snapshot is 2026-10-31: production has 431,322 rows covering 2006-01 to 2026-09 (source last modified 2026-10-22); Adjunto IV has 5,062 rows.
- Both files are UTF-8 with BOM and comma-delimited, and all key columns are present.
- Failure paths were tested: missing column, ragged row, non-UTF-8, same-day skip, `--force` naming.

## Stage 2: load (done 2026-10-31)

[`src/load.py`](../src/load.py) builds `data/processed/vaca_muerta.duckdb` from the latest manifest snapshot by running [`sql/`](../sql/) in order. Plan and the author's answers: [`plans/stage-2-plan.md`](plans/stage-2-plan.md). Diagnostics: [`reports/stage2_load_diagnostics.csv`](../reports/stage2_load_diagnostics.csv), also the `load_diagnostics` table.

- **Database contents:**
  - raw tables `raw_production` and `raw_fracture` (all VARCHAR, as published);
  - typed views `production` and `fracture_job`;
  - `fracture_well_diagnostics`;
  - `fracture_per_well`, one row per `idpozo` with rule C (earliest job wins, confirmed in 5.1);
  - `production_fracture`, a left join with no filtering;
  - tables `cast_failures` and `snapshot_log`.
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
- **Measured here, decided in stage 3:** `tef = 0` in 83,657 rows; `tef` above the days in the month in 71 rows (maximum 79.34); `sub_tipo_recurso` NULL in 460 production rows (116 Vaca Muerta, 2 `idpozo`); 1,006 `idpozo` change `empresa`; 70 rows of one well (`idpozo` 162058, not Vaca Muerta) with x and y swapped.

## Stage 3: profile (done 2026-11-04, closed 2026-11-05)

- **Records:** plan [`plans/stage-3-plan.md`](plans/stage-3-plan.md); evidence and gate records [`plans/stage-3-gate2-proposals.md`](plans/stage-3-gate2-proposals.md).
- **Decisions 5.1–5.9** are in [`decisions.md`](decisions.md), with every threshold in [`config/analysis_params.csv`](../config/analysis_params.csv) (table `analysis_params`).
- **Built by `load.py`:**
  - evidence views `sql/09–12`: `well_month`, `well_summary`, `ev_*`, `well_shutin_episode`;
  - rule tables and views `sql/13–16`: `well_history` (usable history, fit start), `well_month_fit` (fit-usable months, `t_eff_months`), `well_universe`, `universe_funnel`, `universe_exclusion_overlap`.
  - `load.py` checks the grain of each object, that the funnel reconciles at every step, that step 0 equals the stage 2 totals, and that step 3 equals the 3,116 evidence candidates.
- **Read-only outputs:** `src/profile_data.py` writes the evidence CSVs to [`reports/profile/`](../reports/profile/) and the figures `reports/figures/stage3_*.png`, reproducible byte for byte. Results are in [`reports/findings.md`](../reports/findings.md).
- **Funnel (first failing step; full table in `reports/profile/universe_funnel.csv`):**

  | Step | Wells left |
  |---|---|
  | All production `idpozo` | 5,164 |
  | Vaca Muerta | 3,453 |
  | SHALE | 3,448 |
  | From 2013 | 3,116 |
  | Lateral ≥ 500 m | 2,454 |
  | Oil window | 1,764 |
  | 12 usable months = **fit universe** | **1,471** (82,886 production rows) |
  | 24 usable months before the holdout, no re-frac or long shut-in = **hindcast set** | **811** |

- At the provisional minimum of 20 universe wells, 15 areas had their own type curve (1,334 wells) and 23 areas with 137 wells were pooled. Stage 5 replaced the minimum with 25 accepted wells (5.16).
- **Committed sensitivities** for later stages: GOR 356 and 900 (stages 5–6), long shut-in 12 months (stage 4), hindcast minimum 18 usable months (stage 6, 949 wells).

## Stage 4: fit (done 2026-11-25)

- **Records:** plan with the criteria written before any fit, [`plans/stage-4-plan.md`](plans/stage-4-plan.md); gate 2 evidence, [`plans/stage-4-gate2-proposals.md`](plans/stage-4-gate2-proposals.md); decisions 5.10–5.14 in [`decisions.md`](decisions.md).
- **Code:**
  - `src/arps.py` (model);
  - `src/decline_fit.py` (`fit_well`, reusable by stage 6 with a cut-off);
  - `src/fit_rules.py` (approved rules, read from `analysis_params`);
  - `src/fit.py` (full fit and sensitivity);
  - `src/fit_evidence.py` (gate 2 evidence);
  - tests in `tests/` (27, on synthetic data).
- **SQL refactor:** `sql/13` and `sql/14` became table macros (`well_history_for(threshold)`, `well_month_fit_for(history_table)`), so the long shut-in sensitivity reuses the same rules. All 45 stage 3 evidence CSVs stayed byte-identical.
- **Gate 2 evidence:** all 1,471 wells, every candidate definition, fit behaviour only (`reports/fit/gate2_*.csv`). Two full runs gave byte-identical CSVs.
- **Outputs:**
  - tables `well_fit` (one row per fit-universe well, with snapshot date and `model_version`), `fit_funnel`, `well_fit_shutin12`;
  - [`reports/fit/`](../reports/fit/) CSVs and `reports/figures/stage4_*.png`;
  - `fit_rejection_by_area_reason.csv` (added after review): rejections by reason per area, and accepted vs rejected wells in the highest-rejection areas.
- **Checks, all passed:**
  - 1,471 wells = fit universe;
  - 65,773 input months = `is_fit_usable` months, with no point outside usable history;
  - accepted + rejected = 1,471;
  - `b` fixed exactly for wells with at most 23 usable months;
  - the table read back matches the snapshot and `model_version`;
  - a re-run gave identical CSVs.
- **Key numbers:**
  - **1,095 accepted, 376 rejected** (25.6%): poor fit 201, unstable forecast 144, systematic misfit 28, non-physical `qi` 3; every fit converged;
  - 387 wells fitted with fixed `b`;
  - 116 fits flagged "`b` = 0 with no terminal decline" (57 of them accepted);
  - **12-month long shut-in sensitivity:** 42 wells change, 1 would leave the fit universe, 14 change acceptance; accepted total 1,095 → 1,096.

## Stage 5: EUR and type curves (done 2026-11-27)

- **Records:**
  - plan with the criteria written before computing, [`plans/stage-5-plan.md`](plans/stage-5-plan.md);
  - gate 2 evidence, [`plans/stage-5-gate2-proposals.md`](plans/stage-5-gate2-proposals.md);
  - decisions 5.15–5.19 in [`decisions.md`](decisions.md). 5.16 sets the type-curve minimum (25 accepted wells) in its own parameter; 5.6 stays at 20 for the stage 3–4 reports.
- **Code:**
  - `src/eur.py` (EUR per well, rate curves, percentiles, bootstrap, type curves A, A-local and B);
  - `src/type_curves.py` (full run, about 4–6 min);
  - `src/eur_evidence.py` (gate 2 evidence, pinned to the gate 2 minimum of 20);
  - `tests/test_eur.py` (12 tests; 39 in total).
- **SQL refactor:** `sql/15` became the table macro `well_universe_for(gor_threshold)`. All 108 report files (stage 2–5 CSV and PNG) stayed byte-identical.
- **Parameters:** rows were added for 5.16, 5.17 and 5.18; 5.6 is unchanged (20).
  - The post-fit decisions (5.15–5.18, and 5.19 since 2026-11-30) are left out of the `model_version` hash (`fit_rules.POST_FIT_DECISIONS`), so the hash is the stage 4 one (`5ac2c6f083ef`).
  - **No stage 2–4 output changed:** after a full rebuild, all 108 original report files (CSV and PNG, stages 2–4 plus the stage 5 gate 2 evidence) are byte-identical to their stage 4 versions.
  - Between the two, a first version had put 25 into 5.6, which regenerated `universe_by_area.csv` and `fit_rejection_by_area_reason.csv`. That was reverted at the author's request.
- **Lateral data quality (2026-11-30):**
  - `src/lateral_quality.py` writes `reports/eur/quality_*.csv` (lateral vs first-year oil and `qi`, the top 15 wells with their pads). It found `idpozo` 164941.
  - **Decision 5.19** (option A of [`plans/stage-5-lateral-quality-proposal.md`](plans/stage-5-lateral-quality-proposal.md)): `sql/17_lateral_flag.sql` builds `well_lateral_flag` (2,454 rows, one per well passing funnel steps 1–4; grain checked by `load.py`). It flags only 164941.
  - That well is excluded from per-1,000 m statistics, sensitivity ratios, fixed-`b` tables and type curves, kept in per-well results and populations, and named in the tables (funnel step 4).
  - The new population `base_without_lateral_flag` gives per-well statistics without it.
  - A new check reconciles the per-1,000 m well counts with the per-well counts minus the named wells, in every row.
  - All 5.19 parameters are post-fit, excluded from the `model_version` hash: still `5ac2c6f083ef`.
  - **After the rebuild, all 108 original stage 2–4 files are byte-identical.**
- **Outputs:**
  - tables `well_eur` (per well × 9 cases), `eur_percentiles`, `type_curves`, `type_curve_volumes`, `eur_sensitivity`, `eur_fixed_b`, `eur_groups`, `eur_funnel`, `well_fit_sens`, `well_universe_gor356`, `well_universe_gor900`;
  - [`reports/eur/`](../reports/eur/) CSVs, and figures `reports/figures/stage5_*.png`.
- **Checks, all passed:**
  - an EUR for every well of each variant's universe (1,471; GOR 356: 1,416; GOR 900: 1,486);
  - EUR = observed + forecast;
  - observed volume = the sum of usable-history months;
  - groups sum to each population;
  - P10 ≥ P50 ≥ P90;
  - type curve A / A-local volume = EUR percentile (180 curves);
  - the GOR universes nest, and the macro at the approved GOR reproduces `well_universe`. Rule outcomes are compared exactly and the GOR to 1e-9: a whole-row `EXCEPT ALL` failed once on last-bit float differences from DuckDB's parallel sums;
  - the fixed-`b` refit at 1.06 reproduces the base;
  - three runs gave byte-identical CSVs.
- **Key numbers (base population, EUR per 1,000 m, all areas):**
  - P10 98,658 / P50 57,195 / P90 30,432 m³ (1,094 wells; 164941 excluded under 5.19);
  - 9 own groups and "Other" (224 wells, 29 areas);
  - the largest sensitivity is the 20-year horizon (P50 × 0.923);
  - within-area elasticity of EUR with lateral 0.77; model-free first-year oil 0.88.

## Stage 6: hindcast (done 2026-11-30)

- **Records:** plan [`plans/stage-6-plan.md`](plans/stage-6-plan.md); gate 2 evidence [`plans/stage-6-gate2-proposals.md`](plans/stage-6-gate2-proposals.md); decisions 5.20–5.24 in [`decisions.md`](decisions.md), all fixed before any error was computed. The model and every stage 3–5 rule were frozen.
- **Code:**
  - `src/hindcast.py` (forecasts E and V, flat benchmark, errors, pad clusters, pad bootstrap);
  - `src/run_hindcast.py` (runner, about 3 min);
  - `src/hindcast_evidence.py` (gate 2: holdout data quality and truncated-fit behaviour only);
  - `tests/test_hindcast.py` (13 tests; 52 in total).
- **SQL refactor:** `sql/13` gained `well_history_asof(long_shutin_months, end_month)`, and `well_history_for(x)` = `well_history_asof(x, T)`. All 128 stage 2–5 report files stayed byte-identical.
- **Parameters:** new rows for 5.20–5.24, all post-fit (in `fit_rules.POST_FIT_DECISIONS`), so the `model_version` is unchanged (`5ac2c6f083ef`).
- **Outputs:**
  - tables `well_hindcast`, `hindcast_monthly`, `hindcast_summary`, `hindcast_funnel`, `hindcast_vs_eur_spread`, plus working tables `well_history_t12` and `well_universe_gor356` / `_gor900`;
  - [`reports/hindcast/`](../reports/hindcast/) CSVs;
  - figures `reports/figures/stage6_*.png`.
- **Checks, all passed:**
  - **leakage:** the 45,460 truncated fit points equal the full-history points up to T − 12, and no fit start changes;
  - fitted + not fitted = each set (811 / 949 / 792 / 817);
  - 12 holdout months compared per well;
  - row counts unchanged by joins;
  - **all 128 stage 2–5 files are byte-identical after the full rebuild;**
  - two runs gave byte-identical stage 6 CSVs.
- **Key numbers** (base set, 633 wells accepted on the truncated fit):
  - **model, E:** median ln(F/A) −0.046 [−0.077, −0.008], aggregate bias −4.3%;
  - **model, V:** +0.051, aggregate +8.8%; without shut-in wells, V is −0.001;
  - **flat benchmark, E:** +0.108. On the 612 wells where both log ratios are defined (common set, added after review), the median absolute error of model and benchmark is the same (0.211 vs 0.210). Two headline wells with holdout oil have a zero model forecast (146887, 157537; funnel steps 6–7);
  - the under-forecast sits in 24–47 months of history.
- **Addendum, EUR revision (5.25, 2026-11-30):** how much the EUR estimate moves when 12 months are added. This is stability, not accuracy.
  - **Plan:** [`plans/stage-6-eur-revision-plan.md`](plans/stage-6-eur-revision-plan.md). Decision and reading rule written before computing.
  - **Code:** `hindcast.eur_revision` and a step in `run_hindcast.py` that writes new tables and files only: `eur_revision_wells`, `eur_revision_summary`, `eur_revision_vs_eur_spread`, `eur_revision_yardsticks`, and `stage6_eur_revision.png`.
  - **Tests:** 2 new (15 in `test_hindcast.py`, 54 in total).
  - **Checks:**
    - O_full − O_trunc = holdout oil;
    - the holdout term = the stored E forecast;
    - the decomposition reconciles within 0.01 m³ for all 949 wells;
    - well counts per population;
    - all 144 existing stage 2–6 files byte-identical; re-runs identical.
  - **Key numbers (headline 633):**
    - median R +0.006 [0.000, +0.016], aggregate −2.4%;
    - median R_tail +0.013, aggregate −6.2%;
    - both medians smaller than the stage 5 horizon and `Dmin` yardsticks;
    - in 24–47 months, R_tail +0.049, larger than the `Dmin` yardsticks; in the 18–23 stratum, R +0.089, larger than all three.

## Independent code review addressed (2026-11-30 to 2026-12-01)

- **Review:** [`reviews/code-review.md`](reviews/code-review.md), 10 findings (F1–F10), none changing a published result; addendum of 2026-12-01 corrects F1's effect (one column). No rule or result changed; `model_version` is still `5ac2c6f083ef`.
- **Code:**
  - **F1:** the re-frac cut follows 5.1 rule 4 as written: the first job more than 180 days after the first job (`fracture_per_well.later_job_start`, `sql/06`; used in `sql/13`). Before, it was the last job. `has_later_job` is unchanged in meaning. Note under 5.1 rule 4.
  - **F3:** earliest-month tie-breaker on the peak `arg_max` (`sql/13` fit start, `sql/10` evidence). No well has a tied peak in this snapshot.
  - **F2:** the EUR revision fails explicitly if a truncated fit did not converge; `hindcast.aggregate_bias` and `pad_bootstrap` drop F and A together when either is NaN.
  - **F8:**
    - the fit-points check in `fit.py` covers converged wells only;
    - the two sanity-only checks in `type_curves.py` are labelled "(sanity)";
    - the 5.25 decomposition is now also checked against an independent recomputation through `eur.eur_well`: EUR_trunc and the tail term, within 0.01 m³ for all 949 wells.
  - **`reconcile_residual_m3`** (`eur_revision_wells.csv`) is written rounded to 1e-6 m³, normalized so `-0` is written as `0`. It is algebraically 0, and its raw value came from DuckDB float noise: two identical runs differed in it. The check runs on the unrounded value. A CLAUDE.md pitfall records the rule.
  - `hindcast_evidence.truncated_inputs()` holds the truncated-input reading used by stage 6 and by the leakage test (no change in logic).
- **Decisions:** clarifications of existing behaviour, approved by the author, in 5.14 (F4), 5.18 and 5.22 (F5), and 5.20/5.21 (F6), each with its measured impact.
- **Tests (F7), 82 in total:**
  - `tests/sql_harness.py` builds small synthetic databases through the real `sql/` files;
  - `test_sql_rules.py` (14): a 23- vs 24-month gap, `tef` at exactly half the days, a tied peak, three fracture jobs, the GOR window and GOR undetermined, the lateral flag, the first-failing reason, funnel reconciliation. Against the old SQL it failed exactly on F1 and F3;
  - `test_hindcast_pipeline.py` (4): leakage through `well_history_asof` and the truncated inputs, with every holdout month rewritten;
  - `test_stage5_groups.py` (8): `group_map`, fixed membership, `population_masks`, own-population and common-set ratios of `sensitivity_ratios`;
  - 2 new tests in `test_hindcast.py` for NaN handling.
- **Findings:** F9 note on the common-set rows of `hindcast_summary.csv`; F10 wording ("0 to floating-point precision").
- **Rebuild from the new SQL** (load, profile, fit, fit_evidence, type_curves, eur_evidence, lateral_quality, hindcast_evidence, run_hindcast):
  - 148 of the 150 report CSV / PNG files are byte-identical to their versions before the review fixes;
  - the two that changed are the accepted ones: `reports/profile/universe_funnel.csv` (step 0 `rows_out_usable`, now 395,056: three non-Vaca Muerta wells, 136630, 160770, 162702) and `reports/hindcast/eur_revision_wells.csv` (`reconcile_residual_m3`, rounded);
  - **column-by-column comparison against the committed copies (HEAD, exported by the author; their SHA-256 equals the pre-change hashes):**
    - `eur_revision_wells.csv`: same shape (949 × 32) and columns; 31 of 32 columns identical. Only `reconcile_residual_m3` differs, in 826 rows: committed values up to 1.2e-10 m³, now all `0`. The committed column rounded to 1e-6 m³ equals the current one exactly;
    - `universe_funnel.csv`: same shape (8 × 8) and columns; the only differing cell is step 0 `rows_out_usable`, 395,111 → 395,056 (−55 rows, the three non-Vaca Muerta re-frac wells);
    - the author's `git status` shows no other modified file under `reports/`;
  - three runs of `run_hindcast.py` gave byte-identical stage 6 outputs (21 files); all 82 tests pass.

## Stage 7: report (done 2026-12-01)

- **Records:** plan, author's answers and implementation record in [`plans/stage-7-plan.md`](plans/stage-7-plan.md). No new analysis, model, fit, rule, parameter or number.
- **README** rewritten for a public reader: question, short answer with each headline number next to its caveat, four figures with reading guides, method, limitations, verification, reproduce (measured run times; numbers tied to the 2026-10-31 snapshot in the manifest), layout, data and attribution, stack and license.
- **`LICENSE`:** MIT for the code (copyright "renzom1"); the data stays CC-BY 4.0.
- **Summary figure:** `src/report_figures.py` draws `reports/figures/stage7_eur_per_well_vs_per_1000m.png` from saved CSVs only (P50 per 1,000 m next to P50 per well, by group; descriptive, not a ranking). Test `tests/test_report_figures.py` (5 tests; 87 in total). Byte-identical over two runs.
- **[`readme_numbers.md`](readme_numbers.md):** every README number or claim with its value, source file and column or filter, and the matching findings sentence; derived values with the arithmetic (barrels at 6.2898 bbl/m³, the 0.77 elasticity as +70% for a doubled lateral).
- **Wording fixes, no number changed:**
  - `reports/findings.md`: a Headline block at the top; the full-history 638 vs truncated 633 acceptance; "stage 6 measures the 12-month forecast error, not the EUR error" (stage 5 Uncertainty); the Loma Campana GOR hypothesis now quotes its stage 5 ratios from `eur_sensitivity.csv` (GOR 356: 4 of 288 leave, P10 1.002 / P50 1.000 / P90 0.999; GOR 900: no change); a tense fix in stage 4; "(whole stage 6)" on the last *Needs additional data*;
  - `docs/decisions.md`: the same "12-month error" wording in 5.16, and a pointer in decision 1 to the usable-month minimums of 5.3 and 5.9;
  - the same overstated sentence in the footers of `stage5_eur_by_group.png` and `stage5_type_curves.png` (string in `src/type_curves.py`).
- **Full rebuild from the raw files** (`load.py --snapshot 2026-10-31`, then every stage 3–6 script, the evidence scripts, `report_figures.py` and `checks/independent_check.py`; `ingest.py` not run): about 13 min, all exit 0.
  - **148 of the 150 baseline report files are byte-identical.** The two others are the stage 5 PNGs above, and they differ only in the footer: re-running with the old string reproduced both baseline hashes, and old vs new differ only in the rows of the second footer line.
  - Measured run times are in the README; `fit_evidence.py` takes about 3 min, not 15.
- **Checks:** README links all resolve and none points into a git-ignored path; 87 tests pass.
