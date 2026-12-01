# Stage 7 plan: report

**Status:** approved by the author on 2026-12-01 with these answers: MIT license (copyright "renzom1"); new figure yes, with a reading guide saying it is descriptive and not a ranking; barrels once, arithmetic in `readme_numbers.md`; headline block in findings yes; `notebooks/` described as empty; Loma Campana GOR option (b); full rebuild yes, from `data/raw` with `load.py --snapshot 2026-10-31`, no ingest. Change to item 4.3: the overstated sentence is also fixed in the two stage 5 figure footers (plotting code edited before the rebuild). See the implementation record at the end.

**Purpose:** a public-facing README that a recruiter, an engineer and a petroleum engineer can read in a few minutes and trust, final figures, and a wording-only consistency pass over `reports/findings.md` and the docs. No new analysis, model, fit, rule, parameter or number.

**Inputs (read):** `CLAUDE.md`, decisions 1 and 5.15–5.25, `docs/status.md`, `reports/findings.md`, `README.md`, `docs/reviews/code-review.md`, `checks/independent_check.py` and `checks/independent_check_results.csv`, the candidate figures in `reports/figures/`, `reports/eur/eur_percentiles.csv`, `reports/eur/eur_groups.csv`.

## 1. README outline

| # | Section | One line |
|---|---|---|
| — | Title + one-line description | "Decline curve analysis of 1,471 horizontal Vaca Muerta oil wells from public production data: EUR per well, type curves by area, and an out-of-sample test." Then one status line: "Complete for the 2026-10-31 data snapshot." |
| 1 | The question | Decision 1 in two sentences, plus why it matters: public dashboards show production; they do not say how much a well will recover in total or how far to trust such a number. |
| 2 | The answer, in short | Five plain-language bullets, each with its caveat in the same bullet (draft numbers in section 2 below). Terms explained at first use: EUR, P10/P50/P90, lateral, hindcast, pad bootstrap. |
| 3 | Figures | Four figures, each with a one-line "how to read it" (section 3 below). |
| 4 | Method | Seven-stage table (what it does, main output), then one line per key modelling choice: modified hyperbolic Arps, robust log-rate fit on effective time, `Dmin` 8%/yr, 30 effective years and 1 m³/d, fixed `b` for short histories, rejection rules written before fitting, rules decided on data-quality evidence only, hindcast frozen. Each line links to its decision. |
| 5 | Limitations: what this does not show | The list from the prompt's principles, plus: rejected wells are a selection (25.6%, uneven by area and year); E uses holdout uptime; area results are descriptive; one snapshot; no pressure/PVT/completion detail. |
| 6 | How the work was verified | 82 unit tests (counted from the suite), of which the SQL rule tests on synthetic databases built through the real `sql/` files; control totals that fail loudly; byte-identical re-runs; the independent re-computation in `checks/` (17 seeded wells, own code without importing `src/`: EUR from stored parameters within 4e-6 relative, refit EUR within 5e-5); the code review (10 findings, none changing a published number except one funnel cell, F1, explained). What was **not** independently verified: the list in section 4 of the review (stage 1–2 code, evidence scripts, figures, fixed-`b` and type-curve numbers). |
| 7 | Reproduce | Environment, then stages 1–6 in order with run times, with the warning that `load.py` drops the fit and EUR tables. Honest note: `data/raw/` is not versioned and the source changes; a new download is a new snapshot with different numbers. How to check a snapshot against `data/manifest.csv` (`Get-FileHash -Algorithm SHA256` vs the `sha256` column; `load.py` also refuses a mismatch). Saved outputs of this snapshot live in `reports/`. |
| 8 | Repository layout | Updated: adds `checks/`, `docs/reviews/`, `docs/plans/`, `reports/hindcast/`, `tests/`; `notebooks/` described as it is (see question 5). |
| 9 | Data and attribution | Secretaría de Energía, datos.energia.gob.ar, CC-BY 4.0; both datasets with their pages and resource ids; field dictionary at commit `595c090`. |
| 10 | Stack and license | Python 3.13, DuckDB, pandas, NumPy, SciPy, matplotlib (pinned in `requirements.txt`). License line depends on question 1. |

**Order change vs the prompt:** none, except that "Stack and license" merges items 12 and the stack line. The percentile convention gets its own one-line box right under the answer, because the answer is the first place a reader meets P10/P90.

## 2. Draft headline content (all from saved files; full trace goes into `docs/readme_numbers.md`)

