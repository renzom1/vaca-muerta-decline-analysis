# Stage 3 plan: profile

Approved by the author on 2026-11-03 with adjustments (see [Author's adjustments](#authors-adjustments-2026-11-03)). Where an adjustment changes the plan, the adjustment wins.

## Purpose
Turn what stage 2 measured into evidence-backed rules (decisions 5.1–5.x) and build the well universe with a full exclusion funnel. There is no fitting and no EUR in this stage. Rules are judged only on data-quality evidence, never on fit or EUR outcomes.

## How the two gates work
- **Phase A, evidence:** SQL views that only describe; `src/profile.py` exports evidence tables to `reports/profile/` and figures to `reports/figures/`. No rule is applied.
- **Gate 2:** I present the evidence and the proposed rule for each item, with thresholds and the well counts each option includes or excludes. The author approves item by item.
- **Phase B, after gate 2:** write decisions 5.1–5.x in `docs/decisions.md`, then build the rule-dependent views (valid lateral, oil window, month treatment, universe, funnel), then `findings.md`.

## 1. Exclusion funnel
- **Steps, in this order:**
  1. all production `idpozo`;
  2. Vaca Muerta;
  3. SHALE;
  4. first producing month from 2013;
  5. horizontal with a valid lateral;
  6. oil window;
  7. at least 12 producing months (fit);
  8. at least 36 months of history up to T (hindcast).
- **One row per `idpozo`** (all 5,164) in a table `well_universe`, with `exclusion_step` = the **first** failing step. A well excluded for several reasons is counted once, under the first one, and the report says so. A cross-tab of *all* the reasons that apply is also saved, so the ordering doesn't hide overlaps.
- **Funnel table** `universe_funnel`: step, wells in, excluded, out, and production rows out. Saved to the database and to `reports/profile/universe_funnel.csv`.
- **Checks:** each step's output equals the previous step's output minus its exclusions; step 0 equals 5,164 `idpozo` and 431,322 rows, as in stage 2; the universe's rows equal those of `production` filtered to its wells; every join keeps its row count.

## 2. Valid lateral and fracture rule (5.1)
- **Evidence:** Vaca Muerta wells cross-tabulated by `sigla` suffix (h, d, i, st, none) and lateral status (no record, 0, short, plausible); lateral histogram; `tipopozo`, start year, area and production magnitude (peak `prod_pet/tef`) for each lateral-status group. The question is whether lateral-0 or no-record wells are verticals or directionals, missing data, or exploratory wells.
- **Also covered:** rule C (keep, change or replace), shown on the 14 multi-row wells; wells whose rows report different laterals; exact duplicates; jobs that end before they start or start after the snapshot; fracture jobs that start long after the well's first producing month (gap distribution).
- **Lateral bounds:** the lower bound from the gap between the directional and horizontal distributions; the upper bound from the tail (maximum 5,114 m). For each candidate threshold, the wells included and excluded.
- **No imputation:** a well without a usable lateral can't be normalized per 1,000 m.

## 3. Oil vs gas window (5.2)
- **Measure:** cumulative GOR = `sum(prod_gas)*1000 / sum(prod_pet)` over the first N **producing** months, for N = 3, 6 and 12.
- **Evidence:** log-scale histograms for all N; bimodal or continuous; distribution by area; agreement with the declared `tipopozo` (cross-check only, not the rule).
- **Threshold candidates:** around the usual black-oil / volatile-oil / gas-condensate boundaries (about 2,000 and 3,300 scf/bbl, i.e. about 356 and 588 m³/m³). If the distribution has a valley, the threshold goes there.
- **Sensitivity:** how many wells change class for ±25% on the threshold, and for N = 3 vs 6 vs 12.

## 4. Time axis, rate and anomalous months (5.3)
- **Per-well monthly view:** months on production from the first month with `tef > 0` and `prod_pet > 0`; rate = `prod_pet / tef` (m³ per effective day); flags for `tef = 0` inside the life of the well, `tef` greater than the days in the month, low `tef` (fraction of the month), negative volumes, and oil reported with `tef = 0`.
- **Statistics:** frequency of each flag; distribution of the peak month (share of wells peaking after month 1, and how far); gaps (shut-in stretches).
- **Visual inspection:** 24 wells sampled at random with a fixed seed, stratified by area group and start-year cohort, plus 10–12 chosen on purpose among the most anomalous (see adjustment 5). Rate (log scale) against months on production, flagged months marked, peak shown. Saved to `reports/figures/`.
- **Output:** a proposed treatment for each month type (exclude, flag, or start the fit at the peak).

## 5. Left-censoring and the 2013 filter
- Count the Vaca Muerta wells whose first row is 2006-01, and how many of them would otherwise pass the later filters.
- The 2013 filter applies to the **first producing month** as defined in point 4, not the first row. A well whose first row is 2006-01 can never pass it; show that censoring cannot leak into the universe.

## 6. Last complete month and the horizon T
- **Per calendar month over the last 24 months:** reporting `idpozo`, Vaca Muerta wells with `prod_pet > 0`, total oil.
- **Filing lag:** distribution of `fechaingreso` minus the end of the month, compared with the file's `source_last_modified` (2026-10-22), to show which recent months are likely incomplete.
- **Proposal:** the last complete month T. It sets the hindcast horizon and the end of every well's usable history.
- **Not verifiable with one snapshot:** whether old months get revised later (rectifications), and whether `fechaingreso` is overwritten when a row is rectified.

## 7. Groups and operators
- **Areas:** universe wells and history-length distribution per area (table and box plot).
- **Minimum wells per area:** from the sampling stability of P10/P90 (see adjustment 6). Areas below the minimum are pooled as "Other", and the pooled areas are listed.
- **Operator per well:** proposed: the operator at the first producing month (the one that drilled and completed the well), not the latest. Show how many universe wells changed operator.
- **Secondary operator split:** feasible only where an area has at least 2 operators that each meet the minimum well count; list which areas qualify.

## 8. The two Vaca Muerta wells with NULL `sub_tipo_recurso`
Check their other rows, Adjunto IV `subtipo_reservorio`, lateral, `sigla` suffix and GOR, then propose in or out.

## 9. Coordinates
Check universe wells against the Neuquén basin range, with x as longitude and y as latitude. Table only; no maps.

## Not in this stage
Bounds for `b`, `Dmin`, the EUR horizon and the economic-limit rate go to stage 4. The "12 / 36 producing months" thresholds depend on what counts as a producing month, so decision 5.3 must be approved before the funnel's last two steps are computed.

## Implementation (as amended by adjustments 1 and 2)
- **SQL:** evidence views first (`09`+), rule-dependent views after gate 2, continuing the numbering.
- **Python:** `src/load.py` builds everything; `src/profile.py` is read-only and exports evidence and figures.
- **Outputs:** evidence CSVs in `reports/profile/`; figures `reports/figures/stage3_*.png` with units and attribution (Secretaría de Energía, datos.energia.gob.ar, CC-BY 4.0).
- **Stage 2 cleanup:** `load.py` exports the diagnostics CSV from the temporary database **before** `os.replace`.
- **Docs:** Commands, Current status, Known pitfalls, README status line, `findings.md` (phase B). No commits.

## Author's adjustments (2026-11-03)
1. **Architecture.** `src/load.py` builds all views and tables: SQL is the pipeline, and every `sql/NN_*.sql` (09+ included) is executed by `load.py`. `src/profile.py` is **read-only**: it opens the database read-only, exports evidence to `reports/profile/` and draws figures.
2. **Parameters.** Every rule threshold (lateral bounds, GOR threshold, window N, `tef` rules, minimum wells per area, T) is defined once, in a single parameter table keyed by decision number. There are no rule literals scattered in SQL.
3. **Definitions.**
   - (a) "Producing months" counts months with `tef > 0` and `prod_pet > 0`, not the span since first production; both are reported.
   - (b) Usable history ends at the last complete month T.
   - (c) "36 to enter the hindcast" means 36 months of history up to T, with the fit on the first 24.
4. **`sigla` suffix** is corroborating evidence only, not a rule. Also count the `(h)` wells with no usable lateral, which would be lost for per-1,000 m normalization.
5. **Visual inspection:** the 24 random wells, plus 10–12 chosen on purpose among the most anomalous (most flags, late peaks).
6. **Minimum wells per area:** based on the sampling stability of P10/P90 of a simple proxy (e.g. cumulative oil over the first 12 producing months per 1,000 m of lateral), and marked **provisional until stage 5**.
