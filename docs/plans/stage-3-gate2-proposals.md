# Stage 3, gate 2: evidence and proposed rules

Phase A output, 2026-11-03, snapshot 2026-10-31. **Nothing below is decided until the author approves it item by item.** After approval, each approved item goes to `docs/decisions.md` (5.1–5.x) and its thresholds to `config/analysis_params.csv`, before any view uses it.

- **Evidence population:** the "candidate wells" are the 3,116 `idpozo` that pass the criteria already agreed in decision 1: Vaca Muerta, SHALE, first producing month from 2013 (`reports/profile/`, view `ev_candidate_wells`).
- **Sources:** every number cites a file in `reports/profile/` or a figure in `reports/figures/`.
- **Method guard-rail:** no rule was judged on fit, EUR or hindcast outcomes.

---

## 5.1 Valid lateral and fracture rule

**Evidence**

`ev_lateral_by_suffix.csv`, `ev_lateral_group_profile.csv`, `lateral_quantiles_by_suffix.csv`, `stage3_lateral_by_suffix.png`.

| Lateral status (candidate wells) | Wells | `(h)` | `(d)` | What they look like |
|---|---|---|---|---|
| No Adjunto IV record | 218 | 161 | 11 | median first year **2025**, median 9 producing months: mostly young wells, reporting lag |
| Lateral = 0 | 433 | 33 | 335 | median first year 2014, median peak 25 m³/d, 133 producing months: old directional/vertical wells |
| (0, 300) m | 5 | 3 | 1 | median peak 25 m³/d |
| [300, 1000) m | 30 | 27 | 0 | median first year 2016, median peak 54 m³/d: plausible early short laterals |
| ≥ 1000 m | 2,430 | 2,394 | 0 | median peak 90–295 m³/d, rising with lateral |

- **`(h)` wells:** the 1st percentile is 0, the 5th percentile is 1,300 m and the median is 2,591 m.
- **`(d)` wells:** 335 of 336 report lateral 0.
- **Maximum lateral:** 5,114 m. 74 wells have laterals of 4,000 m or more; 73 are `(h)` and one is `(i)`, and all started in 2022 or later, consistent with recent long laterals.
- **Multi-row wells** (`ev_fracture_issue_wells.csv`):
  - split campaigns and resubmissions: the laterals agree or differ by less than 1% (160308: 2,530 vs 2,553 m; 162243: 3,063 vs 3,053.3 m);
  - 4 Bajada del Palo Oeste wells (161998–162001) have a second job in January 2026 with a shorter lateral, a possible re-frac.
- **Impossible dates:** 32 candidate wells (41 rows across all formations) have a job that ends before it starts. Several look like typos: the end is the same day one year earlier, or the day and month are swapped. Example: 167248/167249 start 2026-11-05 and 2026-12-05, which read as 2026-05-11 and 2026-05-12 would precede first production in 2026-06. All of these wells have a single job, so rule C is not affected.
- **Job timing** (`ev_frac_timing.csv`):
  - 2,884 wells were fractured 0–12+ months before first production, as expected;
  - 13 wells have a job 1–12 months *after* first production, and 1 more than 12 months after. Many of them are date typos.

**Proposed rule 5.1**
1. **Valid lateral:** `longitud_rama_horizontal_m` ≥ **500 m**, from the rule C job. No upper bound: the tail up to 5,114 m is consistent with modern wells. The `sigla` suffix is not used.
2. **Rule C confirmed** (earliest job wins: NULL start last, then lowest `id_base_fractura_adjiv`). Exact duplicates are absorbed by it.
3. **Fracture dates are not used to include or exclude** a well: they are unreliable (typos), and only the lateral is used downstream. They are flagged only.
4. **Re-frac (`has_later_job`, 4 candidate wells):** usable history ends at the month before the later job starts. Their pre-re-frac decline (about 5 years) is kept; nothing after it is fitted.

**Effect** (`lateral_threshold_options.csv`, no upper bound)

