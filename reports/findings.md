# Findings

Each section: Observations / Inferences / Hypotheses / Uncertainty / Needs additional data. Every number comes from a saved output, named in brackets, or is derived from one with the arithmetic shown.

- **Snapshot:** 2026-10-31 (`data/manifest.csv`). Production file last modified 2026-10-22; Adjunto IV 2026-10-31.
- **Saved outputs** are in `reports/profile/`, `reports/fit/`, `reports/eur/` and `reports/hindcast/` (CSV) and `reports/figures/` (PNG).
- **Percentile convention:** P10 = high case (90th percentile), P90 = low case (10th percentile).
- **Normalization:** figures per 1,000 m of lateral assume that oil scales linearly with lateral length.
- **Attribution:** source data from the Secretaría de Energía, datos.energia.gob.ar, CC-BY 4.0.

## Headline

The same numbers and caveats as the README summary; each points to the section that supports it.
- **EUR per 1,000 m, all areas** (1,094 accepted wells): P10 98,658, P50 57,195 [55,467–58,639], P90 30,432 m³; per well P50 134,677 m³. A production-data forecast, not a reserves estimate; EUR scales with lateral at an elasticity of 0.77 (0.65–0.88), so per-1,000 m figures favour short laterals. *Stage 5, Observations.*
- **By area:** P50 per 1,000 m from 42,280 (Coirón Amargo Sur Oeste) to 63,408 (Bajada del Palo Oeste); Loma Campana 62,168. Areas differ in lateral mix, start years, history length and rejected share, so this is not a ranking. *Stage 5, Observations (groups).*
- **12-month hindcast** (633 wells accepted on the truncated fit, 237 pads): model E median ln(F/A) −0.046 [−0.077, −0.008], aggregate −4.3%, concentrated in 24–47 months of history; per-well median |ln(F/A)| 0.211, the same as the flat benchmark (0.210 on 612 common wells), which over-forecasts (+0.108). Under full uptime (V) the model over-forecasts (+0.051), and without shut-in wells V is −0.001. *Stage 6, Observations.*
- **EUR revision with 12 more months:** median R +0.006 [0.000, +0.016], smaller than the horizon and `Dmin` yardsticks; larger in 24–47 month wells and in the 18–23 stratum (+0.089). Stability, not accuracy. *Stage 6, EUR revision.*
- **Not tested:** the terminal decline and the 30-year horizon, any year but 2025-09 … 2026-08, and wells that started in 2024–2025. *Stage 6, Uncertainty.*

---

## Stage 3: data profile and well universe

### Observations

**The well universe** [`universe_funnel.csv`]. Each well is counted once, at its first failing step.

| Step | Wells in | Excluded | Wells out | Main reasons for exclusion |
|---|---|---|---|---|
| 0. All production `idpozo` | 5,164 | — | 5,164 | 431,322 rows, equal to the stage 2 totals |
| 1. Vaca Muerta | 5,164 | 1,711 | 3,453 | other formations |
| 2. SHALE | 3,453 | 5 | 3,448 | 3 TIGHT, 2 with `sub_tipo_recurso` NULL on all rows |
| 3. First producing month from 2013 | 3,448 | 332 | 3,116 | 259 never produced oil with tef > 0; 73 started before 2013 |
| 4. Lateral ≥ 500 m | 3,116 | 662 | 2,454 | 433 lateral 0; 218 no Adjunto IV record; 11 below 500 m |
| 5. Oil window, GOR6 ≤ 588 m³/m³ | 2,454 | 690 | 1,764 | 447 gas window; 243 **GOR undetermined** (fewer than 6 producing months), not gas wells |
| 6. At least 12 usable months → **fit universe** | 1,764 | 293 | **1,471** | 177 below 12 usable and 12 producing months; 116 with 12+ producing but fewer than 12 usable |
| 7. Hindcast eligibility → **hindcast set** | 1,471 | 660 | **811** | 633 below 24 usable months before the holdout; 23 long shut-in; 4 re-frac |

**Overlaps.** All failing criteria per well are in [`universe_exclusion_overlap.csv`]. For example, 180 Vaca Muerta wells fail *only* the oil window, and 188 fail only the lateral rule.

**Laterals** [`ev_lateral_by_suffix.csv`, `ev_lateral_group_profile.csv`, `lateral_quantiles_by_suffix.csv`]. Among the 3,116 candidate wells:
- **Lateral 0** (433 wells) are mostly directional: 335 have a `(d)` suffix. Their median start year is 2014, and their median 12-month peak is 25 m³/d.
- **No fracture record** (218 wells) are mostly recent: median start year 2025, median 9 producing months; 161 of them are `(h)` wells.
- **`(h)` laterals** have a median of 2,591 m and a maximum of 5,114 m.

**Oil vs gas window** [`gor_quantiles.csv`, `gor_density_modes_valleys.csv`, `gor6_by_area.csv`, `stage3_gor_hist.png`, `stage3_gor_by_area.png`].
- The 6-month GOR is bimodal: an oil mode at 123 m³/m³, a gas mode at 7,184, and a density valley at 3,004.
- **Base:** the 2,827 candidate wells with a computable 6-month GOR, in 66 areas. This is before the lateral and oil-window filters, so gas wells are included.
  - Of the 26 of those areas that have at least 20 such wells, 14 have all their wells at or below 356 m³/m³.
  - Loma Campana straddles the 588 threshold: 78% of its wells are at or below it.
  - These 26 areas are **not** the type-curve areas (see *Areas* below).

**Months that a fit can use** [`fit_month_status.csv`; fit universe, rows from the first producing month on]:

| Month status | Share of rows |
|---|---|
| Fit-usable | 80.1% |
| Not producing | 6.2% |
| tef below half the month | 6.0% |
| Before the peak (ramp-up) | 4.2% |
| Outside usable history | 3.5% |
| tef above the days in the month | 6 rows |

**Ramp-up** [`peak_month_distribution.csv`]: the oil rate peaks in producing month 1 for only 4% of wells. The mode is month 3 (29%).

**Shut-ins and restarts** [`shutin_restart_ratios.csv`; restart rate / rate before, median of 3 producing months each]:
- 1–2 month gaps (control): median 0.99.
- 12–23 month gaps: median 1.01, the same as the control.
- 24+ month gaps: median 1.09, but 34% of restarts are above 1.5× and 24% below 0.5×. Over months 7–12 after restart the median is 0.65.

**Where usable history ends** [`usable_history_end_reasons.csv`]: at T for 1,444 fit-universe wells, at a long shut-in for 23, and at a re-frac for 4.

**Areas** [`universe_by_area.csv`; minimum 20 wells, provisional; the type-curve groups of stage 5 use 5.16 instead]. **Base:** the 1,471 fit-universe wells, in 38 areas.
- 15 areas have their own type curve: 1,334 wells.
- 23 areas are pooled as "Other": 137 wells. Check: 1,334 + 137 = 1,471.
- The four largest areas are Loma Campana (388 wells; 291 in the hindcast set), La Amarga Chica (261), Bandurria Sur (159) and Bajada del Palo Oeste (131).

