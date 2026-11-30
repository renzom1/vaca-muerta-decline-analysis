# Stage 5 plan: EUR and type curves

**Status:**
- Proposed for gate 1 on 2026-11-26.
- Gate 1 approved by the author on 2026-11-27, with five changes that are applied below:
  - a real dispersion criterion for type curve A (§4);
  - the fixed-`b` propagation adds a noise caveat and a common-`b` scenario (§5);
  - sensitivities add a common-set ratio (§6);
  - groups report start years, plus a note on what the EUR spread mixes (§3);
  - pre-peak months and the percentile method are specified (§4, §5).
- **Approved at gate 1:**
  - the EUR definition (§1);
  - the three populations (§2);
  - B = 5,000 for the bootstrap (§5);
  - the sensitivity mechanics, with the base `well_fit` never overwritten (§6);
  - counting accepted wells for the group minimum (§3);
  - `reports/eur/` as the output folder.
- **Still open, for gate 2:** the minimum itself (§3), the type-curve definition (§4) and the `b` distribution (§5).

## Purpose
Turn the stage 4 fits into:
- (a) an **EUR per well**, also per 1,000 m of lateral;
- (b) **P10/P50/P90 of EUR by concession area**, with bootstrap intervals;
- (c) **P10/P50/P90 type curves by area**;
- every committed sensitivity reported next to the base case.

There is no hindcast in this stage. EUR is a statistical forecast from production data, **never a reserves estimate**. Percentiles follow the petroleum convention: **P10 = high case, P90 = low case** (P10 ≥ P50 ≥ P90).

**Guard-rail:** every open definition is decided from data behaviour and statistics: sample sizes, bootstrap stability, observed vs extrapolated shares, shape dispersion. Never from which choice gives a higher EUR, a narrower range or a nicer curve. No hindcast error is looked at. The criterion for each open decision is written below, **before** any computation.

**Inputs:**
- `well_fit`, read only through `fit.read_well_fit()`, which checks the snapshot date and `model_version`;
- `well_month_fit`, `well_history`, `well_universe`;
- `config/analysis_params.csv`.

## 1. EUR per well (approved at gate 1)

**Definition:**

`EUR_m3 = observed_m3 + forecast_m3`

- **`observed_m3`:** all `prod_pet` from the first producing month to the end of the well's usable history (5.3: T, a re-frac or a long shut-in). This **includes** months excluded from the fit (low `tef`, ramp-up, gas-only months), which stay in cumulative volumes (5.3). It is `well_fit.cum_oil_usable_m3`.
- **`forecast_m3`:** the integral of the fitted model rate (5.10–5.12) over effective time.
  - It runs from the end of the usable history to the earlier of two points: the horizon, 30 effective years counted from the first producing month (5.13), or the time the model rate falls to the economic limit, 1 m³ per effective day (5.13).
  - If the model rate is already below the limit at the end of the history, the forecast is 0.
  - Future months assume `tef` = days in the month (5.3).
- **Model time:** the model runs on effective time since the fit start, so the forecast window is `t_eff_end_usable − t_eff_fit_start` to `360 − t_eff_fit_start` effective months.

**Properties to state with every result:**
- **The forecast is model-based.** It continues the fitted curve, not the last observed rate. The gap between the two at the end of the history is reported per well (`rate_gap_at_end`), so a fit that ends far from the data is visible.
- **For wells whose usable history was cut** (long shut-in or re-frac), the EUR describes the **original completion only**. Production after the cut is not counted. These wells are listed.
- **Observed share** = `observed_m3 / EUR_m3`, reported for every well and summarized per group.
- **EUR per 1,000 m** = `EUR_m3 / lateral_m × 1000`. This **assumes EUR scales linearly with lateral length**, a statement repeated wherever normalized figures appear.
- **Check of the linearity, as evidence and not as a filter:** within each area with enough wells, the slope of log EUR on log lateral (its elasticity), with a bootstrap interval. If the interval excludes 1, that is reported as a limit of the normalization. Normalization is decision 1, so changing it is the author's call.

## 2. Populations (approved at gate 1)

| Variant | Wells |
|---|---|
| **Base** | accepted fits (1,095) |
| All fitted | accepted + rejected (1,471, all converged) |
| Base without flagged | accepted fits without "`b` = 0 with no terminal decline" (1,095 − 57 = 1,038) |

- Every table and figure is produced for all three variants, with the well count per area for each.
- Rejected wells are never silently dropped.

## 3. Groups (counting basis approved; the minimum needs gate 2)

