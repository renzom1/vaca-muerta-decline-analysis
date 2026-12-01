# Decisions

Scope, method and analytical decisions, with justification. Numbered; never renumber.

## 1. Analytical question and scope

**Date:** 2026-10-30. **Status:** agreed with the author.

**Question:** How much oil does a typical horizontal Vaca Muerta oil-window well recover (EUR, P10/P50/P90, per 1,000 m of lateral), how does it vary by concession area, and how accurate is that EUR when the last 12 months of history are hidden and forecast?

- **Fluid:** oil only, oil-window wells (classified by GOR). Gas-window wells and gas forecasts are a possible extension.
- **Grouping:** concession area (`areapermisoconcesion`) as the main split, because location (geology) is expected to matter more than operator; operator as a secondary split within areas that have several. Grouping only by operator would confound operator with location.
- **Wells:** Vaca Muerta, SHALE, horizontal, first production from 2013; at least 12 producing months to fit, 36 to enter the hindcast. *(Superseded by 5.3 and 5.9: the minimums are counted in usable months, 12 to fit and 24 before the holdout to enter the hindcast.)*
- **Out of scope:** reservoir modeling (no pressure data), economics, reserves classification, comparisons of completion design across start-year cohorts (possible extension; it mixes completion and location effects).

## 2. Stack

Python (pandas, scipy, matplotlib) and SQL on DuckDB, no server. SQL for cleaning, filtering and aggregation; Python for fitting, statistics and figures. Notebooks narrate and call `src/`; they hold no logic of their own.

## 3. Language

English for documentation, filenames and code, consistent with the author's data-warehouse project and readable by international reviewers. Source column names stay as published.

## 4. Data source and versioning

Official datasets of the Secretaría de Energía, hosted on its open-data portal datos.energia.gob.ar (the primary source) and mirrored on datos.gob.ar (CC-BY 4.0): unconventional production by well, and fracture data (Adjunto IV, preliminary, updated daily). Raw CSVs and the DuckDB file are not versioned (size, and the sources change); each download is recorded in `data/manifest.csv` (URL, date, size, SHA-256) so results can be tied to a snapshot. Third-party dashboards such as VacaData are used only as cross-checks.

## 5. Analytical conventions