**Start years** [`universe_by_start_year.csv`]:
- Wells that started in 2023–2025 are 227 + 284 + 176 = 687 of the 1,471 fit-universe wells (46.7%).
- The hindcast set contains no well that started in 2024 or 2025, and 72 of the 227 that started in 2023.
- Median usable history: 14 months for 2025 wells, 95.5 months for 2016 wells.

**Hindcast set** [`hindcast_eligibility.csv`]: 187 of the 811 wells have at least one non-producing month in the holdout (2025-09 … 2026-08), and 25 produce nothing in it.

**Data completeness** [`ev_recent_months.csv`, `ev_filing_lag.csv`]:
- The latest months show no drop: Vaca Muerta wells with oil rise steadily to 2,712 in 2026-09.
- The 2026 filing lag is 15 days at the median and 21 days at p99.
- 192 `idpozo` (all formations) have their first oil month in 2026-07, against 18–62 in every other month of the last 36.

**Operators** [`operator_changes.csv`, `operator_split_feasibility.csv`]:
- 252 of the 3,116 candidate wells change `empresa` during their life.
- The only area that passes the secondary-split test does so with legal-name variants of one company (Vista).

**Coordinates** [`ev_coordinates.csv`]: all candidate wells lie in the Neuquén basin range, with x = longitude and y = latitude; none is swapped.

### Inferences

