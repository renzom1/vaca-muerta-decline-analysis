# Independent code review against the decisions

**Date:** 2026-11-30. **Snapshot reviewed:** 2026-10-31 (database `data/processed/vaca_muerta.duckdb`, opened read-only; saved CSVs in `reports/`).
**Scope:** `sql/*.sql`, `src/*.py`, `config/analysis_params.csv`, `tests/`, checked against decision 1 and decisions 5.1–5.25 of `docs/decisions.md`, then the outputs in `reports/` and the statements in `reports/findings.md`.
**Method:** read the decisions first and listed every testable rule; read the code; then ran short read-only queries and calculations (scripts kept outside the repository) to reproduce published numbers and probe edge cases. No file in `src/`, `sql/`, `tests/`, `config/`, `reports/` or `docs/decisions.md` was changed.

## 1. Summary

**No finding changes a published number.** Every discrepancy found is latent (no well in this snapshot triggers it) or concerns how something is checked or described.

| Severity | Findings |
|---|---|
| Contradicts a decision | 1 (F1) |
| Wrong or fragile result | 2 (F2, F3) |
| Ambiguity in the decision | 3 (F4, F5, F6) |
| Missing test | 2 (F7, F8) |
| Style or clarity | 2 (F9, F10) |

**Verified as correct** (traced in code and, where marked, confirmed on data):
- **Units:** `prod_gas` × 1000 in every GOR (`sql/15_well_universe.sql:80,88`, `sql/10_well_summary.sql:130-132`); 30.4375 days per effective month and 365.25 per effective year are consistent (12 × 30.4375 = 365.25), so `t_eff` months and model years agree; `di` and `Dmin` nominal per year throughout.
- **Universe (decision 1, 5.1, 5.2, 5.4, 5.7, 5.9):** steps and order as stated; every threshold read through `param_num` / `param_text`, none hardcoded; all-NULL `sub_tipo_recurso` fails step 2; GOR window counts producing months (`tef > 0` and `prod_pet > 0`) inside usable history; hindcast eligibility counts fit-usable months up to T − 12 (2025-08). Funnel reproduced exactly (section 3).
- **Time axis and month rules (5.3):** `tef` capped at days in the month for the axis; mid-month convention; `tef_fraction >= 0.5` passes (a month at exactly half is kept, as "below 0.5" is excluded); long shut-in at `shutin_months >= 24`, where `shutin_months` is the number of calendar months strictly between producing months (a gap of exactly 24 cuts, 23 does not), matching the evidence definition in `sql/12_shutin_evidence.sql:39`. A well still shut in at T has no restart and no cut (`sql/13_well_history.sql:66`).
- **Joins:** fracture data collapsed to one row per `idpozo` before any join (`sql/06_fracture_per_well.sql`); `validate="one_to_one"` on every pandas merge in stages 4–6; row-count checks before and after joins in `fit.py`, `type_curves.py`, `run_hindcast.py`.
- **5.11b:** `b` fixed exactly for wells with at most 23 fit-usable months (387 wells, confirmed on `well_fit.csv`); in stage 6 the rule uses the truncated count (`fit.read_wells` on `well_history_t12`).
- **5.14:** order of reasons, thresholds and units (ln scale) as written; the drop-3 refit uses the same configuration (same `b` mode, same bounds rule, same starts) on the first n − 3 points (`src/fit.py:108-110`).
- **5.9 rule 5 / 5.14:** stage 6 never joins `well_fit.accepted` into acceptance; it is used only to define the "accepted on both fits" comparison group of 5.25 (`src/run_hindcast.py:418`).
- **Percentiles (5.18):** `numpy.quantile(..., method="linear")` with (0.90, 0.50, 0.10) labelled (P10, P50, P90); the parameter is checked against the code constant (`src/type_curves.py:63-65`). The stored all-areas bootstrap interval reproduces **exactly** from the documented seed stream (section 3).
- **5.17 A-local:** wells within ±0.10 quantile points by EUR per 1,000 m, per-bin median unit shape, rescaled so its volume equals the EUR percentile; control total checked at 1e-9 (`src/type_curves.py:711-714`).
- **5.18 fixed-`b` grid:** 0.0–2.0 step 0.1 plus 0.8, 1.06, 1.36, 1.6; refit at 1.06 reproduces the base EUR and acceptance (`src/type_curves.py:733-738`); draws from accepted free-`b` fits with 24–47 usable months.
- **5.19:** robust z over the fit-universe median, MAD × 1.4826, `> 3`; lateral `< 0.6 ×` median of *other* Vaca Muerta wells within 100 m with a valid lateral.
- **5.20–5.22:** E over capped actual effective days, V over calendar days, forecast stopped at the economic limit; benchmark = median rate of the last 3 fit-usable months of the truncated history; sign = F − A; zero-actual wells out of log metrics and in the aggregate bias; pad bootstrap resamples pads (multinomial counts over pads, every well of a drawn pad enters), weighted median identical to the expanded-sample `linear` quantile (tested).
- **5.21 rule 2 claim** "under E their forecast is also zero, since they have no effective days" holds on data: none of the 25 zero-oil wells has `tef > 0` in the holdout.
- **5.25:** EUR_trunc recomputed independently (own numeric integral of the truncated fit to 30 years / 1 m³/d) for all 949 wells of the base and 18-month sets: max relative difference 7.9e-6 against `eur_revision_wells.csv`. R recomputed from the EUR columns: max difference 7.6e-6 (CSV rounding). Tertile cut points from the headline population of the base set.
- **`model_version`:** `POST_FIT_DECISIONS` = 5.15–5.25 exactly as listed in the 5.17 note (`src/fit_rules.py:46`).

