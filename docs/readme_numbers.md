# README numbers: where each one comes from

Every number or factual claim in [`README.md`](../README.md), its value, the saved file it comes from (with the filter or column), and the sentence of [`reports/findings.md`](../reports/findings.md) it matches. Snapshot 2026-10-31. Derived values show their arithmetic. File paths are relative to the repository root.

Common filters:
- **EUR-base:** `reports/eur/eur_percentiles.csv`, `sensitivity = base`, `population = base`.
- **HC-head:** `reports/hindcast/hindcast_summary.csv`, `set = base`, `population = accepted_truncated`, `shut_in_scope = all wells`, `breakdown = overall`, `cell = all`.
- **REV-head:** `reports/hindcast/eur_revision_summary.csv`, `set = base`, `population = accepted_truncated`, `shut_in_scope = all wells`, `breakdown = overall`, `metric = revision`.

## Title and question

| README claim | Value | Source | Findings sentence |
|---|---|---|---|
| Wells analysed (fit universe) | 1,471 | `reports/profile/universe_funnel.csv`, step 6, `wells_out` | Stage 3, funnel table, step 6: "**1,471**" |
| Snapshot date | 2026-10-31 | `data/manifest.csv`, `downloaded_at` | Header: "Snapshot: 2026-10-31" |

## The answer, in short