**Grouping:** by `areapermisoconcesion_norm`; areas below the minimum are pooled as "Other" and listed (5.6). Loma Campana is reported first (5.2).

**Counting basis (approved):** the minimum counts wells in the **base population** (accepted fits), because the percentiles are computed on them. In this snapshot 11 areas reach 20.

**Criterion for the minimum (written before computing):**
- Keep **20** unless the measured bootstrap at n = 20, in the areas with at least 60 accepted wells, gives a **median relative 95% half-width above 20% for P50 or above 30% for P10** of EUR per 1,000 m.
- In that case, raise the minimum to the smallest n in {25, 30, 40} that meets both.
- **P90** is reported with its width but not used in the criterion, because the low tail is known to be the least stable (5.6).
- **Evidence:** a subsample bootstrap. From each large area, resample n wells with replacement, B = 2,000, fixed seed. The relative half-width is half the 2.5–97.5% interval divided by the area's full-sample percentile. Only these widths are reported, never EUR levels.

**Reported per group:**
- wells per variant;
- the distribution of usable-history length;
- the **distribution of first-production year** (start-year shares per group, plus the median year), because completion design changed over time and an area made of young wells is not comparable with one made of old wells;
- the share of forecast in EUR;
- the rejected share (5.14).

**What the spread means.** The spread of EUR across wells in a group mixes two things: true well-to-well variability, and each well's own forecast error. So P10–P90 is wider than the true variability alone, by an amount not measured in this stage. Stage 6 (hindcast) quantifies the forecast error. This sentence goes into the plan, the figure notes and the findings Stage 5 section.

## 4. Type-curve definition (needs gate 2)

### Time axis and the months before the fit start

- **Time axis:** every type curve is drawn on **effective months since the first producing month**, the same origin as the 30-year horizon (5.13) and the `t_eff_months` axis (5.3). The grid is monthly bins of effective time, 0–360. Each bin's rate is the volume in the bin divided by its effective days (30.4375 per effective month).
- **Months before the fit start** (ramp-up up to the peak, 5.3) are **included, with their observed rates**. They belong to observed volume and to EUR, and dropping them would leave the curve's volume short of the EUR it is labelled with.
- **Each well's rate curve `r_i(t)`** has three parts:
  - **from first production to the middle of the peak month** (`t_eff_fit_start`): observed volumes. Each month's oil is spread uniformly over its effective-time span, and the first half of the peak month gets half of that month's oil. A month with oil but no effective time is placed in the bin where it occurs.
  - **from `t_eff_fit_start` to the horizon:** the fitted model rate, set to zero once it falls below the economic limit. The model is never extrapolated before its t = 0.
  - Inside the fit window the model is used rather than observed rates, so shut-ins and noise don't enter the shape. The observed volume still enters EUR through §1.
- **Ramp-up length varies by well.** The type curve therefore starts with a ramp-up that is an average over wells. It is not aligned at the peak, since aligning at the peak would break the shared horizon origin.

### The constructions compared

- **Unit shape of well i:** `s_i(t) = r_i(t) / V_i`, where `V_i` is the volume of `r_i` up to the horizon. Its integral is 1.
- **A. EUR-percentile type curve.**
  - Compute P10/P50/P90 of EUR per 1,000 m in the area.
  - Take the area's shape: the median of `s_i(t)` across wells at each t, rescaled to an integral of 1.
  - Multiply that shape by each EUR percentile.
  - The volume of each curve equals its EUR percentile **exactly**, and the set of wells is the same at every t.
  - It *assumes* one shape for the area and *hides* shape differences between wells.
- **A-local (fallback).** The same, but each percentile's shape is the median shape of the wells whose EUR per 1,000 m lies within ±10 percentile points of that percentile (e.g. P10 uses wells between the 80th and 100th quantile). It keeps the exact volume and fixed wells, and lets the shape differ between high and low wells.
- **B. Rate-percentile type curve.** At each t, take P10/P50/P90 across wells of the rate per 1,000 m.
  - **B1 uses actual rates,** within usable history only. Later times contain only older, surviving wells (survivorship).
  - **B2 uses `r_i(t)`** (model, extended to the horizon). There is no survivorship, but late times are all extrapolation.
  - The volume under the P50 curve is not the P50 EUR, because percentiles don't add, and no well follows a percentile curve.

### Dispersion measure and criterion (written before computing)

The measure is the share of each well's volume produced in its first 12 effective months, **`F12_i = ∫₀¹² s_i(t) dt`**.
- It is the part of the shape that matters most for early rates. Every fit-universe well has at least 12 usable months, so `F12` is mostly observed or in-window.
- It is computed per area with its own type curve, on the base population.