- **The universe is defined by data completeness as much as by geology.** The lateral rule removes old directional wells, which is intended, but also recent horizontal wells not yet in Adjunto IV (161 `(h)` wells with no record, median start year 2025).
- **`prod_pet / tef` is a sound rate on average** (median neighbour ratio ≈ 1 in every `tef` bin, `tef_fraction_rate_ratio.csv`), but noisy when the well produced for less than half the month. Excluding those months loses 6% of rows and removes the noisiest points.
- **The hindcast will measure forecast accuracy on older wells** (started 2023 or earlier, median usable history much longer than the universe's). That accuracy cannot be assumed for the young wells that dominate the type curves.
- **Type-curve P90 (low case) is the fragile end.** In the large oil areas the 95% bootstrap half-width at 20 wells is 27–35% for P90, against at most about 21% for P10 (`p10_p90_stability.csv`).

### Hypotheses

- Restarts after a shut-in of 24 or more months behave like new wells (e.g. 160473, 157552 at about 3× the previous rate). They may be re-completions or re-fracs that Adjunto IV doesn't report. Not testable with this data.
- The 2026-07 jump in first oil months looks like a change in how condensate is reported by gas operators, not a real start of production. An ad hoc check during profiling (not a saved output) suggested that most of these are non-Vaca Muerta gas wells that had reported zero oil for years, with their 2026-07 rows filed on a single day. It would need to be saved before it is cited as an observation.
- Loma Campana's spread across the GOR threshold reflects its position near the oil / volatile-oil boundary of the play. Its type curve might have been the most sensitive to the 588 threshold. **The stage 5 runs do not show it** [`reports/eur/eur_sensitivity.csv`, population base, group Loma Campana]:
  - **GOR 356:** 4 of its 288 base wells leave, none enter. Ratios to the base on the own population: P10 99,086.5 / 98,841.8 = 1.002, P50 62,167.8 / 62,167.8 = 1.000, P90 37,760.9 / 37,815.9 = 0.999.
  - **GOR 900:** no base well enters or leaves, so every ratio is 1.000.
  - The hypothesis about its position near the boundary is untested; only its effect on the type curve is measured, and it is negligible.

### Uncertainty

- **One snapshot:** whether 2026-08 (T) is complete, whether old months get rectified later, and how many rows were not yet filed cannot be verified.
- **588 m³/m³ cuts through a continuous range:** 151 candidate wells switch class if it moves ±25%, against 32 at the density valley [`gor_threshold_sensitivity.csv`].
- **Long shut-in threshold (24 months):** decided on 128 episodes of 12–23 months and 111 of 24+ months among candidate wells [`ev_shutin_length.csv`]; stage 4 repeats the fits at 12 months.
- **Adjunto IV is preliminary.** 32 candidate wells have impossible fracture dates, and laterals are taken as reported.
- **The minimum of 20 wells per area is provisional,** set on a proxy (12-month oil per 1,000 m), not on EUR. For the type curves, stage 5 sets its own minimum of 25 accepted wells (5.16).

### Needs additional data

- **Completion and well-status records** (re-completion, workover, re-frac dates), to tell whether long shut-in restarts and late fracture jobs are new completions.
- **Subsequent snapshots,** to measure late filings and rectifications and confirm T.
- **A complete lateral record** for recent wells (Adjunto IV lags), so young horizontal wells are not lost to normalization.
- **PVT or separator data,** to classify fluid windows on something firmer than producing GOR near the boundary.

---

## Stage 4: decline fits

**Model** (decisions 5.10–5.14): modified hyperbolic Arps on cumulative effective time.
- **Fit:** robust log-rate least squares on fit-usable months, `b` in [0, 2], `Dmin` 8% per year nominal.
- **Short histories:** `b` fixed at 1.06 for wells with 12–23 usable months.
- **Forecasts:** horizon of 30 effective years from the first producing month, economic limit 1 m³ per effective day.
- **Not here:** no EUR or type curve is reported in this stage. The parameters feed stage 5.
- **Sources:** `reports/fit/` unless stated.

### Observations

**Fit outcome** [`fit_funnel.csv`]:
- All 1,471 fit-universe wells converged.
- **1,095 are accepted and 376 rejected** (25.6%) under the thresholds written before any fit. First failing reasons: poor fit 201, unstable forecast 144, systematic misfit 28, non-physical `qi` 3.
- Rejected wells stay in `well_fit` with their reason.

**By history length** [`fit_summary_by_history.csv`]:

| Usable months | Wells | Rejected | Main reasons |
|---|---|---|---|
| 12–23 (`b` fixed) | 387 | 25.3% | poor fit 63; unstable 17; systematic misfit 17 |
| 24–47 | 508 | **33.3%** | poor fit 90; unstable 78 |
| 48–95 | 504 | 18.9% | unstable 48; poor fit 42 |
| 96+ | 72 | 19.4% | poor fit 6; systematic misfit 6 |

**By area** [`fit_rejection_by_area.csv`], areas with at least 20 wells:
- **Highest rejected shares:** Aguada del Chañar 62.8% (43 wells), Bandurria Sur 45.9% (159), El Trapial Este 45.8% (24), La Amarga Chica 41.0% (261), Loma Campana 25.8% (388).
- **Lowest:** Coirón Amargo Sur Oeste 2.6% (39), Bajada del Palo Este 4.5% (22), Mata Mora Norte 5.4% (37), Bajada del Palo Oeste 6.9% (131), Lindero Atravesado 6.9% (58).

**By area and reason** [`fit_rejection_by_area_reason.csv`; areas with at least 20 fit-universe wells]:
- In the four areas with the most rejections, poor fit is the main reason:
  - Aguada del Chañar: 20 of 27 rejections;
  - Bandurria Sur: 39 of 73;
  - El Trapial Este: 8 of 11;
  - La Amarga Chica: 72 of 107.
- In Loma Campana, unstable forecasts lead (51 of 100).

**Accepted vs rejected wells**, same file; medians, accepted / rejected:
- **Selection of areas:** the top three by rejected share are Aguada del Chañar, Bandurria Sur and El Trapial Este. La Amarga Chica (fourth, 41.0%) is included as named in the review.

| Area | Wells (acc. / rej.) | Start year | Usable months | Lateral (m) | Peak rate (m³/d) |
|---|---|---|---|---|---|
| Aguada del Chañar | 16 / 27 | 2024.5 / 2024 | 16 / 24 | 2,950 / 2,620 | 158 / 197 |
| Bandurria Sur | 86 / 73 | 2023 / 2023 | 33 / 30 | 2,603 / 2,728 | 199 / 194 |
| El Trapial Este | 13 / 11 | 2024 / 2023 | 15 / 27 | 3,044 / 2,459 | 199 / 124 |
| La Amarga Chica | 154 / 107 | 2022 / 2023 | 48.5 / 31 | 2,392 / 2,487 | 161 / 179 |

Peak rate is the highest oil rate within the first 12 producing months of usable history (`well_history`), in m³ per effective day.

**By start year** [`fit_rejection_by_start_year.csv`]:
- 2016–2020 starts: 10–17% rejected.
- 2021–2024 starts: 28–36% rejected.
- 2025 starts: 22.2% (`b` fixed for most of them).

**Fitted `b`** (accepted free-`b` fits, [`fit_accepted_b_quantiles.csv`]):

| Usable months | b quartiles (25th / 50th / 75th) |
|---|---|
| 24–47 | 0.91 / 1.36 / 1.76 |
| 48–95 | 0.74 / 1.21 / 1.61 |
| 96+ | 0.81 / 1.49 / 2.00 |

**Flags** [`fit_flags_summary.csv`]:
- 116 fits are flagged "`b` = 0 with no terminal decline", 57 of them accepted.
- 142 fits sit at `b` = 2, 116 of them accepted.
- 10 fits have `di` at a bound, 3 of them accepted.
- **Hindcast set:** 638 of its 811 wells have accepted fits on the full-history fit. Stage 6 uses acceptance on the truncated fit instead (633 wells, 5.24).

**Identifiability** (gate 2 evidence, [`gate2_identifiability.csv`], [`stage4_b_identifiability.png`](figures/stage4_b_identifiability.png)):
- The 95% profile interval of `b` is wider than 1.0 (half its allowed range) for 63% of wells with 12–23 usable months, 41% with 24–47, 21% with 48–95 and 10% with 96+.
- `b` and ln `di` are strongly correlated within wells (median 0.84–0.91).

**Residuals** [`gate2_residual_tails.csv`]: 5.07% of plain log-rate residuals lie beyond 3 robust standard deviations, against 0.27% for a normal distribution.

**12-month long shut-in sensitivity** [`shutin12_sensitivity.csv`, `shutin12_changed_wells.csv`]:
- The fit data of 42 wells change; 1 would leave the fit universe.
- 14 change acceptance; the accepted total goes from 1,095 to 1,096.
- Among the changed wells still fittable: median absolute change in `b` 0.21, median relative change in `di` 26%, in `qi` 6%.

**Figures:** [`stage4_fit_quality.png`](figures/stage4_fit_quality.png) (rejection by reason and fitted `b` by history length); [`stage4_sample_fits_1–5.png`](figures/) (92 sample wells, gate 2 candidates).

### Inferences

- **The accepted set is not a random subset of the universe.** Rejection concentrates in 24–47 month histories, in wells started 2021–2024, and in some areas (Aguada del Chañar, Bandurria Sur, La Amarga Chica). Type curves built on accepted wells only would underweight those wells. Stage 5 must report the rejected share by area and start year, and results with and without them.
- **Most rejections are data, not model choice.**
  - Poor fits (201) barely changed across the candidate definitions at gate 2 (169–194 under every option, `gate2_rejections.csv`), and in the sample figures they are wells with regime breaks or erratic months.
  - Instability, by contrast, was mostly `b` wandering in short histories: fixing `b` cut it from 251 to 47 at gate 2.
- **`b` cannot be read as a reservoir property from short histories.** With the interval of `b` that wide and `b` tied to `di`, only the combination of the two is constrained by 12–47 months of data.
- **The rejected wells of the high-rejection areas are not systematically weaker wells,** on the descriptors measured (data description only, `fit_rejection_by_area_reason.csv`).
  - In Bandurria Sur and La Amarga Chica the rejected and accepted wells have similar laterals and peak rates; the rejected ones in La Amarga Chica have peak rates above the accepted ones.
  - In Aguada del Chañar the rejected wells have *higher* peak rates and longer histories than the accepted ones.
  - Only in El Trapial Este (24 wells) do the rejected wells have lower peaks and shorter laterals.
  - Excluding rejected wells therefore would not simply drop poor producers; it would remove wells whose data a single decline curve cannot follow.
- **The 24- vs 12-month long shut-in threshold barely matters at the aggregate level** (1,095 vs 1,096 accepted). It does matter for the 42 affected wells individually.

### Hypotheses

- The higher rejection in 2021–2024 wells and in some areas may reflect operating practice: choke management, gas-takeaway curtailment and pad shut-ins, which create breaks a single decline cannot follow. It may also reflect true differences in decline behaviour. The data does not separate the two.
- The 20% of free-`b` fits at the cap of 2 suggests long transient (linear) flow, typical of tight shale wells early in life, rather than boundary-dominated decline. If so, later data would bring `b` down. The stage 5 `b` ≤ 1.5 sensitivity shows how much this matters.

### Uncertainty

- **`Dmin` rests on published practice,** not on this data: the observed late-life decline (median 0.085 nominal on 72 wells, very dispersed; `gate2_dmin_late_decline.csv`) cannot discriminate. For the median well about half of the 30-year forecast falls on the terminal decline (`gate2_dmin_sensitivity.csv`).
- **The fixed `b` = 1.06** comes from older, well-identified wells. Applying it to young wells assumes they share that shape; its uncertainty (spread 0.39) is not in the fitted parameters and is propagated in stage 5 (fixed-`b` section).
  - 1.06 is **below the median of every free-`b` bin of accepted fits**: 1.36 for 24–47 usable months, 1.21 for 48–95, 1.49 for 96+ (`fit_accepted_b_quantiles.csv`).
  - The reason: well-identified fits avoid the bounds by construction, excluding the wells whose `b` sits at 2.
  - The stage 5 propagation of `b` must cover this range, not just the spread around 1.06.
- **Thresholds near their limits:** the horizon criterion (14.3% vs 15%) and the economic-limit criterion (9.7% vs 10%, on 72 wells) were both close (`gate2_horizon.csv`, `gate2_econ_limit_observed.csv`); the committed sensitivities cover them.

### Needs additional data

- **Bottomhole pressure or flowing pressure,** to tell transient from boundary-dominated flow and constrain `b` physically rather than statistically.
- **Choke and facility records** (curtailment, takeaway limits), to separate operating breaks from reservoir decline in the rejected wells.
- **Longer histories:** the oldest wells in the universe have about 11 years, so the terminal decline and years 20–30 of every forecast are extrapolation.

---

## Stage 5: EUR and type curves

**Records:** plan [`docs/plans/stage-5-plan.md`](../docs/plans/stage-5-plan.md); gate 2 evidence [`docs/plans/stage-5-gate2-proposals.md`](../docs/plans/stage-5-gate2-proposals.md); decisions 5.15–5.19.

**Saved outputs:** CSVs in `reports/eur/`, figures `reports/figures/stage5_*.png`.

**How to read every number here:**
- EUR is a statistical forecast from production data, **not a reserves estimate**.
- P10 = high case (0.90 quantile), P90 = low case.
- 95% bootstrap intervals in brackets (5,000 draws).
- Per 1,000 m figures assume EUR scales linearly with lateral, but the measured within-area elasticity is **0.77 (0.65–0.88), with 8 of 11 areas below 1** (`gate2_lateral_linearity.csv`).
- **Per 1,000 m figures exclude the one lateral-unverified well (5.19), `idpozo` 164941.** Per-well figures include it unless the population says otherwise.

### Observations

**Populations and groups** [`eur_funnel.csv`, `eur_groups.csv`]:
- **Base (accepted fits):** 1,095 wells. All fitted: 1,471. Base without the `b` = 0 flag: 1,038. Base without the lateral flag: 1,094.
- **Per 1,000 m statistics and type curves** use 1,094 of the 1,095 base wells (funnel step 4: 164941 excluded, kept in per-well results).
- **Groups:** 9 areas reach 25 accepted wells and have their own group (871 base wells). 224 base wells in 29 areas are pooled as "Other". Check: 871 + 224 = 1,095.
- **Groups differ in composition:**
  - first production from 2021 onward is 45% of base wells in Loma Campana and 94% in Mata Mora Norte;
  - wells with 12–23 usable months are 12% in Loma Campana and 53% in "Other";
  - the median lateral runs from 2,107 m (Loma Campana) to 3,000 m (Lindero Atravesado).

**EUR per 1,000 m, base population** [`eur_percentiles.csv`, sensitivity "base", metric `eur_per_1000m_m3`]:
- **All areas: P10 98,658 m³ [93,222–102,167], P50 57,195 [55,467–58,639], P90 30,432 [28,154–32,107]** (1,094 wells, median lateral 2,509 m).
- **Loma Campana:** P10 98,842 [90,686–106,084], P50 62,168 [58,979–65,074], P90 37,816 [33,526–40,819] (288 wells).
- **P50 by group:** from 42,280 (Coirón Amargo Sur Oeste) to 63,408 (Bajada del Palo Oeste, 121 wells without 164941).
- **P90 is the least certain end.** "Other" has the lowest P90, 18,648 [16,398–23,275].
- **EUR per well** (not normalized, same file, metric `eur_m3`): all areas P50 134,677 m³ [130,193–139,382] (1,095 wells); Loma Campana 125,729.

**Other populations** (same file):
- **All fitted:** all-areas P50 54,888 per 1,000 m, 4.0% below the base (54,888 / 57,195 = 0.960). P90 28,345.
- **Without the `b` = 0 flag:** P50 57,626 and P90 31,127.
- **Without the lateral-unverified well** (per well, `base_without_lateral_flag`):
  - all areas: P10 247,460 m³, P50 134,636 and P90 65,768, against 247,908, 134,677 and 65,791 with it (ratios 0.998, 1.000 and 1.000);
  - Bajada del Palo Oeste: P50 169,616 against 170,486 (ratio 0.995).
  - The effect is small whichever explanation of 164941 holds (5.19).

**Most of a young well's EUR is forecast** [`gate2_eur_behaviour.csv`, `stage5_observed_share.png`]:
- the median observed share is 0.36 for 12–23 usable months and 0.70 for 96+;
- over the whole base population it is 0.51.

**Sensitivities, all areas, base population, P50 ratio to base** [`eur_sensitivity.csv`, `stage5_sensitivity.png`]:
- **horizon 20 years: 0.923**, the largest effect (P10 0.915, P90 0.932); by group from 0.910 to 0.950;
- **`Dmin`:** 0.05 gives 1.041 and 0.10 gives 0.960;
- **`b` ≤ 1.5: 0.986** on the own population and 0.985 on the 1,086 wells common to both. P10 is 0.973 own vs 0.980 common, so part of that change is population change (7 wells enter, 8 leave);
- **economic limit:** 2 m³/d gives 0.993 at P50 but **0.954 at P90**; 0.5 m³/d gives 1.000;
- **GOR:** 356 gives 1.001 (36 base wells leave) and 900 gives 0.998 (13 enter). On the common set both are 1.000 by construction, since the same wells keep the same fits.

**Fixed `b` of the 288 base wells with 12–23 usable months in the per-1,000 m statistics** (289 minus 164941) [`eur_fixed_b.csv`, `stage5_fixed_b.png`]:
- **Common `b`, all areas, P50 ratio to base:** 0.958 at 0.8, 1.027 at 1.36 and 1.053 at 1.6.
- **Groups with many short wells move more.** Bandurria Sur ranges from 0.916 to 1.193, Mata Mora Norte from 0.980 to 1.220, and "Other" from 0.907 to 1.212.
- **Independent draws,** all areas: the median-replicate P50 ratio is 1.019. Combined with the well bootstrap, P50 is 58,259 [56,509–59,950].
- **5.14 failures:** at `b` = 0.8, 13 of the 288 would fail 5.14; at 1.36 and 1.6, 2 would. The population was held at the base.

**Type curves** [`type_curves.csv`, `type_curve_volumes.csv`, `stage5_type_curves.png`]:
- The volume of every A-local and A curve equals its EUR percentile (control total).
- **A-local wells per percentile:** 58 in Loma Campana, 7–8 in the smallest groups. Bajada del Palo Oeste's curves use 121 wells, excluding 164941 (named in `type_curve_volumes.csv`).
- **B2 (rate percentiles of the well curves):** the P50 volume is 0.92–1.04 of the P50 EUR, and the P90 volume 0.66–0.94 of the P90 EUR.

**Linearity with lateral, no model** [`gate2_lateral_modelfree.csv`, `stage5_eur_vs_lateral.png`]:
- Oil in the first 12 producing months has a within-area elasticity of **0.88 (0.79–0.96)** on the 913 base wells of the 11 gate 2 areas.
- **By first-production band** (pooled within area): 0.97 (0.44–1.53) for 2013–2016, 1.02 (0.85–1.21) for 2017–2020, and **0.61 (0.43–0.74) for 2021+**.
- The model EUR shows the same pattern by band: 1.15, 0.92 and 0.70.

**Shape vs EUR, decoupled check** [`gate2_shape_decoupled.csv`]:
- The check is the observed rate at usable month 24 over usable month 12.
- Its Spearman correlation with EUR per 1,000 m is positive in 7 of 11 areas, but its interval excludes 0 only in Loma Campana: 0.22 (0.10–0.34).

**The highest EUR per 1,000 m** belongs to a short-lateral, short-history accepted well [`well_eur.csv`]:
- the well is `idpozo` 164941, in Bajada del Palo Oeste, with a 1,116 m lateral and 12–23 usable months;
- its EUR per 1,000 m is 546,532 m³;
- it is the only well flagged lateral unverified (5.19, `flag_lateral_unverified`), so this value is not in any per-1,000 m statistic.

**Lateral vs production, data-quality check** (report only, nothing filtered) [`quality_lateral_distribution.csv`, `quality_top15_first12_per_1000m.csv`, `quality_top15_qi_per_1000m.csv`, `quality_lateral_indicators.csv`]:
- **Distributions over the 1,471 fit-universe wells:**
  - oil in the first 12 producing months per 1,000 m has a median of 14,096 m³, P99 28,146 and maximum 163,168 (11.6× the median);
  - `qi` per 1,000 m has a median of 67.0 m³/d, P99 152.8 and maximum 844.5.
  - 3 wells lie more than 3 robust standard deviations above the median (on the log scale) on both metrics: 164941, 164127 and 162246.
- **164941 is unique.** Its robust z is 7.1, against 3.1–3.3 for the next two.
  - It also has the highest **absolute** first-year oil of the universe: 182,096 m³, against 125,136 for the runner-up, whose lateral is 3,014 m. So the anomaly is not only a matter of dividing by a short lateral.
  - **Pad:** its wellhead sits within 100 m of 6 other wells. Their median lateral is 2,620 m, including 164942 (3,220 m, 88,991 m³ in its first 12 producing months). Two pad wells (164944, 165698) produce with **no Adjunto IV record**.
  - **Lateral vs stage count:** 1,116 m with 24 stages is 46 m per stage, just below the universe 5th percentile (49 m), with 5.1 t of proppant per metre (P95 is 4.65). Both values come from the same Adjunto IV record, so they cannot corroborate each other.
- **Same sigla, several wellbores:** no fit-universe idpozo reports more than one sigla, in production or in Adjunto IV, and no other idpozo shares 164941's sigla. A sigla check therefore can't show that several wellbores report under one idpozo.
- **The other 14 wells of each top 15** have laterals consistent with their stage counts (spacing inside the 5–95% range, or just below it) and with their pad medians. Their first-year oil per 1,000 m is at most 3.2× the median, so they look like strong wells rather than data errors.
- **Across the universe:**
  - 28 wells (1.9%) have a lateral below 60% of their pad median, counting every pad neighbour with an Adjunto IV record (descriptive). The 5.19 rule counts only valid laterals; it flags one well, because only 164941 also meets the robust-z condition (`well_lateral_flag`);
  - 49 (3.3%) have a pad neighbour producing with no Adjunto IV record;
  - 5 report different laterals on their own fracture jobs;
  - 148 (10%) have a stage spacing outside the universe 5–95% range.

### Inferences

- **Sub-linear scaling with lateral appears in the observed data, concentrated in 2021+ wells.**
  - Pooled within area, the model-free first-year elasticity is 0.88 (0.79–0.96) against 0.77 (0.65–0.88) for EUR, so the forecast adds part of the gap.
  - The robust part is in the observed data. In 2021+ wells first-year oil scales at 0.61 (0.43–0.74), close to 0.70 for EUR. In 2013–2020 wells, the first-year intervals include 1 (`gate2_lateral_modelfree.csv`).
  - **Consequence:** EUR per 1,000 m favours short laterals, and comparing groups with different lateral mixes inherits that.
- **The horizon convention moves EUR more than any other committed assumption:** −7.7% at P50 for 20 instead of 30 years (1 − 0.923). `Dmin` follows at about ±4%. The GOR threshold, the economic limit (except at P90) and the `b` cap move P50 by under 2%.
- **The fixed `b` matters mainly for groups dominated by short histories.** For all areas a coherent shift in `b` moves P50 between −4% and +5%; Bandurria Sur, Mata Mora Norte and "Other" move up to about ±20%. Independent draws understate this, as expected.
- **Rejected wells pull the low end down.** With them included, P90 falls from 30,432 to 28,345 per 1,000 m (ratio 0.931) and P50 by 4.0%.
- **One doubtful well does not move the results.** Removing 164941 changes all-areas per-well percentiles by at most 0.2% and Bajada del Palo Oeste's per-well P50 by 0.5%, so neither explanation of its anomaly matters for the conclusions.

### Hypotheses

- **The lower first-year oil per metre in long 2021+ laterals** may reflect completion intensity not scaling with length, tighter spacing (parent–child interference) or managed early rates. None of these is measured here.
- **The weak positive link between flatter decline and higher EUR in Loma Campana** may reflect its mix of old and new wells. It is not established for other areas.

### Uncertainty

- **The spread of EUR across wells is not pure well-to-well variability.** It mixes true differences between wells with each well's own forecast error, so the P10–P90 range of a group is wider than the true variability, by an amount this stage does not measure. Stage 6 (hindcast) measures the 12-month forecast error, not the error of the 30-year EUR.
- **The forecast share is large:** a median of 0.49 of EUR over the base population (1 − 0.51). Years 20–30 of every forecast are extrapolation beyond the oldest wells.
- **The `b` draws come from fits with estimation noise,** so the independent-draw interval is an upper bound on the dispersion from `b`. The common-`b` scenarios bound a coherent shift only within 0.8–1.6.
- **The lateral of 164941 (and possibly its volumes) is unverified.** Its absolute first-year oil is the highest of the universe and twice that of a 3,220 m neighbour on the same pad, where two wells produce with no Adjunto IV record. Either the lateral is understated, or production of several pad wells is allocated to it; public data cannot tell which.
  - Under 5.19 it is excluded from every per-1,000 m statistic and type curve, kept in per-well results, and shown in a per-well variant without it.
  - The 5.19 thresholds were set from this single case, and there is no evidence that the rule generalizes.
- **Groups below 40 wells have wide P10 and P90 intervals.** Coirón Amargo Sur Oeste P90 is 27,233 [18,832–34,050], and their A-local shapes rest on 7–8 wells.

### Needs additional data

- **Completion design per well** (stages, proppant per metre, spacing), to explain the lateral sub-linearity instead of normalizing it away.
- **Longer histories** for 2021+ wells, to replace the fixed `b` with fitted values.

---

## Stage 6: hindcast

**Records:** plan [`docs/plans/stage-6-plan.md`](../docs/plans/stage-6-plan.md); gate 2 evidence [`docs/plans/stage-6-gate2-proposals.md`](../docs/plans/stage-6-gate2-proposals.md); decisions 5.9 and 5.20–5.24.

**Saved outputs:** `reports/hindcast/` (`hindcast_summary.csv`, `hindcast_funnel.csv`, `well_hindcast.csv`, `hindcast_monthly.csv`, `hindcast_vs_eur_spread.csv`, `gate2_*.csv`) and `reports/figures/stage6_*.png`.

**How to read every number here:**
- **The test:** the frozen model is refitted on history up to 2025-08 and forecasts 2025-09 … 2026-08. Nothing was tuned on these errors.
- **Error** = forecast − actual over the 12 months. The log ratio ln(F/A) is positive for an over-forecast; a log ratio of −0.046 means the forecast is exp(−0.046) = 0.955 of actual.
- **Comparisons:**
  - **E** (primary) integrates the model over the holdout's **actual** effective days. It uses holdout information to isolate decline error from downtime;
  - **V** assumes full uptime, as every stage 5 forecast does.
- **Intervals** in brackets are 95% **pad** bootstrap intervals (5,000 draws; 100 m pads).
- **Error quantiles are q10 / q90;** P10 / P90 refer to EUR only.
- **Headline population** (5.24): wells **accepted on the truncated fit**.

### Observations

**Funnel** [`hindcast_funnel.csv`]:
- **Base hindcast set:** 811 wells, all with a converged truncated fit.
- **Accepted on the truncated fit: 633**, the headline. The 178 rejected are unstable forecast 105, poor fit 63, systematic misfit 9 and non-physical `qi` 1. Without the `b` = 0 flag: 578.
- **Shut in during the holdout:** 187 of 811.
- **No holdout oil:** 25 wells, listed in the funnel. They are kept out of the log metrics (5.21).
- **The headline:** 633 wells on 237 pads. 497 of them were not shut in, so 633 − 497 = 136 were (`hindcast_summary.csv`).

**Headline accuracy, all areas** [`hindcast_summary.csv`, set base, population `accepted_truncated`, breakdown overall]:

| Forecast | Median ln(F/A) | Aggregate bias ΣF/ΣA − 1 | q10 / q90 of ln(F/A) | Median \|ln(F/A)\| |
|---|---|---|---|---|
| **Model, E** | **−0.046 [−0.077, −0.008]** | **−4.3% [−7.4%, −1.2%]** | −0.500 / +0.405 | 0.211 |
| Model, V | +0.051 [+0.018, +0.085] | +8.8% [+4.6%, +13.4%] | −0.406 / +0.661 | 0.235 |
| Flat benchmark, E | +0.108 [+0.082, +0.141] | +14.8% [+11.1%, +18.6%] | −0.327 / +0.558 | 0.210 |
| Flat benchmark, V | +0.219 [+0.182, +0.254] | +31.5% [+26.8%, +36.7%] | −0.188 / +0.854 | 0.271 |

Same file, same population:
- **The relative error, median vs mean** (model, E): median −4.6%, mean +11.6%. Under V the mean relative error is +530% against a median of +5.2%, pulled up by wells with very low actual oil, which is why the median log ratio is the summary (5.22).
- **Without the 136 shut-in wells** (497 wells): model E −0.051 [−0.086, −0.014]; **model V −0.001 [−0.031, +0.046]**, with an aggregate bias of +2.9%.
- **All hindcast wells** (811, rejected included): model E −0.062 [−0.094, −0.029], aggregate −7.5%.
- **Accepted without the `b` = 0 flag** (578): model E **−0.031 [−0.064, +0.011]**, aggregate −2.5%.

**By usable months before the holdout** (model, E, headline) [`hindcast_summary.csv`; `stage6_error_by_history.png`]:
- **24–47 months** (304 wells, 112 pads): −0.069 [−0.103, −0.025];
- **48–95** (299, 131): −0.010 [−0.065, +0.048];
- **96+** (30, 20): −0.038 [−0.247, +0.365], with q10 / q90 of −0.885 / +1.046;
- **18–23**, from the 18-month sensitivity, with `b` fixed at 1.06 (102 wells, 40 pads): −0.084 [−0.129, −0.007].

**By area group** (5.16; model, E, headline) [`stage6_error_by_group.png`]:
- **Loma Campana** (219 wells, 74 pads): −0.025 [−0.093, +0.058];
- **La Amarga Chica** (104, 38): −0.085 [−0.166, +0.073];
- **Bajada del Palo Oeste** (59, 16): −0.009 [−0.095, +0.058];
- **Bandurria Sur** (54, 18): **+0.154** [−0.058, +0.289];
- **Cruz de Lorena** (33, 11): **−0.198 [−0.332, −0.087]**;
- **Lindero Atravesado** (33, 16): +0.052 [−0.058, +0.095];
- **Sierras Blancas** (24, 7): −0.119 [−0.342, +0.020];
- **"Other"** (79, 47): −0.053 [−0.088, −0.005];
- **not interpreted** (fewer than 20 wells, 5.23): Coirón Amargo Sur Oeste (17) and Mata Mora Norte (11).

**By start year** (model, E, headline):
- **bands:** 2013–2016 (77 wells) −0.062 [−0.188, +0.163]; 2017–2020 (252) −0.043 [−0.088, +0.020]; 2021+ (304) −0.047 [−0.093, −0.005];
- 2013 has no headline well and 2014 has 4, so neither is interpreted;
- **no hindcast well started in 2024–2025.**

**Model vs flat benchmark on the same wells** [`hindcast_summary.csv`, breakdowns "model-benchmark common set"; `hindcast_funnel.csv`, steps 6–7]:
- **Why a common set:** in the full-population rows above, the model has a defined log ratio for 612 headline wells and the benchmark for 614. The model forecast is zero for 2 headline wells with holdout oil (`idpozo` 146887 and 157537, whose fits reach the economic limit before the holdout). The comparison below therefore uses the **612 headline wells (232 pads) where all four log ratios are defined.**
- **All wells:**
  - median ln(F/A): model E −0.046 [−0.077, −0.009] vs benchmark E +0.108 [+0.087, +0.141];
  - **median absolute log ratio: 0.211 vs 0.210,** with q10 / q90 of −0.500 / +0.405 vs −0.326 / +0.559.
- **By history bin** (E, median ln(F/A) and median absolute log ratio, model vs benchmark):
  - **24–47** (295 wells): −0.069 vs +0.154, absolute 0.188 vs 0.219;
  - **48–95** (289): −0.010 vs +0.071, absolute 0.221 vs 0.207;
  - **96+** (28): −0.038 vs +0.024, absolute 0.388 vs 0.159.
- **The benchmark over-forecasts in every bin,** as a flat rate must for declining wells. The model's median is closer to zero in 24–47 and 48–95 months, while in 96+ the benchmark's is as close and its scatter is smaller.
- **By start band** (full-population rows): the model's median is closer to zero in 2017–2020 and 2021+. In 2013–2016 the two are about equally close (−0.062 vs +0.057).

**Sensitivities** (model, E, headline, all wells):
- **18-month minimum** (735 wells): −0.051 [−0.086, −0.016]. On the 633 wells common with the base it equals the base, −0.046.
- **GOR 356** (620 wells): −0.045 [−0.077, −0.008].
- **GOR 900** (638 wells): −0.047 [−0.078, −0.009].
- On the common sets every variant reproduces the base, because the truncated fits do not depend on the GOR threshold.
- **Reading the "common set: base and …" rows of `hindcast_summary.csv`:** each pair (one row labelled with the variant, one labelled "base") covers the same wells with the same forecasts, so the point estimates repeat by construction. The two rows differ only in pad ids (pads are clustered within each set, 5.22) and in the bootstrap stream, so their intervals differ by resampling noise only, not by any real difference.

**Spread of 12-month errors next to the stage 5 EUR spread** (description only) [`hindcast_vs_eur_spread.csv`]:
- **All areas:** q90 − q10 of ln(F/A) = 0.905 against ln(P10/P90) of EUR per 1,000 m = 1.176.
- **Loma Campana:** 1.069 vs 0.961.
- **La Amarga Chica:** 1.098 vs 1.205.
- **Bandurria Sur:** 1.103 vs 1.064.
- **Lindero Atravesado:** 0.289 vs 0.931.

### Inferences

- **At 12 months, on the effective-time axis, the frozen model slightly under-forecasts accepted wells:** about 4–5% for the median well and 4.3% in aggregate (−0.046 and −4.3%, both intervals excluding 0).
  - The bias sits in 24–47 months of history (and 18–23, where `b` is fixed); wells with 48–95 months show none.
  - **For stage 5 this suggests the early part of EUR forecasts is, if anything, conservative for young wells.** This rests on wells with 18–47 usable months; the youngest stage 5 wells (12–23 months, fixed `b`) are not in the hindcast set (see Uncertainty). Twelve months say nothing about the late decline that dominates a 30-year EUR.
- **Downtime, not decline, drives the calendar-time over-forecast.** V over-forecasts (+0.051; aggregate +8.8%), but without the shut-in wells it is unbiased (−0.001). The full-uptime convention of 5.3 overstates calendar-time delivery by the operational downtime. **EUR is a volume convention on effective time, not a calendar promise** (5.13).
- **The model removes most of the bias of "the last rate continues" (except in the oldest wells, where both are near zero) but not the per-well scatter.**
  - On the 612 common wells its median absolute error equals the flat benchmark's (0.211 vs 0.210). It is smaller in 24–47 months (0.188 vs 0.219) and larger in 96+ (0.388 vs 0.159, on 28 wells).
  - At a 12-month horizon, most per-well error comes from something neither forecast captures (operations, interference, data noise).
- **Including rejected wells moves the errors further toward under-forecast,** but the difference is not established: the median goes from −0.046 to −0.062 and the aggregate from −4.3% to −7.5%, and the intervals overlap ([−0.077, −0.008] vs [−0.094, −0.029]).
  - The comparison is also **partly circular:** rejection (5.14) is defined from fit quality and forecast stability on the same truncated history, so the rejected wells are by construction those whose fits extrapolate least reliably.
- **"`b` = 0" wells push toward under-forecast.** Without them the median is −0.031 and its interval includes 0. This fits their fits declining at `di` forever (5.11).
- **The two spreads are of comparable magnitude but measure different things.**
  - The 12-month error spread across wells is the q90 − q10 of ln(F/A) = 0.905: an error over one year.
  - The stage 5 EUR spread is ln(P10/P90) of EUR per 1,000 m = 1.176: a dispersion of 30-year volumes across wells.
  - **The share of the EUR spread that is forecast error is not measured here.** The comparison only shows that a 12-month forecast error of this size exists alongside the across-well EUR spread, as the stage 5 warning about P10–P90 anticipated.

### Hypotheses

- **The under-forecast at 24–47 months** may come from early fits declining too fast: the `b`–`di` trade-off over short windows, or transient flow lasting longer than the window shows. Operational changes in the holdout could also add oil (artificial lift, choke opening, workovers not in Adjunto IV). None is measured here.
- **Cruz de Lorena's under-forecast** (−0.198; 11 pads) and **Bandurria Sur's over-forecast** (+0.154; its interval includes 0) may reflect pad-level events: shared shut-ins or new neighbouring wells (parent–child) during the holdout. Neither is tested, and no area-level claim about reservoir or operator is made.
- **Nothing was changed because of these errors.** A model with a different early-time treatment would be a new, labelled version, proposed separately.

### Uncertainty

- **Known leaks, stated and not fixed:**
  - the fixed `b` = 1.06, `Dmin`, the bounds, the loss and the rejection thresholds were all set with full-history data that include the holdout. This affects the 18–23 stratum most (fixed `b`) and every stratum mildly;
  - the 5.16 group membership comes from full-history acceptance, which affects only which areas are named;
  - hindcast eligibility excluded re-frac and long shut-in wells using full-period information.
- **Survivorship:**
  - the set excludes wells whose decline was interrupted (long shut-ins, re-fracs) and has no 2024–2025 starts, so its accuracy cannot be assumed for those wells;
  - the 25 wells that stopped before the holdout are kept, but they are out of the log metrics.
- **E uses the holdout's actual effective days,** so it is not a forecast that could have been made at T − 12. V is the operational version.
- **Pads:** with 11–18 pads, the area-group intervals (Cruz de Lorena, Bandurria Sur, Bajada del Palo Oeste) rest on few independent units. Sierras Blancas has 7 pads.
- **Multiple comparisons:**
  - The headline breakdowns (model, E) carry 23 interpreted cells with an interval: 3 history bins, 8 area groups, 9 start years and 3 bands (`hindcast_summary.csv`). At 95%, one or more may exclude zero by chance.
  - **The area and year results are descriptive and not a basis for any area-level claim.** That includes Cruz de Lorena (−0.198) and Bandurria Sur (+0.154).
- **The youngest stage 5 wells are not tested.**
  - Wells with 12–23 usable months, which stage 5 forecast with `b` fixed at 1.06 (5.11b), are not in the base hindcast set (24-month minimum, 5.9).
  - The nearest test is the 18–23 stratum of the 18-month sensitivity (102 accepted wells, −0.084 [−0.129, −0.007]), and its fixed `b` itself comes from full-history fits (a stated leak).
  - The "conservative early forecasts" inference therefore rests on wells with 18–47 usable months, and on 24–47 months in the base set.
- **One holdout year, one snapshot:** the errors describe 2025-09 … 2026-08 only.

### EUR revision when 12 months are added (5.25)

**What this measures:** how much the frozen model's EUR estimate of a well moves when the 12 hidden months are added to its history. This is **stability, not accuracy.**
- The true ultimate recovery is unknown, and a method can be stable and biased.
- Both fits share all data up to T − 12, so revisions are correlated by construction.
- The late decline (`Dmin`, `b` beyond the data) stays an assumption in both.

**Definitions:**
- R = ln(EUR_full / EUR_trunc), where EUR_full is the stage 5 `well_eur` and EUR_trunc uses the 5.15 definition on the truncated fit. Positive means the EUR went up.
- R_tail compares the two fits' forecasts over the same effective-time window after the holdout.

**Reading rule (5.25):** each median is compared with three yardsticks, the |ln| of the stage 5 effects on the all-areas P50:
- a 20-year horizon, 0.080;
- `Dmin` 5%, 0.040;
- `Dmin` 10%, 0.041.

It is also checked against its own pad-bootstrap interval. No stability label is attached.

**Saved outputs:** `reports/hindcast/eur_revision_wells.csv`, `eur_revision_summary.csv`, `eur_revision_vs_eur_spread.csv` and `eur_revision_yardsticks.csv`; figure `stage6_eur_revision.png`.

#### Observations

**Control totals passed:**
- O_full − O_trunc = actual holdout oil for every well;
- the holdout term equals the stored E hindcast forecast;
- holdout term + tail term = EUR_full − EUR_trunc within 0.01 m³ for each of the 949 wells.

**Headline** (633 wells accepted on the truncated fit, base set, 237 pads) [`eur_revision_summary.csv`]:
- **R:** median **+0.006 [0.000, +0.016]**, so the interval includes 0. Aggregate ΣEUR_full / ΣEUR_trunc − 1 = **−2.4% [−4.7%, −0.2%]**.
  - q10 / q90 = −0.249 / +0.192, interquartile range −0.054 … +0.082, median |R| 0.065.
  - |median| is smaller than all three yardsticks.
- **R_tail:** median **+0.013 [0.000, +0.033]**, aggregate −6.2% [−11.2%, −1.1%], q10 / q90 = −0.815 / +0.540, median |R_tail| 0.155. |median| is smaller than all three yardsticks.
- **The two terms:** the median holdout term is +0.15% of EUR_trunc and the median tail term +0.5%.
- **The 19 headline wells with no holdout oil get no new fit data,** so their revision is 0 to floating-point precision (`eur_revision_wells.csv`; 18 are exactly 0 and one is −1.1e-16). Without the shut-in wells (497):
  - R +0.015 [+0.003, +0.028], with an interval that excludes 0;
  - R_tail +0.032 [+0.003, +0.050];
  - both smaller than the three yardsticks.

**Other populations** (overall, all wells):
- **All hindcast** (811): R +0.012 [+0.004, +0.022], aggregate −0.3%.
- **Accepted on both fits** (551): R +0.009 [+0.002, +0.020], with a narrower q10 / q90 of −0.115 / +0.177.
- **Without the `b` = 0 flag** (578): R +0.004 [−0.001, +0.013], aggregate −3.6%.
- **All of these medians are smaller than the three yardsticks.**

**By usable months before the holdout** (headline):
- **24–47 months** (304 wells, 112 pads): R +0.026 [+0.004, +0.047]; R_tail **+0.049** [+0.013, +0.093], with q10 / q90 of −1.305 / +0.933.
  - R_tail's median is **larger** than the two `Dmin` yardsticks and smaller than the horizon one.
- **48–95 months** (299 wells): R 0.000 [−0.007, +0.006] and R_tail 0.000.
- **96+ months** (30 wells): about 0.
- **The 18–23 stratum** (18-month set, 102 wells; `b` fixed in the truncated fit and free in the full fit):
  - R **+0.089** [0.000, +0.215], with a median |R| of 0.286. This median is **larger** than all three yardsticks;
  - R_tail +0.159 [0.000, +0.382].

**By start band** (headline):
- **2021+** (304 wells): R +0.023 [+0.002, +0.041]; R_tail +0.045 [+0.009, +0.087], larger than the `Dmin` yardsticks.
- **2013–2016 and 2017–2020:** medians about 0, with intervals including 0.

**By observed share of EUR_trunc** (headline tertiles, cut points 0.495 and 0.627):
- **T1, lowest observed share** (most of the EUR is forecast; 211 wells): R_tail −0.047 [−0.082, −0.002], q10 −1.601, median |R_tail| 0.127.
- **T2** (211): R_tail +0.008 [−0.015, +0.038], median |R_tail| 0.117.
- **T3, highest observed share** (211): R_tail **+0.158 [+0.096, +0.262]**, median |R_tail| 0.326. Its R is only +0.042 [+0.017, +0.062].

**By area group** (headline; descriptive only, as in the hindcast):
- **Cruz de Lorena** (33 wells, 11 pads): R +0.079 [+0.017, +0.159]. This is larger than the `Dmin` yardsticks and smaller than the horizon one.
- **Bandurria Sur** (54 wells, 18 pads): R −0.054 [−0.171, +0.013]; R_tail −0.163, larger than all three yardsticks, with an interval that includes 0.
- **Loma Campana** (219): R 0.000 [−0.007, +0.009].
- Coirón Amargo Sur Oeste and Mata Mora Norte are not interpreted (fewer than 20 wells).

**Next to the stage 5 spread** (description only, `eur_revision_vs_eur_spread.csv`):
- **All areas:** q90 − q10 of R = 0.441 against ln(P10/P90) of EUR per 1,000 m = 1.176.
- **Loma Campana:** 0.467 vs 0.961.
- **La Amarga Chica:** 0.618 vs 1.205.
- **Bandurria Sur:** 0.759 vs 1.064.

#### Inferences

- **For the typical accepted well, adding 12 months moves the EUR estimate by less than any of the stage 5 sensitivity yardsticks.** The median revision is +0.6% and the tail revision +1.3%.
  - In aggregate the EUR goes down by 2.4% (tail −6.2%), so the larger EUR estimates tend to be revised down.
  - Per well the revisions are not small: q10 / q90 of −0.25 / +0.19 in R.
- **Revisions concentrate where the history is short:**
  - 24–47 months and 2021+ starts revise up, and their tail revisions exceed the `Dmin` yardsticks;
  - the 18–23 stratum, where a fixed `b` is replaced by a fitted one, exceeds every yardstick;
  - wells with 48+ months barely move.
  - This agrees in direction with the 12-month hindcast, which under-forecast the 24–47 month wells. The two are not independent evidence, because they come from the same truncated fits.
- **The tail revision does not grow where more of the EUR is forecast.**
  - Where the observed share is lowest, the tail is revised slightly down.
  - The largest relative tail revisions are in the wells where most of the EUR is already observed. There the remaining tail is small, so a modest change in volume is a large change in log terms, and the total R stays small (+0.042).
- **The spread of revisions across wells (0.441) is well below the across-well EUR spread (1.176).** This is a description of the estimate's sensitivity to one more year of data, not of how much of the EUR spread is error.

#### Uncertainty

- **Stability is not accuracy.**
  - A model that extrapolates the same wrong late decline from both histories would show small revisions.
  - The late decline (`Dmin`, `b` beyond the data, the 30-year horizon) is untouched by 12 more months, and the stage 5 sensitivities show it moves EUR by more than these median revisions.
- **Revisions are correlated by construction,** because both fits share the data up to T − 12. The 19 no-holdout-oil wells are revised by 0 (to floating-point precision), which pulls the medians toward 0; the rows without shut-in wells show the effect.
- **The 18–23 stratum mixes two changes,** 12 more months and the switch from fixed to fitted `b`, and its fixed `b` comes from full-history fits (a stated leak).
- **Coverage:** no 2024–2025 wells are in the set, and the youngest stage 5 wells (12–23 months in the base) are not tested.
- **Multiple comparisons:** with many cells, some intervals will exclude zero by chance. The area results are descriptive.

### Needs additional data (whole stage 6)

- **Operating records** (choke, artificial lift, workovers, facility outages), to separate operational from reservoir causes of per-well error.
- **Later snapshots:** re-running the same frozen model on data after 2026-08 is a true out-of-sample test, and a 24–36 month holdout would reach further into the decline.