## 2. Findings

### F1. Re-frac cut uses the last fracture job, not the first job more than 180 days after the first one

- **Severity:** contradicts a decision.
- **Decision 5.1, rule 4:** "a job starting more than 180 days after the first (`later_job_gap_days`, `has_later_job`) ends the well's usable history at the month before that job."
- **Code:** `sql/05_fracture_well_diagnostics.sql:46` takes `last_start = max(fecha_inicio_fractura)`; `sql/13_well_history.sql:46-48` sets `refrac_end_month = date_trunc('month', d.last_start) - 1 month`. `has_later_job` itself compares first and last start (`sql/06_fracture_per_well.sql:41`).
- **What happens:** with three or more jobs, where the second job is already more than 180 days after the first, the usable history continues through the second job and is cut only before the last one. The decline after the real re-frac would then be fitted as part of the original completion.
- **Example on data:** idpozo 136630 (first re-frac job 2014-07-05, last job 2015-05-30), 160770 (2019-12-27 vs 2022-08-16) and 162702 (2022-05-19 vs 2023-06-17) would be cut at different months under the decision's wording.
- **Effect on published numbers:** none. All three are outside Vaca Muerta (`pass_formation = false`). The 4 fit-universe re-frac wells (161998–162001) each have exactly two jobs, so first-after-gap and last coincide (cut 2025-12-01 for all four). It would matter for a future snapshot.

### F2. A non-converged truncated fit would abort the EUR-revision run; `aggregate_bias` is asymmetric on NaN

- **Severity:** wrong or fragile result (latent).
- **Decision 5.24:** "all hindcast wells with a truncated fit"; 5.25 computes the revision for every hindcast well, then summarizes by population.
- **Code:**
  - `src/run_hindcast.py:102-103` sets the model forecast to NaN for a non-converged well. `revision_wells` (`src/run_hindcast.py:381-410`) runs over **every** well of the base and 18-month sets before any population filter, and `np.allclose(d.forecast_trunc_holdout_m3, d.model_E_m3)` (`:407`) returns False on NaN (no `equal_nan`). One non-converged truncated fit would therefore stop stage 6 with "holdout forecast differs from model_E_m3", a misleading message.
  - `src/hindcast.py:111-114` (`aggregate_bias`) applies `nansum` to F and A separately, so a NaN forecast would drop from ΣF while its actual stays in ΣA. In the current code no population reaches it (both `accepted_truncated` and `all_hindcast` require convergence, `src/run_hindcast.py:169-172`), but the function would bias any future caller that passes such a well.
