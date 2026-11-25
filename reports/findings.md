# Findings

Each section: Observations / Inferences / Hypotheses / Uncertainty / Needs additional data. Every number comes from a saved output, named in brackets, or is derived from one with the arithmetic shown.

- **Snapshot:** 2026-10-31 (`data/manifest.csv`). Production file last modified 2026-10-22; Adjunto IV 2026-10-31.
- **Saved outputs** are in `reports/profile/` and `reports/fit/` (CSV) and `reports/figures/` (PNG).
- **Percentile convention:** P10 = high case (90th percentile), P90 = low case (10th percentile).
- **Normalization:** figures per 1,000 m of lateral assume that oil scales linearly with lateral length.
- **Attribution:** source data from the Secretaría de Energía, datos.energia.gob.ar, CC-BY 4.0.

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

**Areas** [`universe_by_area.csv`; minimum 20 wells, provisional]. **Base:** the 1,471 fit-universe wells, in 38 areas.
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
- Loma Campana's spread across the GOR threshold reflects its position near the oil / volatile-oil boundary of the play. Its type curve may be the most sensitive to the 588 threshold; the sensitivity runs at 356 and 900 committed in 5.2 will show it.

### Uncertainty

- **One snapshot:** whether 2026-08 (T) is complete, whether old months get rectified later, and how many rows were not yet filed cannot be verified.
- **588 m³/m³ cuts through a continuous range:** 151 candidate wells switch class if it moves ±25%, against 32 at the density valley [`gor_threshold_sensitivity.csv`].
- **Long shut-in threshold (24 months):** decided on 128 episodes of 12–23 months and 111 of 24+ months among candidate wells [`ev_shutin_length.csv`]; stage 4 repeats the fits at 12 months.
- **Adjunto IV is preliminary.** 32 candidate wells have impossible fracture dates, and laterals are taken as reported.
- **The minimum of 20 wells per area is provisional,** set on a proxy (12-month oil per 1,000 m), not on EUR.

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
- **Hindcast set:** 638 of its 811 wells have accepted fits.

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
- **The fixed `b` = 1.06** comes from older, well-identified wells. Applying it to young wells assumes they share that shape; its uncertainty (spread 0.39) is not in the fitted parameters and must be propagated in stage 5.
  - 1.06 is **below the median of every free-`b` bin of accepted fits**: 1.36 for 24–47 usable months, 1.21 for 48–95, 1.49 for 96+ (`fit_accepted_b_quantiles.csv`).
  - The reason: well-identified fits avoid the bounds by construction, excluding the wells whose `b` sits at 2.
  - The stage 5 propagation of `b` must cover this range, not just the spread around 1.06.
- **Thresholds near their limits:** the horizon criterion (14.3% vs 15%) and the economic-limit criterion (9.7% vs 10%, on 72 wells) were both close (`gate2_horizon.csv`, `gate2_econ_limit_observed.csv`); the committed sensitivities cover them.

### Needs additional data

- **Bottomhole pressure or flowing pressure,** to tell transient from boundary-dominated flow and constrain `b` physically rather than statistically.
- **Choke and facility records** (curtailment, takeaway limits), to separate operating breaks from reservoir decline in the rejected wells.
- **Longer histories:** the oldest wells in the universe have about 11 years, so the terminal decline and years 20–30 of every forecast are extrapolation.