The baseline conventions are listed in [CLAUDE.md](../CLAUDE.md#analytical-conventions-mandatory). Rules left open there are recorded here as 5.1, 5.2, ..., each with the evidence that supports it, before anything uses them.

**Decided in stage 3 (2026-11-04):**

| Decision | Topic |
|---|---|
| 5.1 | Valid lateral and fracture de-duplication |
| 5.2 | Oil-window GOR threshold and window |
| 5.3 | Time axis, rate, low-`tef` and ramp-up months, long shut-ins |
| 5.4 | Left-censoring |
| 5.5 | Last complete month T |
| 5.6 | Minimum wells per area (provisional until stage 5), operators |
| 5.7 | NULL `sub_tipo_recurso` |
| 5.8 | Coordinates |
| 5.9 | Hindcast definitions |

**Decided in stage 4 (2026-11-25):**

| Decision | Topic |
|---|---|
| 5.10 | Decline model, loss function and optimizer |
| 5.11 | Bounds for `b` and fit flags |
| 5.11b | Short histories: fixed `b` |
| 5.12 | Terminal decline `Dmin` |
| 5.13 | EUR horizon and economic limit |
| 5.14 | Fit-quality metrics and rejection rule |

**Decided in stage 5 (2026-11-27):**

| Decision | Topic |
|---|---|
| 5.15 | EUR per well, populations and sensitivity mechanics |
| 5.16 | Groups: counting basis and minimum for type curves (5.6 stays for the stage 3–4 reports) |
| 5.17 | Type curves: time axis, pre-peak months, definition |
| 5.18 | Uncertainty: percentile method, bootstrap, fixed-`b` propagation |
| 5.19 | Lateral unverified: laterals that production contradicts (2026-11-30) |

**Decided in stage 6 (2026-11-30), all before any hindcast error was computed:**

| Decision | Topic |
|---|---|
| 5.20 | Hindcast comparison: effective time (E) primary, calendar (V) alongside; naive benchmark |
| 5.21 | Shut-ins in the holdout; wells with no holdout oil |
| 5.22 | Error summaries and the pad bootstrap |
| 5.23 | Minimum cell size to interpret |
| 5.24 | Headline population: wells accepted on the truncated fit |
| 5.25 | EUR revision when 12 months are added (stability, not accuracy) |

Thresholds live once in [`config/analysis_params.csv`](../config/analysis_params.csv), keyed by decision number. SQL reads them through `param_num` / `param_text`, and never hardcodes a rule value.

All stage 3 evidence refers to the 2026-10-31 snapshot. The evidence population is the 3,116 "candidate wells" that pass decision 1 (Vaca Muerta, SHALE, first producing month from 2013). Files cited below are in `reports/profile/` and `reports/figures/`. The proposals and the full evidence are in [`docs/plans/stage-3-gate2-proposals.md`](plans/stage-3-gate2-proposals.md). Rules were judged on data-quality evidence only, never on fit, EUR or hindcast outcomes.

### 5.1 Valid lateral and fracture rule

**Date:** 2026-11-04. **Status:** approved by the author (gate 2).

**Rules:**
1. **Valid lateral:** `longitud_rama_horizontal_m` of the well's fracture record is at least **500 m** (`lateral_min_m`), with no upper bound.
2. **One fracture record per `idpozo`: rule C, confirmed.** The earliest job wins: lowest `fecha_inicio_fractura` with NULLs last, then lowest `id_base_fractura_adjiv`. Exact duplicates and split campaigns are absorbed by it.
3. **Fracture dates are flags only.** They never include or exclude a well.
4. **Re-frac:** a job starting more than 180 days after the first (`later_job_gap_days`, `has_later_job`) ends the well's usable history at the month before that job. Such wells stay in fits on their pre-re-frac history and are **excluded from the hindcast**. In this snapshot: 4 candidate wells (161998–162001, Bajada del Palo Oeste, second job January 2026).
   - *Implementation note (2026-12-01, code review F1, accepted by the author):* until 2026-11-30 the code cut usable history before the **last** job, not before the first job more than 180 days after the first one. It now cuts as written above (`fracture_per_well.later_job_start`, `sql/06`, `sql/13`; tested in `tests/test_sql_rules.py`). On the 2026-10-31 snapshot this moved only one published number: `reports/profile/universe_funnel.csv`, step 0 `rows_out_usable` (now 395,056). That number covers three non-Vaca Muerta wells with three or more jobs: 136630, 160770 and 162702. No other funnel step and no stage 4–6 output changed; the 4 candidate wells above have two jobs each, so their cut is the same.

**Evidence:** `ev_lateral_by_suffix.csv`, `ev_lateral_group_profile.csv`, `lateral_quantiles_by_suffix.csv`, `lateral_threshold_options.csv`, `ev_fracture_issue_wells.csv`, `ev_frac_timing.csv`, `stage3_lateral_by_suffix.png`.
- Wells with lateral 0 are almost all directional or vertical: 335 of 336 `(d)` wells report 0; they have a median start year of 2014 and a median peak of 25 m³/d.
- Wells with no Adjunto IV record are mostly young: median start year 2025, a reporting lag.
- `(h)` laterals: 5th percentile 1,300 m, median 2,591 m, maximum 5,114 m. 74 wells have 4,000 m or more, all started in 2022 or later.
- Below 500 m, normalizing per 1,000 m amplifies any error in the lateral. Only 11 candidate wells have laterals in (0, 500) m.
- 32 candidate wells have a job ending before it starts, some with day and month apparently swapped, so fracture dates are unreliable.
- The `sigla` suffix ((h) / (d)) was used as corroborating evidence only.

**Effect on candidate wells:** 2,454 kept and 662 excluded (218 with no record, 433 with lateral 0, 11 below 500 m).

**Lost to normalization:** 201 `(h)` wells have no usable lateral; 161 of them are simply not yet in Adjunto IV.

### 5.2 Oil vs gas window

**Date:** 2026-11-04. **Status:** approved by the author (gate 2).

**Rule:** a well is in the oil window if its cumulative GOR over the **first 6 producing months** of its usable history is at most **588 m³/m³** (about 3,300 scf/bbl, the conventional volatile-oil / gas-condensate boundary).
- GOR is `sum(prod_gas) * 1000 / sum(prod_pet)` over producing months (`tef > 0` and `prod_pet > 0`); gas is in thousand m³.
- Parameters: `gor_threshold_m3_per_m3` and `gor_window_producing_months`.
- A well with fewer than 6 producing months in its usable history is **undetermined** and excluded at this step. It would fail the 12-month fit minimum anyway.

**Commitment:** stages 5 and 6 repeat the type curves and the hindcast with thresholds **356** and **900 m³/m³** (`gor_sensitivity_low_m3_per_m3`, `gor_sensitivity_high_m3_per_m3`) and report the differences, **Loma Campana first**.

**Evidence:** `gor_quantiles.csv`, `gor_density_modes_valleys.csv`, `gor_threshold_sensitivity.csv`, `gor_window_agreement.csv`, `gor6_vs_tipopozo.csv`, `gor6_by_area.csv`, `stage3_gor_hist.png`, `stage3_gor_by_area.png`.
- The GOR distribution is bimodal on a log scale: oil mode about 120 m³/m³, gas mode about 7,000–8,000, density valley about 2,900–3,300.
- 588 sits on the continuous shoulder between the modes. It is the physically meaningful boundary for "oil window", but it is less stable than the valley: 151 wells switch class for ±25% at N = 6, against 32 at 3,000.
- Most areas fall clearly on one side. Loma Campana straddles the boundary: 78% of its wells are at or below 588.
- N = 6 agrees better with N = 12 than N = 3 does (48 vs 79 wells change class at 588).
- The declared `tipopozo` agrees: 2,088 *petrolífero* vs 9 *gasífero* wells at or below 588. It is a cross-check, not the rule.

### 5.3 Time axis, rate and anomalous months

**Date:** 2026-11-04. **Status:** approved by the author (gate 2, with additions; long shut-in rule at gate 2b).

Implemented in `sql/13_well_history.sql` and `sql/14_well_month_fit.sql`.

**Rules:**

1. **Producing month:** `tef > 0` and `prod_pet > 0` (stage 3 plan, adjustment 3a).
   - The first producing month is the oil-based start of the well (decision 1, 5.4).
   - Calendar months on production and the count of producing months are both kept and reported.

2. **Fit time axis: cumulative effective time** since the first producing month, in months:
   `t_eff = (sum of tef in earlier months + tef / 2) / 30.4375` (`days_per_month`), with the mid-month convention.
   - `tef` is capped at the days in the month, so a month reporting `tef` above the calendar adds no extra time.
   - Shut-in months add no time, so a decline is not stretched over shut-ins.
   - **Forecasts on this axis assume the well produces every day of the month (tef = days in the month).** A forecast's calendar timing and its volume per calendar month therefore assume no future shut-ins.

3. **Rate:** `prod_pet / tef`, in m³ per effective day.

4. **Months excluded from fits.** They are kept in the data and in cumulative volumes, never deleted. The first reason that applies is recorded in `fit_exclusion_reason`:
   - outside the usable history (rule 6);
   - not producing: `tef = 0`, oil with `tef = 0`, or `tef > 0` with no oil;
   - negative volume (none in the universe);
   - `tef` above the days in the month (rate understated: neighbour ratio 0.83);
   - `tef` / days in month below **0.5** (`min_tef_fraction_fit`). The median rate is unbiased, but 16–28% of such months fall outside 0.5–2× their neighbours, against 4% for full months;
   - before the fit start (rule 5).

5. **Ramp-up:** the fit starts at the month with the **highest oil rate within the first 12 producing months** of the usable history (`peak_search_producing_months`).
   - The peak is searched only among months that pass the `tef` criteria of rule 4, so a noisy low-`tef` month cannot set the fit start.
   - Only 4% of wells peak in producing month 1, and 89% peak by month 6. Wells peaking late (after month 6) are inspected in stage 4, not excluded.

6. **Usable history** ends at the earliest of:
   - T (5.5);
   - the month before a re-frac job (5.1);
   - **the last producing month before the first long shut-in**, a gap of **24 or more calendar months** between producing months (`long_shutin_months`).
   - Wells with a long shut-in in their usable history stay in fits on the history before it and are **excluded from the hindcast**.
   - A well still shut in at T has no restart and so no cut; its holdout months count zero volume (5.9).

7. **Sensitivity:** stage 4 repeats the fits with a long shut-in threshold of **12 months** (`long_shutin_sensitivity_months`).

8. **Usable months** are the months that pass rule 4 inside the usable history. Funnel step 6 counts usable months, not producing months (gate 2b), and needs at least 12 (`min_usable_months_fit`). 5.9 counts the same usable months.

**Evidence:**
- `ev_month_flags.csv`, `tef_fraction_distribution.csv`, `tef_fraction_rate_ratio.csv`, `peak_month_distribution.csv`, `month1_over_peak_ratio.csv`, `stage3_tef_fraction_rate_ratio.png`, `stage3_peak_month.png`, `stage3_sample_random.png`, `stage3_sample_anomalous.png`.
- **Long shut-ins:** `ev_shutin_length.csv`, `shutin_restart_ratios.csv`, `shutin_example_wells.csv`, `shutin_rule_options.csv`, `stage3_shutin_restart_ratio.png`, `stage3_shutin_examples.png`. Here a gap is the run of calendar months between two producing months. Restart ratio = median rate of the first 3 producing months after restart over the last 3 before:

  | Gap | Median ratio | Share > 1.5 | Share < 0.5 | Median ratio, months 7–12 after |
  |---|---|---|---|---|
  | 1–2 months (control) | 0.99 | 19% | 13% | 0.82 |
  | 12–23 months | 1.01 | 23% | 14% | 0.83 |
  | **24+ months** | 1.09 | **34%** | **24%** | **0.65** |

  - The 12–23 month group is indistinguishable from the control; distinct restart behaviour appears only from 24 months.
  - **Why 24, not the proposed 12:** the author's decision, based on this table.
  - **Why rule A** (cut before the first long shut-in) rather than fitting after the last one or excluding the well: it keeps the original completion's decline, which is what the type curve describes, and it keeps the most wells (at 12 months it kept 67 of 71 wells, against 32 and 0).
  - Restarts after very long gaps look like new regimes, possibly re-completions not reported in Adjunto IV (e.g. 160473: 3.1× after 65 months; 157733: 12.1× after 14 months). The data cannot confirm the cause.

**Effect on the universe:**
- 23 fit-universe wells have usable history cut by a long shut-in, and 4 by a re-frac (`usable_history_end_reasons.csv`).
- 116 wells have 12 or more producing months but fewer than 12 usable ones, and fail step 6 (`fit_minimum_producing_vs_usable.csv`).

### 5.4 Left-censoring and the 2013 filter

**Date:** 2026-11-04. **Status:** approved by the author (gate 2).

**Rule:** no extra rule. The 2013 filter applies to the oil-based first producing month (`first_producing_month_min`).

**Evidence:** `ev_left_censoring.csv`.
- Of the 100 Vaca Muerta wells whose first row is 2006-01, only 1 produces in that row. It starts before 2013 and is excluded.
- 53 others have all-zero rows and a first producing month from 2013. They are formation-level records (`idpozo` is per formation) that began producing later, so real censoring cannot leak into the universe.

### 5.5 Last complete month T

**Date:** 2026-11-04. **Status:** approved by the author (gate 2).

**Rule:** **T = 2026-08** (`last_complete_month`). Every well's usable history ends at T, and the hindcast holdout is T−11 … T (2025-09 … 2026-08).

**Evidence:** `ev_recent_months.csv`, `ev_filing_lag.csv`, `stage3_recent_months.png`.
- No drop in the last reported months.
- 2026 filing lag: median 15 days, p99 21 days. The file was exported 22 days after the end of 2026-09, so up to about 1% of 2026-09 rows could still have been missing.
- One month of buffer avoids reading a truncated month as a shut-in.

**Not verifiable with one snapshot:** rows not yet filed, later rectifications, and whether `fechaingreso` changes on rectification.

### 5.6 Minimum wells per area; operators

**Date:** 2026-11-04. **Status:** approved by the author (gate 2). The minimum was **provisional until stage 5**.

**Since 2026-11-27, 5.16 sets the type-curve minimum:** 25 accepted wells, in its own parameter `type_curve_min_accepted_wells_per_group`. The value 20 here stays as the provisional threshold of the stage 3 and 4 reports (`universe_by_area.csv`, `fit_rejection_by_area_reason.csv`), which are therefore unchanged.

**Rules:**
1. **Minimum wells per area:** an area needs at least **20 universe wells** (`min_wells_per_area`) for its own type curve. Smaller areas are pooled as "Other", and the pooled areas are listed.
   - Each area's P10/P90 is reported with its bootstrap interval.
   - P90 (low case) is stated as the less certain end.
2. **Operator per well:** the operator at the first producing month (`operator_at_first_production`).
3. **No secondary operator split:** it is not feasible.

**Evidence:** `p10_p90_stability.csv`, `stage3_p10p90_stability.png`, `area_min_wells_options.csv`, `operator_split_feasibility.csv`, `operator_changes.csv`.
- The proxy is oil over the first 12 producing months per 1,000 m of lateral. It assumes oil scales linearly with lateral.
- At 20 wells, the 95% bootstrap half-width of P10 (high case) is at most about 21% in the large oil areas. P90 (low case) is 27–35%.
- Small samples bias P90 upward, by +2% to +13% at n = 10–20.
- No area has two *distinct* companies that each meet the minimum. The only apparent case is legal-name variants of Vista.

### 5.7 Vaca Muerta wells with NULL `sub_tipo_recurso`

**Date:** 2026-11-04. **Status:** approved by the author (gate 2).

**Rule:** a well passes the SHALE step only if every row's `sub_tipo_recurso` is SHALE. Wells whose rows are all NULL fail it, under the reason "sub_tipo_recurso NULL".

**Evidence:** `ev_null_subtipo_wells.csv`.
- The two such wells are 162390 and 163371 (Fortín de Piedra). Every row is NULL, Adjunto IV is NULL too, the lateral is 0, and GOR6 is 13,940–38,006 m³/m³.
- They would fail the lateral and oil-window steps anyway.
- No Vaca Muerta well mixes SHALE and TIGHT rows.

### 5.8 Coordinates

**Date:** 2026-11-04. **Status:** approved by the author (gate 2).

**Rule:** `coordenadax` is longitude and `coordenaday` is latitude (WGS84 decimal degrees). No correction is needed for the universe.

**Evidence:** `ev_coordinates.csv`. All 3,116 candidate wells lie within longitude −69.81 … −68.23 and latitude −39.36 … −34.67 (Mendoza, Neuquén, Río Negro), and none is swapped. The one swapped well in the file (162058) is not Vaca Muerta.

### 5.9 Hindcast definitions

**Date:** 2026-11-04. **Status:** approved by the author (gate 2; minimum at gate 2b).

**Rules:**
1. **Holdout:** the 12 calendar months T−11 … T, i.e. 2025-09 … 2026-08 (`hindcast_holdout_months`). **Fit on all usable history up to T−12**, not only the first 24 months.
2. **Eligibility:** at least **24 usable months** (5.3, rule 8) before T−11 (`hindcast_min_usable_months_before_holdout`). Calendar months are not used. This replaces decision 1's "36 months to enter the hindcast" with an operational definition.
3. **Shut-ins in the holdout:** a well shut in during the holdout counts its actual volume. Stage 6 reports how many such wells there are and shows results with and without them.
4. **Exclusions:** re-frac wells (5.1) and wells with a long shut-in in their usable history (5.3) are excluded from the hindcast.
5. **Fit acceptance in the hindcast** (added 2026-11-25, after stage 4):
   - In stage 6 a well's fit is accepted or rejected by applying the 5.14 rule to its **truncated** fit (history up to T−12). The full-history `well_fit.accepted` flag is **never** used, because it was decided with the holdout months.
   - 173 of the 811 hindcast-set wells are rejected on full history (`reports/fit/fit_flags_summary.csv`). Stage 6 therefore reports results for **all** hindcast wells, and for those **accepted on the truncated fit**.

**Effect** (`hindcast_eligibility.csv`, `universe_funnel.csv`): of the 1,471 fit-universe wells, **811** are eligible.
- 660 are not: 633 have fewer than 24 usable months before the holdout, 23 have a long shut-in, 4 are re-fracs.
- Of the 811, **187** have at least one non-producing month in the holdout, and 25 produce nothing in it.
- **Alternative minimums:** 18 months → 949 wells; 30 → 696; 36 → 581.

**Committed sensitivity (2026-11-05):** stage 6 also runs the hindcast with a minimum of **18 usable months** before T−11 (`hindcast_sensitivity_min_usable_months_before_holdout`).
- With the 24-month long shut-in rule, that is 949 wells. The **18–24 month stratum** (949 − 811 = 138 wells) is shown separately.
- **24 remains the primary rule.** Nothing above changes: the 811 wells and all counts stand.
- **Why 18, and why only 18:**
  - The evaluated grid is 6 months apart (12 / 18 / 24 / 30 / 36). One month of threshold moves about 23 wells ((949 − 811) / 6 ≈ 23, about 2–3% of the set), far below the bootstrap uncertainty, so intermediate values add nothing.
  - 18 adds the cohort that started up to about 2024-03, which is absent from the 24-month set.
  - 12 is the fit minimum (step 6), so the sensitivity stops above it.
- **The value is a convention,** fixed before any hindcast result has been seen.

---

**Stage 4 decisions (5.10–5.14).**
- **Records:** plan with the criteria written before any fit ran, [`docs/plans/stage-4-plan.md`](plans/stage-4-plan.md); evidence, [`docs/plans/stage-4-gate2-proposals.md`](plans/stage-4-gate2-proposals.md).
- **Evidence run:** every candidate definition fitted to all 1,471 fit-universe wells, reporting **fit behaviour only** (convergence, bound hits, identifiability, quality, stability). No EUR distribution, EUR by group or hindcast was looked at.
- **Files:** in `reports/fit/` (`gate2_*.csv`) and `reports/figures/stage4_*.png`.
- **Short names:** history bins are fit-usable months 12–23 / 24–47 / 48–95 / 96+. A *well-identified* fit has 48+ usable months and a 95% profile interval for `b` touching neither 0 nor 2.

### 5.10 Decline model, loss function and optimizer

**Date:** 2026-11-25. **Status:** approved by the author (stage 4 gate 2). Code: `src/arps.py`, `src/decline_fit.py`.

**Model:** modified hyperbolic Arps on the 5.3 axes.
- **Data:** fit-usable months only; rate `prod_pet / tef` in m³ per effective day.
- **Time:** effective time since the fit start, `t = t_eff_months − t_eff_months(peak month)`, so t = 0 at the middle of the peak month. The model works in effective years.
- **Hyperbolic part:** `q(t) = qi · (1 + b·di·t)^(−1/b)`.
- **Switch** where the instantaneous decline `di / (1 + b·di·t)` falls to `Dmin`, at `t* = (di/Dmin − 1) / (b·di)`; then `q(t) = q(t*) · exp(−Dmin·(t − t*))`.
- **Special cases:** if `di ≤ Dmin` the curve is exponential at `di` from the start. If `b` = 0 it is exponential at `di` and never switches (see the flag in 5.11).
- **Units:** `qi` in m³/d, the model rate at the middle of the peak month, fitted rather than pinned to the observed peak. `di` and `Dmin` are **nominal per year**.
- **Volumes:** integrate the rate over effective time at 365.25 days per effective year, consistent with "tef = days in the month" (5.3).

**Fitting:**
- **Residuals:** ln(observed rate) − ln(model rate).
- **Loss:** **robust `soft_l1`**, scale 0.3 in ln-rate units (`loss`, `loss_f_scale`).
- **Optimizer:** `scipy.optimize.least_squares` (method `trf`, with bounds) on ln `qi`, ln `di`, `b`.
- **Starts:** `b` ∈ {0.3, 0.8, 1.3, 1.8}, `di` from a straight-line fit of ln rate over the first 12 points, `qi` from the first 3 points; the lowest cost is kept.
- **Bounds:** `qi` within a factor of 10 of the observed maximum; `di` in [0.01, 50] per year.

**Criterion (written before the run):** use the robust loss if more than 1% of the residuals in the plain fits exceed 3 robust standard deviations (a normal distribution would give 0.27%).

**Evidence** (`gate2_residual_tails.csv`, `gate2_candidate_summary.csv`):
- **5.07%** of 65,773 plain residuals exceed 3 robust SD, so the criterion selects the robust loss.
- With the robust loss, `di` hits a bound in 0.7% of fits (plain: 1.7%) and start dependence is 0.5% (plain: 1.0%).
- Every candidate converged for all 1,471 wells.

### 5.11 Bounds for `b` and fit flags

**Date:** 2026-11-25. **Status:** approved by the author (stage 4 gate 2).

**Rules:**
1. **`b` ∈ [0, 2]** (`b_lower`, `b_upper`).
2. **Flags in the output, not rejections:**
   - `b` at a bound;
   - `di` at a bound;
   - start dependence;
   - **"`b` = 0 with no terminal decline"**: `b` at the lower bound while `di` > `Dmin`. The curve then declines at `di` forever and never switches to `Dmin`.
3. **Sensitivity:** stage 5 repeats with **`b` ≤ 1.5** (`b_upper_sensitivity`), reported alongside.
4. **Stages 5 and 6 report results with and without the wells flagged "`b` = 0 with no terminal decline".**

**Criterion (written before the run):** the lowest upper bound in {1.0, 1.5, 2.0} that binds for at most 5% of well-identified fits. Lower bound 0, because `b` < 0 is non-physical.

**Evidence** (`gate2_b_upper_bound.csv`, `gate2_candidate_summary.csv`, `gate2_identifiability.csv`, `stage4_b_identifiability.png`):
- Of 252 well-identified fits, 55.6% bind at 1.0, **5.95% at 1.5** and 0% at 2.0, so the criterion selects 2.0.
- **This criterion is partly circular.** "Well-identified" excludes wells whose profile interval touches 2, so the 0% at 2.0 holds partly by construction. Across all wells:
  - **20% of fits sit at `b` = 2.0** (32% of 12–23 month wells, 11% of 48–95);
  - the profile interval reaches 2 for 32–64% of wells, depending on the history bin.
  - Many wells would go above 2 if allowed. The cap at 2 follows the literature, which reads b above 2 as transient flow; the `b` ≤ 1.5 sensitivity shows how much the cap matters.
- **`b` = 0 fits:** 181 of 1,471 (robust loss), across all history bins. Their `di` is moderate (quartiles 0.47–1.13 per year), so their forecast declines at about 40–70% a year with no terminal switch (e.g. 166617, 165672, 152994 in `stage4_sample_fits_*.png`). They come from regime breaks late in the window. No criterion had been written for them, so the lower bound stays at 0 and they are flagged.
- **`di` at its lower bound:** 10 fits (robust loss), nearly flat curves through scattered data. Flagged.

### 5.11b Short histories: fixed `b`

**Date:** 2026-11-25. **Status:** approved by the author (stage 4 gate 2).

**Rule:** a well with **fewer than 24 fit-usable months** (`short_history_max_usable_months` = 23) is fitted with **`b` fixed at 1.06** (`b_fixed_short_history`); only `qi` and `di` are fitted. From 24 usable months `b` is free in [0, 2]; the 24–47 month bin stays free.
- **In stage 6** the rule applies to the history *as truncated*: a well cut back to fewer than 24 usable months gets fixed `b`.

**Criterion (written before the run):** `b` is not identifiable in a history bin if more than 50% of its wells have a 95% profile interval for `b` wider than half the allowed range. The options were A (free), B (fixed at the typical value) and C (penalized), compared on profile width, bound hits, drop-3 stability and residuals, not on EUR.

**Evidence** (`gate2_identifiability.csv`, `gate2_short_history_options.csv`, `gate2_typical_b.csv`):

| Usable months | Share of wells whose `b` interval is wider than 1.0 |
|---|---|
| 12–23 | **63%** (above 50%: not identifiable) |
| 24–47 | 41% |
| 48–95 | 21% |
| 96+ | 10% |

- `b` and ln `di` are strongly correlated within wells (median 0.84–0.91).
- **Effect of fixing `b` in the 12–23 month bin:** unstable forecasts fall from 45% to 18%, the rejected share from 51% to 27%, and `b` bound hits from 47% to 0%. The median log-RMSE rises only from 0.188 to 0.204.

**What fixing `b` implies:**
- **1.06 comes from older wells.** It is the median `b` of the 252 well-identified fits, which have 48+ months and therefore started years earlier; its spread is 0.39 (1.4826 × MAD, `b_fixed_spread`). Fixing it **assumes that young wells share the decline shape of older ones**, which completion changes after 2016 could violate.
- **Fixing `b` hides its uncertainty.** Stage 5 must propagate it for the 12–23 month wells, for example by sampling `b` from the observed spread of the well-identified fits, or at least report the resulting range.
- **1.06 is below the median of every free-`b` bin of accepted fits** (added 2026-11-25): 1.36 for 24–47 usable months, 1.21 for 48–95, 1.49 for 96+ (`reports/fit/fit_accepted_b_quantiles.csv`).
  - The reason is that well-identified fits avoid the bounds by construction: their profile interval touches neither 0 nor 2, which excludes the wells whose `b` sits at 2.
  - **Stage 5's propagation of `b` must cover this range,** not just the spread around 1.06.
- **The test of this rule** for the 18–23 month stratum is the stage 6 hindcast sensitivity with an 18-month minimum (5.9).

### 5.12 Terminal decline `Dmin`

**Date:** 2026-11-25. **Status:** approved by the author (stage 4 gate 2).

**Rule:** `Dmin` = **8% per year, nominal** (`d_min_nominal_per_year` = 0.08; 7.7% effective).

**Sensitivities:** stage 5 repeats with **5% and 10%** nominal (`d_min_sensitivity_low`, `d_min_sensitivity_high`), reported alongside.

**Criterion (written before the run):** the published unconventional midpoint (8% per year), unless the median late-life decline of wells with 96+ usable months is lower. That decline is measured as an exponential fit to each well's last 24 usable months; if it is lower, use it, floored at 5%.

**Evidence** (`gate2_dmin_late_decline.csv`, `gate2_dmin_sensitivity.csv`):
- The observed median late-life decline is **0.085** nominal (72 wells), not lower than 0.08, so the criterion keeps 8%.
- **The late-life evidence cannot discriminate.** 0.085 is barely above 0.08, the spread is very wide (q10 −0.28, q90 0.87), and at least a quarter of those wells show *rising* rates over their last 24 months. 8% therefore rests on published practice, not on this data.
- **The choice matters:** for the median well, 52% of its 30-year forecast falls after the switch to `Dmin` (33% with 5%, 59% with 10%).

### 5.13 EUR horizon and economic limit

**Date:** 2026-11-25. **Status:** approved by the author (stage 4 gate 2).

**Rules:**
1. **Horizon: 30 effective years counted from the first producing month** (`eur_horizon_years`), not from the fit start.
   - On the effective-time axis this means 30 years of production at full uptime.
   - In calendar terms it is longer: every future shut-in month pushes the end date later without adding volume. It is a volume convention, not a date.
2. **Economic limit: 1 m³ per effective day** (`econ_limit_m3_per_day`, about 6.3 bbl/d). The forecast stops at the horizon or at the economic limit, whichever comes first.
3. **Sensitivities:** stage 5 repeats with a **20-year horizon** and with economic limits of **0.5 and 2 m³/d** (`eur_horizon_sensitivity_years`, `econ_limit_sensitivity_low`, `econ_limit_sensitivity_high`), reported alongside.

**Criteria (written before the run):**
- **Horizon:** 30 years unless, for the median well, more than 15% of the 30-year forecast falls in years 20–30.
- **Economic limit:** 1 m³/d unless more than 10% of the wells with 96+ usable months still produce below it in their last 12 usable months.

**Evidence** (`gate2_horizon.csv`, `gate2_econ_limit_observed.csv`, `gate2_econ_limit_timing.csv`):
- **Horizon:** the median share in years 20–30 is **14.3%**, so 30 years (18–27% for wells with 48+ months).
- **Economic limit:** **9.7%** (7 of 72 wells) produce below 1 m³/d, so 1 m³/d.
- **Both results are close to their thresholds,** hence the committed sensitivities.
- With 1 m³/d, only 36% of fits reach the limit before 30 years, so **the horizon binds for most wells**.

### 5.14 Fit-quality metrics and rejection rule

**Date:** 2026-11-25. **Status:** approved by the author (stage 4 gate 2), thresholds as written before the run.

**Metrics per well:**
- number of fit points and fit window;
- RMSE of ln rate;
- lag-1 autocorrelation of the residuals, and the mean residual over the last third of the window;
- `qi` / observed peak;
- standard errors of ln `di` and `b`, and their correlation;
- the flags of 5.11;
- **drop-3 stability:** refit without the last 3 usable months, and compare the 5-year forecast volume from the end of the window.

**Rejection rule** (first failing reason wins; parameters in `config/analysis_params.csv`, 5.14):

| Order | Reason | Rule |
|---|---|---|
| 1 | Not converged | no start converges |
| 2 | Non-physical `qi` | `qi` / observed peak outside [1/3, 3] |
| 3 | Poor fit | log-RMSE > ln 2 (a typical month off by a factor of 2) |
| 4 | Systematic misfit | \|mean residual over the last third\| > ln 1.5 |
| 5 | Unstable forecast | the drop-3 change in the 5-year forecast > 25% |

**Rejected wells are kept** in `well_fit` with their reason and counted in the fit funnel. They are **never dropped silently**.

**Clarification of existing behaviour (2026-11-30, approved by the author; code review F4, [`reviews/code-review.md`](reviews/code-review.md)).** The rule above did not state three details. They are recorded as implemented; no code or result changed.
- **"Observed peak"** in the `qi` rule is the **maximum rate among the well's fit points** (`src/decline_fit.py`, `qi_over_observed_peak`), not the 5.3 peak (highest rate in the first 12 producing months). They differ for 30 fit-universe wells, whose later fit point exceeds the 5.3 peak; using the 5.3 peak would change the "non-physical `qi`" outcome of **0** wells.
- **A failed drop-3 refit skips the stability test** (the change is undefined, so reason 5 cannot fire; `src/fit_rules.py`). In this snapshot **0** wells are affected, in `well_fit` and in the stage 6 truncated fits.
- **"Last third of the window"** is the **last n // 3 fit points** (at least one), counted in points, not in effective time. The 5-year stability window starts at the middle of the last fit month.

**In the stage 6 hindcast** (added 2026-11-25): the rule is applied to each well's **truncated** fit, never through the full-history `accepted` flag, which used the holdout months. 173 of the 811 hindcast-set wells are rejected on full history. Results are reported for all hindcast wells and for those accepted on the truncated fit (5.9, rule 5).

**They are a selection, not noise.**
- The evidence projects about 26% rejected under the approved definitions, concentrated in short histories and regime breaks (`gate2_short_history_options.csv`).
- Stage 5 must therefore report the **rejected share by area and by start year**, and show the type curves **with and without** the rejected wells.

**Evidence** (`gate2_rejections.csv`, `gate2_sample.csv`): with free `b` ≤ 2 and the robust loss, 470 of 1,471 wells were rejected (194 poor fit, 251 unstable). With fixed `b`, unstable forecasts fall to 47. Poor fits barely change with the definition: they reflect broken or erratic data, as the sample figures show.

---

Stage 5 records: plan with the criteria written before any computation, [`plans/stage-5-plan.md`](plans/stage-5-plan.md); gate 2 evidence, [`plans/stage-5-gate2-proposals.md`](plans/stage-5-gate2-proposals.md). Evidence files are in `reports/eur/` (`gate2_*.csv`) and `reports/figures/stage5_gate2_*.png`. Nothing below was chosen by its EUR level, the width of its range or a hindcast result.

### 5.15 EUR per well, populations and sensitivity mechanics

**Date:** 2026-11-27. **Status:** approved by the author (stage 5 gate 1).

**Rules:**
1. **EUR = observed + forecast.**
   - **Observed:** all `prod_pet` from the first producing month to the end of the usable history (5.3, 5.5), including months excluded from the fit (`well_fit.cum_oil_usable_m3`).
   - **Forecast:** the integral of the fitted model (5.10–5.12) from the end of the usable history to the earlier of the horizon (5.13, counted from the first producing month) and the economic limit (5.13). It is 0 if the model is already below the limit. Future months assume `tef` = days in the month (5.3).
   - The forecast continues the **fitted curve**, not the last observed rate. The gap between the two at the end of the history is reported per well (`rate_gap_at_end_ln`).
   - Wells whose usable history was cut (long shut-in or re-frac) have an EUR for the **original completion only**, and are listed.
   - The observed share of EUR is reported for every well.
2. **Normalization (decision 1, unchanged): EUR per 1,000 m of lateral.**
   - It assumes linear scaling. The measured elasticity of EUR with lateral, within area, is **0.77 (95% interval 0.65–0.88), and 8 of 11 areas fall below 1** (`gate2_lateral_linearity.csv`). That statement goes next to every normalized figure and table.
   - EUR per well (not normalized) and the median lateral per group are published alongside.
   - **The sub-linearity is in the data, not only in the forecast.** On the same wells, the model-free elasticity of oil in the first 12 producing months is **0.88 (0.79–0.96)** within area. Within start-year bands it is 0.97 (2013–2016), 1.02 (2017–2020) and **0.61 (0.43–0.74) for 2021+** (`gate2_lateral_modelfree.csv`). So it is not an artefact of the fixed `b` of young wells.
3. **Populations**, each reported with its well count per group:
   - **base** = accepted fits;
   - **all fitted** = accepted + rejected;
   - **base without flagged** = accepted fits without `flag_b0_no_terminal_decline`.
4. **Sensitivities** (values in `analysis_params`, 5.2, 5.11, 5.12, 5.13):
   - `b` ≤ 1.5 refits the free-`b` wells; fixed-`b` wells are unchanged.
   - `Dmin` 5% and 10% refit every well.
   - All three refits re-evaluate acceptance with 5.14.
   - The horizon and economic-limit sensitivities change only the forecast.
   - The GOR thresholds change the universe through `well_universe_for()` (`sql/15`, a table macro since 2026-11-27, byte-identical to the previous table). Wells entering at the higher threshold are fitted with the same code and rules.
   - The base `well_fit` is never overwritten. Sensitivity fits go to `well_fit_sens`.
5. **Two ratios to the base wherever the population changes:**
   - on each variant's own accepted population;
   - on the **common set** of wells in both, so model change and population change are separable.
   - The counts entering, leaving and in common are given with each.

### 5.16 Groups: counting basis and minimum

**Date:** 2026-11-27. **Status:** approved by the author (stage 5 gate 2). It sets the type-curve minimum. The provisional 5.6 value (20 universe wells) is kept only as the threshold of the stage 3–4 reports, so those outputs do not change retroactively.

**Rules:**
1. **Group = `areapermisoconcesion_norm`.** An area gets its own type curve if it has at least **25 wells in the base population** (accepted fits) (`5.16 type_curve_min_accepted_wells_per_group`). Other areas are pooled as "Other" and listed.
   - Its parameter, like every post-fit parameter, is left out of the `model_version` hash. See the note in 5.17.
2. **Membership is fixed from the base population** and used unchanged in every population and sensitivity. Variants therefore compare like with like. Wells that enter only at the GOR 900 threshold join the group of their area, or "Other" if the area has no own group.
3. **Reported per group:**
   - wells per population;
   - usable-history length;
   - first-production year (start-year shares);
   - forecast share of EUR;
   - rejected share;
   - median lateral.

**Criterion (written before computing):** keep 20 unless, in areas with at least 60 accepted wells, the median relative 95% half-width at n = 20 exceeds 20% for P50 or 30% for P10. In that case, take the smallest n in {25, 30, 40} that meets both.

**Evidence** (`gate2_group_min_summary.csv`):
- At n = 20 the median half-width is 26.3% for P10 and **20.3% for P50**, which fails.
- At n = 25 it is 23.3% and 19.3%, which passes.
- The P50 margin is small; the criterion was applied as written.
- **Result:** 9 areas get their own group. Bajada del Palo Este and Bandurria Centro (21 accepted each) are pooled.

**The spread of EUR across wells** mixes true well-to-well variability with each well's forecast error. P10–P90 is therefore wider than the true variability by an amount stage 5 does not measure. Stage 6 measures the 12-month forecast error, not the error of the 30-year EUR (wording corrected in stage 7, 2026-12-01; no rule changed).

### 5.17 Type curves: time axis, pre-peak months, definition

**Date:** 2026-11-27. **Status:** approved by the author (stage 5 gate 2).

**Rules:**
1. **Time axis:** effective months since the first producing month (the 5.13 horizon origin), in monthly bins from 0 to 360. Rates are m³ per effective day per 1,000 m of lateral.
2. **Each well's rate curve `r_i(t)`:**
   - **Up to the middle of the peak month** (the fit start), observed volumes, each month spread uniformly over its effective-time span. The months before the peak (ramp-up) are therefore **included with their observed rates**.
   - **After that,** the fitted model rate, set to zero below the economic limit. The model is never extrapolated before its t = 0.
3. **Published definition: A-local.**
   - For each percentile (P10, P50, P90 of EUR per 1,000 m), the shape is the median unit shape (`r_i / its volume`) of the wells whose EUR per 1,000 m lies within **±10 percentile points** of it (`a_local_half_window`).
   - That shape is scaled so its volume equals the EUR percentile **exactly**. The set of wells is the same at every time.
   - **A** (one median shape for the group), **B1** (percentiles of observed rates) and **B2** (percentiles of `r_i`) are shown alongside on the same data. They come with the volume mismatch of B1/B2 against the EUR percentiles and the wells contributing to B1 at each time.

**Criterion (written before computing):** with `F12` = the share of a well's volume produced in its first 12 effective months:
- recommend A-local if, in most areas with their own curve, the Spearman correlation of `F12` with EUR per 1,000 m has `|rho|` ≥ 0.3 and a 95% interval excluding 0;
- otherwise A, with a band of shapes if `Q75/Q25` of `F12` exceeds 1.5 in most areas.

**Evidence** (`gate2_shape_dispersion.csv`, `gate2_shape_verdict.csv`):
- The dependence threshold is exceeded in **8 of 11** areas, with rho from −0.27 to −0.79, all negative.
- The spread threshold is exceeded in 5 of 11.
- With the minimum of 25 it is 8 of 9 areas, so the outcome is the same.

**Caveats:**
- **The F12–EUR dependence is partly mechanical.** `F12` is first-year volume divided by the well's total volume, and that total is closely tied to EUR, the variable it is correlated with. A flatter forecast raises EUR and lowers `F12` at the same time.
  - The verdict therefore rests on the criterion **as written**, not on a claim that high- and low-EUR wells truly differ in shape.
  - A-local costs nothing when shapes don't depend on EUR: the local medians then coincide with the group median, and **A-local reduces to A**.
- **A decoupled check, report only, does not change the decision** (`gate2_shape_decoupled.csv`).
  - The check is the observed rate at usable month 24 over usable month 12, which shares no denominator with EUR, on wells with at least 24 usable months.
  - Its correlation with EUR per 1,000 m is positive in 7 of 11 areas (Bajada del Palo Este has only 6 qualifying wells). Its interval excludes 0 only in **Loma Campana: 0.22 (0.10–0.34)**.
  - So the observed data show at most a weak link between shape and EUR level, and most of the `F12` dependence is the mechanical coupling.
- **Each A-local shape rests on about 20% of the group's wells.** The count is published with each curve.

**Note on `model_version` (added 2026-11-27, extended 2026-11-30).**
- `model_version` = `modified-hyperbolic-arps 5.10-5.14 params:<sha12>`, where the hash covers every row of `analysis_params` **except** the decisions in `fit_rules.POST_FIT_DECISIONS`.
- **The excluded keys, explicitly:**
  - **5.15:** none yet;
  - **5.16:** `type_curve_min_accepted_wells_per_group`;
  - **5.17:** `type_curve_definition`, `a_local_half_window`;
  - **5.18:** `percentile_method`, `bootstrap_draws`, `bootstrap_seed`, `bootstrap_interval_level`, `fixed_b_grid_min`, `fixed_b_grid_max`, `fixed_b_grid_step`, `fixed_b_common_values`, `fixed_b_dist_min_usable_months`, `fixed_b_dist_max_usable_months`;
  - **5.19:** `lateral_flag_robust_sd`, `lateral_flag_pad_fraction`, `lateral_flag_pad_radius_m`, `lateral_flag_oil_window_producing_months`;
  - **5.20–5.24** (stage 6, added 2026-11-30): `hindcast_primary_comparison`, `hindcast_benchmark_months`, `hindcast_shutin_rule`, `hindcast_bootstrap_draws`, `hindcast_bootstrap_seed`, `hindcast_interval_level`, `hindcast_pad_radius_m`, `hindcast_min_wells_interpreted`, `hindcast_headline_population`;
  - **5.25:** `eur_revision_headline_population`, `eur_revision_reconcile_tol_m3`.
  - The hindcast's truncated fits use the frozen rules, whose parameters stay in the hash, so their `model_version` equals the stage 4 one.
- **Why:**
  - these parameters are read only after the fit (EUR, groups, type curves, uncertainty, the lateral flag) and cannot change a fitted parameter, a rejection or the fit universe;
  - including them would force a refit on every stage 5 edit and change `well_fit.csv`, which must stay byte-identical to stage 4;
  - with them excluded, the hash equals the stage 4 one (`5ac2c6f083ef`).
- **Any new post-fit decision must be added to that tuple.** Any parameter that can affect a fit must not be.

### 5.18 Uncertainty: percentile method, bootstrap, fixed-`b` propagation

**Date:** 2026-11-27. **Status:** approved by the author (gate 1 for the bootstrap and percentile method, gate 2 for the `b` distribution).

**Rules:**
1. **Percentiles:** `numpy.quantile(..., method="linear")` (Hyndman–Fan type 7). P10 = 0.90 quantile (high case), P50 = 0.50, P90 = 0.10 quantile (low case).
2. **Bootstrap:** resample wells with replacement within each group, with **5,000 draws** and a fixed seed (`bootstrap_draws`, `bootstrap_seed`). Each population, sensitivity and group has its own reproducible stream. 95% percentile intervals are given for P10, P50 and P90, and P90 is stated as the least certain end.
   - *Clarification (2026-11-30, approved by the author):* the "All areas" row resamples wells across all groups, not stratified by group. See the clarification under 5.22.
3. **Fixed-`b` propagation** (the 5.11b wells):
   - **Refit grid:** each fixed-`b` well is refitted at every `b` in the grid **0.0–2.0 step 0.1**, plus the common-`b` values. The code and rules are the same; only `qi` and `di` are free. The well keeps its EUR and its 5.14 outcome at each `b`.
   - The grid starts at 0 rather than the planned 0.2, so it covers the whole support of the chosen distribution (7% of which is at `b` = 0).
   - **The population is held at the base.** The number of wells that would fail 5.14 at each `b` is reported.
   - **Scenario 1, independent draws:** in each bootstrap replicate, every fixed-`b` well draws its own `b` from the empirical `b` of **accepted free-`b` fits with 24–47 usable months**, and takes the EUR at that `b`, interpolated linearly on the grid.
     - The distribution covers the free-`b` bin medians (IQR 0.91–1.76 vs medians 1.21–1.49; `gate2_b_candidates.csv`).
     - It includes estimation noise: the `b`–`di` trade-off, 15.6% at the `b` = 2 cap and 7.1% at 0. **Its spread is an upper bound on the true spread** of `b` among short wells.
     - It is reported twice: with `b` draws only, and combined with the well bootstrap.
   - **Scenario 2, common `b`:** all fixed-`b` wells take the same `b`, in turn **0.8, 1.06, 1.36 and 1.6** (`fixed_b_common_values`). This is the coherent shift that independent draws average out.

### 5.19 Lateral unverified: laterals that production contradicts

**Date:** 2026-11-30. **Status:** approved by the author (option A of [`plans/stage-5-lateral-quality-proposal.md`](plans/stage-5-lateral-quality-proposal.md), with one addition: a per-well variant without the flagged wells).

**Rule** (computed in SQL, `sql/17_lateral_flag.sql`, table `well_lateral_flag`; parameters in `analysis_params`, 5.19). A well is flagged **lateral unverified** when **both** hold:
1. **Its oil is extreme for its lateral.** Oil over the first 12 producing months of usable history, per 1,000 m of lateral, is more than **3 robust standard deviations** above the fit-universe median on the log scale (robust SD = 1.4826 × MAD). It is model-free.
2. **Its lateral is short for its pad.** The lateral is below **60% of the median valid lateral of its pad**: the other Vaca Muerta wells whose wellheads lie within **100 m**, counting only laterals valid under 5.1.

**Treatment:**
- **Excluded** from every per-1,000 m statistic (percentiles, bootstrap, sensitivity ratios, fixed-`b` tables) and from the type curves, which are per 1,000 m.
- **Kept** in every per-well result and in the populations, groups and funnel, because only the lateral is doubtful.
- **Named** in the tables (`excluded_lateral_unverified`, `lateral_unverified_wells`, funnel step 4).
- **Shown as an extra variant:** per-well EUR statistics are also published without the flagged wells, as the population `base_without_lateral_flag`, next to "without the `b` = 0 flag". The reader can then see the effect is small whichever explanation holds.
- The flag never changes the universe, the usable history or a fit. It is a post-fit parameter (note in 5.17).

**Limits, stated with the rule:**
- **The thresholds were set from a single observed case,** `idpozo` 164941 (robust z 7.1; lateral 1,116 m = 43% of its pad median of 2,620 m).
- **There is no evidence that the rule generalizes.** In this snapshot it flags only that well. The next wells by robust z, 164127 (3.3) and 162246 (3.1), have laterals consistent with their pads.
- **The two explanations cannot be separated with public data:**
  - the lateral is understated;
  - production of pad neighbours is reported under one `idpozo`. Two wells of the same pad produce with no Adjunto IV record, and 164941's absolute first-year oil is the highest of the universe.
  - Under the first, only the per-1,000 m figures are wrong, and the rule removes the well from them. Under the second, its per-well EUR is also inflated, which is why the per-well variant without it is shown.

**Evidence:** `reports/eur/quality_*.csv` (`src/lateral_quality.py`); [`plans/stage-5-lateral-quality-proposal.md`](plans/stage-5-lateral-quality-proposal.md).

**Effect, for information only** (it was not used to set the rule; `eur_percentiles.csv`): per-well all-areas P50 is 134,636 m³ without the flagged well (`base_without_lateral_flag`) against 134,677 with it (`base`).

---

**Stage 6 decisions (5.20–5.24).**
- **Records:** plan [`plans/stage-6-plan.md`](plans/stage-6-plan.md); gate 2 evidence [`plans/stage-6-gate2-proposals.md`](plans/stage-6-gate2-proposals.md), `reports/hindcast/gate2_*.csv`.
- **Everything below was fixed before any forecast was compared with an actual.** The evidence was holdout data quality and truncated-fit behaviour only.
- **The model and every rule of stages 3–5 are frozen.** The hindcast is a test, not a tuning set. A model change would be a new, labelled model version proposed separately.

**The set-up stays as in 5.9:**
- holdout 2025-09 … 2026-08; truncated history up to 2025-08, rebuilt by `well_history_asof(…, T − 12)` (`sql/13`). The fit start, usable months, `b` mode (5.11b on the truncated count) and acceptance (5.14) are all recomputed on it;
- **leakage controls:** the truncated fit points equal the full-history points restricted to months up to T − 12, and a unit test checks that rewriting the holdout changes nothing.

### 5.20 Hindcast comparison and naive benchmark

**Date:** 2026-11-30. **Status:** approved by the author (stage 6 gate 2).

**Rules:**
1. **E (effective time) is primary** (`hindcast_primary_comparison`).
   - The truncated model is integrated from the end of the truncated usable history over the holdout's **actual** effective days, month by month, and compared with actual holdout oil.
   - **E uses holdout information** (the actual `tef`) on purpose, to isolate decline-model error from downtime. It is not a forecast that could have been made at T − 12.
2. **V (calendar, full uptime) is always reported alongside:** the same model over the calendar days, as every stage 5 forecast assumes (5.3).
3. **The forecast stops at the economic limit** (5.13), as in stage 5.
4. **Naive benchmark, a reference and not a tuning target:**
   - a flat rate equal to the median effective-day rate of the last **3** fit-usable months of the truncated history (`hindcast_benchmark_months`), with no fitting;
   - it is scored under E and V with the same metrics, side by side with the model.

**Criterion (written before computing):** E is primary if more than 10% of hindcast wells have holdout uptime (Σ `tef` / calendar days) below 0.9.

**Evidence** (`gate2_holdout_quality.csv`, base set of 811):
- 364 wells (**44.9%**) are below 0.9, against 43.7–45.3% in the other sets;
- the median uptime is 0.913;
- 82% of holdout months have `tef` below the calendar days.

### 5.21 Shut-ins in the holdout; wells with no holdout oil

**Date:** 2026-11-30. **Status:** approved by the author (stage 6 gate 2).

**Rules:**
1. **Shut in during the holdout:** at least one holdout month with `tef` = 0 or no oil (`hindcast_shutin_rule`). Every result is reported **with and without** these wells (5.9).
2. **Wells with no holdout oil** (actual = 0):
   - their relative error and log ratio are undefined, so they are **left out of the per-well log metrics**;
   - they are **listed by name and counted** in every table;
   - under V they enter the **aggregate bias** with their full forecast and zero actual. Under E their forecast is also zero, since they have no effective days.
3. **Missing holdout rows count as zero oil and zero effective days.** There are none in this snapshot.

**Clarification of existing behaviour, 5.20 and 5.21 (2026-11-30, approved by the author; code review F6, [`reviews/code-review.md`](reviews/code-review.md)).** "Actual effective days" in E are the holdout's `tef` capped at the days in the month, **including months with `tef` > 0 and no oil**, consistent with the 5.3 time axis, where those days also advance `t_eff`. E therefore forecasts oil over those days while the actual is 0. In the base set this is **19 months on 12 wells** (293.8 effective days). All 12 wells are "shut in during the holdout" under rule 1, so the "without shut-in wells" results are unaffected. No code or result changed.

**Evidence** (`gate2_holdout_quality.csv`):
- 187 of the 811 are shut in during the holdout;
- 25 have no holdout oil, and all 25 stopped producing before the holdout without restarting;
- no holdout row is missing.

### 5.22 Error summaries and the pad bootstrap

**Date:** 2026-11-30. **Status:** approved by the author (stage 6 gate 2).

**Rules:**
1. **Per well,** with F = forecast and A = actual 12-month oil:
   - the signed relative error (F − A) / A;
   - the log ratio ln(F / A);
   - **positive = over-forecast.**
2. **Per group:**
   - **bias:** the **median log ratio** (primary), the median relative error, and the aggregate bias ΣF / ΣA − 1;
   - **spread:** the interquartile range, the **q10 / q90** of the log ratio, and the median absolute log ratio;
   - **the mean relative error** is shown only next to the median, because a very low actual dominates it.
3. **Labels and quantiles:**
   - error quantiles are labelled **q10 / q90**; **P10 / P90 are reserved for EUR**;
   - quantiles use numpy `method="linear"`, as in 5.18.
4. **Bootstrap intervals (95%)** for the median log ratio and the aggregate bias:
   - they **resample pads within each group**, B = **5,000**, with their own seed (`hindcast_bootstrap_draws`, `hindcast_bootstrap_seed`, `hindcast_interval_level`);
   - a pad is a connected cluster of wellheads within **100 m** (`hindcast_pad_radius_m`, the stage 6 key; the same distance as 5.19);
   - each replicate takes all the wells of the pads drawn.

**Clarification of existing behaviour, 5.22 and 5.18 (2026-11-30, approved by the author; code review F5, [`reviews/code-review.md`](reviews/code-review.md)).** No code or result changed.
- **Pads are clustered among the wells of each hindcast set** (base, 18-month, GOR 356, GOR 900), not among all wellheads: a well outside the set that would bridge two set wells within 100 m is ignored. Base set: **253 pads** this way (published) against 252 when clustering over all Vaca Muerta wellheads; headline population 237 against 236.
- **Pooled rows are resampled over all wells or pads, not stratified by group.** The stage 5 "All areas" row (5.18) resamples wells across all groups, and the stage 6 "overall" cell (5.22) resamples pads across all groups. "Within each group" applies to the group rows; a pooled row is treated as one group.

**Evidence:**
- **Low actuals** (`gate2_holdout_actual_oil.csv`): 31 wells produced under 100 m³ in the holdout (25 of them zero) and 68 under 1,000.
- **Pads** (`gate2_pads.csv`): 811 wells on **253 pads**; 95.4% of wells share a pad; median 3 wells per pad, maximum 11. A well-level bootstrap would treat correlated pad-mates as independent.

### 5.23 Minimum cell size to interpret

**Date:** 2026-11-30. **Status:** approved by the author (stage 6 gate 2).

**Rules:**
- Cells with at least **20 wells** (`hindcast_min_wells_interpreted`) are interpreted. Smaller cells are shown and marked "not interpreted".
- Every cell shows its well and **pad** counts. With about 3 wells per pad, 20 wells is about 7 independent pads.
- **The hindcast set has no wells that started in 2024–2025,** so its accuracy cannot be assumed for them.

**Evidence** (`gate2_cell_sizes.csv`, base): below 20 are Coirón Amargo Sur Oeste (18), Mata Mora Norte (13) and start years 2013 (1) and 2014 (5).

### 5.24 Headline population: wells accepted on the truncated fit

**Date:** 2026-11-30. **Status:** approved by the author (stage 6 gate 2), **fixed before any error was computed**.

**Rules:**
- **The headline population is the wells accepted on the truncated fit** (5.14 applied to the history up to T − 12; `hindcast_headline_population`).
- **Always reported next to it:**
  - all hindcast wells with a truncated fit;
  - accepted on the truncated fit without the `b` = 0 flag.
- The funnel shows what rejection removes, counted by reason.

**Reason:**
- stage 5 EUR percentiles and type curves are built on accepted fits (5.15), so this is the population whose forecasts the hindcast is meant to test;
- the acceptance is decided on the truncated fit, so it uses nothing from the holdout (5.9 rule 5).

**Evidence** (`gate2_truncated_funnel.csv`, base): 633 accepted on the truncated fit, 178 rejected (unstable 105, poor fit 63, systematic misfit 9, non-physical `qi` 1), 578 accepted without the `b` = 0 flag.

### 5.25 EUR revision when 12 months are added

**Date:** 2026-11-30. **Status:** approved by the author, **written before any value was computed**. Plan: [`plans/stage-6-eur-revision-plan.md`](plans/stage-6-eur-revision-plan.md).

**What it is and is not:**
- It measures the **stability** of the EUR estimate: how much the frozen model's EUR moves when it sees 12 more months.
- It is **not accuracy** against the true ultimate recovery, which is unknown. A method can be stable and biased.
- Both fits share all data up to T − 12, so revisions are **correlated by construction**.
- The 12 months reach only the early decline. The late decline (`Dmin`, `b` beyond the data, the horizon) stays an assumption in both fits.

**Definitions** (5.15 EUR: 30 effective years from first production, 1 m³/d, `tef` = days in the month; τ = effective months since first production):
1. **The two EUR values:**
   - **EUR_trunc = O_t + F_t[τ_t → H]**, from the stage 6 truncated fit;
   - **EUR_full = O_f + F_f[τ_f → H]**, the stage 5 `well_eur` (sensitivity "base"), read as stored. Same `model_version`.
2. **R = ln(EUR_full / EUR_trunc)**, positive when the EUR goes up.
3. **Decomposition on effective time,** split at τ_f = τ_t + the holdout's actual effective days:
   - EUR_full − EUR_trunc = **(A_h − F_t[τ_t → τ_f])** + **(F_f[τ_f → H] − F_t[τ_f → H])**;
   - the **holdout term** equals the stage 6 E hindcast in EUR units;
   - the **tail term** compares both fits on the same effective-time window;
   - both are reported as shares of EUR_trunc, d_hold + d_tail = EUR_full / EUR_trunc − 1, reconciled per well within `eur_revision_reconcile_tol_m3`;
   - **tail-only log ratio:** R_tail = ln(F_f[τ_f→H] / F_t[τ_f→H]).
4. **Summaries:**
   - the median R (headline), the aggregate revision ΣEUR_full / ΣEUR_trunc − 1, the interquartile range, q10 / q90 and the median |R|;
   - the same for R_tail;
   - the median d_hold and d_tail;
   - 95% pad-bootstrap intervals (stage 6 seed, new stream keys);
   - cells interpreted from 20 wells (5.23).
   - **Why the median log ratio** (as 5.22): it is symmetric, scale-free and robust to wells with tiny EUR_trunc.
5. **Populations:**
   - the **headline** is accepted on the truncated fit (`eur_revision_headline_population`);
   - also all hindcast wells; **accepted on both fits** (the full-history flag is used only to define this comparison group); without the `b` = 0 flag; and with and without shut-in wells;
   - the 18–23 stratum of the 18-month set is shown separately: `b` is fixed in its truncated fit and free in its full fit.
6. **Breakdowns:**
   - usable months before the holdout, area groups (5.16), start year, start band;
   - **tertiles of the observed share O_t / EUR_trunc,** with cut points from the headline population of the base set (numpy `linear` 1/3 and 2/3 quantiles) and applied to every population. They show whether R_tail grows where more of the EUR is forecast.

**Reading rule (fixed before computing; there is no pass/fail threshold):**
- **The yardsticks:**
  - the stage 5 effects on the all-areas P50 of EUR per 1,000 m (`eur_sensitivity.csv`, base population, ratio on its own population): **a 20-year horizon, `Dmin` 5% and `Dmin` 10%**, each taken as |ln(ratio)|, read from the saved file at run time;
  - the **pad-bootstrap interval** of the summary itself (does it include 0?).
- **What each summary states:** for the median R and the median R_tail, only whether |median| is **smaller or larger** than each yardstick, and whether its interval includes 0.
- **No "stable" or "unstable" label** is attached.

**Comparison with the stage 5 spread:** q90 − q10 of R per group next to ln(P10/P90) of EUR per 1,000 m, as a description only. It does not say how much of the stage 5 spread is error.
