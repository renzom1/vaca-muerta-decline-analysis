# Stage 4 plan: fit

Approved by the author on 2026-11-24, with changes (see [Author's changes](#authors-changes-2026-11-24)). Where a change modifies the plan, the change wins.

## Purpose
Fit a modified hyperbolic Arps decline to each of the 1,471 fit-universe wells.
- **Output:** a per-well parameters table with fit-quality metrics and a named rejection reason. Rejected wells are kept, never dropped.
- **Reusable code:** a fitting function that stage 6 calls on truncated history.
- **Not in this stage:** type curves, P10/P50/P90 across wells, the hindcast. EUR is computed only where needed to evaluate the horizon and the economic limit.

## 1. Model definition (decision 5.10)
- **Data:** months with `well_month_fit.is_fit_usable`. The rate is `prod_pet / tef`, in m³ per effective day (5.3).
- **Time:** `t = t_eff_months − t_eff_months(fit start month)`, in effective months, so t = 0 at the middle of the peak month. The model works in effective years (`t_years = t / 12`); every decline is **nominal per year**.
- **Model:** parameters `qi_m3_per_day`, `di_per_year`, `b`, and a fixed `d_min_per_year`.
  - **Hyperbolic part:** `q(t) = qi · (1 + b·di·t)^(−1/b)`.
  - **Switch to exponential:** at `t* = (di/d_min − 1) / (b·di)`, where the instantaneous decline `D(t) = di / (1 + b·di·t)` falls to `d_min`.
  - **Exponential tail:** `q(t) = q(t*) · exp(−d_min·(t − t*))`.
  - **Special cases:** if `di ≤ d_min` the curve is exponential from the start. As b → 0 the curve is exponential, and that limit is handled explicitly.
- **`qi`:** fitted, not pinned. It is the model rate at the middle of the peak month; `qi` / observed peak is reported as a diagnostic.
- **b > 1:** allowed, because the switch to exponential keeps EUR finite. A pure hyperbolic EUR with b > 1 is never computed.
- **EUR per well** (horizon and economic-limit evidence only):
  - actual cumulative oil over the usable history (all months since the first producing month, including months excluded from the fit);
  - plus the integral of the model rate from the end of the usable history to the horizon or to the economic-limit rate, whichever comes first;
  - volumes on effective time use 365.25 days per effective year (30.4375 per month).

## 2. Decisions and the criterion each will be judged by (stated before any fit is run)

**Guard-rail:** every decision rests on how individual fits behave (convergence, bound hits, identifiability, residuals, stability) and on published practice. None is chosen by the EUR level, by a type curve or by a hindcast error.

**Definitions used by the criteria:**
- **History bins** (fit-usable months): 12–23, 24–47, 48–95, 96+.
- **Well-identified fit:** at least 48 usable months, and a 95% profile interval for `b` that touches neither bound.

### 5.10 Loss function and optimizer
- **Optimizer:** `scipy.optimize.least_squares` (method `trf`, with bounds).
- **Residual:** log of the observed rate minus log of the model rate.
- **Starting values:** `qi` from the first fit points; `di` from a straight-line fit of log rate over the first 12 points; `b` ∈ {0.3, 0.8, 1.3, 1.8}, clipped to the bounds. The lowest-cost result is kept.
- **Criterion, plain vs robust loss:** use the robust `soft_l1` loss (scale 0.3 in log units) **if more than 1% of residuals in the plain fits exceed 3 robust standard deviations**, i.e. 3 × 1.4826 × MAD of each well's residuals, pooled. A normal distribution would give 0.27%. Otherwise use plain least squares.
- **Start dependence** (reported, not a decision): the share of wells where another start reaches a cost within 0.1% of the best with a `b` that differs by more than 0.2.

### 5.11 Bounds for `b`
- **Lower bound:** 0. A b below 0 is non-physical (decline accelerating in log-time).
- **Criterion for the upper bound:** take the **lowest candidate in {1.0, 1.5, 2.0} that binds for at most 5% of well-identified fits** (the fits whose `b` the data can actually determine).
  - If even 2.0 binds for more than 5%, keep 2.0 and report it. b above 2 is read in the literature as a transient-flow artefact, not as boundary-dominated behaviour.

### 5.11b Treatment of short histories (option for the author)
- **Criterion for "b is not identifiable":** in a history bin, more than 50% of wells have a 95% profile interval for `b` that covers more than half of the allowed range.
- **Options**, evaluated on every bin; the author decides:
  - **A.** Free `b`, uncertainty reported.
  - **B.** Fix `b` at the typical value: the median `b` of well-identified fits.
  - **C.** A Gaussian penalty pulling `b` toward that typical value, with spread 1.4826 × MAD of those fits.
- **What the options are compared on:** profile width, bound hits, drop-3 stability and residual diagnostics. Not on EUR.

### 5.12 `Dmin`
- **Candidates:** 5 / 8 / 10 / 15% per year, nominal (effective equivalents reported).
- **Criterion:** take the **published unconventional midpoint, 8% per year**, unless the median late-life decline is lower.
  - The late-life decline is measured on wells with 96+ usable months, as an exponential fit to their last 24 usable months.
  - If that median is lower, use it, floored at 5%.
  - Rationale: declines measured at 8–10 years are still above terminal, so they are an upper limit on `Dmin`, never a reason to raise it.
- **Sensitivity** (reported only): the share of each well's forecast produced after the switch to exponential.

### 5.13 EUR horizon and economic limit
- **Horizon candidates:** 20 and 30 effective years, **counted from the first producing month**, not from the fit start.
- **Criterion for the horizon:** **30 years** (the usual unconventional convention), **unless** for the median well more than 15% of the 30-year forecast volume falls between years 20 and 30. That would make the result depend heavily on extrapolating far beyond the longest observed history (about 11 years); in that case, 20.
- **Economic-limit candidates:** 0.5 / 1 / 2 m³ per effective day (about 3 / 6 / 13 bbl/d).
- **Criterion for the economic limit:** **1 m³/d** (the middle, conventional value), **unless** more than 10% of wells with 96+ usable months are still producing *below* 1 m³/d in their last 12 usable months. In that case the limit would truncate wells that are in fact still producing, and 0.5 is used.

### 5.14 Fit-quality metrics and rejection rule
Thresholds stated before any fit is run:

| Reason | Rule |
|---|---|
| Not converged | the optimizer reports failure for every start |
| Poor fit | RMSE of log rate > ln 2 ≈ 0.69, i.e. a typical month is off by a factor of 2 or more |
| Systematic misfit | the mean residual over the last third of the fit window, in absolute value, > ln 1.5 ≈ 0.41, i.e. the fit misses the recent trend by more than 50% |
| Unstable forecast | refitting without the last 3 usable months changes the 5-year cumulative forecast (from the end of the window) by more than 25% |
| Non-physical start | `qi` / observed peak rate outside [1/3, 3] |
| Flag only, not rejection | `b` or `di` at a bound; start dependence |

The count of each reason is reported on all 1,471 wells for every candidate definition.

## 3. Evidence for gate 2
- **All 1,471 wells**, every candidate definition: fit behaviour only.
  - **Reported:** convergence, bound hits, identifiability (profile of `b`, correlation of `b` with `di`), quality metrics, stability.
  - **Not reported:** EUR distributions, EUR by area or group, forecast-volume rankings, any hindcast.
- **Figures by eye:** a sample of about 100 wells.
  - **Random part:** 4 history bins × 5 area groups (Loma Campana, La Amarga Chica, Bandurria Sur, Bajada del Palo Oeste, all others), 4 wells per cell, fixed seed. **Cells with fewer than 4 wells are reported, not filled.**
  - **Chosen on purpose:** late peak, high low-`tef` share, history cut by a long shut-in or re-frac, the shortest histories, and wells whose usable history would change with a 12-month long shut-in threshold.
- **Delivered in** `docs/plans/stage-4-gate2-proposals.md`, with CSVs in `reports/fit/` and figures in `reports/figures/stage4_*.png`.

## 4. After gate 2 (not before)
- **Final definitions:** written as 5.10–5.14 in `docs/decisions.md`, with their parameters in `config/analysis_params.csv`.
- **Full fit:** table `well_fit` in `vaca_muerta.duckdb` plus `reports/fit/well_fit.csv`, carrying the snapshot date and `model_version` (checked when the table is read back), and a fit funnel.
- **Sensitivity:** `sql/13` and `sql/14` refactored into table macros, with the byte-identical check on the stage 3 evidence CSVs, then the 12-month long shut-in sensitivity.
- **Code:** `src/arps.py` (model), `src/decline_fit.py` (`fit_well`), a runner, and `unittest` tests on synthetic data, with the test command in Commands.
- **Docs:** findings, status, pitfalls and README.

## Author's changes (2026-11-24)
1. **Gate 2 evidence on all 1,471 wells,** fit behaviour only: no EUR distribution, EUR by area or group, forecast-volume ranking or hindcast. Eyeball figures stay on the ~100-well sample.
2. **SQL table macros** for the 12-month sensitivity are approved, with the byte-identical check on the stage 3 evidence CSVs.
3. **`well_fit` in `vaca_muerta.duckdb`**, storing the snapshot date and `model_version`, checked on load.
4. **`unittest`** for tests, with the test command in Commands.
5. **The criterion for each decision is written before looking at results** (section 2).
6. **A short-history treatment** (fix or penalize `b`) is presented as an option for the author (5.11b).
7. **Sample cells with fewer than 4 wells are reported,** not filled silently.
8. **Horizon candidates are 20 and 30 effective years only,** counted from the first producing month, with their calendar meaning stated in 5.13.
