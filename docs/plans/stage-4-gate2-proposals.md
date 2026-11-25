# Stage 4, gate 2: evidence and proposed model definition

Evidence run 2026-11-24 on the 2026-10-31 snapshot. **Nothing below is decided until the author approves it item by item.** Approved items then go to `docs/decisions.md` (5.10–5.14) and `config/analysis_params.csv`, before the full fit.

## How to read this file

**What was run.** `src/fit_evidence.py` fitted every candidate definition to **all 1,471 fit-universe wells**:
- `b` upper bound 1.0 / 1.5 / 2.0, each with plain and robust (`soft_l1`) loss;
- the short-history options B (fixed `b`) and C (penalized `b`), plain loss, `b` ≤ 2;
- a profile of `b` on [0, 2] in steps of 0.05, for every well.

**What is reported.** Fit behaviour only, as instructed: convergence, bound hits, identifiability, quality metrics, stability. There is no EUR distribution, no EUR by area or group, no forecast-volume ranking and no hindcast. Horizon and economic-limit evidence uses *shares* of each well's own forecast and *times*, never volumes.

**Criteria.** Each decision is judged by the criterion written *before* the run, in `docs/plans/stage-4-plan.md`, section 2. It is quoted below as **Criterion (written beforehand)**.

**Checks.**
- The input is 65,773 fit-usable points from 1,471 wells. That equals the `is_fit_usable` months of the fit universe (`reports/profile/fit_month_status.csv`), so no point outside usable history was used.
- All candidates converged for all 1,471 wells.
- A second run produced identical CSVs (see [Determinism](#determinism)).

**Files.**
- **CSVs** in `reports/fit/`: `gate2_candidate_summary`, `gate2_rejections`, `gate2_identifiability`, `gate2_b_upper_bound`, `gate2_residual_tails`, `gate2_typical_b`, `gate2_short_history_options`, `gate2_dmin_late_decline`, `gate2_dmin_sensitivity`, `gate2_horizon`, `gate2_econ_limit_observed`, `gate2_econ_limit_timing`, `gate2_sample`, `gate2_sample_cells`, and `gate2_fit_runs` (every well × candidate).
- **Figures:** `reports/figures/stage4_b_identifiability.png`, `stage4_b_di_tradeoff.png`, `stage4_sample_fits_1.png` … `stage4_sample_fits_5.png`.

**Defaults while evidence was collected:** `Dmin` 8% per year nominal for every fit (it rarely binds inside a fit window).

**Short names used below:**
- history bins = fit-usable months: 12–23, 24–47, 48–95, 96+;
- well-identified fit = 48+ usable months and a 95% profile interval for `b` touching neither 0 nor 2.

---

## 5.10 Loss function and optimizer

**Criterion (written beforehand):** use the robust `soft_l1` loss (scale 0.3 in log units) if more than 1% of the residuals in the plain fits exceed 3 robust standard deviations of their well's residuals. A normal distribution would give 0.27%.

**Evidence** (`gate2_residual_tails.csv`, `gate2_candidate_summary.csv`):

| Measure | Plain (b ≤ 2) | Robust `soft_l1` (b ≤ 2) |
|---|---|---|
| Residuals beyond 3 robust SD (pooled) | **5.07%** (3,334 of 65,773) | — |
| Converged | 1,471 of 1,471 | 1,471 of 1,471 |
| `di` at a bound | 1.7% | 0.7% |
| Start dependence (another start within 0.1% of cost with `b` differing by more than 0.2) | 1.0% | 0.5% |
| Rejected under the 5.14 thresholds | 470 | 470 |

**Recommendation: robust `soft_l1` loss.** Residual tails are about 19 times heavier than normal (5.07% against 0.27%), well above the 1% criterion. These are months with one-off drops or spikes, visible in the sample figures. The robust loss also halves bound hits on `di` and start dependence.

**Optimizer** (no decision needed): `scipy.optimize.least_squares` (trf, bounds), parameters `ln qi`, `ln di`, `b`. Starts at `b` ∈ {0.3, 0.8, 1.3, 1.8}; the lowest cost is kept. It converged for every well under every candidate.

---

## 5.11 Bounds for `b`

### Upper bound

**Criterion (written beforehand):** take the lowest candidate in {1.0, 1.5, 2.0} that binds for at most 5% of well-identified fits.

**Evidence** (`gate2_b_upper_bound.csv`; 252 well-identified fits):

| Upper bound | Well-identified fits at the bound | Share |
|---|---|---|
| 1.0 | 140 | 55.6% |
| 1.5 | 15 | **5.95%** |
| 2.0 | 0 | 0% |

**Outcome under the criterion: 2.0.** 1.5 misses the 5% limit narrowly (5.95%).

**Caveat (please weigh it).** "Well-identified" was defined from the profile on [0, 2] and excludes wells whose interval touches 2. So the 0% at 2.0 is partly true by construction. Across all wells (`gate2_candidate_summary.csv`, plain, `b` ≤ 2):
- 20% of fits sit at 2.0 (32% in the 12–23 month bin, 11% in 48–95);
- the profile interval reaches 2 for 32–64% of wells, depending on the bin (`gate2_identifiability.csv`).

Many wells *would* go above 2 if allowed. The literature reads b above 2 as transient flow, not boundary-dominated behaviour, which is the stated reason for capping at 2.

**Recommendation: 2.0,** as the criterion gives. **Alternative:** 1.5, which binds for 6% of well-identified fits. It is stricter physically, at the cost of about twice as many bound hits overall (37% against 20%).

### Lower bound and the `b` = 0 fits (an issue the criteria did not anticipate)

**Criterion (written beforehand):** lower bound 0, because a `b` below 0 is non-physical.

**Finding** (counted from `gate2_fit_runs.csv`):
- **How many:** 181 fits (robust loss) or 203 (plain) end at `b` = 0, i.e. 12–14% of wells, across all history bins.
- **What they look like:** their `di` is moderate (quartiles 0.47–1.13 per year).
- **Why that is a problem:** with `b` = 0 the decline never falls to `Dmin`, so the curve never switches to the terminal exponential and declines at about 40–70% a year for 30 years. In the figures these are the curves collapsing to near zero (`stage4_sample_fits_1.png`: 166617, 165672; `stage4_sample_fits_5.png`: 152994).
- **Typical data behind them:** a regime break late in the window (a step down after a shut-in, a choke change) that a single decline curve cannot follow.

**Options (author's decision):**
- **(i) Keep 0, as the criterion says.** The rejection rule (5.14) catches some of these wells as unstable or poorly fitted, but not all.
- **(ii) Flag** "`b` at 0 with no terminal decline" in the output, so stages 5–6 can show results with and without these wells.
- **(iii) Rely on the short-history option.** Fixed `b` (B) removes them entirely: 0 fits at `b` = 0. The penalty (C) leaves 43, none of them in the 12–23 month bin.

**Recommendation: (i) + (ii)** for histories of 24 months or more, with the short-history option handling 12–23. I don't propose raising the lower bound: no criterion was written for that, and choosing a number now would be choosing it after seeing the results.

**Related degenerate case:** `di` at its lower bound (0.01 per year) with `b` near 2 gives an almost flat line through scattered data (`stage4_sample_fits_1.png`: 166317, 166131). This is 10 wells with the robust loss and 22 with plain. Most fail the poor-fit rule; I propose flagging them too.

---

## 5.11b Short histories (12–24 usable months): option for the author

**Criterion (written beforehand):** `b` is not identifiable in a history bin if more than 50% of its wells have a 95% profile interval for `b` wider than half the allowed range (more than 1.0 on [0, 2]).

**Evidence** (`gate2_identifiability.csv`, `stage4_b_identifiability.png`, `stage4_b_di_tradeoff.png`):

| Usable months | Wells | Median profile width | Share wider than 1.0 | Median SE of `b` | Median within-well corr(`b`, ln `di`) |
|---|---|---|---|---|---|
| 12–23 | 387 | 1.30 | **63%** | 0.76 | 0.91 |
| 24–47 | 508 | 0.85 | 41% | 0.35 | 0.88 |
| 48–95 | 504 | 0.65 | 21% | 0.24 | 0.88 |
| 96+ | 72 | 0.48 | 10% | 0.27 | 0.84 |

**Under the criterion, `b` is not identifiable only in the 12–23 month bin.** 24–47 is below the line (41%) but not far from it. `b` and `di` are strongly correlated in every bin (0.84–0.91): data can raise one and lower the other with little change in fit.

**Typical `b`** (`gate2_typical_b.csv`): the median of the 252 well-identified fits is **1.06**, with a spread of 0.39 (1.4826 × MAD).

**Options compared** (`gate2_short_history_options.csv`; plain loss, `b` ≤ 2, `Dmin` 8%):

| Option | Usable months | `b` at a bound | Drop-3 change over 25% | Median log-RMSE | Rejected (5.14) |
|---|---|---|---|---|---|
| A free `b` | 12–23 | 47% | 45% | 0.188 | 51% |
| B fixed `b` = 1.06 | 12–23 | 0% | **18%** | 0.204 | **27%** |
| C penalized toward 1.06 | 12–23 | 1% | 31% | 0.193 | 39% |
| A free `b` | 24–47 | 33% | 24% | 0.289 | 33% |
| B fixed `b` = 1.06 | 24–47 | 0% | 5% | 0.317 | 21% |
| C penalized toward 1.06 | 24–47 | 5% | 17% | 0.294 | 29% |

The misfit cost of B is small: median log-RMSE rises from 0.188 to 0.204 in 12–23.

**Recommendation: option B (fixed `b` = 1.06) for wells with 12–23 usable months, and free `b` from 24 months on**, as the criterion gives.
- B is the most stable option and removes the degenerate `b` = 0 and `b` = 2 fits.
- It is also transparent: the forecast of a short well is explicitly "a typical-shape decline scaled to its own early data", which is honest about what 12–23 months can tell us.
- **Alternative:** C keeps some data influence on `b` but is less stable.
- **Open point:** whether 24–47 should also get B. The criterion says no (41% under 50%), but its drop-3 instability under A (24%) is high; your call.
- **In stage 6,** the same rule would apply to the *truncated* history: a well cut back to fewer than 24 usable months gets fixed `b`.

---

## 5.12 `Dmin`

**Criterion (written beforehand):** the published unconventional midpoint, **8% per year**, unless the median late-life decline of wells with 96+ usable months (an exponential fit to their last 24 usable months) is lower. In that case use it, floored at 5%.

**Evidence** (`gate2_dmin_late_decline.csv`, `gate2_dmin_sensitivity.csv`):

| Late-life decline, 72 wells with 96+ months (nominal per year) | q10 | q25 | median | q75 | q90 |
|---|---|---|---|---|---|
| | −0.28 | −0.11 | **0.085** | 0.41 | 0.87 |

| `Dmin` (nominal per year) | Effective per year | Median share of each well's 30-year forecast produced after the switch |
|---|---|---|
| 0.05 | 4.9% | 33% |
| 0.08 | 7.7% | 52% |
| 0.10 | 9.5% | 59% |
| 0.15 | 13.9% | 72% |

**Outcome under the criterion: 8% per year nominal** (7.7% effective). The observed median (0.085) is not lower than 8%. The result is the same if "8%" is read as effective (0.083 nominal), since 0.085 is above both.

**Caveats:**
- The late-life evidence is weak: 72 wells, and a very wide spread. A quarter of these wells have *rising* rates over their last 24 months, after restarts or choke changes.
- The choice matters: for the median well, about half of its 30-year forecast falls on the terminal exponential, so `Dmin` drives the late forecast.

**Recommendation: `Dmin` = 8% per year nominal,** with sensitivity at 5% and 10% reported in stage 5.

---

## 5.13 EUR horizon and economic limit

### Horizon

**Definition:** the horizon is counted **from the first producing month**, on the effective-time axis.
- 30 effective years means 30 years of production at full uptime (`tef` = days in every month).
- In calendar terms it is *longer*: every future shut-in month pushes the end date later without adding volume. The horizon is a volume convention, not a calendar date.

**Criterion (written beforehand):** **30 years**, unless for the median well more than 15% of the 30-year forecast volume falls in years 20–30; in that case **20 years**.

**Evidence** (`gate2_horizon.csv`; share of each well's forecast between the end of its usable history and 30 years that falls in years 20–30):

| Usable months | Wells | 25th percentile | Median | 75th percentile |
|---|---|---|---|---|
| 12–23 | 387 | 5.4% | 12.7% | 13.7% |
| 24–47 | 508 | 9.9% | 14.5% | 15.6% |
| 48–95 | 504 | 13.1% | 18.5% | 21.2% |
| 96+ | 72 | 23.6% | 26.9% | 28.1% |
| **all** | 1,471 | 9.4% | **14.3%** | 17.7% |

**Outcome under the criterion: 30 years** (median 14.3%, just under 15%).

**Caveats:**
- The result is close to the threshold.
- For long-history wells the share is larger (medians of 18–27%), because most of their remaining forecast is the late tail.
- The longest observed history is about 11 years, so years 20–30 are extrapolation for every well.

**Recommendation: 30 effective years,** as the criterion gives. Stage 5 reports EUR at 20 years alongside.

### Economic limit

**Criterion (written beforehand):** **1 m³ per effective day**, unless more than 10% of the wells with 96+ usable months still produce below 1 m³/d in their last 12 usable months; in that case **0.5**.

**Evidence** (`gate2_econ_limit_observed.csv`, `gate2_econ_limit_timing.csv`):

| Rate | Wells with 96+ months whose last-12-month median rate is below it (of 72) |
|---|---|
| 0.5 m³/d | 5.6% |
| **1 m³/d** | **9.7%** (7 wells) |
| 2 m³/d | 13.9% |

| Economic limit | Median years from first production to reach it | Reached before 20 years | Reached before 30 years |
|---|---|---|---|
| 0.5 m³/d | 44.5 | 21% | 27% |
| 1 m³/d | 35.9 | 26% | 36% |
| 2 m³/d | 27.2 | 34% | 61% |

**Outcome under the criterion: 1 m³/d** (9.7%, just under 10%).

**Caveats:**
- Close to the threshold, and on only 72 wells: one more well below 1 m³/d would flip it.
- With 1 m³/d, the **horizon binds for most wells**: only 36% reach the limit before 30 years. The economic limit therefore matters mainly for weaker wells.

**Recommendation: 1 m³ per effective day** (about 6.3 bbl/d), as the criterion gives.

---

## 5.14 Fit-quality metrics and rejection rule

**Criterion (written beforehand), first failing reason wins:**

| Reason | Rule |
|---|---|
| Not converged | no start converges |
| Non-physical `qi` | `qi` / observed peak outside [1/3, 3] |
| Poor fit | log-RMSE > ln 2 |
| Systematic misfit | \|mean residual over the last third of the window\| > ln 1.5 |
| Unstable forecast | refit without the last 3 usable months changes the 5-year forecast by more than 25% |
| Flag only | `b` or `di` at a bound; start dependence |

**Evidence** (`gate2_rejections.csv`, `gate2_candidate_summary.csv`; first failing reason, 1,471 wells):

| Candidate | Accepted | Non-physical `qi` | Poor fit | Systematic misfit | Unstable forecast |
|---|---|---|---|---|---|
| Free `b` ≤ 2, plain | 1,001 | 15 | 169 | 8 | 278 |
| Free `b` ≤ 2, robust | 1,001 | 2 | 194 | 23 | 251 |
| Fixed `b` = 1.06 (all wells) | 1,190 | 22 | 180 | 32 | 47 |
| Penalized `b` (all wells) | 1,083 | 17 | 169 | 13 | 189 |

Rejected share by history bin under free `b` ≤ 2, plain (`gate2_short_history_options.csv`): 51% (12–23), 33% (24–47), 18% (48–95), 15% (96+).

**Reading the numbers:**
- Under free `b`, about **one well in three** fails the thresholds written beforehand.
- **Instability is mostly short-history `b` wandering:** fixing `b` cuts the unstable count from 278 to 47.
- **Poor fit (169–194 wells)** barely changes across options. It reflects noisy or broken data, such as regime changes and erratic months, not the choice of `b`.

**What the recommended combination would give** (derived, not computed directly):
- Under the recommended definitions (B for 12–23, free `b` ≤ 2 from 24 months), plain-loss shares give about **377 rejected (26%)**:
  - 12–23 under B: 0.2687 × 387 ≈ 104;
  - 24–47 under A: 0.3346 × 508 ≈ 170;
  - 48–95 under A: 0.1825 × 504 ≈ 92;
  - 96+ under A: 0.1528 × 72 ≈ 11.
- The exact count under the final definitions, with the robust loss, comes from the full fit after approval.

**Recommendation: keep the thresholds as written.** The flags (bound hits, `b` = 0 with no terminal decline, `di` at bound, start dependence) go into the output table. Rejected wells stay in the table with their reason and enter a fit funnel: 1,471 → converged → accepted.

**Please check by eye:** `gate2_sample.csv` lists each sample well's reason under the main candidates, next to its page in `stage4_sample_fits_*.png`. Section [Sample](#sample-for-the-eyeball-figures) summarizes it.

---

## Sample for the eyeball figures

**Random part** (`gate2_sample_cells.csv`): 4 per cell over history bin × area group.
- **Two cells have no wells and are not filled:** 96+ months × Bandurria Sur, and 96+ months × Bajada del Palo Oeste.
- So the random part is 72 wells, not 80.
- **Chosen on purpose** (20 wells, 4 per group): late peak, high low-`tef` share, history cut by a long shut-in or re-frac, shortest histories (12 usable months), and wells whose usable history would change with the 12-month long shut-in threshold.
- **Total:** 92 wells on 5 pages (`stage4_sample_fits_1.png` … `_5.png`; page 5 holds the purposive picks).

**What the figures show:**
- **Long histories (48+ months):** all candidate curves agree closely inside the data. They diverge in the late forecast, where the upper bound on `b` shows.
- **Short histories:** the free-`b` curves swing between `b` = 0 (collapse) and `b` = 2 (slow tail). The fixed-`b` curve (dashed) stays plausible.
- **Regime breaks inside the window:** steps after shut-ins, and the wells that change with the 12-month rule (e.g. 152994, 154212). These produce the `b` = 0 and poor-fit cases.

**Rejections in the sample** (`gate2_sample.csv`, 92 wells; page = `stage4_sample_fits_<page>.png`):
- **Free `b` ≤ 2, robust loss:** 63 accepted; 15 unstable, 13 poor fit, 1 systematic misfit.
- **Fixed `b` = 1.06 applied to every well:** 73 accepted; 11 poor fit, 5 unstable, 2 non-physical `qi`, 1 systematic misfit.

Wells to look at first, by reason under free `b` ≤ 2, robust loss:

| Reason | Wells (page) | What they show |
|---|---|---|
| Poor fit, with fixed `b` too | 165363, 165668, 165672, 166218 (p1); 163587, 165178, 163842 (p2); 156761 (p3); 147488, 165789, 152994 (p5) | scattered or broken data; no single decline curve fits them |
| Unstable under free `b`, accepted with fixed `b` | 166570, 166249 (p1); 162890, 164573, 162883, 164411, 164625 (p2); 161421, 162881 (p3); 161603, 162642, 163530 (p4); 166460 (p5) | `b` wanders when the last 3 months are dropped; fixing `b` removes it |
| Changes reason with fixed `b` | 166131, 165175 (non-physical `qi` with fixed `b`); 166617, 164380 | edge cases between rules |

---

## Determinism

The full evidence run was executed twice (2026-11-24).
- All 14 CSVs common to both runs are **byte-identical** (SHA-256).
- `gate2_sample.csv` differs only because the second run added the per-candidate rejection-reason columns.
- Fits run in parallel processes, but results are collected in input order. The random sample uses a fixed seed (20261124) over an explicitly sorted well list.

---

## Decisions for the author

1. **5.10:** robust `soft_l1` loss (the criterion gives it: 5.07% of residuals beyond 3 robust SD).
2. **5.11 upper bound:** 2.0 (the criterion gives it; 1.5 misses by 0.95 points, and there is a construction caveat). Alternative: 1.5.
3. **5.11 lower bound:** keep 0 (the criterion), and flag "`b` at 0 with no terminal decline" and "`di` at bound" in the output.
4. **5.11b short histories:** fixed `b` = 1.06 for 12–23 usable months, free `b` from 24 (the criterion gives it). Open: also fix `b` for 24–47?
5. **5.12 `Dmin`:** 8% per year nominal (the criterion gives it; weak late-life evidence).
6. **5.13 horizon:** 30 effective years from the first producing month (the criterion gives it, close to its threshold). **Economic limit:** 1 m³/d (the criterion gives it, close to its threshold).
7. **5.14:** rejection thresholds as written beforehand, plus the flags above.

**After approval:**
- the full fit (`well_fit` table and CSV, `model_version`, snapshot date, fit funnel);
- the SQL table-macro refactor and the 12-month long shut-in sensitivity;
- tests extended to the final definitions;
- docs.