- **On data:** all 955 truncated fits converged (`well_hindcast.csv`; `hindcast_funnel.csv` step 1), so nothing is affected now.
- **Effect on published numbers:** none.

### F3. The fit start depends on `arg_max` with no tie-breaker

- **Severity:** wrong or fragile result (latent).
- **Decision 5.3 rule 5:** the fit starts at "the month with the highest oil rate within the first 12 producing months". CLAUDE.md pitfall: DuckDB returns no guaranteed order.
- **Code:** `sql/13_well_history.sql:94-95`, `arg_max(m.period_month, m.oil_rate_m3_per_day)` and `arg_max(m.producing_month_number, …)`. If two months tie on the maximum rate, the chosen month (and the two columns could even disagree) is not deterministic between runs.
- **On data:** 0 Vaca Muerta wells have a tied maximum in the peak-search window (query on `well_month` × `well_history` with the 5.3 filters). The same pattern appears in evidence-only views (`sql/10_well_summary.sql:69-75`).
- **Effect on published numbers:** none. A tie-breaker (earliest month) would make it deterministic by construction.

### F4. Three 5.14 details are not stated in the decision and were implemented one way

- **Severity:** ambiguity in the decision. Measured impact: none on this snapshot.
- **(a) "observed peak" in the `qi` rule.** Decision: "`qi` / observed peak outside [1/3, 3]". Code: `src/decline_fit.py:203` divides by the maximum rate among the fit points (`q.max()`), not by the 5.3 peak (highest rate in the first 12 producing months, `well_history.peak_oil_rate_m3_per_day`). On data, 30 fit-universe wells have a later fit point above the 5.3 peak; using the 5.3 peak instead would change the "non-physical qi" outcome of **0** wells.
- **(b) a failed drop-3 refit.** `src/fit_rules.py:131` skips the stability test when the change is NaN (refit not converged, or zero 5-year volume), so the well is accepted on that criterion. The unit test asserts this choice (`tests/test_fit_rules.py:86`), but 5.14 does not state it. On data: 0 wells in `well_fit.csv` and 0 in `well_hindcast.csv` have a NaN `drop3_forecast_change`.
- **(c) "last third" and "end of the window".** The last third is the last `n // 3` fit points (`src/decline_fit.py:177,202`), not the last third of the effective-time window; the 5-year stability window starts at the middle of the last fit month, `t[-1]` (`src/fit.py:110`), not at its end. With gaps in fit-usable months the point-based and time-based thirds differ. Not quantified.

### F5. Pads are clustered among the wells of each hindcast set, not among all wellheads

- **Severity:** ambiguity in the decision.
- **Decision 5.22 rule 4:** "a pad is a connected cluster of wellheads within 100 m".
- **Code:** `src/run_hindcast.py:584-590` (and `src/hindcast_evidence.py:250-252`) run `pad_clusters` on the wells of one set only. A well outside the set that bridges two set wells within 100 m is ignored, so chained clusters can split.
- **On data (own union-find, same distance formula):** base set, 253 pads clustering within the set (stored value, reproduced) vs **252** clustering over all Vaca Muerta wellheads; headline 237 vs **236**.
- **Effect:** one pad fewer at most; bootstrap intervals would move by resampling noise only. Not a contradiction, but the decision does not say which wellheads define the clusters.
- **Related:** 5.18 rule 2 and 5.22 rule 4 say "resample … within each group". The "All areas" row (`src/type_curves.py:161,169`) and the "overall" cell (`src/run_hindcast.py:182-184`) resample wells / pads pooled across groups, not stratified by group. This is a reasonable reading (the pooled cell is its own group), but it is a choice the decisions leave open.

### F6. E forecasts oil over holdout days with `tef > 0` and no oil

