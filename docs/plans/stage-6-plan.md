# Stage 6 plan: hindcast

**Status:**
- Proposed for gate 1 on 2026-11-30.
- **Gate 1 approved 2026-11-30:** set-up, populations, metrics, sensitivities, the byte-identical refactor of `sql/13`, and parameters outside the fit hash.
- **Five additions from the review, applied below:**
  - a naive benchmark (§4b);
  - pad-level bootstrap (§4);
  - the survivorship leak (§8);
  - q10/q90 labels for errors (§4);
  - E uses holdout information (§3).
- **Open for gate 2:** the comparison definition, the shut-in definition and the minimum cell size.

## Purpose
Answer the third part of the question: *how accurate is the forecast when the last 12 months of history are hidden?*
- For each hindcast-set well, refit the approved model on history up to `T − 12`.
- Forecast the 12 hidden months and compare with what was produced.
- Report signed error and bias by history length, area, start year and `b` mode.
- Say what this does and does not imply for the stage 5 EUR.

**Guard-rail:** the model and every rule from stages 3–5 are **frozen** (5.3, 5.10–5.14, 5.11b, 5.16).
- The hindcast is a test, not a tuning set.
- Large or biased errors are reported with hypotheses. A model change would be a new, labelled model version proposed afterwards, never applied here.
- The open definitions of this stage (comparison, shut-ins, summaries, bins) are decided from the question and from holdout data-quality evidence, with the criteria **written below before any error is computed**.

## 1. Set-up (from 5.9)

**Periods:**
- Holdout: T − 11 … T, that is 2025-09 … 2026-08.
- Fit history: usable history up to T − 12 (2025-08).
- Hindcast set: `well_universe.in_hindcast` (811 wells: at least 24 usable months before T − 11, no re-frac, no long shut-in).

**Truncated history, recomputed with no holdout information:**
- `sql/13` gets an end-month argument: `well_history_asof(long_shutin_months, end_month)`.
  - `well_history_for(x)` becomes `well_history_asof(x, T)`, with the byte-identical check on every stage 2–5 output, as with `sql/13–15` before.
  - The runner builds `well_history_t12` = `well_history_asof(24, T − 12)`, and reads fit months through `well_month_fit_for('well_history_t12')`.
- **Recomputed on the truncated history:** the fit start (peak), the fit-usable months, the usable-month count for 5.11b (fixed `b` if 23 or fewer truncated usable months), the drop-3 stability test and the 5.14 acceptance.
- **The fit itself:** `fit.fit_one` with the frozen rules (the same code as stage 4). The `cutoff_months` argument of `decline_fit.fit_well` is not needed, because the inputs already stop at T − 12.

**Leakage tests:**
- **Unit test (synthetic):** changing every holdout month (volumes, `tef`, zeros) leaves the truncated inputs, the fit and the acceptance identical.
- **Runtime control:** no truncated fit point is after T − 12, and the truncated inputs of each well equal its full-history inputs restricted to months up to T − 12, except where the recomputed fit start differs. Those wells are counted.

## 2. Acceptance

- **Rule:** 5.14 is applied to the **truncated** fit. `well_fit.accepted` is never read (5.9 rule 5).
- **Populations reported:**
  - **all hindcast wells** with a converged truncated fit;
  - **accepted on the truncated fit**;
  - accepted on the truncated fit **without the `b` = 0 flag** (flag recomputed on the truncated fit).
- Rejected and non-converged wells are kept and counted by reason in the funnel: 811 → converged → accepted on the truncated fit.

## 3. Forecast and comparison (needs gate 2)

**Forecast:** the truncated model, from the end of the truncated usable history.

**Candidate comparison definitions:**
- **E (effective time).** The forecast is integrated over the holdout's **actual** effective days (actual `tef`), and compared with actual holdout oil.
  - It tests the decline model on the axis it was fitted on, the same axis EUR is defined on (5.13). Downtime is not counted as error.
  - **E uses holdout information:** the actual effective days of the hidden months. That is deliberate, to isolate decline-model error from downtime. But it is not a forecast that could have been made at T − 12, which is why **V is always reported next to it**.
- **V (calendar, full uptime).** The forecast assumes `tef` = days in the month (5.3), as every stage 5 forecast does, and is compared with actual holdout oil. It tests the forecast as used, but downtime counts as over-forecast.
- **R (rate).** Monthly forecast rate vs actual rate per effective day, on producing holdout months. It is shown per month in figures, and is not a per-well headline.

**Criterion (written now):**
- **E is primary** if downtime is material: more than **10%** of hindcast wells have holdout uptime (Σ `tef` / Σ calendar days) below **0.9**. Otherwise **V is primary**, because V and E then nearly coincide and V is the operational test.
- **Both are always reported.**
- **What each hides:** E hides whether shut-ins happen; V mixes operations into the decline error.