| Lower bound | Wells kept | Excluded: no record / 0 / below bound | `(h)` wells lost |
|---|---|---|---|
| > 0 | 2,465 | 218 / 433 / 0 | 194 |
| 300 m | 2,460 | 218 / 433 / 5 | 197 |
| **500 m (proposed)** | **2,454** | **218 / 433 / 11** | **201** (161 no record, 33 lateral 0, 7 short) |
| 1,000 m | 2,430 | 218 / 433 / 35 | 224 |

**Why 500 m:** below 500 m a per-1,000 m normalization amplifies any error in the lateral. Only 11 wells fall between 0 and 500 m. Between 500 and 1,000 m there are 24 more wells, which look like real early short laterals (median start 2016), so I'd keep them.

**Lost to normalization (adjustment 4):** 201 `(h)` wells with no usable lateral, 161 of them simply not yet in Adjunto IV.

---

## 5.2 Oil vs gas window

**Evidence**

`gor_quantiles.csv`, `gor_density_modes_valleys.csv`, `gor_threshold_sensitivity.csv`, `gor_window_agreement.csv`, `gor6_vs_tipopozo.csv`, `gor6_by_area.csv`, `stage3_gor_hist.png`, `stage3_gor_by_area.png`.

- **The distribution is clearly bimodal on a log scale, for every window.**
  - Oil mode at about **120 m³/m³**; gas mode at about **7,000–8,000 m³/m³**.
  - The density valley is at about **2,900–3,300 m³/m³** (roughly 16,000–19,000 scf/bbl).
  - Between about 356 and 3,000 there is a **continuous shoulder**, not a gap: rich-condensate and volatile-oil wells.
- **The split is by area** (`stage3_gor_by_area.png`; 26 areas with at least 20 wells with a 6-month GOR):
  - 14 areas have all their wells at or below 356;
  - Fortín de Piedra, Aguada Pichana Este, El Orejano, Rincón del Mangrullo, La Ribera I and Aguada de la Arena have none at or below 900, and La Calera has 1.8%;
  - **Loma Campana straddles the boundary** (q10 111, median 214, q90 847; 78% at or below 588), along with El Trapial Este (88%) and Bajo del Choique (97%).
- **Declared `tipopozo` (cross-check only):** at GOR6 ≤ 588, 2,088 wells are *petrolífero* and 9 *gasífero*. Between 588 and 1,500 the classes mix (176 vs 46). Above 3,000 almost all are *gasífero* (436 vs 3).
- **Window sensitivity** at 588: 79 wells change class between N = 3 and N = 12, but only 48 between N = 6 and N = 12.

**Proposed rule 5.2**
- **Threshold: GOR ≤ 588 m³/m³ (≈ 3,300 scf/bbl),** the conventional volatile-oil / gas-condensate boundary.
  - It is a physical definition of "oil window", not a data-driven valley.
  - The valley at about 3,000 m³/m³ separates "liquids-rich" from "dry gas", not oil from gas, so it would put rich-condensate wells in the "oil" type curve.
- **Window: the first 6 producing months.**
  - It is more stable than 3 months (48 vs 79 wells changing class against 12 months).
  - It reflects initial fluid before GOR rises as pressure falls.
  - A well with fewer than 6 producing months can't be classified, but it would fail the 12-month fit threshold anyway, so N = 6 costs no extra wells.

**Sensitivity** at N = 6 (`gor_threshold_sensitivity.csv`): 2,817 wells have a 6-month GOR.

| Threshold | Oil window | Gas window | Wells switching for ±25% |
|---|---|---|---|
| 356 | 1,928 | 889 | 222 |
| **588** | **2,100** | **717** | **151** |
| 900 | 2,227 | 590 | 132 |
| 3,000 (valley) | 2,377 | 440 | 32 |

The ±25% band (441–735) holds 151 wells, mostly Loma Campana. These counts are on candidate wells, before the lateral filter.

**Trade-off, stated plainly:**
- The valley (3,000) is the most *stable* boundary: only 32 wells switch for ±25%.
- 588 is the more *physically meaningful* boundary for "oil window", but it cuts through the continuous shoulder: 151 wells switch for ±25%.
- With 588, the classification of wells near the boundary (Loma Campana in particular) is sensitive to the threshold. Stage 5 should therefore report the type curve's sensitivity to 588 ± 25%.

