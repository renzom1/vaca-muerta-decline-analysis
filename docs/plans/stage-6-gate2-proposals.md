# Stage 6, gate 2: evidence and proposals

**Status:** evidence computed 2026-11-30. Nothing below is decided until the author approves. No decision text, parameters or full hindcast yet.

**What the evidence covers:** holdout data quality and truncated-fit behaviour only. **No forecast has been compared with an actual,** so there is no error by any group. The criteria were written in [`stage-6-plan.md`](stage-6-plan.md) before this ran.

**Source:** `src/hindcast_evidence.py` → `reports/hindcast/gate2_*.csv` (7 files).

**Sets:**
- base: 811 wells;
- 18-month sensitivity: 949;
- GOR 356: 792;
- GOR 900: 817.

**Holdout:** 2025-09 … 2026-08. Truncated history: up to 2025-08.

## Done since gate 1

- **`sql/13` refactor:** `well_history_asof(long_shutin_months, end_month)`, with `well_history_for(x)` = `well_history_asof(x, T)`. After a full rebuild, **all 128 report files of stages 2–5 (CSV and PNG) are byte-identical.**
- **Leakage controls, all passed:**
  - every truncated fit point is on or before 2025-08;
  - **the 45,460 truncated fit points equal the full-history fit points restricted to months up to T − 12** (same months, rates and time axis) for all 955 wells of the four sets;
  - the fit start is recomputed on the truncated history and changes for **0** wells.
- **Unit tests:** `tests/test_hindcast.py`, 11 tests, all passing:
  - a known curve recovered from truncated history;
  - holdout forecast = model integral;
  - changing every holdout month leaves the truncated fit identical;
  - sign convention;
  - bias on a constructed case;
  - a low-actual well dominating the mean relative error;
  - pad clustering.

## 1. Comparison definition (5.20) → proposal: **E primary, V always alongside**

**Evidence** (`gate2_holdout_quality.csv`, base set):
- no holdout rows are missing: 12 per well, 9,732 months;
- **82% of holdout months have `tef` below the calendar days**, 7.6% have `tef` = 0 and 7.8% have no oil;
- **well uptime** (Σ `tef` / calendar days of the 12 months) has a median of 0.913, quartiles 0.815–0.971 and q10 0.580;
- **364 of 811 wells (44.9%) have uptime below 0.9.** That is above the 10% written in the criterion, so **E is primary.** The other three sets give 43.7–45.3%, the same outcome.

**Why it matters:** with downtime this common, V would count about 9% downtime for the median well as decline error. E isolates the decline model.

**As stated in the plan:** E uses the holdout's actual effective days, which is information not available at T − 12. **V is therefore always reported next to it,** and the naive benchmark is scored the same way under both.

## 2. Shut-ins and wells without holdout oil (5.21) → proposal: **definition as written; zero-oil wells listed and kept out of log metrics**

**Evidence:**
- **Shut in during the holdout** (at least one month with `tef` = 0 or no oil): **187 wells** in the base, 212 in the 18-month set.
- **No holdout oil at all: 25 wells.** All 25 stopped producing before the holdout and never restarted (`wells_stopped_before_holdout_no_restart` = 25).

**Proposal:**
- Every result is shown with all wells and **without the 187** (5.9).
- **The 25 zero-oil wells:**
  - their log ratio and relative error are undefined (A = 0). Under E their forecast is also 0, since they have no effective days;
  - they are **listed by name, counted in every table, and left out of the per-well log metrics**;
  - under V they enter the **aggregate bias** (ΣF / ΣA − 1) with their full forecast and zero actual, so the cost of "a well that stopped" is visible in the portfolio view.

## 3. Low actual volumes and the summary statistic (5.22) → proposal: **median log ratio primary, as written**

**Evidence** (`gate2_holdout_actual_oil.csv`, base):
- actual 12-month oil has q05 = 244 m³, q10 = 1,293 and a median of 6,238;
- 31 wells are below 100 m³ (25 of them zero), 68 below 1,000 and 115 below 2,000.