**Shut-ins:**
- **Definition (fixed now):** a well is *shut in during the holdout* if at least one holdout month has `tef` = 0 or no oil. 5.9 counted 187 such wells, 25 of them with no holdout oil at all.
- Every result is shown **with and without** shut-in wells (5.9).
- **Wells with zero actual holdout oil:** the log ratio is undefined, and under E the forecast is also zero if they had no effective days. They are counted and listed separately, never dropped silently.
- **Missing holdout rows:** gate 2 checks whether any well lacks a row in a holdout month. A missing month counts as zero, and the number of months compared is recorded per well.

## 4. Error metrics (criteria written now)

**Per well,** on the 12-month holdout volume, with F = forecast and A = actual:
- **signed relative error** (F − A) / A;
- **log ratio** ln(F / A);
- **sign convention:** positive = over-forecast.

**Per group:**
- **Bias:** the **median log ratio** (primary), the median relative error, and the aggregate bias ΣF / ΣA − 1 (a volume-weighted, portfolio view).
- **Spread:** the interquartile range and the **q10 / q90** of the log ratio, plus the median absolute log ratio.
  - **Error quantiles are always labelled q10 / q90** (the 0.10 / 0.90 quantiles: q90 = the largest over-forecasts).
  - **P10 / P90 stay reserved for EUR** (petroleum convention, P10 = high case), so the two are never confused.
- **Why the median log ratio:**
  - it is symmetric for over- and under-forecast;
  - it is robust to a few wells;
  - unlike relative error, it does not blow up as A → 0.
- **The mean relative error** is reported only next to the median, with a note: a well with very low actual oil can contribute an error of +1,000% and dominate the mean.
- **Quantiles:** numpy `method="linear"`, as in 5.18.
- **Bootstrap 95% intervals** for the median log ratio and the aggregate bias per group, with B and the seed in parameters (stage 6 keys, not the 5.18 ones).
  - **They resample pads, not wells.** A pad is a cluster of wellheads within **100 m** of each other: the connected components of the "within 100 m" graph, as in 5.19, but with its own stage 6 radius key.
  - **Why pads:** wells on one pad share facilities, shut-ins, takeaway limits and possibly interference, so their holdout errors are correlated. A well-level bootstrap would then understate the uncertainty of a group's bias.
  - Each replicate draws pads with replacement within the group and takes all their wells.
  - Gate 2 reports how many pads there are and how big they are. If almost every pad has a single well in the hindcast set, the two bootstraps coincide, and that is stated.
  - Tables and findings say which resampling is used.

### 4b. Naive benchmark (a reference, not a tuning target)

- **The benchmark:** a flat rate equal to the **median effective-day rate of the last 3 fit-usable months of the truncated history**, with no fitting.
- **It is forecast with the same comparison definitions:**
  - E: the flat rate × the holdout's actual effective days;
  - V: the flat rate × the calendar days.
- **It is scored with the same metrics,** and the model and the benchmark are reported **side by side per group** (history length, area, start year, `b` mode, variant).
- **What it shows:** whether the decline model adds anything over "the last rate continues" at a 12-month horizon. A flat rate over-forecasts declining wells by construction, so it is a floor to beat, not a competitor.
- **Nothing is changed** because of how the model compares with it.

## 5. Breakdowns

Every cell shows its well count. Cells with fewer than **20** wells are shown but **not interpreted** (proposed threshold, gate 2).
- **History length:** truncated usable months, with the stage 4 bins 24–47 / 48–95 / 96+, plus 18–23 in the sensitivity.
- **Area:** the 5.16 groups (same membership as stage 5; "Other" listed).
- **Start year:** single years, and bands 2013–2016 / 2017–2020 / 2021+.
  - **The hindcast set has no wells from 2024–2025, so its accuracy cannot be assumed for them.** This is stated in the tables, figures and findings.
- **`b` mode:** free vs fixed. In the base every truncated fit has 24+ months, so `b` is free; fixed `b` appears only in the 18-month sensitivity.

## 6. Committed sensitivities (each against the base, none tuned)

- **Hindcast minimum 18 usable months** (5.9, existing parameter): 949 wells. The **18–23 stratum** (138 wells, `b` fixed at 1.06 by 5.11b on the truncated count) is reported separately.
- **GOR 356 and 900** (5.2):
  - the hindcast sets come from `well_universe_for()`;
  - every hindcast well is refitted truncated anyway, so wells that enter use the same function;
  - results are compared on each variant's own set and on the **common set**.
- **Populations:** with and without rejected wells (truncated acceptance), and without the `b` = 0 flag.
- **Storage:** stage 4 and 5 tables are never overwritten. Stage 6 writes its own tables only.

## 7. What this implies for stage 5 (interpretation only)

**What a 12-month hindcast can say:**
- it tests the early part of the forecast (months 25+ after first production for the base set);
- it shows whether the model is biased over that horizon, and by history length.

