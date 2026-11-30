# Proposal: flag laterals that production contradicts (not applied)

**Status:** proposed 2026-11-27. **Approved 2026-11-30 as option A**, plus a per-well variant without the flagged wells. Recorded as decision 5.19 and implemented in `sql/17_lateral_flag.sql`. In the implemented rule the pad median counts only laterals valid under 5.1.

**Evidence:** `src/lateral_quality.py`, which writes `reports/eur/quality_*.csv`; summary in `reports/findings.md`, Stage 5, Observations and Uncertainty. The proposal is judged on data consistency only. Its effect on EUR was not computed and will not be used to decide.

## What the check shows

- `idpozo` 164941 (Bajada del Palo Oeste) has the highest first-year oil per 1,000 m of the 1,471 wells, at 7.1 robust standard deviations above the median on the log scale.
- Its **absolute** first-year oil (182,096 m³) is also the highest, so the anomaly is not only a matter of dividing by a short lateral.
- Its 1,116 m lateral is 43% of its pad median (2,620 m).
- Two pad neighbours produce with no Adjunto IV record.
- The other wells above 3 robust standard deviations (164127 at 3.3, 162246 at 3.1) have laterals consistent with their stage counts and pad medians.

## Proposed rule (would be 5.19)

**Flag "lateral unverified"** when **both** of these hold:
1. first-year oil per 1,000 m (model-free) is more than **3 robust standard deviations** above the fit-universe median on the log scale;
2. the lateral is below **60% of the median lateral of its pad** (wellheads within 100 m, wells with an Adjunto IV record).

In this snapshot only 164941 meets both.

**Treatment options:**
- **A (recommended):** keep the well in every per-well result (EUR per well, rejected/accepted counts, populations). Exclude it from **per-1,000 m** statistics and type curves, and list it by name. Its lateral is the doubtful quantity, and normalization is the only place the lateral enters.
- **B:** also exclude it from per-well EUR statistics, on the grounds that its volumes may include production of pad neighbours. This assumes a volume error that public data cannot confirm.
- **C:** no rule; keep the well, with the current note in findings.

Both thresholds would go into `analysis_params` under 5.19. The flag would be computed in SQL from `well_summary` and coordinates, like the other universe flags.