- **Severity:** ambiguity in the decision.
- **Decisions:** 5.20 rule 1, E integrates "over the holdout's actual effective days"; 5.21 rule 1 counts a month with no oil as shut in; 5.3 rule 1 defines a producing month as `tef > 0` **and** `prod_pet > 0`.
- **Code:** `src/run_hindcast.py:95-99` uses `effective_days` from `well_month_fit`, which includes `tef` of months with no oil (`sql/14_well_month_fit.sql:45-47`), so E forecasts oil over those days while the actual is 0.
- **On data:** 19 holdout months on 12 base-set wells, 293.8 effective days in total. All 12 wells are flagged "shut in during the holdout", so the "without shut-in wells" rows are unaffected; the "all wells" rows include them. This is consistent with the 5.3 time axis (those days also advance `t_eff`), but neither 5.20 nor 5.21 says whether non-oil effective days count as "actual effective days" for E.

### F7. No test covers any SQL rule

- **Severity:** missing test.
- **What is untested:** every rule implemented in SQL: long shut-in cut and its restart condition (`sql/13`), re-frac cut (see F1, which a test with three jobs would have caught), the GOR window and GOR undetermined (`sql/15`), fit-usable month rules and the first-failing reason (`sql/14`), funnel ordering, and the 5.19 lateral flag (`sql/17`). `tests/` covers only Python modules on synthetic series. `checks/independent_check.py` re-computed the time axis, usable history and fit months for 17 seeded wells, but not edge cases (a gap of exactly 23 vs 24 months, `tef` at exactly half the month, a tied peak, three fracture jobs) and not the GOR, lateral, re-frac or lateral-flag rules.
- **Also untested:** the orchestration functions where populations and groups are assembled: `type_curves.group_map`, `population_masks`, `sensitivity_ratios` (common-set logic), `fixed_b_tables` / `interp_eur`, and `run_hindcast.summary_table` / `revision_populations`. The leakage test (`tests/test_hindcast.py:86-94`) tests `fit_well(cutoff_months=…)`, which the pipeline does not use; the pipeline's truncation is `well_history_asof` in SQL, guarded only by the run-time check in `src/hindcast_evidence.py:107-120`.

### F8. Some run-time checks cannot fail, or compare a quantity with itself

- **Severity:** missing test (checks give less assurance than their message says).
- `src/fit.py:387`: `n_fit_points.sum() == n_usable or not df.converged.all()` passes whenever any well fails to converge, which is exactly when it would matter.
- `src/run_hindcast.py:409` ("decomposition reconciles within 0.01 m³"): algebraically, EUR_full − EUR_trunc − d_hold − d_tail = O_full − O_trunc − A_h, because EUR_trunc is built from the same two forecast pieces the terms subtract. It is therefore the same test as the check two lines earlier (`:403`) and cannot detect an error in how F_t is split at τ_f. (I verified the split independently instead: section 1, 5.25.)
- `src/type_curves.py:691` ("observed volume = sum of usable-history months") compares `cum_oil_usable_m3` (`src/fit.py:80-81`) with `prod_pet` summed over `read_months` (`src/type_curves.py:94-100`): the same SQL view with the same filters, so it checks pandas against DuckDB arithmetic, not the definition.
- `src/type_curves.py:701` (P10 ≥ P50 ≥ P90) holds for any input by monotonicity of quantiles. Harmless; it guards only against label swaps.

### F9. The "common set: base and …" rows of `hindcast_summary.csv` repeat the same point estimate twice

- **Severity:** style or clarity.
- **Code:** `src/run_hindcast.py:197-203` writes one row labelled with the variant set and one labelled "base" for the common wells. A well's truncated fit and forecast do not depend on the set, so both rows have identical wells, medians and aggregate bias; they differ only in pad ids (clustered within each set, F5) and bootstrap stream.
- **On data** (model, E, headline, all wells): min18 and base rows both −0.045752 on 633 wells, with intervals [−0.0765, −0.0084] vs [−0.0776, −0.0091]; gor356 and base both −0.045201 on 620. Findings states this correctly ("every variant reproduces the base, because the truncated fits do not depend on the GOR threshold"). A reader of the CSV could read the different intervals as a real difference; a note in the table would prevent that.

### F10. Minor wording in findings: "revision exactly 0"

- **Severity:** style or clarity.
- `reports/findings.md:522` says the 19 headline wells with no holdout oil have a revision of exactly 0. On `eur_revision_wells.csv`, 18 are exactly 0 and one (idpozo 157330) is −1.1e-16 (floating-point noise; its truncated and full fits are identical). The statement holds in substance; "0 to floating-point precision" would be exact.