**What it cannot say:** the error of a 30-year EUR, which depends on the late decline (`Dmin`, `b`) that 12 months do not reach.

**A description only:** the spread of 12-month log errors is set next to the stage 5 P10–P90 spread (ln P10/P90 of EUR per 1,000 m). This shows how much of the stage 5 spread *could* be forecast error at short horizons. No claim is made about long-term EUR accuracy.

## 8. Known leaks (stated, not fixed)

Some global choices were made with full-history data that include the holdout months:
- **the fixed `b` = 1.06** (5.11b, from well-identified full-history fits). It affects mostly the **18–23 stratum** of the sensitivity, where `b` is fixed;
- **`Dmin`**, the `b` and `di` bounds, the loss, and the 5.14 rejection thresholds (stage 4 evidence on full histories). They affect every stratum, mildly;
- **the 5.16 group membership** (from full-history acceptance counts). It affects only which areas are named, not the errors;
- **hindcast eligibility (5.9):** re-frac and long shut-in detection over the full period, so a well whose long shut-in restarts in the holdout is excluded with future information. This affects selection.
- **Survivorship of the hindcast set:**
  - **Wells with a long shut-in in their usable history are excluded,** and these are exactly the wells whose decline was interrupted. Re-frac wells are excluded too.
  - **The set is made of wells with at least 24 usable months before the holdout,** so it is older and longer-lived than the fit universe: no 2024–2025 starts.
  - **There is no rule requiring a well to still produce at T.** A well shut in for good before the holdout stays in the set, with zero holdout oil (5.9 counts 25 wells with no holdout oil), and it is not dropped.
  - Gate 2 reports how many hindcast wells stopped producing before the holdout and stayed shut in.
  - **Direction:** the excluded wells are those with regime breaks, so errors on this set probably understate the errors on interrupted wells.

These go into the plan, the findings (Uncertainty) and the figure notes where relevant.

## 9. Outputs, checks, code

**Tables** (database + `reports/hindcast/*.csv`):
- **`well_hindcast`**, one row per well and variant:
  - truncated parameters and acceptance;
  - the forecast and actual holdout volumes per month and over 12 months (E and V);
  - signed errors;
  - flags: shut in during the holdout, `b` mode, rejected, `b` = 0;
  - `model_version`.
- `hindcast_monthly` (well × holdout month);
- summaries by history length, area, start year, `b` mode and variant;
- `hindcast_funnel`, counted by reason.

**Figures** (`reports/figures/stage6_*.png`), each with units, the error sign convention, the percentile convention and the attribution:
- forecast vs actual over the 12 months (cumulative, all wells; and by well);
- error distributions by history length and by area, with the well count per box.

**Control totals (fail loudly):**
- fitted + not fitted = hindcast set (811; 949 for the sensitivity);
- every truncated fit point is on or before T − 12;
- holdout months compared = 12 per well, or the counted number available;
- row counts are equal before and after every join;
- the 5.14 counts reconcile in the funnel;
- re-runs are identical;
- stage 2–5 outputs stay byte-identical.

**Parameters:** stage 6 keys under new decisions (5.20+): the primary comparison, the shut-in definition, the minimum cell size, the bootstrap draws and seed. They are added to `fit_rules.POST_FIT_DECISIONS`, because they cannot change the full-history fit, so `well_fit` stays byte-identical.

**Code:**
- `src/hindcast.py`: pure functions for truncated inputs, holdout forecasts (E and V), errors and summaries;
- `src/run_hindcast.py`: the runner;
- `src/hindcast_evidence.py`: gate 2 evidence, holdout data quality only;
- `tests/test_hindcast.py`: a known Arps curve recovered from truncated history, holdout forecast = model, leakage, sign convention, bias on a constructed case.

**Docs:** Commands, Current status, `docs/status.md`, Known pitfalls, the README status line, and a Stage 6 section in `findings.md`.

## Gate 2 evidence (no hindcast errors)

Data quality of the holdout and behaviour of the truncated fits only:
1. **Holdout `tef`:** the share of months with `tef` below the days in the month and with `tef` = 0; the distribution of well uptime; wells shut in (with the list); wells with zero holdout oil; missing holdout rows.
2. **The criterion for E vs V,** evaluated: the share of wells with uptime below 0.9.
3. **The low-actual problem:** the distribution of actual holdout oil, the number of wells below small thresholds, and why the median log ratio is preferred.
4. **The truncated-fit funnel:** converged, accepted on the truncated fit and rejection reasons; how many wells change fit start vs full history. This is fit behaviour, with no forecast compared.
5. **Cell sizes:** wells per history bin, group, start year and `b` mode, to set the minimum interpreted cell size.
6. **Pads:** the number of pads in the hindcast set and wells per pad, for the bootstrap choice.
7. **Benchmark inputs:** whether every well has 3 fit-usable months at the end of its truncated history.
8. **Survivorship:** the number of wells whose production stopped before the holdout and did not restart.
