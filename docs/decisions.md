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

**Still open, to be decided at the start of stage 4 with sample fits:** model bounds (`b`), terminal decline `Dmin`, EUR horizon and economic-limit rate.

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
