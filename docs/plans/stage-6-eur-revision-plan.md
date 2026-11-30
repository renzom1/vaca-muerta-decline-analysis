# Stage 6 addendum plan: EUR revision when 12 months are added

**Status:** proposal, 2026-11-30. Nothing is computed until the author approves. The model and every rule stay frozen, and no existing output may change.

## Question

How much does a well's EUR estimate move when the last 12 months of history (2025-09 … 2026-08) are hidden?

**What it is and is not**, stated in the decision, the findings and the figure note:
- It measures the **stability** of the EUR estimate: how consistent the model is when it sees more data.
- It is **not accuracy** against the true ultimate recovery, which is unknown. A method can be stable and biased.
- Both fits share all data up to T − 12, so revisions are **correlated by construction** and understate the uncertainty of a truly independent estimate.
- The 12 added months reach only the early decline. The late decline (`Dmin`, `b` beyond the data, the horizon) stays an assumption in both fits.

## Definitions (fixed before computing)

All volumes use the 5.15 EUR definition: horizon 30 effective years from first production, economic limit 1 m³/d, `tef` = days in the month.

Notation: τ is effective months since first production.
- τ_t is the end of the truncated usable history (end of 2025-08).
- τ_f is the end of the full usable history: τ_t plus the holdout's **actual** effective days. For the hindcast set the usable history ends at T (no re-frac or long shut-in, 5.9).
- H is the horizon.

**The two EUR values:**
1. **EUR_trunc = O_t + F_t[τ_t → H]**
   - O_t is observed oil up to the end of the truncated usable history.
   - F_t is the truncated fit's forecast (the stage 6 truncated fit, frozen rules).
2. **EUR_full = O_f + F_f[τ_f → H]**
   - This is the stage 5 EUR of the same well: `well_eur`, sensitivity "base", read without recomputation.
   - The same `model_version` is checked on both fits.
   - **Control:** O_f = O_t + A_h, where A_h is actual holdout oil.

**Revision:** R = ln(EUR_full / EUR_trunc). Positive means the EUR went up when the 12 months were added.

**Decomposition, additive in volume.** Splitting F_t at τ_f gives

EUR_full − EUR_trunc = **(A_h − F_t[τ_t → τ_f])** + **(F_f[τ_f → H] − F_t[τ_f → H])**.

- **Holdout term:** F_t[τ_t → τ_f] is exactly the E forecast of the volume hindcast (5.20). This term repeats the 12-month test in EUR units.
- **Tail term:** both fits forecast the **same effective-time window**, so it isolates how much the long-term extrapolation changes when the fit sees 12 more months.
- **Reported as shares of EUR_trunc,** d_hold + d_tail = EUR_full / EUR_trunc − 1, which reconciles to a tolerance per well (control total).
- **Also a tail-only log ratio:** R_tail = ln(F_f[τ_f→H] / F_t[τ_f→H]).

**Why the tail term is reported separately:**
- The holdout term is mostly the already-measured 12-month error, and it is small against a 30-year EUR.
- The tail term is the part of the EUR that rests on extrapolation, so it shows whether the long-term estimate is stable.
- A small total revision could hide a large tail revision offset by the holdout term, or the reverse.

**Summaries, as in 5.22:**
- **Bias:** the median R (headline) and the aggregate revision ΣEUR_full / ΣEUR_trunc − 1.
- **Spread:** the interquartile range, q10 / q90 (error-style labels; P10 / P90 stay for EUR) and the median |R|.
- **The same for R_tail,** plus the median d_hold and d_tail.
- **Why the median log ratio:**
  - it is symmetric for up and down revisions and scale-free;
  - it is robust to a few wells with tiny EUR_trunc, where ratios explode;
  - the aggregate gives the volume-weighted view.
- **Intervals:** 95% pad bootstrap (5,000 draws, stage 6 seed with new stream keys, 100 m pads).
- **Cells:** interpreted from 20 wells, with well and pad counts shown (5.23).

## Populations and breakdowns

**Headline:** accepted on the truncated fit (5.24), base set of 811.

**Also reported:**
- all hindcast wells;
- **accepted on both fits.** This uses the full-history `well_fit.accepted`, only to define a comparison population, never as hindcast acceptance (5.9 rule 5);
- accepted without the `b` = 0 flag (truncated flag);
- with and without wells shut in during the holdout;
- **the 18–23 stratum** of the 18-month set, separately. There `b` is fixed at 1.06 in the truncated fit and free in the full fit (30–35 usable months), so its revision also contains a change of `b` mode, and that is stated.

**Breakdowns:** usable months before the holdout, area groups (5.16) and start year (single years and bands).

**Next to the stage 5 spread, as a description only:** q90 − q10 of R per group against ln(P10/P90) of EUR per 1,000 m. No claim is made about how much of the stage 5 spread is error.

## Deliverables and checks (after OK)

**Deliverables:**
- **Decision 5.25** and its parameters, all post-fit and added to `POST_FIT_DECISIONS`:
  - `eur_revision_headline_population` = `accepted_truncated`;
  - `eur_revision_reconcile_tol_m3` (decomposition tolerance).
  - Every other value is reused from 5.13, 5.15 and 5.20–5.24.
- **Code:** `hindcast.eur_revision(...)` (pure), and a step in `run_hindcast.py` that writes **new** files only.
- **Outputs:**
  - `reports/hindcast/eur_revision_wells.csv`, `eur_revision_summary.csv`, `eur_revision_vs_eur_spread.csv` (and the same tables in the database);
  - the figure `stage6_eur_revision.png`: R and R_tail by history bin, with units, the sign convention and the attribution.
- **Tests:**
  - a synthetic well following the model exactly gives R ≈ 0 and R_tail ≈ 0;
  - the sign convention;
  - the decomposition adds up.
- **Docs:** a findings subsection (Observations / Inferences / Uncertainty), `docs/status.md`, CLAUDE.md and the README.

**Control totals (fail loudly):**
- wells with both EUR values = wells in each population;
- O_f − O_t = A_h for every well;
- the decomposition reconciles within the tolerance;
- the holdout term equals the stored E hindcast volumes;
- every existing stage 2–6 file is byte-identical;
- re-runs are identical;
- all tests pass.
