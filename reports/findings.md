# Findings

Each section: Observations / Inferences / Hypotheses / Uncertainty / Needs additional data. Every number comes from a saved output, named in brackets, or is derived from one with the arithmetic shown.

- **Snapshot:** 2026-10-31 (`data/manifest.csv`). Production file last modified 2026-10-22; Adjunto IV 2026-10-31.
- **Saved outputs** are in `reports/profile/` (CSV) and `reports/figures/` (PNG).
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