| README claim | Value | Source | Findings sentence |
|---|---|---|---|
| EUR per 1,000 m, all areas, P10 / P50 / P90 | 98,658 / 57,195 / 30,432 m³ | EUR-base, `group = All areas`, `metric = eur_per_1000m_m3`, columns `P10`, `P50`, `P90` (98,657.8 / 57,194.7 / 30,431.7) | Stage 5: "All areas: P10 98,658 [93,222–102,167], P50 57,195 [55,467–58,639], P90 30,432 …" |
| P50 interval | 55,467–58,639 | same row, `P50_lo`, `P50_hi` (55,466.5 / 58,638.9) | same sentence |
| Wells in the per-1,000 m statistic; median lateral | 1,094; 2,509 m | same row, `wells`, `median_lateral_m` | same sentence: "(1,094 wells, median lateral 2,509 m)" |
| P50 per well | 134,677 m³ | EUR-base, `All areas`, `metric = eur_m3`, `P50` | Stage 5: "EUR per well … all areas P50 134,677 m³" |
| P50 per well in barrels | about 847,000 bbl | derived: 134,677 m³ × 6.2898 bbl/m³ = 847,091 bbl, rounded to the thousand (1 m³ = 6.28981 US oil barrels) | not in findings (unit conversion only) |
| Median share of EUR still forecast | 0.49 | `reports/eur/gate2_eur_behaviour.csv` (median observed share 0.51); 1 − 0.51 = 0.49 | Stage 5 Uncertainty: "a median of 0.49 of EUR over the base population (1 − 0.51)" |
| Forecast share, 12–23 usable months | 0.64 | same file, median observed share 0.36 for 12–23 months; 1 − 0.36 = 0.64 | Stage 5: "the median observed share is 0.36 for 12–23 usable months" |
| Elasticity of EUR with lateral | 0.77 (0.65–0.88) | `reports/eur/gate2_lateral_linearity.csv`, pooled row, `elasticity`, `lo95`, `hi95` | Stage 5 header: "measured within-area elasticity is 0.77 (0.65–0.88)" |
| Doubling the lateral adds about 70% | +70% | derived: 2^0.77 = 1.705, i.e. +70.5% | not in findings (arithmetic on the elasticity) |
| P50 per 1,000 m, lowest and highest group | 42,280 (Coirón Amargo Sur Oeste); 63,408 (Bajada del Palo Oeste) | EUR-base, `metric = eur_per_1000m_m3`, `P50` (42,279.9; 63,408.5) | Stage 5: "P50 by group: from 42,280 (Coirón Amargo Sur Oeste) to 63,408 (Bajada del Palo Oeste …)" |
| Loma Campana P50 per 1,000 m and interval | 62,168 [58,979–65,074] | EUR-base, `group = loma campana`, `metric = eur_per_1000m_m3`, `P50`, `P50_lo`, `P50_hi` | Stage 5: "Loma Campana: … P50 62,168 [58,979–65,074]" |
| Median lateral by group, range | 2,107 to 3,000 m | `reports/eur/eur_groups.csv`, `median_lateral_m_base` (Loma Campana 2,107; Lindero Atravesado 3,000) | Stage 5: "the median lateral runs from 2,107 m (Loma Campana) to 3,000 m (Lindero Atravesado)" |
| Share of wells started 2021 or later, range | 45% to 94% | `reports/eur/eur_groups.csv`, `share_2021_plus` (Loma Campana 0.451; Mata Mora Norte 0.943) | Stage 5: "first production from 2021 onward is 45% of base wells in Loma Campana and 94% in Mata Mora Norte" |
| Hidden months | 2025-09 to 2026-08 | decision 5.9; `reports/hindcast/hindcast_funnel.csv` | Stage 6 header: "forecasts 2025-09 … 2026-08" |
| Hindcast set | 811 wells | `reports/hindcast/hindcast_funnel.csv`, base set; `reports/profile/universe_funnel.csv` step 7 | Stage 6 Funnel: "Base hindcast set: 811 wells" |
| Headline wells; pads | 633; 237 | HC-head, `method = model`, `comparison = E`, `wells`, `pads` | Stage 6 Funnel: "633 wells on 237 pads" |
| Model E median log ratio and interval | −0.046 [−0.077, −0.008] | HC-head, model, E, `median_log_ratio` (−0.04575), `median_log_ratio_lo` (−0.07664), `_hi` (−0.00842) | Stage 6 table, Model E |
| "about 4–5% under-forecast" | 4.5% | derived: exp(−0.0458) = 0.955, i.e. 4.5% below actual | Stage 6 Inferences: "about 4–5% for the median well" |
| Aggregate bias, model E | −4.3% | HC-head, model, E, `aggregate_bias` (−0.0434) | Stage 6 table, Model E: "−4.3% [−7.4%, −1.2%]" |
| Under-forecast concentrated in 2–4 years of history | 24–47 months: −0.069 [−0.103, −0.025]; 48–95: −0.010 | `hindcast_summary.csv`, base, accepted_truncated, all wells, `breakdown = history bin (truncated usable months)`, model, E | Stage 6: "24–47 months (304 wells, 112 pads): −0.069 …"; Inferences: "The bias sits in 24–47 months of history" |
| Per-well scatter, factor about 1.23 | 0.211 | HC-head, model, E, `median_abs_log_ratio` (0.2110); derived exp(0.211) = 1.235 | Stage 6 table: "Median \|ln(F/A)\| 0.211" |
| Benchmark scatter on common wells | 0.210 on 612 wells | `hindcast_summary.csv`, base, accepted_truncated, all wells, `breakdown = model-benchmark common set: overall`, benchmark, E, `median_abs_log_ratio` (0.2097), `wells` 612 | Stage 6: "median absolute log ratio: 0.211 vs 0.210" |
| Benchmark bias | +0.108 | HC-head, benchmark, E, `median_log_ratio` (0.1078) | Stage 6 table, Flat benchmark E |
| "removes the benchmark's bias, not its scatter" | — | the two rows above | Stage 6 Inferences: "The model removes most of the bias … but not the per-well scatter" |
| Model V median; aggregate | +0.051; +8.8% | HC-head, model, V, `median_log_ratio` (0.0515), `aggregate_bias` | Stage 6 table, Model V |
| Model V without shut-in wells | −0.001 | `hindcast_summary.csv`, base, accepted_truncated, `shut_in_scope = without shut-in wells`, overall, model, V (−0.00106), 497 wells | Stage 6: "model V −0.001 [−0.031, +0.046]" |
| Downtime explains the gap | — | the two rows above | Stage 6 Inferences: "Downtime, not decline, drives the calendar-time over-forecast" |
| EUR revision, median | +0.006 [0.000, +0.016] | REV-head, `median` (0.00584), `median_lo` (0), `median_hi` (0.0162) | Stage 6 EUR revision: "R: median +0.006 [0.000, +0.016]" |
| "+0.6%" | 0.59% | derived: exp(0.00584) − 1 = 0.0059 | Inferences: "The median revision is +0.6%" |
| Smaller than horizon and `Dmin` effects | yardsticks 0.080 / 0.040 / 0.041 | REV-head, `abs_median_vs_yardstick_*` = smaller; `reports/hindcast/eur_revision_yardsticks.csv` | "\|median\| is smaller than all three yardsticks" |
| Larger moves in 2–4 year wells | R_tail +0.049 | `eur_revision_summary.csv`, base, accepted_truncated, all wells, history bin 24-47, `metric = tail_revision` | "24–47 months … R_tail +0.049 …" |
| "about +9%" with fitted instead of fixed `b` | R +0.089 | `eur_revision_summary.csv`, `set = min18`, history bin 18-23, `metric = revision`; derived exp(0.089) − 1 = 0.093 | "The 18–23 stratum … R +0.089 [0.000, +0.215]" |
| Half of the 30-year forecast falls on the terminal decline (median well) | about half | `reports/fit/gate2_dmin_sensitivity.csv` | Stage 4 Uncertainty: "For the median well about half of the 30-year forecast falls on the terminal decline" |
| No 2024–2025 wells in the hindcast set | 0 | `reports/profile/universe_by_start_year.csv` | Stage 3: "The hindcast set contains no well that started in 2024 or 2025" |
| Youngest wells (12–23 months) not in the hindcast set | — | decision 5.9 (24-month minimum) | Stage 6 Uncertainty: "Wells with 12–23 usable months … are not in the base hindcast set" |