**Alternatives:** 356 (black oil only, stricter), or the valley at 3,000 (oil + rich condensate; more stable, but not "oil window" in the usual sense).

---

## 5.3 Time axis, rate and anomalous months

**Evidence**

`ev_month_flags.csv`, `tef_fraction_distribution.csv`, `tef_fraction_rate_ratio.csv`, `peak_month_distribution.csv`, `month1_over_peak_ratio.csv`, `ev_gas_before_oil.csv`, `stage3_tef_fraction_rate_ratio.png`, `stage3_peak_month.png`, `stage3_sample_random.png`, `stage3_sample_anomalous.png`.

- **Low `tef`.** 7.1% of producing months have tef < 50% of the month.
  - The **median** rate ratio (rate / median rate of the ±2 producing neighbours) is about 1 in every `tef` bin, so `prod_pet / tef` corrects shut-ins *on average*.
  - The **spread** grows as `tef` falls. The share of months outside 0.5–2× their neighbours is 4% for full months in months 1–12, against 16–28% for tef < 75%.
- **`tef` above the days in the month:** 15 rows in 14 wells. The rate ratio is 0.83 later in life, so the rate is understated.
- **`tef = 0` inside a well's life:** 11,712 rows in 1,109 wells (the shut-ins). Long shut-ins are visible in the samples (e.g. 156471 and 158431 stop for years).
- **Oil with `tef = 0`:** 60 rows in 21 wells. **`tef > 0` with no oil:** 5,382 rows in 428 wells (gas-only months). **Negative volumes:** 0 rows in candidate wells.
- **Ramp-up.** Only 4% of wells peak in producing month 1; the mode is month 3 (29%); 89% peak by month 6; 5% peak in months 9–12. The median month-1 rate is 27% of the 12-month peak.
- **Gas before oil** (`ev_gas_before_oil.csv`): 54 candidate wells produced gas for more than 12 months before their first oil month, so their oil-based time axis starts late.

**Proposed rule 5.3**
1. **Fit time axis: cumulative effective production time**, t = (sum of `tef` before the month + tef/2) / 30.4375, in months.
   - Shut-in months add no time, so the decline isn't stretched over shut-ins.
   - Calendar `month_on_production` and `producing_month_number` remain available and are reported.
   - **Alternative:** `producing_month_number` (counts months, ignores partial `tef`).
2. **Months excluded from fits** (they stay in cumulative volumes and EUR history):
   - `tef = 0`, and oil with `tef = 0`;
   - `tef > 0` with zero oil;
   - **tef / days in month < 0.5** (parameter `min_tef_fraction_fit`, 7.1% of producing months);
   - `tef` above the days in the month (14 wells);
   - negative volumes (none present).
3. **Ramp-up:** the fit starts at the **peak-rate month within the first 12 producing months**. Earlier months are excluded from the fit but counted in cumulative production. **Late peak** (after producing month 6, 11% of wells) is flagged for stage 4 inspection, not excluded.
4. **First producing month stays oil-based** (convention). The 54 gas-before-oil wells are flagged; phase B reports how many survive the oil-window filter.

---

## 5.4 Left-censoring and the 2013 filter

**Evidence:** `ev_left_censoring.csv`.

- 100 Vaca Muerta wells have a first row of 2006-01, but **only 1** produces in that first row; it starts before 2013 and is excluded.
- 53 of the 100 have years of all-zero rows and a first producing month from 2013. These look like formation-level records (`idpozo` is per formation) whose Vaca Muerta completion began later. Example: LLL-546(h) and LLL-547(h) were fractured in January 2013 and produced from March 2013.

**Proposed 5.4:** no extra rule. The 2013 filter applies to the oil-based first producing month (`first_producing_month_min`); real left-censoring (1 well) cannot leak into the universe.

---

## 5.5 Last complete month T

**Evidence:** `ev_recent_months.csv`, `ev_filing_lag.csv`, `stage3_recent_months.png`.