Two thresholds:
1. **Spread:** `Q75(F12) / Q25(F12)` above **1.5**. At that point the middle half of wells differ by more than 50% in the share of volume they produce in year 1, so a single shape misplaces a typical well's first-year volume by about ±20% (√1.5 ≈ 1.22).
2. **Dependence on level:** the Spearman correlation between `F12` and EUR per 1,000 m has `|rho|` ≥ **0.3** and a bootstrap 95% interval (B = 2,000, fixed seed) that excludes 0. If high- and low-EUR wells have systematically different shapes, one shape is biased at the P10 and P90 ends.

Decision, applied to every area alike and decided by the majority of the areas with their own type curve:
- **Neither threshold exceeded:** recommend **A**.
- **Only spread (1) exceeded:** recommend **A**, published with the P10–P90 band of the unit shapes around each curve. The text then states that the curve is volume-consistent but its rate at any given time does not describe individual wells.
- **Dependence (2) exceeded:** recommend **A-local**.

Reported alongside, with no threshold: the ratio of the 90th to the 10th quantile of `s_i(t)` at t = 6, 12, 24 and 48 effective months. B1 and B2 are always shown for transparency, with their volume mismatch against the EUR percentiles and the number of wells contributing at each t.

## 5. Uncertainty

**Percentile method (all of stage 5):** `numpy.quantile(x, q, method="linear")`, NumPy's default (Hyndman–Fan type 7). P10 is the 0.90 quantile, P50 the 0.50 and P90 the 0.10. Bootstrap intervals use the same method at 0.025 and 0.975.

**Bootstrap of EUR percentiles (approved):**
- For each area and variant, resample wells with replacement, B = 5,000, seed fixed and stated.
- 95% percentile intervals for P10, P50 and P90.
- The width of P90 (the low case) is shown separately as the least certain end.

**Propagation of the fixed `b` (the distribution needs gate 2).** 387 wells have `b` fixed at 1.06 (5.11b), below the median of every free-`b` bin (1.36 / 1.21 / 1.49).

- **Refit grid:** for each of those wells, refit `qi` and `di` with the same code at each `b` in {0.2, 0.3, …, 2.0} ∪ {1.06, 1.36}, keeping the EUR and the 5.14 outcome at each `b`. The population is held at the base: wells are not dropped for failing 5.14 at another `b`, but the number that would fail is reported.
- **Scenario 1, independent draws.** In every bootstrap replicate, each fixed-`b` well draws its own `b` from the chosen distribution (seeded) and takes the EUR at that `b`, interpolated linearly between grid points.
- **Scenario 2, common `b`.** All fixed-`b` wells take the same `b`, in turn **0.8, 1.06, 1.36 and 1.6**.
  - This is the coherent shift: if 1.06 is wrong, it is likely wrong in the same direction for all short wells. Independent draws average out inside an area and understate that.
  - These values go into `analysis_params` with the stage 5 decisions.
- **Report:** P10/P50/P90 per area under both scenarios, next to the base.
- **Criterion for the distribution of `b` in scenario 1 (written before computing):** it must come from the data and cover the medians of all free-`b` bins (1.21–1.49), as 5.11b requires.
  - **Proposed:** the empirical distribution of `b` in **accepted free-`b` fits with 24–47 usable months**. It is the nearest history class and it includes wells at the bounds. Its median (1.36) and quartiles (0.91–1.76) cover the 1.21–1.49 range.
  - **Caveat, stated with every result:** this distribution includes estimation noise. Within a well, `b` trades off with `di` (correlation 0.84–0.91), and about 20% of free-`b` fits sit at the `b` = 2 cap. Its spread is therefore an **upper bound** on the true spread of `b` among short wells, and scenario 1 overstates the dispersion it adds. Scenario 2 is the complement for a coherent shift.
  - **Alternatives:** the spread of the well-identified fits around 1.06 (sd 0.39, which does *not* cover the bin medians well), or all accepted free-`b` fits.

## 6. Committed sensitivities (mechanics approved)

Each sensitivity is reported against the base. None is tuned or picked as "best".

