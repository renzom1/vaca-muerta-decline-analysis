# Stage 5, gate 2: evidence and proposals

**Status:** evidence computed 2026-11-27. Nothing below is decided until the author approves. No decision text, parameters, full computation or `well_eur` table yet.

**Criteria:** written in [`stage-5-plan.md`](stage-5-plan.md) (§3, §4, §5) before this evidence was computed. Each proposal below applies the criterion as written.

**Source:** `src/eur_evidence.py`, which reads `well_fit` through `fit.read_well_fit()` and writes:
- 12 CSVs in `reports/eur/gate2_*.csv`;
- figures `reports/figures/stage5_gate2_{group_widths,shapes,b_candidates}.png`.

**What the evidence shows:** widths, shapes, ratios and coverage only, never EUR levels by area. Every number here is in a named CSV.

**Checks (all passed):**
- an EUR for each of the 1,471 fit-universe wells;
- `EUR = observed + forecast` for every well;
- observed volume in `well_fit` = the sum of usable-history months in `well_month_fit`;
- forecast ≥ 0;
- a second run into another folder gave byte-identical CSVs.

**Conventions:** EUR per 1,000 m assumes EUR scales linearly with lateral (but see §4). P10 = high case, P90 = low case. Every quantile uses `numpy` `method="linear"`.

## 1. Group minimum (§3 criterion) → proposal: **raise to 25**

**Evidence:** `gate2_group_min_summary.csv`, `gate2_group_min_subsample.csv`, `gate2_group_own_width.csv`, figure `stage5_gate2_group_widths.png`. Areas with ≥ 60 accepted wells: Loma Campana, La Amarga Chica, Bajada del Palo Oeste, Bandurria Sur.

Median relative 95% half-width across the four areas:

| n | P10 (limit 30%) | P50 (limit 20%) | P90 (not in criterion) |
|---|---|---|---|
| 20 | 26.3% | **20.3%** ✗ | 35.7% |
| 25 | 23.3% | 19.3% ✓ | 29.9% |
| 30 | 22.0% | 16.6% | 27.8% |
| 40 | 20.2% | 14.0% | 25.3% |

- **At n = 20, P50 fails by 0.3 points.** The criterion says to take the smallest n in {25, 30, 40} that meets both limits, which is **25**.
- The margin is small. I still propose to follow the criterion as written rather than re-judge it after seeing the number.
- **Consequence:** 9 areas keep their own type curve instead of 11. Bajada del Palo Este (21 accepted) and Bandurria Centro (21) join "Other" (`gate2_groups.csv`).
- **Consistent with their own bootstrap at their actual n** (`gate2_group_own_width.csv`):
  - Bajada del Palo Este: P10 32.9%, P50 20.1%;
  - Bandurria Centro: P10 39.5%, P50 26.4%;
  - the nine remaining areas: P10 ≤ 24.5% and P50 ≤ 14.4%.
- **P90 is wide at every n.** At 25 wells, Bandurria Sur's P90 half-width is 41% (`gate2_group_min_subsample.csv`), so the low case stays the least certain end, as 5.6 anticipated.

**For the author:** approve 25 (in `analysis_params` as `5.6 min_wells_per_area`, replacing the provisional 20), or keep 20 against the criterion with a stated reason.

*Outcome:* approved. The value finally went into its own parameter, `5.16 type_curve_min_accepted_wells_per_group`, and 5.6 stays at 20 for the stage 3–4 reports (follow-up of 2026-11-27).

## 2. Type-curve definition (§4 criterion) → proposal: **A-local**

**Evidence:** `gate2_shape_dispersion.csv`, `gate2_shape_verdict.csv`, `gate2_typecurve_b_mismatch.csv`, `gate2_typecurve_b1_contributing.csv`, figure `stage5_gate2_shapes.png`. Computed on the 11 areas with ≥ 20 accepted wells (the provisional minimum).