**Why:** with dozens of wells near zero, a mean relative error is dominated by a handful of them. The unit test shows one well at 1 m³ moving the mean to +475% while the median log ratio stays 0.

**Proposal:**
- the median log ratio is the primary bias, with the aggregate bias as the volume-weighted view;
- the mean relative error is shown only next to them, with that note;
- error quantiles are labelled q10 / q90.

## 4. Bootstrap: pads, not wells (5.22) → proposal: **pad bootstrap**

**Evidence** (`gate2_pads.csv`):
- the 811 base wells form **253 pads** (wellheads within 100 m, connected);
- **95.4% of wells sit on multi-well pads**, with a median of 3 wells per pad, q90 5 and a maximum of 11;
- only 37 pads have a single well.

**Proposal:** resample **pads within each group**, B = 5,000 with a stage 6 seed. Pad-mates share facilities and shut-ins, so a well-level bootstrap would treat roughly 3 correlated wells as 3 independent ones and understate the intervals. Tables and findings will say "pad bootstrap".

## 5. Minimum cell size to interpret (5.23) → proposal: **20 wells, with pads shown**

**Evidence** (`gate2_cell_sizes.csv`, base, all truncated fits):
- **history bins:** 24–47: 425; 48–95: 351; 96+: 35.
  - the 18-month set adds 18–23 with 138 wells (102 accepted on the truncated fit);
- **groups:** two fall below 20: Coirón Amargo Sur Oeste (18) and Mata Mora Norte (13). Loma Campana has 291;
- **start years:**
  - 2013 has 1 well and 2014 has 5; 2015–2023 each have 25–187;
  - the bands have 93 / 294 / 424;
  - **there are no 2024–2025 wells**, as expected;
- **`b` mode:** all 811 free (24+ truncated months). Fixed `b` appears only in the 18–23 stratum (138).

**Proposal:**
- interpret cells with at least **20 wells**, and show smaller cells marked "not interpreted";
- report the pad count of every cell, because with about 3 wells per pad, 20 wells is roughly 7 independent pads. That is a reason for caution, not for a higher threshold;
- **start-year breakdown:** single years 2015–2023 plus the three bands.

## Context for the decisions (fit behaviour, no errors)

**Truncated-fit funnel** (`gate2_truncated_funnel.csv`, base):
- 811 converged and **633 were accepted on the truncated fit**;
- 178 were rejected: unstable forecast 105, poor fit 63, systematic misfit 9, non-physical `qi` 1;
- 104 carry the `b` = 0 flag, leaving 578 accepted without it;
- the benchmark's 3 last fit-usable months exist for all wells.

**Truncated vs full-history acceptance** (`gate2_truncated_vs_full_acceptance.csv`):
- 551 accepted on both;
- 87 accepted on full history but rejected truncated;
- 82 the reverse.
- This is why 5.9 rule 5 (truncated acceptance only) matters: the two flags disagree for 169 of 811 wells.

**Survivorship** (plan §8): of the 811, 25 stopped before the holdout and stayed shut in. They are kept. The selection leak is in what eligibility excluded (23 long shut-ins and 4 re-fracs, from 5.9), not in a "still producing" rule.

## Parameters proposed (written after approval, all post-fit)

**Keys:**
- **5.20:** `hindcast_primary_comparison` = E;
- **5.21:** `hindcast_shutin_rule` (text);
- **5.22:** `hindcast_bootstrap_draws` 5000; `hindcast_bootstrap_seed`; `hindcast_pad_radius_m` 100;
- **5.23:** `hindcast_min_wells_interpreted` 20; `hindcast_benchmark_months` 3.

These are all added to `fit_rules.POST_FIT_DECISIONS`, so `well_fit` and the stage 4 hash stay unchanged.

## After approval

1. Decisions 5.20–5.23 and the parameters.
2. The runner `src/run_hindcast.py`: the forecasts (E and V, model and benchmark), errors, summaries by group and variant, pad bootstrap, funnel, figures.
3. The byte-identical check of stages 2–5, tests, docs and the findings Stage 6 section.