- **No drop in the last months.** Vaca Muerta wells with oil > 0 rise steadily to 2,712 in 2026-09, and Vaca Muerta oil reaches 3.33 million m³ in 2026-09.
- **Filing lag** (end of month to `fechaingreso`) in 2026: median 15 days, p90 19, p99 21. The production file was modified 2026-10-22, 22 days after the end of 2026-09, and the latest 2026-09 row was filed 2026-10-20.
- **What one snapshot can't show:**
  - rows *not yet filed* (the lag is measured only on rows that exist);
  - later rectifications;
  - whether `fechaingreso` is overwritten when a row is rectified (`rectificado` is `t` only in 2015 rows).
- **Reporting artefact in 2026-07:** 192 `idpozo` have their first oil month in 2026-07, against a usual 30–50. About 150 of them are non-Vaca Muerta gas wells that reported zero oil for years and report oil from 2026-07, almost all filed on 2026-08-14 (174 rows). This doesn't affect Vaca Muerta T, but it is a pitfall for "first producing month" outside the universe.

**Proposed 5.5:** **T = 2026-08** (parameter `last_complete_month`). About 1% of 2026-09 rows may still have been missing at export (p99 lag 21 days vs a 22-day margin). One month is a cheap buffer against a truncated last month, which a hindcast would read as a shut-in.

**Alternative:** T = 2026-09.

---

## 5.6 Minimum wells per area (provisional until stage 5) and operators

**Evidence:** `p10_p90_stability.csv`, `stage3_p10p90_stability.png`, `area_min_wells_options.csv`, `operator_split_feasibility.csv`, `operator_changes.csv`, `stage3_history_by_area.png`.

- **Proxy:** oil over the first 12 producing months per 1,000 m, for wells with lateral ≥ 1,000 m (2,015 wells). The proxy population still contains gas-window wells, so the pooled P90 is unstable (half-width above 100% even at n = 60). Per-area figures are the relevant ones.
- **P10 (high case):** the 95% half-width is at most about 20% from about **20 wells** in every large area except La Calera, a gas area.
- **P90 (low case):** less stable. At n = 20 the half-width is 27–35% in the oil areas (Loma Campana, La Amarga Chica, Bandurria Sur, Bajada del Palo Oeste, Lindero Atravesado), and it falls to 18–30% only at n = 30–40.
- **Bias:** small samples bias P90 upward, by +2% to +13% at n = 10–20.

| Min wells | Areas with own curve | Wells in own areas | Areas pooled | Wells pooled |
|---|---|---|---|---|
| 15 | 25 | 1,880 | 29 | 135 |
| **20** | **22** | **1,830** | **32** | **185** |
| 30 | 16 | 1,686 | 38 | 329 |

**Proposed 5.6:**
- **Minimum 20 wells per area,** provisional until stage 5 recomputes the stability on the real universe and the real EUR.
- Report each area's P10/P90 with its bootstrap interval, and say plainly that P90 (low case) is the less certain end.
- Areas below 20 wells are pooled as "Other", with the list of pooled areas published.

**Operators:**
- 252 of 3,116 candidate wells change `empresa` during their life. Many changes are **renames of the same company** (e.g. Vista Energy Argentina SAU / Vista Oil & Gas Argentina SAU / SA).
- **Operator per well = operator at the first producing month** (`operator_at_first_production`).
- **The secondary operator split is not feasible.** No area has two *distinct* companies that each meet the minimum; the only area that passes the test (Bajada del Palo Oeste) does so through Vista's renames. Harmonizing company names would be a further decision that isn't needed for the question.

---

## 5.7 The two Vaca Muerta wells with NULL `sub_tipo_recurso`

**Evidence:** `ev_null_subtipo_wells.csv`.

- `idpozo` 162390 and 163371 (TPT.Nq.FP-1326(h) and FP-1442(h), Fortín de Piedra, Tecpetrol).
- `sub_tipo_recurso` is NULL on **all** of their rows (64 and 52), and Adjunto IV `subtipo_reservorio` is also NULL.
- Both report lateral 0 and are gas wells: GOR6 38,006 and 13,940 m³/m³, declared *gasífero*.

