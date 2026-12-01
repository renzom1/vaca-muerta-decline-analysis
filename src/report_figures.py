"""Stage 7 (report): summary figure drawn from saved CSVs only.

Run from the repository root, after src/type_curves.py:

    .venv\\Scripts\\python src\\report_figures.py

Reads reports/eur/eur_percentiles.csv, reports/eur/eur_groups.csv, reports/eur/gate2_lateral_linearity.csv,
reports/fit/well_fit.csv (snapshot date only) and data/manifest.csv (source dates). It opens no database,
recomputes nothing and writes one figure:

    reports/figures/stage7_eur_per_well_vs_per_1000m.png

P50 EUR per 1,000 m of lateral next to P50 EUR per well, by group (5.16), base population (accepted fits,
5.15), with the stored 95% bootstrap intervals (5.18). It is descriptive: it shows that the order of the
groups depends on normalization, and it is not a ranking of areas.

Percentile convention (CLAUDE.md): P10 is the HIGH case, P90 the LOW case.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
EUR_DIR = REPO_ROOT / "reports" / "eur"
FIT_DIR = REPO_ROOT / "reports" / "fit"
MANIFEST = REPO_ROOT / "data" / "manifest.csv"
FIG_NAME = "stage7_eur_per_well_vs_per_1000m"
ALL = "All areas"
METRICS = ("eur_per_1000m_m3", "eur_m3")


def select_rows(pct: pd.DataFrame, groups: list[str]) -> pd.DataFrame:
    """Base sensitivity, base population, one row per (group, metric) for every group and "All areas".

    Fails loudly if a row is missing or duplicated, or if the CSV has a group not in `groups`.
    """
    sel = pct.loc[pct.sensitivity.eq("base") & pct.population.eq("base") & pct.metric.isin(METRICS)]
    expected = set(groups) | {ALL}
    extra = set(sel.group) - expected
    if extra:
        raise ValueError(f"groups in eur_percentiles.csv not in eur_groups.csv: {sorted(extra)}")
    counts = sel.groupby(["group", "metric"]).size()
    for g in expected:
        for m in METRICS:
            n = int(counts.get((g, m), 0))
            if n != 1:
                raise ValueError(f"expected exactly 1 base row for ({g}, {m}), found {n}")
    for col in ("P50", "P50_lo", "P50_hi", "wells", "median_lateral_m"):
        if sel[col].isna().any():
            raise ValueError(f"missing {col} in a base row")
    if not ((sel.P50_lo <= sel.P50) & (sel.P50 <= sel.P50_hi)).all():
        raise ValueError("a P50 lies outside its own bootstrap interval")
    return sel.sort_values(["group", "metric"]).reset_index(drop=True)


def plot_order(sel: pd.DataFrame) -> list[str]:
    """Groups by P50 per 1,000 m, highest first (tie-breaker: name); "All areas" first and "Other" last."""
    per_m = sel.loc[sel.metric.eq(METRICS[0]) & ~sel.group.isin([ALL, "Other"])]
    named = per_m.sort_values(["P50", "group"], ascending=[False, True]).group.tolist()
    tail = ["Other"] if (sel.group == "Other").any() else []
    return [ALL] + named + tail


def attribution() -> str:
    snap = str(pd.read_csv(FIT_DIR / "well_fit.csv", usecols=["snapshot_date"]).snapshot_date.iloc[0])[:10]
    man = pd.read_csv(MANIFEST)
    man = man.loc[man.downloaded_at.str[:10].eq(snap)]
    prod = man.loc[man.source.eq("production")]
    frac = man.loc[man.source.eq("fracture")]
    if len(prod) != 1 or len(frac) != 1:
        raise ValueError(f"manifest must have exactly one production and one fracture row for snapshot {snap}")
    return ("Source: Secretaría de Energía, datos.energia.gob.ar (CC-BY 4.0). "
            f"Snapshot {snap}: production file modified {prod.source_last_modified.iloc[0][:10]}, "
            f"Adjunto IV modified {frac.source_last_modified.iloc[0][:10]}.")


def elasticity_note() -> str:
    lin = pd.read_csv(EUR_DIR / "gate2_lateral_linearity.csv")
    pooled = lin.loc[lin.scope.str.startswith("pooled")].iloc[0]
    areas = lin.loc[~lin.scope.str.startswith("pooled")]
    below = int((areas.hi95 < 1).sum())
    return (f"Per 1,000 m assumes EUR scales linearly with lateral; measured within-area elasticity "
            f"{pooled.elasticity:.2f} ({pooled.lo95:.2f}-{pooled.hi95:.2f}), {below} of {len(areas)} areas below 1, "
            "so per-1,000 m figures favour short laterals.")


def draw(sel: pd.DataFrame, order: list[str], note: str, source: str) -> Path:
    from profile_data import INK, INK_2, MUTED, SERIES, finish, setup_style
    setup_style()
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.2), sharey=True)
    y = list(range(len(order)))[::-1]
    lateral = sel.loc[sel.metric.eq(METRICS[0])].set_index("group").median_lateral_m
    titles = {METRICS[0]: "P50 EUR per 1,000 m of lateral (m³)", METRICS[1]: "P50 EUR per well (m³), not normalized"}
    for ax, metric, colour in zip(axes, METRICS, (SERIES[0], SERIES[1])):
        d = sel.loc[sel.metric.eq(metric)].set_index("group").loc[order]
        for yi, (g, r) in zip(y, d.iterrows()):
            c = INK if g == ALL else colour
            ax.plot([r.P50_lo, r.P50_hi], [yi, yi], color=c, lw=2.2, solid_capstyle="butt")
            ax.plot([r.P50], [yi], "o", color=c, ms=6)
            ax.text(r.P50_hi, yi + 0.22, f" {r.P50:,.0f}  n={int(r.wells)}", fontsize=7, color=INK_2, va="bottom")
        ax.set_title(titles[metric], loc="left", fontsize=10)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.grid(axis="y", visible=False)
        lo, hi = d.P50_lo.min(), d.P50_hi.max()
        ax.set_xlim(lo - 0.08 * (hi - lo), hi + 0.30 * (hi - lo))
    labels = [f"{g}  (median lateral {lateral[g]:,.0f} m)" for g in order]
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(labels, fontsize=8)
    axes[0].tick_params(axis="y", length=0)
    return finish(fig, FIG_NAME, "Same wells, two yardsticks: P50 EUR per 1,000 m and per well, by area group",
                  source, note)


def main() -> int:
    pct = pd.read_csv(EUR_DIR / "eur_percentiles.csv", dtype={"excluded_lateral_unverified": str})
    groups = pd.read_csv(EUR_DIR / "eur_groups.csv").group.tolist()
    groups = [g for g in groups if g != ALL]
    sel = select_rows(pct, groups)
    order = plot_order(sel)
    excl = sel.loc[sel.metric.eq(METRICS[0]), "excluded_lateral_unverified"].dropna()
    excl_ids = ", ".join(sorted({i.strip() for s in excl for i in re.split(r"[;,\s]+", s) if i.strip()}))
    note = ("Descriptive, not a ranking of areas: groups differ in lateral mix, start years, history length and rejected "
            "share (eur_groups.csv). Base population (accepted fits, 5.15); dot = P50, bar = 95% bootstrap interval of "
            "P50 (5.18).\nP50 = median; P10 = high case, P90 = low case. EUR is a production-data forecast "
            "(30 effective years, 1 m³/d), not a reserves estimate. " + elasticity_note()
            + f"\nLateral unverified (5.19), excluded from the per-1,000 m panel only: {excl_ids or 'none'}. "
            "Groups: areas with >= 25 accepted wells (5.16); the rest pooled as Other.")
    path = draw(sel, order, note, attribution())
    print(f"wrote {path.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