## Figures

| README claim | Source | Findings sentence |
|---|---|---|
| EUR per 1,000 m by group | `reports/figures/stage5_eur_by_group.png` (from `eur_percentiles.csv`, `well_eur.csv`) | Stage 5, Observations |
| Per 1,000 m vs per well, order changes | `reports/figures/stage7_eur_per_well_vs_per_1000m.png`, drawn by `src/report_figures.py` from EUR-base rows. Example: Bandurria Sur is 4th of 9 per 1,000 m (61,099) and 2nd per well (168,941); Lindero Atravesado 8th per 1,000 m (44,022) and 5th per well (131,794) | Stage 5: "Groups differ in composition"; Inferences: "EUR per 1,000 m favours short laterals" |
| Hindcast cumulative, 633 wells | `reports/figures/stage6_cumulative.png` | Stage 6, Observations |
| Hindcast error by history | `reports/figures/stage6_error_by_history.png` | Stage 6, "By usable months before the holdout" |

## Method

| README claim | Value | Source | Findings sentence |
|---|---|---|---|
| Funnel | 5,164 → 1,471 | `reports/profile/universe_funnel.csv`, steps 0 and 6 | Stage 3 funnel table |
| `Dmin` | 8% per year | `config/analysis_params.csv`, 5.12 | Stage 4: "`Dmin` 8% per year nominal" |
| Fixed `b` | 1.06 for 12–23 usable months | `config/analysis_params.csv`, 5.11b | Stage 4: "`b` fixed at 1.06 for wells with 12–23 usable months" |
| Horizon, economic limit | 30 effective years, 1 m³/d | `config/analysis_params.csv`, 5.13 | Stage 4: "horizon of 30 effective years … economic limit 1 m³ per effective day" |
| Lateral minimum | 500 m | `config/analysis_params.csv`, 5.1 | Stage 3 funnel step 4 |
| Rejected fits | 376 of 1,471 (25.6%) | `reports/fit/fit_funnel.csv` | Stage 4: "1,095 are accepted and 376 rejected (25.6%)" |

## Limitations