| Sensitivity | Mechanics |
|---|---|
| **`b` ≤ 1.5** | refit every free-`b` well with `b_upper` = 1.5, same code and rules. Acceptance is re-evaluated by 5.14. Fixed-`b` wells are unchanged, since 1.06 < 1.5. |
| **`Dmin` 5% and 10%** | refit every well with the alternative `Dmin` (it can matter inside the fit window), and re-evaluate acceptance |
| **Horizon 20 years** | forecast only; same fits |
| **Economic limit 0.5 and 2 m³/d** | forecast only; same fits |
| **GOR 356 and 900** (5.2) | these change the universe. `sql/15_well_universe.sql` becomes a table macro of the GOR threshold, as was done for 13–14 in stage 4, with the byte-identical check on the stage 3 and stage 4 outputs. 356 removes wells (no refit). 900 adds wells, fitted with `fit.fit_one` (same code, same rules). Each variant gets its own funnel. |

- **Storage:** the base `well_fit` is **never overwritten**. Sensitivity fits go to `well_fit_sens` with a `variant` column, and the GOR-900 additions are stored there too.
- **Two ratios to the base, where the population changes.** This applies to the `b` ≤ 1.5 and `Dmin` refits, where acceptance can change, and to GOR 356 and 900, where the universe changes. Each is reported:
  - **on each variant's own accepted population** (what the variant would publish);
  - **on the common set:** the wells accepted in both the base and the variant, so the model change is separated from the population change. The difference between the two ratios is the population effect.
  - The counts of wells entering, leaving and in common are shown with each.
  - For the forecast-only sensitivities, the population is identical and only one ratio applies.
- **Summary:** one table of P10/P50/P90 of EUR per 1,000 m per area and sensitivity, with both ratios to the base. It states which assumption moves EUR most, as an observation.

## 7. Outputs, checks, code

**Tables** (database + `reports/eur/*.csv`):
- `well_eur`: per well and variant — EUR, EUR per 1,000 m, observed and forecast m³, observed share, `F12`, end-of-history rate gap, flags, group, first-production year;
- `eur_percentiles`: area × variant × sensitivity — P10/P50/P90 with 95% intervals, wells, seed, B;
- `type_curves`: area × percentile × effective month, rate per 1,000 m;
- `eur_sensitivity`: own-population and common-set ratios, with the counts entering, leaving and in common;
- `eur_fixed_b`: area × scenario (independent draws; common `b` 0.8 / 1.06 / 1.36 / 1.6) — P10/P50/P90, plus the wells failing 5.14 at each `b`;
- `eur_funnel`: fit universe → accepted → own group vs pooled "Other", counted by reason.

**Figures** (`reports/figures/stage5_*.png`), each with units, the percentile convention, the normalization assumption, the note that the spread includes forecast error, and the attribution:
- wells' EUR per 1,000 m by area, coloured by history length, with the percentile bands;
- type curves;
- sensitivity dot plot;
- observed-share distribution;
- EUR vs lateral check.

**Control totals (fail loudly):**
- wells with an EUR = wells in the population of each variant (1,471 for "all fitted");
- groups sum to the population;
- row counts are equal before and after every join;
- `EUR = observed + forecast` for every well;
- P10 ≥ P50 ≥ P90 everywhere;
- each type curve A's volume equals its EUR percentile;
- re-runs are identical.

**Code:**
- `src/eur.py` (EUR per well, well rate curves, percentiles, bootstrap, type-curve construction): pure functions;
- `src/type_curves.py` (runner);
- `src/eur_evidence.py` for gate 2, reporting widths, shapes and coverage only;
- unit tests: EUR of a known Arps curve, the horizon and economic-limit cut, the observed/model split of the well curve, P10 ≥ P50 ≥ P90, bootstrap reproducibility with a seed, type curve A's volume equal to its EUR percentile.

**Docs:** Commands, Current status, `docs/status.md`, Known pitfalls, the README status line, and a Stage 5 section in `findings.md` (including the sentence on what the EUR spread mixes).

## Gate 2 evidence (computed before any full computation that depends on it)

1. **Group minimum** (§3): relative bootstrap half-widths by subsample size n ∈ {20, 25, 30, 40} in areas with ≥ 60 accepted wells.
2. **Type-curve definition** (§4): `F12` spread and dependence per area; the 90/10 shape ratios; B1 and B2 volume mismatch and wells contributing at each t; unit-shape figures (no EUR levels).
3. **Distribution of `b` for scenario 1** (§5): candidates, their quantiles and coverage of the bin medians.
4. **Linearity of EUR with lateral** (§1): elasticity per area with a bootstrap interval, reported only.

Gate 2 needs EUR per well. EUR uses only definitions already decided (5.10–5.14) plus §1, so it is computed for the evidence now. The evidence reports widths, shapes, ratios and coverage, not EUR levels by area.