**Proposed 5.7:** they fail the SHALE step and are counted there under "sub_tipo_recurso NULL". They aren't shown to be SHALE, and they would fail the lateral and oil-window steps anyway, so the choice has no effect on results.

---

## 5.8 Coordinates

**Evidence:** `ev_coordinates.csv`.

- All 3,116 candidate wells have x in −69.81 … −68.23 (longitude) and y in −39.36 … −34.67 (latitude), across Mendoza, Neuquén and Río Negro.
- None is swapped or outside the basin range.
- The stage 2 swapped well (162058, `agrio`) is not Vaca Muerta.

**Proposed 5.8:** x = longitude and y = latitude (WGS84) are confirmed for the universe; no correction is needed.

---

## Gate 2b (2026-11-04): long shut-ins and the hindcast minimum

At gate 2 the author approved 5.1, 5.2, 5.4–5.8 and the hindcast definitions. 5.3 was approved with two additions: (a) cumulative effective time is the fit axis; (b) evidence and a rule for long shut-ins.

The universe and funnel are built through step 6: **1,590 wells in the fit universe** (`universe_funnel.csv`).

### Evidence: long shut-ins

**Sources:** `ev_shutin_length.csv`, `shutin_restart_ratios.csv`, `shutin_long_wells_summary.csv`, `shutin_example_wells.csv`, `shutin_rule_options.csv`, `stage3_shutin_restart_ratio.png`, `stage3_shutin_examples.png`.

**Definition:** a shut-in episode is the run of calendar months between two consecutive producing months. It covers months with `tef = 0`, months with no oil, and missing rows.

**Length distribution (candidate wells):**

| Length | Episodes | Wells |
|---|---|---|
| 1 month | 1,485 | 906 |
| 2 months | 527 | 400 |
| 3–5 months | 519 | 411 |
| 6–11 months | 257 | 216 |
| 12–23 months | 128 | 116 |
| 24+ months | 111 | 108 |

**Restart vs before.** The ratio is the median rate of the first 3 producing months after restart, over the median rate of the last 3 before.

| Shut-in length | Median ratio (1–3 after) | Share > 1 | Share > 1.5 | Share < 0.5 | Median ratio (7–12 after) |
|---|---|---|---|---|---|
| 1–2 months (control) | 0.99 | 49% | 19% | 13% | 0.82 |
| 3–5 | 1.02 | 53% | 22% | 11% | 0.90 |
| 6–11 | 1.06 | 60% | 28% | 14% | 1.03 |
| 12–23 | 1.01 | 51% | 23% | 14% | 0.83 |
| 24+ | 1.09 | 58% | 34% | 24% | 0.65 |

- **Up to 11 months, a shut-in behaves like the control.** The restart continues the trend on the cumulative-effective-time axis, which needs no special rule. The slight excess at 6–11 months (60% higher) is consistent with mild pressure build-up and fades by months 7–12 (1.03).
- **From 12 months, the spread widens and the later rate falls below trend.** At 24+ months, 34% of restarts are more than 1.5× higher and 24% less than half; by months 7–12 the median is 0.65.
- **The author's examples** (`stage3_shutin_examples.png`) look like regime changes, not continuations:
  - 160473: 9 producing months, a 65-month shut-in, then a 3.1× restart and a new decline;
  - 157552: 73 months, 3.0×;
  - 157733: 47 then 14 months, 1.9× and 12.1×;
  - 160557: 14 months, 3.7×;
  - 146712: 65 and 17 months, 0.58× and 0.56×, i.e. lower.
  - These may be re-completions or re-fracs not reported in Adjunto IV; the data cannot tell.
- **Count:** 376 candidate wells have at least one shut-in of 6 months or more, and 236 of them have at least one restart with a higher rate. In the fit universe (1,590 wells), 161 have a shut-in of 6+ months, **71 of 12+ months**, and 26 of 24+ months.

### Options (`shutin_rule_options.csv`; fit universe, 12 producing months needed to fit)