## 3. Verified numbers

All reproduced with my own queries / calculations on the database (read-only) or the saved CSVs. "Match" means equal at the precision published.

| # | Statement in `reports/findings.md` | Report value | My value | Source used | Result |
|---|---|---|---|---|---|
| 1 | Funnel, fit universe / hindcast set | 1,471 / 811 | 1,471 / 811 | `well_universe` (count of `in_fit_universe`, `in_hindcast`) | match |
| 2 | Funnel steps 0–7 (in / excluded / out) | 5,164 … 811 | identical at every step | `universe_funnel` | match |
| 3 | Fits accepted / rejected; reasons | 1,095 / 376; 201 / 144 / 28 / 3 | 1,095 / 376; 201 / 144 / 28 / 3 | `reports/fit/well_fit.csv` | match |
| 4 | Rejected share by history bin | 25.3 / 33.3 / 18.9 / 19.4% | 25.32 / 33.27 / 18.85 / 19.44% | `well_fit.csv` | match |
| 5 | Aguada del Chañar rejected share; poor fit | 62.8% (43); 20 of 27 | 62.79% (43); 20 of 27 | `well_fit.csv` | match |
| 6 | Flags: `b` = 0 (accepted), `b` = 2 (accepted); hindcast wells accepted on full history | 116 (57), 142 (116); 638 | 116 (57), 142 (116); 638 | `well_fit.csv` | match |
| 7 | All-areas EUR per 1,000 m, base, P10 / P50 / P90 (1,094 wells, median lateral 2,509 m) | 98,658 / 57,195 / 30,432 | 98,658 / 57,195 / 30,432; 2,509 m | `reports/eur/well_eur.csv` (accepted, without 164941) | match |
| 8 | Its bootstrap intervals | P10 [93,222–102,167], P50 [55,467–58,639], P90 [28,154–32,107] | stored stream `default_rng([20261127, 1, 0, 0, 10, 0])` gives 93,221.6–102,166.5, 55,466.5–58,638.9, 28,154.2–32,107.1 | `well_eur.csv`, own resampling | match (rounding) |
| 9 | Loma Campana P50 per 1,000 m (288 wells) | 62,168 | 62,168 (288) | `well_eur.csv` | match |
| 10 | "Other" P90 per 1,000 m | 18,648 | 18,648 | `well_eur.csv` | match |
| 11 | Per-well all-areas P50 (1,095 wells); all-fitted per-1,000 m P50 | 134,677; 54,888 | 134,677; 54,888 | `well_eur.csv` | match |
| 12 | Median observed share, base | 0.51 | 0.515 | `well_eur.csv` | match |
| 13 | Sensitivity P50 ratios: horizon 20 y; `Dmin` 0.05 / 0.10; `b` ≤ 1.5; econ 2 m³/d | 0.923; 1.041 / 0.960; 0.986; 0.993 | 0.9227; 1.0407 / 0.9599; 0.9860; 0.9928 | `well_eur` table per-well rows, own percentiles | match |
| 14 | 20-year forecast of individual wells (152993, 162562, 164885) | stored 13,639.6 / 13,022.4 / 64,933.7 m³ | own numeric integral 13,639.6 / 13,022.4 / 64,933.4 | `well_fit.csv` parameters, own Arps code | match |
| 15 | Hindcast set shut in / no holdout oil | 187 / 25 | 187 / 25 | raw `production` rows 2025-09…2026-08 (not `well_month_fit`) | match |
| 16 | Headline: wells / pads; model E median ln(F/A); aggregate; q10 / q90; median abs | 633 / 237; −0.046; −4.3%; −0.500 / +0.405; 0.211 | 633 / 237 (own pad clustering); −0.0458; −4.34%; −0.500 / +0.405; 0.211 | `reports/hindcast/well_hindcast.csv`; own union-find on `well_summary` coordinates | match |
| 17 | Model V median and aggregate; V without shut-in (497) | +0.051, +8.8%; −0.001 | +0.0515, +8.80%; −0.0011 (497) | `well_hindcast.csv` | match |
| 18 | 24–47 months: wells, pads, median | 304, 112, −0.069 | 304, 112, −0.0691 | `well_hindcast.csv` | match |
| 19 | Groups: Loma Campana / Cruz de Lorena / Bandurria Sur (wells, pads, median) | 219, 74, −0.025 / 33, 11, −0.198 / 54, 18, +0.154 | 219, 74, −0.0249 / 33, 11, −0.1978 / 54, 18, +0.1536 | `well_hindcast.csv` | match |
| 20 | Headline wells with oil but zero model forecast | 146887, 157537 | 146887, 157537 | `well_hindcast.csv` | match |
| 21 | EUR revision headline: median R; aggregate; median R_tail | +0.006; −2.4%; +0.013 | +0.0058; −2.43%; +0.0130 | `reports/hindcast/eur_revision_wells.csv` | match |
| 22 | Tertile cut points | 0.495, 0.627 | 0.495, 0.627 | `eur_revision_wells.csv` | match |
| 23 | Yardsticks | 0.080 / 0.040 / 0.041 | 0.0804 / 0.0399 / 0.0409 | `eur_revision_yardsticks.csv` vs item 13 | match |
| 24 | 18–23 stratum: wells, median R | 102, +0.089 | 102, +0.0887 | `eur_revision_wells.csv` | match |
| 25 | Control total: holdout + tail = EUR_full − EUR_trunc within 0.01 m³ | passes | max \|residual\| 1.2e-10 m³; d_hold + d_tail = EUR_full / EUR_trunc − 1 to 9e-6 | `eur_revision_wells.csv` (but see F8) | match |
| 26 | 19 zero-oil headline wells revised by exactly 0 | 19 | 18 exactly 0, one −1.1e-16 | `eur_revision_wells.csv` | match in substance (F10) |