**Spread of F12** (Q75/Q25 > 1.5):
- exceeded in 5 of 11 areas, so there is no majority;
- values range from 1.18 (Bajada del Palo Este) to 1.59 (La Amarga Chica).

**Dependence of F12 on EUR per 1,000 m** (|rho| ≥ 0.3, with an interval excluding 0):
- exceeded in **8 of 11** areas, a majority;
- every rho is **negative**, from −0.27 to −0.79: high-EUR wells produce a smaller share of their volume in the first year, so their shape is flatter;
- the three areas that don't exceed are Coirón Amargo Sur Oeste, Bajada del Palo Este and Bandurria Centro, the last two because their intervals include 0 at n = 21;
- with the minimum at 25, it is 8 of the remaining 9 areas, so the outcome is the same.

**Criterion outcome:** A-local (`gate2_shape_verdict.csv`). Each percentile's curve uses the median shape of the wells within ±10 percentile points of it, scaled to that EUR percentile. It keeps the exact volume and the same wells at every time.

**Caveats to state with the decision:**
- **Part of the dependence is mechanical.** `F12` and EUR come from the same forecast: a flatter forecast raises EUR and lowers `F12`. The measure cannot separate true shape differences between high and low wells from this coupling. Either way, a single shape would not match the wells at the P10 and P90 ends, and that is what the criterion tests.
- **Each A-local percentile shape rests on about 20% of the area's wells:** about 5 wells at n = 25, and about 58 in Loma Campana. In the smallest areas each shape is therefore noisy. The per-percentile well count is published with each curve.
- **Some wells reach the economic limit before 30 years.** The 10–90% band of shapes falls to zero late in several areas, and Bandurria Centro's median shape reaches zero at about 250 months (`stage5_gate2_shapes.png`). The type curves inherit this; their volume is still exact.

**Rate-percentile curves, shown for transparency:**
- **B2 (model curves to the horizon):** the volume under the P50 curve is 0.92–1.09 times the P50 EUR. Under the P90 curve it is **0.66–0.97 times** the P90 EUR, so rate percentiles misstate the low case most (`b2_volume_over_eur_pctl`).
- **B1 (actual rates):** survivorship sets in early. At 48 effective months, 63% of Loma Campana's wells still contribute, 33% of Bandurria Sur's and 6% of Mata Mora Norte's. At 72 months it is 44%, 1% and 3% (`gate2_typecurve_b1_contributing.csv`).

**For the author:** approve A-local as the published definition, with A, B1 and B2 shown alongside on the same data. Or choose A with a stated reason.

## 3. Distribution of `b` for the fixed-`b` propagation (§5 criterion) → proposal: **accepted free-`b`, 24–47 months**

**Evidence:** `gate2_b_candidates.csv`, `gate2_b_bin_medians.csv`, figure `stage5_gate2_b_candidates.png`.

**What must be covered:** the medians of the free-`b` bins of accepted fits run from 1.206 (48–95 months) to 1.486 (96+); 24–47 months is 1.356.

**Fixed-`b` wells:** 387, of which 289 are accepted.

| Candidate | Wells | Q25–Q75 | Covers 1.206–1.486? | At `b` = 2 | At `b` = 0 |
|---|---|---|---|---|---|
| **Accepted free-`b`, 24–47 months (proposed)** | 339 | 0.913–1.759 | yes | 15.6% | 7.1% |
| Accepted free-`b`, all bins | 806 | 0.845–1.711 | yes | 14.4% | 7.1% |
| Normal(1.06, 0.39), the well-identified spread | — | 0.797–1.323 | **no** | — | — |

- **The proposed candidate meets the criterion.** The normal around 1.06 does not, which confirms the 5.11b note.
- **It is an upper bound on the spread** (plan §5 caveat). Both bound spikes are visible in the figure: 15.6% of the candidate's wells sit at `b` = 2 and 7.1% at `b` = 0. Independent draws will therefore overstate the dispersion they add.
- **The common-`b` scenarios (0.8, 1.06, 1.36, 1.6) cover the coherent shift.** Those values go into `analysis_params` with the decision.