| "Long" from | Wells affected | A: cut usable history before the first long shut-in | B: fit only after the last long shut-in | C: exclude the well |
|---|---|---|---|---|
| 6 months | 161 | 147 kept, 14 lost | 105 kept, 56 lost | 161 lost |
| **12 months** | **71** | **67 kept, 4 lost** | 32 kept, 39 lost | 71 lost |
| 24 months | 26 | 23 kept, 3 lost | 9 kept, 17 lost | 26 lost |

### Proposed long shut-in rule (to be part of 5.3)

**A long shut-in is 12 or more calendar months without a producing month.** The usable history ends at the last producing month before the well's **first** long shut-in, the same treatment as a re-frac (5.1).
- Wells left with fewer than 12 producing months fail step 6: 4 wells.
- Wells with a long shut-in in their usable history are **excluded from the hindcast**: their holdout would be compared against a decline that was cut off.
- Shut-ins shorter than 12 months need no rule: the cumulative-effective-time axis handles them.
- **Why A and not B:** A keeps the original completion's decline, which is what the type curve describes, and it keeps 67 of 71 wells against 32. B would describe a post-restart regime whose cause is unknown.

### Hindcast minimum (5.9)

**Sources:** `hindcast_eligibility_options.csv`, `hindcast_usable_months_distribution.csv`.

**Usable months** are producing months before the holdout (before 2025-09) that the 5.3 items approved at gate 2 don't exclude: tef ≥ 50% of the month, tef not above the days in the month, and not before the peak month. Re-frac wells and wells with a long shut-in (12+ months) are excluded.

| Minimum usable months before T−11 | Eligible wells | With shut-in months in the holdout | With zero holdout production |
|---|---|---|---|
| 18 | 906 | 189 | 28 |
| **24** | **769** | **165** | **21** |
| 30 | 656 | 141 | 14 |
| 36 | 541 | 126 | 12 |

**Proposed:** **24 usable producing months** before T−11 (`hindcast_min_usable_months_before_holdout`). It keeps the intent of "fit on at least 24 months", and 769 wells is a large enough sample to split by area and history length.
- 165 of them have at least one non-producing month in the holdout, and 21 produce nothing in it. Stage 6 shows results with and without them, as agreed.

**Open point for the fit minimum (step 6):** step 6 counts producing months, as in decision 1 and adjustment 3a, not usable months. A well can pass with 12 producing months but fewer usable ones (pre-peak and low-`tef` months excluded). I propose keeping step 6 as is and letting stage 4's fit-quality flags reject fits with too few points; the alternative is counting usable months at step 6 too.

### Author's decisions at gate 2b (2026-11-04)

1. **Long shut-in threshold: 24 months, not the proposed 12.**
   - Distinct restart behaviour appears only from 24 months; the 12–23 month group is indistinguishable from the 1–2 month control.
   - 12 months stays as a stage 4 sensitivity parameter.
   - Rule A is approved: usable history ends before the first long shut-in, and those wells are excluded from the hindcast.
2. **Hindcast minimum: 24 usable months before T−11, approved.** Recomputed with the 24-month threshold: **811** eligible wells (`hindcast_eligibility.csv`). The 769 above was computed with a 12-month threshold.
3. **Funnel step 6 counts usable months, not producing months.** 116 wells have 12+ producing months but fewer than 12 usable ones (`fit_minimum_producing_vs_usable.csv`).

These are written in `docs/decisions.md` (5.3, 5.9) and `config/analysis_params.csv`. The tables above are kept reproducible "as presented" by `gate2b_evidence()` in `src/profile_data.py`.

---

## Definitions to confirm (plan adjustment 3c)

"36 months of history up to T, fit on the first 24" is read as follows:
- a well enters the hindcast if the calendar months from its first producing month to T are 36 or more;
- the holdout is the 12 calendar months T−11 … T;
- the fit uses all history before T−11, which is at least 24 months.

Two points need your confirmation:
1. For wells with more than 36 months, is the fit on **all** history up to T−12, or only on the first 24 months? I propose all history up to T−12, which is the hindcast described in CLAUDE.md.
2. A well shut in during the holdout counts its actual (low) volume, not an exclusion. I propose reporting how many hindcast wells have shut-ins in the holdout.