## 4. Not reviewed

- **Stage 1–2 code** (`src/ingest.py`, `src/load.py`, `sql/01`–`sql/08`) beyond the cast macros in `sql/00_macros.sql` and the fracture collapse in `sql/05`–`sql/06`. Manifest integrity and control totals of the load were not re-checked.
- **Evidence-only scripts** (`src/profile_data.py`, `src/fit_evidence.py`, `src/eur_evidence.py`, `src/lateral_quality.py`, `sql/11`, `sql/12` beyond the episode definition): they produced the gate 2 evidence behind decisions already approved; I did not re-derive their numbers (e.g. 5.07% residual tails, 0.77 elasticity, the 5.16 half-width criterion).
- **Figures** in `reports/figures/`: not inspected visually; I checked only that the plotting code labels P10 / P90, units and attribution.
- **Statistical behaviour of the fits** (convergence quality, start dependence, profile intervals): covered by the gate 2 evidence and `checks/independent_check.py`, not repeated.
- **Fixed-`b` propagation and type-curve numbers** (`eur_fixed_b.csv`, `type_curve_volumes.csv`): code traced (section 1), numbers not reproduced.
- **GOR 356 / 900 universes:** the macro equivalence check in `src/type_curves.py:620-632` was read, not re-run.
- **Decision 1's "36 producing months to enter the hindcast"** is explicitly replaced by 5.9 rule 2; not treated as a finding.

## Addendum (2026-12-01): correction to F1

The review states that F1 "changes no published number". **That is wrong for one column.**
- `reports/profile/universe_funnel.csv` step 0 counts every production `idpozo`, including the three non-Vaca Muerta wells named in F1 (136630, 160770, 162702).
- With the fix, their usable history ends before their first re-frac job instead of their last one, so step 0 `rows_out_usable` changes; it is now 395,056.
- No other funnel step changes, because the three wells leave at step 1, and no stage 4–6 output changes.
- The author accepted the change as the code now matching 5.1 (see the implementation note under 5.1 rule 4 in `docs/decisions.md`).
- One more output changed while the findings were addressed: `reconcile_residual_m3` in `reports/hindcast/eur_revision_wells.csv` is now written rounded to 1e-6 m³. It was not reproducible between identical runs, because its last bits come from DuckDB parallel float sums.