**For the author:** approve the proposed candidate, or take all accepted free-`b` fits (which also covers the range).

## 4. Linearity of EUR with lateral (reported only; decision 1 is the author's)

**Evidence:** `gate2_lateral_linearity.csv`. Elasticity is the slope of ln EUR on ln lateral, with a 95% bootstrap interval (B = 2,000).

- **Pooled within-area over the 11 areas (913 wells): 0.77 (0.65–0.88).** The interval excludes 1.
- **By area:**
  - 8 of 11 areas have intervals that exclude 1, all of them **below 1**. Examples: La Amarga Chica 0.28 (0.04–0.51), Cruz de Lorena 0.65 (0.34–0.92), Lindero Atravesado −0.17 (−0.77–0.35).
  - Loma Campana 1.07 (0.94–1.23), Bandurria Sur 0.98 (0.51–1.57) and Bandurria Centro 1.76 (0.94–2.53) include 1.
- **Observation:** within most areas, EUR grows less than proportionally with lateral. EUR per 1,000 m is therefore lower for long laterals than for short ones in the same area. Comparisons of EUR per 1,000 m between areas with different lateral mixes inherit this.
- **Not causal:**
  - lateral length is mixed up with start year (longer laterals are newer, with shorter histories and more forecast);
  - completion design and well spacing aren't measured here.
- **Options for the author:**
  - (a) **keep the linear normalization** (decision 1), state this check next to every normalized figure, and publish EUR per well (not normalized) next to it, which the plan already includes;
  - (b) change the normalization. That changes decision 1 and is outside this gate's scope unless the author asks for it.
  - **I recommend (a).**

## 5. Other behaviour, for context (no decision)

From `gate2_eur_behaviour.csv` and `gate2_groups.csv`.

**Observed share of EUR in the base population:**
- median 0.36 for 12–23 usable months, 0.46 for 24–47, 0.61 for 48–95 and 0.70 for 96+;
- so most of a young well's EUR is forecast.

**Model rate vs last observed rate** (ln of the ratio, against the median of the last 3 fit-usable months):
- median −0.08, so the model ends about 8% below the data;
- 90% of base wells are within ±0.43;
- the spread grows with history length: the q90 of |gap| is 0.34 for 12–23 months and 0.79 for 96+.

**Other counts:**
- 4 base wells (7 of all fitted) have a forecast of 0 (already below the economic limit at the end of their history);
- 23 base wells (27 of all fitted) have a cut history, and their EUR covers the original completion only;
- no well has a negative bin in its rate curve.

**Start years differ a lot between groups:**
- Bandurria Centro: 90% of base wells started in 2017–2020;
- Bajada del Palo Este: 100% from 2021, and 71% have 12–23 usable months;
- Loma Campana is mixed: 24% 2013–2016, 31% 2017–2020, 45% 2021+.

So areas are not like-for-like, and each group is published with these distributions.

## What happens after approval

1. **Decisions in [`decisions.md`](../decisions.md):**
   - **5.15:** EUR, populations and sensitivity mechanics (approved at gate 1);
   - **5.16:** groups (counting basis, minimum);
   - **5.17:** type curves (time axis, pre-peak months, definition, percentile method);
   - **5.18:** uncertainty (bootstrap, fixed-`b` scenarios, `b` distribution).
2. **Parameters:** new rows in `config/analysis_params.csv`.
3. **SQL:** the `sql/15` GOR table macro, with byte-identical checks.
4. **Full computation:**
   - tables `well_eur`, `eur_percentiles`, `type_curves`, `eur_sensitivity`, `eur_fixed_b`, `eur_funnel`;
   - `reports/eur/` CSVs;
   - `stage5_*` figures.
5. **Tests and docs.**