| README claim | Value | Source | Findings sentence |
|---|---|---|---|
| Sub-linearity concentrated in 2021+ wells | first-year elasticity 0.61 (0.43–0.74) for 2021+ | `reports/eur/gate2_lateral_modelfree.csv` | Stage 5 Inferences: "concentrated in 2021+ wells" |
| 20-year horizon lowers P50 by 7.7% | ratio 0.923 | `reports/eur/eur_sensitivity.csv`, `sensitivity = horizon 20 y`, base, All areas, P50, `ratio_own`; 1 − 0.923 = 0.077 | Stage 5 Inferences: "−7.7% at P50 for 20 instead of 30 years (1 − 0.923)" |
| `Dmin` 5% / 10% about ±4% | 1.041 / 0.960 | same file, `Dmin 0.05` and `Dmin 0.1`, All areas, P50, `ratio_own` | Stage 5: "`Dmin`: 0.05 gives 1.041 and 0.10 gives 0.960" |
| Coherent `b` shift moves some area P50s by up to about ±20% | Bandurria Sur 0.916–1.193; Mata Mora Norte 0.980–1.220; Other 0.907–1.212 | `reports/eur/eur_fixed_b.csv` | Stage 5 Inferences: "Bandurria Sur, Mata Mora Norte and "Other" move up to about ±20%" |
| Rejection by area, range | 2.6% to 62.8% (areas with ≥ 20 wells) | `reports/fit/fit_rejection_by_area.csv` | Stage 4: "Aguada del Chañar 62.8% … Coirón Amargo Sur Oeste 2.6%" |
| Higher rejection in 2021–2024 wells | 28–36% vs 10–17% for 2016–2020 | `reports/fit/fit_rejection_by_start_year.csv` | Stage 4 "By start year" |
| With rejected wells, P50 per 1,000 m 4.0% lower | 54,888 / 57,195 = 0.960 | `eur_percentiles.csv`, `population = all_fitted`, base, All areas, per 1,000 m, `P50` | Stage 5: "All fitted: all-areas P50 54,888 per 1,000 m, 4.0% below the base" |
| Area cells on 7–18 pads | Sierras Blancas 7; Bandurria Sur 18 | `hindcast_summary.csv`, HC-head filters but `breakdown = group (5.16)`, model, E, `pads` | Stage 6 Uncertainty: "with 11–18 pads … Sierras Blancas has 7 pads" |

## How the work was verified

Letters refer to the three bullets of the README section.

| README claim | Value | Source |
|---|---|---|
| (a) Unit tests | 87 | `.venv\Scripts\python -m unittest discover -s tests` output, "Ran 87 tests … OK" (2026-12-01) |
| (a) SQL rule tests on synthetic databases built through the real `sql/` files | — | `tests/sql_harness.py`, `tests/test_sql_rules.py` |
| (a) Control totals fail loudly | — | checks in `src/load.py`, `src/fit.py`, `src/type_curves.py`, `src/run_hindcast.py` (listed per stage in `docs/status.md`) |
| (a) Full rebuild byte-identical except the two figure footers edited in stage 7 | 148 of 150 baseline files identical; the 2 others differ only in the footer | `docs/plans/stage-7-plan.md`, implementation record; `docs/status.md`, stage 7 |
| (b) Recomputation from raw data on 17 seeded wells, from the decisions only, without reading `src/` | 17 | `checks/independent_check_results.csv`, rows; docstring of `checks/independent_check.py` |
| (b) Usable histories and fit points match exactly | `end_mine` = `end_saved`, `n_fit_mine` = `n_fit_saved` for all 17; `trunc_n_mine` = `trunc_n_saved` for all 13 hindcast wells | same file |
| (b) EUR and hindcast volumes within 5e-5 relative | max relative difference: EUR from stored parameters 4.0e-6 (`eur_storedparams_mine` / `eur_saved`), EUR from the separate refit 4.5e-5 (`eur_refit_mine` / `eur_saved`), hindcast E 3.8e-5 (`hold_E_mine` / `hold_E_saved`, 11 wells with a non-zero forecast), V 3.8e-5 (12 wells); the two zero forecasts are zero in both. Also, not quoted in the README: time axis and observed volumes within 3.2e-6 (`t_end`, `obs`) | same file |
| (b) Code review against every decision: ten findings, all addressed, none changing a fit, EUR or hindcast result | F1–F10 | `docs/reviews/code-review.md`, sections 1–2; `docs/status.md`, "Independent code review addressed" |
| (b) One funnel cell for wells outside Vaca Muerta changed and is documented | step 0 `rows_out_usable` 395,056 | `docs/reviews/code-review.md`, addendum; `reports/profile/universe_funnel.csv` |
| (c) Not verified separately | ingest and load beyond casts and fracture de-duplication; evidence-only scripts; figures' drawing; fixed-`b` and type-curve numbers; GOR sensitivity universes | `docs/reviews/code-review.md`, section 4 |
