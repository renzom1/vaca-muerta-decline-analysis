# Decisions

Scope, method and analytical decisions, with justification. Numbered; never renumber.

## 1. Analytical question and scope

**Date:** 2026-10-30. **Status:** agreed with the author.

**Question:** How much oil does a typical horizontal Vaca Muerta oil-window well recover (EUR, P10/P50/P90, per 1,000 m of lateral), how does it vary by concession area, and how accurate is that EUR when the last 12 months of history are hidden and forecast?

- **Fluid:** oil only, oil-window wells (classified by GOR). Gas-window wells and gas forecasts are a possible extension.
- **Grouping:** concession area (`areapermisoconcesion`) as the main split, because location (geology) is expected to matter more than operator; operator as a secondary split within areas that have several. Grouping only by operator would confound operator with location.
- **Wells:** Vaca Muerta, SHALE, horizontal, first production from 2013; at least 12 producing months to fit, 36 to enter the hindcast.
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

Thresholds live once in [`config/analysis_params.csv`](../config/analysis_params.csv), keyed by decision number. SQL reads them through `param_num` / `param_text`, and never hardcodes a rule value.

All stage 3 evidence refers to the 2026-10-31 snapshot. The evidence population is the 3,116 "candidate wells" that pass decision 1 (Vaca Muerta, SHALE, first producing month from 2013). Files cited below are in `reports/profile/` and `reports/figures/`. The proposals and the full evidence are in [`docs/plans/stage-3-gate2-proposals.md`](plans/stage-3-gate2-proposals.md). Rules were judged on data-quality evidence only, never on fit, EUR or hindcast outcomes.

### 5.1 Valid lateral and fracture rule

**Date:** 2026-11-04. **Status:** approved by the author (gate 2).

**Rules:**
1. **Valid lateral:** `longitud_rama_horizontal_m` of the well's fracture record is at least **500 m** (`lateral_min_m`), with no upper bound.
2. **One fracture record per `idpozo`: rule C, confirmed.** The earliest job wins: lowest `fecha_inicio_fractura` with NULLs last, then lowest `id_base_fractura_adjiv`. Exact duplicates and split campaigns are absorbed by it.
3. **Fracture dates are flags only.** They never include or exclude a well.
4. **Re-frac:** a job starting more than 180 days after the first (`later_job_gap_days`, `has_later_job`) ends the well's usable history at the month before that job. Such wells stay in fits on their pre-re-frac history and are **excluded from the hindcast**. In this snapshot: 4 candidate wells (161998–162001, Bajada del Palo Oeste, second job January 2026).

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

**Date:** 2026-11-04. **Status:** approved by the author (gate 2). The minimum is **provisional until stage 5**, which recomputes the stability on the real universe and EUR.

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

**In the stage 6 hindcast** (added 2026-11-25): the rule is applied to each well's **truncated** fit, never through the full-history `accepted` flag, which used the holdout months. 173 of the 811 hindcast-set wells are rejected on full history. Results are reported for all hindcast wells and for those accepted on the truncated fit (5.9, rule 5).

**They are a selection, not noise.**
- The evidence projects about 26% rejected under the approved definitions, concentrated in short histories and regime breaks (`gate2_short_history_options.csv`).
- Stage 5 must therefore report the **rejected share by area and by start year**, and show the type curves **with and without** the rejected wells.

**Evidence** (`gate2_rejections.csv`, `gate2_sample.csv`): with free `b` ≤ 2 and the robust loss, 470 of 1,471 wells were rejected (194 poor fit, 251 unstable). With fixed `b`, unstable forecasts fall to 47. Poor fits barely change with the definition: they reflect broken or erratic data, as the sample figures show.