- **EUR per 1,000 m, all areas** (1,094 accepted wells): P10 98,658 / P50 57,195 / P90 30,432 m³, intervals [93,222–102,167] / [55,467–58,639] / [28,154–32,107]. Per well, not normalized: P50 134,677 m³. Caveat: EUR grows less than proportionally with lateral (within-area elasticity 0.77, 0.65–0.88), so per-1,000 m figures favour short laterals. [`eur_percentiles.csv`, findings stage 5]
- **By area:** P50 per 1,000 m from 42,280 (Coirón Amargo Sur Oeste) to 63,408 (Bajada del Palo Oeste); Loma Campana 62,168 [58,979–65,074]. Why not like-for-like: different lateral mixes (median 2,107 to 3,000 m), start years (2021+ share 45% to 94%) and history lengths; rejected share differs by area. No ranking of areas, no claim about rock or operator.
- **Hindcast (12 hidden months, 633 wells, 237 pads):** median ln(F/A) −0.046 [−0.077, −0.008] on actual producing days (E), i.e. about 4–5% under-forecast, concentrated in wells with 24–47 months of history; aggregate −4.3%. Per-well scatter: median |ln(F/A)| 0.211, i.e. a typical well is off by a factor of about 1.23 either way, the same as a flat "last rate continues" benchmark (0.210 on the 612 common wells) — the model removes the benchmark's bias (+0.108), not the scatter. On calendar time (V, full uptime) the model over-forecasts (+0.051, aggregate +8.8%), and without wells shut in during the holdout V is unbiased (−0.001): downtime, not decline.
- **EUR revision:** adding the 12 months moves the median well's EUR by +0.6% (median R +0.006 [0.000, +0.016]), less than the 20-year-horizon and `Dmin` effects; more in 24–47 month wells and much more (+0.089) where a fixed `b` is replaced by a fitted one. Stability, not accuracy.
- **Not tested:** the late decline and years 12+ of the 30-year EUR (the median well's EUR is about half forecast, 0.49); one holdout year; no 2024–2025 wells; the youngest wells (12–23 months, fixed `b`) are not in the base hindcast set.

## 3. Figures

Embedded (existing files, unchanged):
1. `stage5_eur_by_group.png` — EUR per 1,000 m by group with P10/P50/P90 and bootstrap intervals. Reading guide: each dot is a well; the spread mixes real differences with forecast error.
2. `stage6_cumulative.png` — sum of 12 hidden months, actual vs model and benchmark, E and V. Reading guide: the black line is what happened; blue solid (model, E) is just under it.
3. `stage6_error_by_history.png` — per-well error by history length, model vs benchmark. Reading guide: box = middle half of wells; the model is centred nearer zero, the boxes are as wide.
4. **New, if approved (question 2):** `stage7_eur_per_well_vs_per_1000m.png`. Otherwise `stage6_eur_revision.png`.

Linked, not embedded: `stage5_type_curves.png` (10 panels, too dense for a README), `stage6_eur_revision.png` (if 4 is the new figure), `stage5_eur_vs_lateral.png`, `stage5_sensitivity.png`.

**Proposed new figure (question 2).** `src/report_figures.py`, reading only `reports/eur/eur_percentiles.csv` (sensitivity `base`, population `base`) and `reports/eur/eur_groups.csv`. Two side-by-side dot-and-interval panels, one row per group plus "All areas", same order in both: left P50 EUR per 1,000 m with its 95% interval; right P50 EUR per well with its interval; median lateral printed next to each group label. It shows directly why areas are not like-for-like: the ordering changes when you stop normalizing. Footer: units, percentile convention, the 0.77 elasticity caveat, 164941 excluded from per-1,000 m, attribution, snapshot. It reuses the existing plotting style helper, fails loudly if any group row is missing or duplicated, and is checked byte-stable over two runs. Test `tests/test_report_figures.py`: the row selection on a small synthetic CSV (right rows picked, a missing group raises). Added to *Commands* in `CLAUDE.md`.

## 4. Consistency pass: what I found in `reports/findings.md` (wording only, no number changes)

No number looked wrong. Proposed wording fixes:
1. **Opening:** findings starts directly with stage 3. Add a 5-line "Headline" block after the conventions, with the same numbers and caveats as the README answer, each pointing to its section (question 4).
2. **Stage 4, Flags:** "638 of its 811 wells have accepted fits" (full-history fit) sits next to stage 6's 633 (truncated fit). Add "on the full-history fit; stage 6 uses acceptance on the truncated fit (633)".
3. **Stage 5, Uncertainty:** "Stage 6 (hindcast) quantifies the forecast error" overstates what stage 6 did; stage 6 itself says the share of the EUR spread that is forecast error is not measured. Reword to "Stage 6 measures the 12-month forecast error, not the error of the 30-year EUR." (Same phrase in decision 5.16 and in two figure footers; I would fix only findings and 5.16, and leave the figures, which must stay byte-identical.)
4. **Stage 3, Hypotheses (Loma Campana and the GOR threshold):** still in future tense ("the sensitivity runs at 356 and 900 … will show it"). Stage 5 findings report the GOR sensitivity for all areas only, although CLAUDE.md says to report Loma Campana first. Options: (a) wording only, "stage 5 reports the GOR sensitivity for all areas; the Loma Campana rows are in `eur_sensitivity.csv`"; (b) also quote the Loma Campana ratios from that file (a number from a saved output, but new in findings). Question 6.
5. **Stage 4, Uncertainty:** "must be propagated in stage 5" → "is propagated in stage 5 (fixed-`b` section)". Tense only.
6. **Stage 3, Hypotheses (2026-07 condensate artefact):** findings correctly says it is not a saved output; `CLAUDE.md` *Known pitfalls* states it as fact with counts. The README will not mention it. No change proposed, flagged only.
7. **Section order:** Stage 6 "Needs additional data" comes after the EUR revision sub-section, so it reads as part of it. Move the EUR-revision sub-section after it, or add "(whole stage 6)" to the heading. I propose the heading note (smaller diff).
8. **Decision 1** still says "36 producing months to enter the hindcast"; 5.9 replaced it (24 usable). The README will use 5.9. I propose a one-line pointer in decision 1 ("superseded by 5.9 rule 2"), no other change.

Also noted, not changed: in `stage6_eur_revision.png` the `Dmin` 5% line (0.040) is hidden under the `Dmin` 10% line (0.041). Cosmetic; changing it would break byte-identity of a stage 6 output.

## 5. Checks

- Every README number and claim traced in `docs/readme_numbers.md` (number, value, file and column/row filter, matching findings sentence; derived values with the arithmetic).
- All README relative links resolve to existing files, and none is git-ignored (`.gitignore` ignores `data/raw/*`, `data/processed/*`, `docs/prompts/`; the README will not link into them, only to `data/manifest.csv`).
- SHA-256 of every file under `reports/` (and `checks/independent_check_results.csv`) before and after my work: all byte-identical, the new figure being the only addition.
- New figure generated twice, same hash.
- Unit tests at the end.
- After README approval: `docs/status.md` and `CLAUDE.md` *Current status* to "stages 1–7 done".

## 6. Open questions

1. **License.** The repository has **no LICENSE file**, so the code is currently "all rights reserved" by default. Options: **MIT** (recommended: short, permissive, common for portfolio code), Apache-2.0 (permissive, explicit patent grant, longer), or no license (others may read but not reuse). The CC-BY 4.0 of the data is separate and stays in the attribution section either way. Your choice.
2. **New figure** (section 3): yes or no? I recommend yes; it is the one message the existing figures don't show at a glance.
3. **Barrels.** Show m³ only, or add barrels once in the answer (e.g. P50 per well 134,677 m³ ≈ 847,000 bbl, at 6.2898 bbl/m³, arithmetic in `readme_numbers.md`)? I recommend adding them once, in parentheses, for readers used to bbl.
4. **Headline block at the top of findings.md** (item 4.1): yes or no?
5. **`notebooks/`** contains only `.gitkeep`. Describe it in the layout as "empty: everything runs from `src/`", or leave it out of the layout? I recommend the former.
6. **Loma Campana GOR sensitivity** (item 4.4): option (a) wording only, or (b) also quote its ratios?
7. **Run times / full rebuild.** Known run times: type curves ~6 min, hindcast ~3 min, fit evidence ~15 min, evidence scripts ~1 min; `ingest`, `load`, `profile_data` and `fit` have no recorded time. I can do one full rebuild from the raw files (stages 2–6, roughly 30–40 min) to time each step and confirm all report files come out byte-identical, which would make the "Reproduce" section first-hand. Recommended, but optional.

## Implementation record (2026-12-01)

- **Baseline:** SHA-256 of all 150 files under `reports/` plus `checks/independent_check_results.csv`, taken before any code edit. The two `post_shutin_*.png` files had already been moved out by the author and are not in it.
- **Code edits before the rebuild:** the footer string in `src/type_curves.py` (`figures`, variable `spread`); new `src/report_figures.py` and `tests/test_report_figures.py` (5 tests).
- **Rebuild** from `data/raw/` with `load.py --snapshot 2026-10-31`, then `profile_data`, `fit`, `fit_evidence`, `type_curves`, `eur_evidence`, `lateral_quality`, `hindcast_evidence`, `run_hindcast`, `report_figures`, `checks/independent_check.py`. All exited 0. Seconds: 22, 59, 38, 171, 210, 14, 4, 14, 216, 4, 6 (about 13 min). `ingest.py` was not run.
- **Hashes after the rebuild:** 148 of the 150 baseline files byte-identical. Changed: `reports/figures/stage5_eur_by_group.png` and `reports/figures/stage5_type_curves.png` (expected), and `reports/findings.md` (edited by hand in this stage). New: `reports/figures/stage7_eur_per_well_vs_per_1000m.png`, byte-identical over two runs.
- **The two PNGs differ only in the footer:**
  - re-running `type_curves.py` with the old footer string reproduced both baseline hashes exactly; restoring the new string reproduced the post-rebuild hashes of every file;
  - pixel comparison, old vs new, same image size: `stage5_eur_by_group.png` differs only in rows 773–787 of 820, `stage5_type_curves.png` only in rows 1,412–1,426 of 1,459, i.e. the second footer line.
- **Tests:** 87, all pass. README links: all relative links resolve, none into a git-ignored path.
