"""Stage 3 (profile), phase A: export the evidence for decisions 5.1-5.x.

Run from the repository root, after src/load.py:

    .venv\\Scripts\\python src\\profile_data.py

Read-only by design (stage 3 plan, adjustment 1): it opens
data/processed/vaca_muerta.duckdb read-only, exports the evidence views built by
sql/11_profile_evidence.sql to reports/profile/, computes distributions that
need statistics (quantiles, density valleys, bootstrap), and draws the figures
in reports/figures/stage3_*.png. It applies no rule: every TBD threshold is
proposed at gate 2 and, once approved, lives in config/analysis_params.csv.

Percentile convention (CLAUDE.md): P10 is the HIGH case (90th percentile of the
values), P90 the LOW case (10th percentile).
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import gaussian_kde  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "profile"
FIG_DIR = REPO_ROOT / "reports" / "figures"

# Evidence settings (descriptive grids and sampling, not rules).
SEED = 20261103
N_RANDOM_SAMPLE = 24
N_ANOMALOUS_BY_FLAGS = 6
N_ANOMALOUS_BY_LATE_PEAK = 6
COHORTS = [(2013, 2016), (2017, 2019), (2020, 2022), (2023, 2026)]
GOR_WINDOWS = (3, 6, 12)
GOR_CANDIDATE_THRESHOLDS = (300, 356, 450, 588, 700, 900, 1200, 1500, 3000)  # m3/m3; 3000 ~ density valley
GOR_REFERENCE_LINES = {356: "≈2,000 scf/bbl", 588: "≈3,300 scf/bbl"}
GOR_SENSITIVITY_MARGIN = 0.25
LATERAL_MIN_OPTIONS = (1, 100, 300, 500, 1000)          # m; 1 = "any positive"
LATERAL_MAX_OPTIONS = (4000, 4500, 5000, None)          # m; None = no upper bound
PROXY_MIN_LATERAL_M = 1000   # stand-in population for the P10/P90 stability proxy
BOOTSTRAP_B = 2000
STABILITY_SAMPLE_SIZES = (5, 10, 15, 20, 25, 30, 40, 60, 80, 100)
STABILITY_MIN_AREA_WELLS = 60
MIN_WELL_OPTIONS = (10, 15, 20, 25, 30)
TEF_FRACTION_BINS = [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0 + 1e-9, np.inf]
TEF_FRACTION_LABELS = ["[0, 0.10)", "[0.10, 0.25)", "[0.25, 0.50)", "[0.50, 0.75)",
                       "[0.75, 0.90)", "[0.90, 1.00]", "> 1.00"]

# Reference palette (dataviz skill, light mode).
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
SURFACE = "#fcfcfb"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]


# --------------------------------------------------------------------------- helpers


def connect() -> duckdb.DuckDBPyConnection:
    if not DB_PATH.exists():
        raise SystemExit(f"{DB_PATH} not found: run src/load.py first")
    return duckdb.connect(str(DB_PATH), read_only=True)


def df(con, sql: str, params=None) -> pd.DataFrame:
    return con.execute(sql, params or []).df()


def save_csv(frame: pd.DataFrame, name: str) -> Path:
    path = OUT_DIR / f"{name}.csv"
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    return path


def setup_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": AXIS, "axes.labelcolor": INK_2, "axes.titlecolor": INK,
        "axes.titlesize": 10, "axes.labelsize": 9, "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.6, "axes.axisbelow": True, "axes.spines.top": False,
        "axes.spines.right": False, "xtick.color": MUTED, "ytick.color": MUTED,
        "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
        "legend.frameon": False, "font.family": "sans-serif",
        "font.sans-serif": ["Segoe UI", "DejaVu Sans", "Arial"], "lines.linewidth": 2,
    })


def plain_log_ticks(ax) -> None:
    """Plain numbers on a log y axis (10, 30, 100) instead of 3x10^1."""
    from matplotlib.ticker import FuncFormatter, NullFormatter
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.4g}"))
    ax.yaxis.set_minor_formatter(NullFormatter())


def finish(fig, name: str, title: str, attribution: str, note: str | None = None) -> Path:
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    # Footer BELOW the figure (va="top" at y=0): bbox_inches="tight" extends the
    # canvas to include it, so it can never collide with axis labels.
    footer = attribution if note is None else f"{note}\n{attribution}"
    fig.text(0.01, -0.01, footer, ha="left", va="top", fontsize=7, color=MUTED)
    path = FIG_DIR / f"{name}.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def attribution_text(con) -> str:
    snap = df(con, "SELECT source, snapshot_date, source_last_modified FROM snapshot_log")
    prod = snap.loc[snap.source == "production"].iloc[0]
    frac = snap.loc[snap.source == "fracture"].iloc[0]
    return ("Source: Secretaría de Energía, datos.energia.gob.ar (CC-BY 4.0). "
            f"Snapshot {prod.snapshot_date:%Y-%m-%d}: production file modified "
            f"{str(prod.source_last_modified)[:10]}, Adjunto IV modified {str(frac.source_last_modified)[:10]}.")


# --------------------------------------------------------------------------- 1. exports


def export_views(con) -> list[str]:
    views = [r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_type = 'VIEW' AND table_name LIKE 'ev\\_%' ESCAPE '\\' ORDER BY table_name").fetchall()]
    for v in views:
        if v == "ev_candidate_wells":
            continue  # well-level; summarized elsewhere (too wide to be useful as a report)
        save_csv(df(con, f"SELECT * FROM {v}"), v)
    return views


# --------------------------------------------------------------------------- 2. lateral (5.1)


def lateral_evidence(con, cand: pd.DataFrame, attribution: str) -> dict:
    lat = cand.loc[cand.longitud_rama_horizontal_m.notna()].copy()
    lat["suffix_group"] = lat.sigla_suffix.map({"h": "(h)", "d": "(d)"}).fillna("other / none")

    q = (lat.groupby("suffix_group").longitud_rama_horizontal_m
         .describe(percentiles=[0.01, 0.05, 0.1, 0.5, 0.9, 0.95, 0.99]).reset_index())
    q.insert(2, "n_zero", lat.groupby("suffix_group").longitud_rama_horizontal_m
             .apply(lambda s: int((s == 0).sum())).values)
    save_csv(q, "lateral_quantiles_by_suffix")

    # Options for the lower / upper bound: wells kept, and (h) wells lost (adjustment 4).
    rows = []
    for lo in LATERAL_MIN_OPTIONS:
        for hi in LATERAL_MAX_OPTIONS:
            ok = cand.longitud_rama_horizontal_m >= lo
            if hi is not None:
                ok &= cand.longitud_rama_horizontal_m <= hi
            h = cand.sigla_suffix == "h"
            rows.append({
                "lateral_min_m": lo, "lateral_max_m": hi if hi is not None else "none",
                "candidate_wells": len(cand), "wells_kept": int(ok.sum()),
                "wells_excluded": int((~ok).sum()),
                "excluded_no_record": int(cand.longitud_rama_horizontal_m.isna().sum()),
                "excluded_zero": int((cand.longitud_rama_horizontal_m == 0).sum()),
                "excluded_below_min_gt0": int(((cand.longitud_rama_horizontal_m > 0)
                                               & (cand.longitud_rama_horizontal_m < lo)).sum()),
                "excluded_above_max": int((cand.longitud_rama_horizontal_m > hi).sum()) if hi else 0,
                "h_wells": int(h.sum()), "h_wells_kept": int((ok & h).sum()),
                "h_wells_lost": int((~ok & h).sum()),
                "h_wells_lost_no_record": int((h & cand.longitud_rama_horizontal_m.isna()).sum()),
                "d_wells_kept": int((ok & (cand.sigla_suffix == "d")).sum()),
            })
    opts = pd.DataFrame(rows)
    save_csv(opts, "lateral_threshold_options")

    # Figure: lateral distribution by sigla suffix (small multiples, shared x).
    groups = ["(h)", "(d)", "other / none"]
    fig, axes = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
    bins = np.arange(0, 5300, 100)
    for ax, g, color in zip(axes, groups, SERIES[:3]):
        s = lat.loc[lat.suffix_group == g, "longitud_rama_horizontal_m"]
        ax.hist(s[s > 0], bins=bins, color=color, edgecolor=SURFACE, linewidth=0.6)
        ax.set_title(f"sigla suffix {g}: {len(s):,} wells with a fracture record; "
                     f"{int((s == 0).sum()):,} report lateral = 0 (not drawn)", loc="left")
        ax.set_ylabel("wells")
    axes[-1].set_xlabel("Lateral length, longitud_rama_horizontal_m (m), earliest job (provisional rule C)")
    finish(fig, "stage3_lateral_by_suffix",
           "Vaca Muerta candidate wells: lateral length by sigla suffix", attribution,
           "Candidate wells: Vaca Muerta, SHALE, first producing month from 2013. "
           "sigla suffix is corroborating evidence only ((h) horizontal, (d) directional by naming practice).")
    return {"lateral_options": opts}


# --------------------------------------------------------------------------- 3. GOR (5.2)


def density_extrema(values: np.ndarray) -> tuple[list[float], list[float]]:
    """Modes and valleys of a 1-D KDE (on log10 values)."""
    kde = gaussian_kde(values)
    grid = np.linspace(values.min(), values.max(), 600)
    dens = kde(grid)
    d1 = np.diff(dens)
    modes = [grid[i + 1] for i in range(len(d1) - 1) if d1[i] > 0 >= d1[i + 1]]
    valleys = [grid[i + 1] for i in range(len(d1) - 1) if d1[i] < 0 <= d1[i + 1]]
    return modes, valleys


def gor_evidence(con, cand: pd.DataFrame, attribution: str) -> None:
    cols = {n: f"gor_first{n}_m3_per_m3" for n in GOR_WINDOWS}

    quant_rows, extrema_rows, sens_rows = [], [], []
    for n, c in cols.items():
        s = cand[c].dropna()
        s = s[s > 0]
        quant_rows.append({"window_producing_months": n, "wells": len(s),
                           **{f"q{int(p * 100):02d}": float(np.quantile(s, p))
                              for p in (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)}})
        modes, valleys = density_extrema(np.log10(s.values))
        extrema_rows.append({"window_producing_months": n, "wells": len(s),
                             "modes_m3_per_m3": "; ".join(f"{10 ** m:,.0f}" for m in modes),
                             "valleys_m3_per_m3": "; ".join(f"{10 ** v:,.0f}" for v in valleys)})
        for t in GOR_CANDIDATE_THRESHOLDS:
            lo, hi = t * (1 - GOR_SENSITIVITY_MARGIN), t * (1 + GOR_SENSITIVITY_MARGIN)
            sens_rows.append({
                "window_producing_months": n, "threshold_m3_per_m3": t,
                "threshold_scf_per_bbl": round(t * 5.615), "wells_with_gor": len(s),
                "oil_window_wells": int((s <= t).sum()), "gas_window_wells": int((s > t).sum()),
                "oil_share": round(float((s <= t).mean()), 3),
                f"wells_switching_if_threshold_moves_pm{int(GOR_SENSITIVITY_MARGIN * 100)}pct":
                    int(((s > lo) & (s <= hi)).sum()),
                "oil_wells_if_threshold_minus": int((s <= lo).sum()),
                "oil_wells_if_threshold_plus": int((s <= hi).sum()),
            })
    save_csv(pd.DataFrame(quant_rows), "gor_quantiles")
    save_csv(pd.DataFrame(extrema_rows), "gor_density_modes_valleys")
    save_csv(pd.DataFrame(sens_rows), "gor_threshold_sensitivity")

    # Window agreement: wells with all three windows defined.
    full = cand.dropna(subset=list(cols.values()))
    agree = []
    for t in GOR_CANDIDATE_THRESHOLDS:
        k = {n: full[c] <= t for n, c in cols.items()}
        agree.append({"threshold_m3_per_m3": t, "wells_with_all_windows": len(full),
                      "differ_3_vs_12": int((k[3] != k[12]).sum()),
                      "differ_6_vs_12": int((k[6] != k[12]).sum()),
                      "differ_3_vs_6": int((k[3] != k[6]).sum())})
    save_csv(pd.DataFrame(agree), "gor_window_agreement")

    # Cross-check with the declared well type (not a rule).
    x = cand.dropna(subset=[cols[6]]).copy()
    x["gor6_band"] = pd.cut(x[cols[6]], [0, 200, 356, 588, 900, 1500, 3000, np.inf],
                            labels=["<200", "200-356", "356-588", "588-900", "900-1500", "1500-3000", ">3000"])
    ct = pd.crosstab(x.gor6_band, x.tipopozo_at_first_production.fillna("(null)")).reset_index()
    save_csv(ct, "gor6_vs_tipopozo")

    # By area (areas with >= 20 wells with a 6-month GOR).
    g = cand.dropna(subset=[cols[6]])
    by_area = (g.groupby("areapermisoconcesion_norm")[cols[6]]
               .agg(wells="count", q10=lambda s: s.quantile(0.1), median="median",
                    q90=lambda s: s.quantile(0.9),
                    share_le_356=lambda s: (s <= 356).mean(), share_le_588=lambda s: (s <= 588).mean(),
                    share_le_900=lambda s: (s <= 900).mean())
               .reset_index().sort_values("median"))
    save_csv(by_area, "gor6_by_area")

    # Figure 1: histograms of log10 GOR, one panel per window.
    fig, axes = plt.subplots(len(GOR_WINDOWS), 1, figsize=(9, 7.5), sharex=True)
    bins = np.linspace(1, 6, 101)
    for ax, (n, c), color in zip(axes, cols.items(), SERIES):
        s = cand[c].dropna()
        s = s[s > 0]
        ax.hist(np.log10(s), bins=bins, color=SERIES[0], edgecolor=SURFACE, linewidth=0.5)
        # Lines are close on a log axis: label the lower one to its left and the
        # upper one to its right so the labels never overlap.
        for k, (t, lab) in enumerate(GOR_REFERENCE_LINES.items()):
            ax.axvline(np.log10(t), color=INK_2, linestyle="--", linewidth=1)
            left = k == 0
            ax.text(np.log10(t), ax.get_ylim()[1] * 0.95,
                    f"{t} m³/m³ ({lab}) " if left else f" {t} m³/m³ ({lab})",
                    fontsize=7, color=INK_2, va="top", ha="right" if left else "left")
        ax.set_title(f"First {n} producing months: {len(s):,} wells", loc="left")
        ax.set_ylabel("wells")
    ticks = [10, 30, 100, 300, 1000, 3000, 10000, 30000, 100000, 300000, 1000000]
    axes[-1].set_xticks(np.log10(ticks), [f"{t:,}" for t in ticks])
    axes[-1].set_xlabel("Cumulative GOR over the window (m³ gas / m³ oil, log scale); dashed lines: candidate thresholds")
    finish(fig, "stage3_gor_hist", "Vaca Muerta candidate wells: cumulative GOR by window", attribution,
           "GOR = sum(prod_gas)·1000 / sum(prod_pet) over producing months (tef > 0 and prod_pet > 0); "
           "prod_gas is in thousand m³. 1 m³/m³ ≈ 5.615 scf/bbl.")

    # Figure 2: GOR by area (areas with >= 20 wells), dots + median tick.
    big = by_area.loc[by_area.wells >= 20, "areapermisoconcesion_norm"].tolist()
    fig, ax = plt.subplots(figsize=(9, 0.32 * len(big) + 1.5))
    rng = np.random.default_rng(SEED)
    for i, area in enumerate(big):
        v = np.log10(g.loc[g.areapermisoconcesion_norm == area, cols[6]].clip(lower=1))
        ax.scatter(v, i + rng.uniform(-0.18, 0.18, len(v)), s=8, color=SERIES[0], alpha=0.45, linewidths=0)
        ax.plot([np.median(v)] * 2, [i - 0.3, i + 0.3], color=INK, linewidth=2)
    for t in GOR_REFERENCE_LINES:
        ax.axvline(np.log10(t), color=INK_2, linestyle="--", linewidth=1)
    ax.set_yticks(range(len(big)), [f"{a} (n={int(by_area.set_index('areapermisoconcesion_norm').wells[a])})"
                                    for a in big])
    ax.set_xticks(np.log10(ticks), [f"{t:,}" for t in ticks])
    ax.set_xlabel("GOR over the first 6 producing months (m³/m³, log scale); black tick = area median")
    ax.grid(axis="y", visible=False)
    finish(fig, "stage3_gor_by_area", "GOR (first 6 producing months) by concession area", attribution,
           "Areas with at least 20 candidate wells with 6 producing months; sorted by median GOR. "
           "Dashed lines: 356 and 588 m³/m³.")


# --------------------------------------------------------------------------- 4. months (5.3)


def month_evidence(con, cand: pd.DataFrame, months: pd.DataFrame, attribution: str) -> None:
    # Rate in a month vs the median rate of its producing neighbours (±2 producing
    # months), by tef fraction: does prod_pet / tef behave in low-tef months?
    m = months.loc[months.is_producing].sort_values(["idpozo", "period_month"]).copy()
    r = m.groupby("idpozo").oil_rate_m3_per_day
    neighbours = pd.concat([r.shift(k) for k in (-2, -1, 1, 2)], axis=1)
    m["neighbour_median_rate"] = neighbours.median(axis=1, skipna=True)
    m["n_neighbours"] = neighbours.notna().sum(axis=1)
    m = m.loc[(m.n_neighbours >= 3) & (m.neighbour_median_rate > 0)]
    m["rate_ratio"] = m.oil_rate_m3_per_day / m.neighbour_median_rate
    m["tef_bin"] = pd.cut(m.tef_fraction, TEF_FRACTION_BINS, labels=TEF_FRACTION_LABELS, right=False)
    m["phase"] = np.where(m.producing_month_number <= 12, "producing months 1-12", "producing months 13+")
    ratio = (m.groupby(["phase", "tef_bin"], observed=True).rate_ratio
             .agg(months="count", q25=lambda s: s.quantile(0.25), median="median",
                  q75=lambda s: s.quantile(0.75),
                  share_outside_0p5_2=lambda s: ((s < 0.5) | (s > 2)).mean())
             .reset_index())
    save_csv(ratio, "tef_fraction_rate_ratio")

    tf = months.loc[months.is_producing, "tef_fraction"]
    tef_dist = (pd.cut(tf, TEF_FRACTION_BINS, labels=TEF_FRACTION_LABELS, right=False)
                .value_counts(sort=False).rename_axis("tef_fraction_bin").reset_index(name="producing_months"))
    tef_dist["share"] = (tef_dist.producing_months / tef_dist.producing_months.sum()).round(4)
    save_csv(tef_dist, "tef_fraction_distribution")

    # Peak timing among wells with >= 12 producing months.
    w = cand.loc[cand.n_producing_months >= 12].copy()
    peak = (w.peak12_producing_month_number.value_counts().sort_index()
            .rename_axis("peak_producing_month_in_first12").reset_index(name="wells"))
    peak["share"] = (peak.wells / peak.wells.sum()).round(4)
    peak["cum_share"] = peak.share.cumsum().round(4)
    save_csv(peak, "peak_month_distribution")

    first = (months.loc[months.producing_month_number == 1, ["idpozo", "oil_rate_m3_per_day"]]
             .rename(columns={"oil_rate_m3_per_day": "month1_rate"}))
    w = w.merge(first, on="idpozo", how="left")
    w["month1_over_peak12"] = w.month1_rate / w.peak12_oil_rate_m3_per_day
    m1 = w.month1_over_peak12.describe(percentiles=[0.1, 0.25, 0.5, 0.75, 0.9]).to_frame("month1_rate_over_peak12_rate")
    save_csv(m1.reset_index().rename(columns={"index": "stat"}), "month1_over_peak_ratio")

    # Figure: rate ratio by tef bin (median and IQR), two phases.
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, phase, color in zip(axes, ["producing months 1-12", "producing months 13+"], SERIES[:2]):
        d = ratio.loc[ratio.phase == phase]
        x = np.arange(len(d))
        ax.vlines(x, d.q25, d.q75, color=color, linewidth=6, alpha=0.35)
        ax.scatter(x, d["median"], color=color, s=40, zorder=3)
        ax.axhline(1, color=INK_2, linewidth=1, linestyle="--")
        ax.set_xticks(x, [f"{b}\nn={n:,}" for b, n in zip(d.tef_bin, d.months)], fontsize=7)
        ax.set_yscale("log")
        plain_log_ticks(ax)
        ax.set_title(phase, loc="left")
        ax.set_xlabel("tef / days in month")
    axes[0].set_ylabel("rate / median rate of ±2 producing neighbours\n(median dot, IQR bar)")
    finish(fig, "stage3_tef_fraction_rate_ratio",
           "Does oil rate per effective day (prod_pet / tef) hold up in low-tef months?", attribution,
           "Candidate wells, producing months with at least 3 producing neighbours. A ratio near 1 means "
           "the tef correction gives a rate consistent with adjacent months.")

    # Figure: peak month distribution.
    fig, ax = plt.subplots(figsize=(8, 3.5))
    ax.bar(peak.peak_producing_month_in_first12, peak.wells, color=SERIES[0], width=0.8)
    for _, row in peak.iterrows():
        ax.text(row.peak_producing_month_in_first12, row.wells, f"{row.share:.0%}", ha="center",
                va="bottom", fontsize=7, color=INK_2)
    ax.set_xticks(range(1, 13))
    ax.set_xlabel("Producing month of the highest oil rate within the first 12 producing months")
    ax.set_ylabel("wells")
    finish(fig, "stage3_peak_month", "When does the oil rate peak?", attribution,
           f"Candidate wells with at least 12 producing months (n={int(peak.wells.sum()):,}); "
           "rate = prod_pet / tef (m³ per effective day).")


def pick_samples(cand: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    pool = cand.loc[(cand.longitud_rama_horizontal_m > 0) & (cand.n_producing_months >= 6)].copy()
    chosen = []
    per_cohort = N_RANDOM_SAMPLE // len(COHORTS)
    for lo, hi in COHORTS:
        c = pool.loc[pool.first_producing_year.between(lo, hi)]
        order = rng.permutation(len(c))
        areas, picks = set(), []
        for i in order:  # first pass: one well per area, for area diversity
            row = c.iloc[i]
            if row.areapermisoconcesion_norm not in areas:
                picks.append(row.idpozo)
                areas.add(row.areapermisoconcesion_norm)
            if len(picks) == per_cohort:
                break
        for i in order:  # top up if the cohort has fewer areas than picks
            if len(picks) == per_cohort:
                break
            if c.iloc[i].idpozo not in picks:
                picks.append(c.iloc[i].idpozo)
        chosen += [(p, "random", f"{lo}-{hi}") for p in picks]
    random_ids = {p for p, _, _ in chosen}

    anom = cand.loc[(cand.longitud_rama_horizontal_m > 0) & (cand.n_producing_months >= 12)
                    & ~cand.idpozo.isin(random_ids)].copy()
    anom["n_flags"] = (anom.n_tef_zero_inside_life + anom.n_tef_above_days
                       + anom.n_oil_without_tef + anom.n_negative_volume)
    by_flags = anom.sort_values(["n_flags", "idpozo"], ascending=[False, True]).head(N_ANOMALOUS_BY_FLAGS)
    rest = anom.loc[~anom.idpozo.isin(by_flags.idpozo)]
    by_peak = rest.sort_values(["peak12_producing_month_number", "idpozo"], ascending=[False, True]) \
                  .head(N_ANOMALOUS_BY_LATE_PEAK)
    chosen += [(p, "most flags", "") for p in by_flags.idpozo]
    chosen += [(p, "latest peak", "") for p in by_peak.idpozo]
    s = pd.DataFrame(chosen, columns=["idpozo", "selection", "cohort"])
    return s.merge(cand[["idpozo", "sigla", "areapermisoconcesion_norm", "first_producing_month",
                         "longitud_rama_horizontal_m", "n_producing_months", "producing_span_months",
                         "peak12_producing_month_number", "n_tef_zero_inside_life", "n_tef_above_days",
                         "n_oil_without_tef", "gor_first6_m3_per_m3"]], on="idpozo")


def plot_wells(sample: pd.DataFrame, months: pd.DataFrame, name: str, title: str,
               ncols: int, attribution: str) -> None:
    n = len(sample)
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(3.1 * ncols, 2.3 * nrows), squeeze=False)
    for ax, (_, w) in zip(axes.flat, sample.iterrows()):
        m = months.loc[(months.idpozo == w.idpozo) & (months.month_on_production >= 1)]
        prod = m.loc[m.is_producing]
        full = prod.loc[prod.tef_fraction >= 0.5]
        low = prod.loc[prod.tef_fraction < 0.5]
        ax.plot(prod.month_on_production, prod.oil_rate_m3_per_day, color=SERIES[0], linewidth=1, alpha=0.6)
        ax.scatter(full.month_on_production, full.oil_rate_m3_per_day, s=9, color=SERIES[0], zorder=3)
        ax.scatter(low.month_on_production, low.oil_rate_m3_per_day, s=16, facecolors="none",
                   edgecolors=SERIES[1], linewidths=1, zorder=4)
        if not prod.empty:
            ax.set_yscale("log")
            plain_log_ticks(ax)
            ymin = prod.oil_rate_m3_per_day.min()
            gaps = m.loc[~m.is_producing]
            ax.scatter(gaps.month_on_production, np.full(len(gaps), ymin * 0.7), marker="|", s=25,
                       color=SERIES[7], zorder=4)
            pk = prod.loc[prod.producing_month_number <= 12]
            if not pk.empty:
                p = pk.loc[pk.oil_rate_m3_per_day.idxmax()]
                ax.scatter([p.month_on_production], [p.oil_rate_m3_per_day], marker="*", s=70,
                           color=SERIES[3], edgecolors=INK, linewidths=0.4, zorder=5)
        ax.set_title(f"{w.idpozo} · {w.areapermisoconcesion_norm[:22]}\n"
                     f"{w.first_producing_month:%Y-%m} · {w.longitud_rama_horizontal_m:,.0f} m · {w.selection}",
                     fontsize=7, loc="left")
        ax.tick_params(labelsize=6)
    for ax in list(axes.flat)[n:]:
        ax.set_visible(False)
    fig.supxlabel("Month on production (calendar months since first producing month)", fontsize=8, color=INK_2)
    fig.supylabel("Oil rate, prod_pet / tef (m³ per effective day, log)", fontsize=8, color=INK_2, x=-0.005)
    finish(fig, name, title, attribution,
           "Blue dots: producing months with tef ≥ 50% of the month; orange rings: tef < 50%; "
           "red ticks at the bottom: non-producing months (tef = 0 or no oil); star: peak within the first "
           "12 producing months.")


# --------------------------------------------------------------------------- 5.3 long shut-ins


SHUTIN_EXAMPLE_WELLS = (146712, 157552, 160473, 157733, 160557, 160472)  # chosen by the author at gate 2
LONG_SHUTIN_MONTHS = 6   # evidence split requested by the author (">= 6 months"), not a rule


def cumulative_effective_months(m: pd.DataFrame) -> pd.Series:
    """Mid-month cumulative effective time, sum(tef) / 30.4375, per well (rows sorted)."""
    tef = m.tef.clip(lower=0).fillna(0)
    cum = tef.groupby(m.idpozo).cumsum()
    return (cum - tef / 2) / 30.4375


def shutin_evidence(con, months: pd.DataFrame, attribution: str) -> None:
    ep = df(con, """SELECT * FROM well_shutin_episode
                    WHERE idpozo IN (SELECT idpozo FROM ev_candidate_wells)
                    ORDER BY idpozo, restart_month""")
    ep["length_group"] = pd.cut(ep.shutin_months, [0, 2, 5, 11, 23, np.inf],
                                labels=["1-2 (control)", "3-5", "6-11", "12-23", "24+"])
    ep["is_long"] = ep.shutin_months >= LONG_SHUTIN_MONTHS

    def summarize(g: pd.DataFrame) -> pd.Series:
        r = g.ratio_after_1_3_to_before.dropna()
        r7 = g.ratio_after_7_12_to_before.dropna()
        return pd.Series({
            "episodes": len(g), "wells": g.idpozo.nunique(),
            "with_ratio": len(r),
            "ratio_1_3_q25": r.quantile(0.25), "ratio_1_3_median": r.median(), "ratio_1_3_q75": r.quantile(0.75),
            "share_ratio_1_3_gt_1": (r > 1).mean(), "share_ratio_1_3_gt_1p5": (r > 1.5).mean(),
            "share_ratio_1_3_lt_0p5": (r < 0.5).mean(),
            "with_ratio_7_12": len(r7), "ratio_7_12_median": r7.median(),
            "share_ratio_7_12_gt_1": (r7 > 1).mean(),
            "median_producing_months_before": g.producing_months_before.median(),
        })

    by_len = ep.groupby("length_group", observed=True).apply(summarize, include_groups=False).reset_index()
    long_all = summarize(ep.loc[ep.is_long]).to_frame().T
    long_all.insert(0, "length_group", f">= {LONG_SHUTIN_MONTHS} (all long)")
    save_csv(pd.concat([by_len, long_all], ignore_index=True), "shutin_restart_ratios")

    # Wells with at least one long shut-in: how many, how many restart higher.
    long_wells = ep.loc[ep.is_long].groupby("idpozo").agg(
        long_episodes=("is_long", "sum"), longest_months=("shutin_months", "max"),
        last_long_restart=("restart_month", "max"),
        any_restart_higher=("ratio_after_1_3_to_before", lambda s: bool((s > 1).any())))
    cand_ids = set(df(con, "SELECT idpozo FROM ev_candidate_wells").idpozo)
    lat_ok = set(df(con, "SELECT idpozo FROM ev_candidate_wells WHERE longitud_rama_horizontal_m >= 500").idpozo)
    save_csv(pd.DataFrame([{
        "candidate_wells": len(cand_ids),
        f"wells_with_shutin_ge_{LONG_SHUTIN_MONTHS}": len(long_wells),
        "of_which_lateral_ge_500": int(long_wells.index.isin(lat_ok).sum()),
        "of_which_more_than_one_long_shutin": int((long_wells.long_episodes > 1).sum()),
        "of_which_any_restart_rate_higher": int(long_wells.any_restart_higher.sum()),
    }]), "shutin_long_wells_summary")

    ex = ep.loc[ep.idpozo.isin(SHUTIN_EXAMPLE_WELLS) & (ep.shutin_months >= 3)]
    save_csv(ex[["idpozo", "last_month_before", "restart_month", "shutin_months", "producing_months_before",
                 "rate_before", "rate_after_first", "rate_after_1_3", "rate_after_7_12",
                 "ratio_after_1_3_to_before", "ratio_after_7_12_to_before"]], "shutin_example_wells")

    # Figure 1: restart ratio by shut-in length (dots, median tick), log scale.
    groups = list(by_len.length_group)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    rng = np.random.default_rng(SEED)
    for ax, col, lab in zip(axes, ["ratio_after_1_3_to_before", "ratio_after_7_12_to_before"],
                            ["first 3 producing months after restart", "producing months 7-12 after restart"]):
        for i, g in enumerate(groups):
            v = ep.loc[ep.length_group == g, col].dropna()
            v = v[v > 0]
            ax.scatter(i + rng.uniform(-0.2, 0.2, len(v)), v, s=6, alpha=0.35, color=SERIES[0], linewidths=0)
            if len(v):
                ax.plot([i - 0.3, i + 0.3], [v.median()] * 2, color=INK, linewidth=2)
        ax.axhline(1, color=INK_2, linestyle="--", linewidth=1)
        ax.set_yscale("log")
        ax.set_ylim(0.01, 100)
        plain_log_ticks(ax)
        ax.set_xticks(range(len(groups)), [f"{g}\nn={int(by_len.loc[by_len.length_group == g, 'episodes'].iloc[0])}"
                                           for g in groups], fontsize=7)
        ax.set_xlabel("Shut-in length (calendar months without a producing month)")
        ax.set_title(f"Rate {lab} / rate in the last 3 before", loc="left", fontsize=9)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Rate ratio (log); black tick = median")
    finish(fig, "stage3_shutin_restart_ratio", "Oil rate after a shut-in vs before", attribution,
           "Candidate wells; rate = prod_pet / tef (m³ per effective day), medians over 3 (or 6) producing months. "
           "1-2 month gaps are the control group.")

    # Figure 2: the six example wells on the cumulative effective time axis.
    m = months.loc[months.idpozo.isin(SHUTIN_EXAMPLE_WELLS) & (months.month_on_production >= 1)].copy()
    m = m.sort_values(["idpozo", "period_month"])
    m["t_eff_months"] = cumulative_effective_months(m)
    fig, axes = plt.subplots(2, 3, figsize=(11, 6), squeeze=False)
    for ax, well in zip(axes.flat, SHUTIN_EXAMPLE_WELLS):
        w = m.loc[m.idpozo == well]
        prod = w.loc[w.is_producing]
        ax.plot(prod.t_eff_months, prod.oil_rate_m3_per_day, color=SERIES[0], linewidth=1, alpha=0.6)
        ax.scatter(prod.t_eff_months, prod.oil_rate_m3_per_day, s=9, color=SERIES[0], zorder=3)
        for _, e in ep.loc[(ep.idpozo == well) & ep.is_long].iterrows():
            t_restart = w.loc[w.period_month == e.restart_month, "t_eff_months"]
            if len(t_restart):
                ax.axvline(t_restart.iloc[0], color=SERIES[7], linewidth=1.2)
                ax.text(t_restart.iloc[0], ax.get_ylim()[1] if False else prod.oil_rate_m3_per_day.max(),
                        f" {int(e.shutin_months)} mo", color=SERIES[7], fontsize=7, va="top")
        ax.set_yscale("log")
        plain_log_ticks(ax)
        area = df(con, "SELECT areapermisoconcesion_norm FROM well_summary WHERE idpozo = ?", [well]).iloc[0, 0]
        ax.set_title(f"{well} · {area}", loc="left", fontsize=8)
        ax.tick_params(labelsize=7)
    fig.supxlabel("Cumulative effective time, sum(tef) / 30.4375 (months)", fontsize=8, color=INK_2)
    fig.supylabel("Oil rate, prod_pet / tef (m³ per effective day, log)", fontsize=8, color=INK_2, x=-0.005)
    finish(fig, "stage3_shutin_examples", "Long shut-ins on the cumulative effective time axis", attribution,
           f"Red lines: restart after a shut-in of at least {LONG_SHUTIN_MONTHS} months (length in months). "
           "Wells chosen by the author from the anomalous inspection sample.")


# --------------------------------------------------------------------------- gate 2b: options


LONG_SHUTIN_OPTIONS = (6, 12, 24)        # months: candidate definitions of a "long" shut-in
HINDCAST_MIN_OPTIONS = (12, 18, 24, 30, 36)  # usable producing months before the holdout


def gate2b_evidence(con, attribution: str) -> None:
    """Evidence for the long shut-in rule (5.3) and the hindcast minimum (5.9),
    reproduced exactly AS PRESENTED AT GATE 2B (2026-11-04).

    At gate 2b the long shut-in rule did not exist yet, so this function
    rebuilds that day's population on purpose: usable history ended at T or a
    re-frac only, the oil window was evaluated on that history, and the fit
    minimum counted PRODUCING months. It applies the 5.3 month exclusions as
    they were proposed then (tef/days < 0.5, tef > days, months before the
    peak). The final rules are applied in SQL (13-16) and summarized by
    final_universe_evidence(); this function only keeps the gate 2b tables
    reproducible.
    """
    t_month = pd.Timestamp(df(con, "SELECT param_text('5.5', 'last_complete_month')").iloc[0, 0])
    holdout = int(df(con, "SELECT param_num('1', 'hindcast_holdout_months')").iloc[0, 0])
    holdout_start = t_month - pd.DateOffset(months=holdout - 1)
    min_fit = int(df(con, "SELECT param_num('1', 'min_usable_months_fit')").iloc[0, 0])

    # Gate 2b population: passed steps 1-4, oil window on the T/re-frac history.
    u = df(con, """
        WITH h AS (SELECT idpozo, end_before_shutin_rule_month AS end_m, refrac_cut FROM well_history),
        s AS (SELECT idpozo FROM well_universe
              WHERE pass_formation AND pass_shale AND pass_start AND pass_lateral),
        g AS (
            SELECT m.idpozo,
                   count(*) FILTER (WHERE m.is_producing) AS n_prod,
                   sum(m.prod_pet) FILTER (WHERE m.producing_month_number <= param_num('5.2', 'gor_window_producing_months')) AS oil_w,
                   sum(m.prod_gas) FILTER (WHERE m.producing_month_number <= param_num('5.2', 'gor_window_producing_months')) AS gas_w,
                   count(*) FILTER (WHERE m.producing_month_number <= param_num('5.2', 'gor_window_producing_months')) AS n_w
            FROM well_month AS m JOIN h USING (idpozo)
            WHERE m.period_month <= h.end_m AND m.idpozo IN (SELECT idpozo FROM s)
            GROUP BY m.idpozo)
        SELECT g.idpozo, h.end_m AS usable_history_end_month, h.refrac_cut,
               g.n_prod >= param_num('1', 'min_usable_months_fit') AS in_fit_universe,
               w.peak12_producing_month_number
        FROM g JOIN h USING (idpozo) JOIN well_summary AS w USING (idpozo)
        WHERE g.n_w >= param_num('5.2', 'gor_window_producing_months')
          AND g.gas_w * 1000 / g.oil_w <= param_num('5.2', 'gor_threshold_m3_per_m3')
        ORDER BY g.idpozo""")
    ids = tuple(int(i) for i in u.idpozo)
    m = df(con, f"""SELECT idpozo, period_month, is_producing, producing_month_number, tef_fraction,
                           flag_tef_above_days
                    FROM well_month WHERE idpozo IN {ids} ORDER BY idpozo, period_month""")
    m = m.merge(u[["idpozo", "usable_history_end_month", "peak12_producing_month_number"]], on="idpozo")
    m = m.loc[m.period_month <= m.usable_history_end_month]
    ep = df(con, f"SELECT * FROM well_shutin_episode WHERE idpozo IN {ids} ORDER BY idpozo, restart_month")
    ep = ep.merge(u[["idpozo", "usable_history_end_month"]], on="idpozo")
    ep = ep.loc[ep.restart_month <= ep.usable_history_end_month]

    prod = m.loc[m.is_producing]
    fit_universe = set(u.loc[u.in_fit_universe, "idpozo"])

    # Options for the long shut-in rule, per definition of "long".
    rows = []
    for L in LONG_SHUTIN_OPTIONS:
        long_ep = ep.loc[ep.shutin_months >= L]
        wells = sorted(set(long_ep.idpozo) & fit_universe)
        first_break = long_ep.groupby("idpozo").last_month_before.min()
        last_restart = long_ep.groupby("idpozo").restart_month.max()
        a_kept = b_kept = 0
        for w in wells:
            pw = prod.loc[prod.idpozo == w]
            if (pw.period_month <= first_break[w]).sum() >= min_fit:
                a_kept += 1
            if (pw.period_month >= last_restart[w]).sum() >= min_fit:
                b_kept += 1
        rows.append({
            "long_shutin_min_months": L, "fit_universe_wells": len(fit_universe),
            "wells_with_long_shutin": len(wells),
            "share_of_fit_universe": round(len(wells) / len(fit_universe), 4),
            "with_more_than_one": int((long_ep.loc[long_ep.idpozo.isin(wells)]
                                       .groupby("idpozo").size() > 1).sum()),
            "A_cut_before_first_long_shutin_kept": a_kept,
            "A_lost_fewer_than_min_before": len(wells) - a_kept,
            "B_fit_after_last_long_shutin_kept": b_kept,
            "B_lost_fewer_than_min_after": len(wells) - b_kept,
            "C_exclude_well_lost": len(wells),
        })
    save_csv(pd.DataFrame(rows), "shutin_rule_options")

    # Hindcast eligibility: usable producing months before the holdout, by
    # long shut-in option A at 12 months (the proposal) and with no shut-in rule.
    pre = prod.loc[prod.period_month < holdout_start].copy()
    pre["fit_usable"] = ((pre.tef_fraction >= 0.5) & ~pre.flag_tef_above_days
                         & (pre.producing_month_number >= pre.peak12_producing_month_number))
    long12 = ep.loc[ep.shutin_months >= 12].groupby("idpozo").last_month_before.min()
    brk = pre.idpozo.map(long12)
    pre["before_long12"] = brk.isna() | (pre.period_month <= brk)
    counts = pd.DataFrame({
        "producing_before_holdout": pre.groupby("idpozo").size(),
        "usable_no_shutin_rule": pre.loc[pre.fit_usable].groupby("idpozo").size(),
        "usable_with_shutin_rule_A12": pre.loc[pre.fit_usable & pre.before_long12].groupby("idpozo").size(),
    }).reindex(sorted(fit_universe)).fillna(0).astype(int)
    hold = prod.loc[(prod.period_month >= holdout_start) & (prod.period_month <= t_month)]
    counts["producing_months_in_holdout"] = hold.groupby("idpozo").size().reindex(counts.index).fillna(0).astype(int)
    refrac = set(u.loc[u.refrac_cut, "idpozo"])
    has_long12 = set(long12.index)

    elig = []
    for k in HINDCAST_MIN_OPTIONS:
        for col in ("usable_no_shutin_rule", "usable_with_shutin_rule_A12"):
            ok = counts[col] >= k
            ok &= ~counts.index.isin(refrac)
            if col == "usable_with_shutin_rule_A12":
                # Option A: history after a long shut-in is not used; a well whose
                # break falls before the holdout cannot be compared on the holdout.
                ok &= ~counts.index.isin(has_long12)
            elig.append({
                "min_usable_months_before_holdout": k, "usable_months_definition": col,
                "fit_universe_wells": len(counts), "eligible_wells": int(ok.sum()),
                "eligible_with_full_holdout_12_producing": int((ok & (counts.producing_months_in_holdout == 12)).sum()),
                "eligible_with_shutin_in_holdout": int((ok & (counts.producing_months_in_holdout < 12)).sum()),
                "eligible_with_zero_holdout_production": int((ok & (counts.producing_months_in_holdout == 0)).sum()),
            })
    save_csv(pd.DataFrame(elig), "hindcast_eligibility_options")
    q = counts.describe(percentiles=[0.1, 0.25, 0.5, 0.75, 0.9]).T.reset_index().rename(columns={"index": "measure"})
    q.insert(1, "holdout", f"{holdout_start:%Y-%m}..{t_month:%Y-%m}")
    save_csv(q, "hindcast_usable_months_distribution")


def final_universe_evidence(con) -> None:
    """Summaries of the universe built with the FINAL rules (sql/13-16), cited by findings.md."""
    min_hc = int(df(con, "SELECT param_num('5.9', 'hindcast_min_usable_months_before_holdout')").iloc[0, 0])

    # Step 6: producing vs usable months (gate 2b asked for both and the difference).
    save_csv(df(con, """
        SELECT count(*) AS wells_passing_steps_1_5,
               count(*) FILTER (WHERE producing_meets_fit_minimum)                     AS producing_months_ge_min,
               count(*) FILTER (WHERE pass_fit_minimum)                                 AS usable_months_ge_min,
               count(*) FILTER (WHERE producing_meets_fit_minimum AND NOT pass_fit_minimum) AS differ_producing_ok_usable_not,
               count(*) FILTER (WHERE NOT producing_meets_fit_minimum AND pass_fit_minimum) AS differ_usable_ok_producing_not
        FROM well_universe
        WHERE pass_formation AND pass_shale AND pass_start AND pass_lateral AND pass_oil_window"""),
        "fit_minimum_producing_vs_usable")

    # Why months are not fit-usable, in the fit universe (rows).
    save_csv(df(con, """
        SELECT coalesce(f.fit_exclusion_reason, 'fit-usable') AS month_status,
               count(*) AS rows,
               count(DISTINCT f.idpozo) AS wells,
               round(count(*) / sum(count(*)) OVER (), 4) AS share_of_rows
        FROM well_month_fit AS f
        WHERE f.idpozo IN (SELECT idpozo FROM well_universe WHERE in_fit_universe)
          AND f.period_month >= f.first_producing_month
        GROUP BY ALL ORDER BY rows DESC, month_status"""), "fit_month_status")

    # Where usable history ends, fit universe and hindcast set.
    save_csv(df(con, """
        SELECT usable_history_end_reason,
               count(*) FILTER (WHERE in_fit_universe) AS fit_universe_wells,
               count(*) FILTER (WHERE in_hindcast)     AS hindcast_wells
        FROM well_universe GROUP BY ALL ORDER BY fit_universe_wells DESC, usable_history_end_reason"""),
        "usable_history_end_reasons")

    # Hindcast eligibility under the final rules, for a grid of minimums, and
    # holdout completeness (shut-ins in the holdout count actual volume, 5.9).
    grid = df(con, """
        WITH holdout AS (
            SELECT idpozo,
                   count(*) FILTER (WHERE is_producing) AS producing_months_in_holdout
            FROM well_month_fit
            WHERE NOT before_holdout AND period_month <= CAST(param_text('5.5', 'last_complete_month') AS DATE)
            GROUP BY idpozo)
        SELECT u.idpozo, u.refrac_cut, u.has_long_shutin, u.n_fit_usable_months_before_holdout,
               coalesce(h.producing_months_in_holdout, 0) AS producing_months_in_holdout
        FROM well_universe AS u LEFT JOIN holdout AS h USING (idpozo)
        WHERE u.in_fit_universe ORDER BY u.idpozo""")
    rows = []
    for k in HINDCAST_MIN_OPTIONS:
        ok = (~grid.refrac_cut) & (~grid.has_long_shutin) & (grid.n_fit_usable_months_before_holdout >= k)
        rows.append({
            "min_usable_months_before_holdout": k, "approved_minimum": k == min_hc,
            "fit_universe_wells": len(grid), "eligible_wells": int(ok.sum()),
            "with_full_holdout_12_producing": int((ok & (grid.producing_months_in_holdout == 12)).sum()),
            "with_shutin_in_holdout": int((ok & (grid.producing_months_in_holdout < 12)).sum()),
            "with_zero_holdout_production": int((ok & (grid.producing_months_in_holdout == 0)).sum()),
        })
    save_csv(pd.DataFrame(rows), "hindcast_eligibility")

    # Fit universe and hindcast set by area, with usable-history length; areas
    # below the 5.6 minimum are marked as pooled into "Other".
    save_csv(df(con, """
        WITH m AS (SELECT CAST(param_num('5.6', 'min_wells_per_area') AS INTEGER) AS min_wells)
        SELECT u.areapermisoconcesion_norm,
               count(*) FILTER (WHERE u.in_fit_universe)                       AS fit_universe_wells,
               count(*) FILTER (WHERE u.in_hindcast)                           AS hindcast_wells,
               count(*) FILTER (WHERE u.in_fit_universe) < any_value(m.min_wells) AS pooled_as_other,
               quantile_cont(u.n_fit_usable_months, 0.1) FILTER (WHERE u.in_fit_universe) AS usable_months_q10,
               median(u.n_fit_usable_months) FILTER (WHERE u.in_fit_universe)             AS usable_months_median,
               quantile_cont(u.n_fit_usable_months, 0.9) FILTER (WHERE u.in_fit_universe) AS usable_months_q90,
               min(year(u.first_producing_month)) FILTER (WHERE u.in_fit_universe)        AS first_year_min,
               max(year(u.first_producing_month)) FILTER (WHERE u.in_fit_universe)        AS first_year_max
        FROM well_universe AS u CROSS JOIN m
        WHERE u.in_fit_universe
        GROUP BY u.areapermisoconcesion_norm
        ORDER BY fit_universe_wells DESC, u.areapermisoconcesion_norm"""), "universe_by_area")

    # Fit universe by first producing year (young wells dominate? survivorship?).
    save_csv(df(con, """
        SELECT year(first_producing_month) AS first_producing_year,
               count(*) FILTER (WHERE in_fit_universe) AS fit_universe_wells,
               count(*) FILTER (WHERE in_hindcast)     AS hindcast_wells,
               median(n_fit_usable_months) FILTER (WHERE in_fit_universe) AS usable_months_median
        FROM well_universe WHERE in_fit_universe
        GROUP BY ALL ORDER BY first_producing_year"""), "universe_by_start_year")


# --------------------------------------------------------------------------- 6. recent months


def recent_months_figure(con, attribution: str) -> None:
    r = df(con, "SELECT * FROM ev_recent_months ORDER BY period_month")
    last_mod = df(con, "SELECT source_last_modified FROM snapshot_log WHERE source = 'production'").iloc[0, 0]
    fig, axes = plt.subplots(3, 1, figsize=(9, 7.5), sharex=True)
    x = pd.to_datetime(r.period_month)
    panels = [("wells_oil_gt0_vm", "Vaca Muerta idpozo with prod_pet > 0"),
              ("oil_m3_vm", "Vaca Muerta oil (m³ per month)"),
              ("wells_first_producing_here", "idpozo with their first producing month here (all formations)")]
    for ax, (col, lab) in zip(axes, panels):
        ax.bar(x, r[col], width=20, color=SERIES[0])
        ax.set_title(lab, loc="left")
    axes[-1].set_xlabel(f"Reported month (production file last modified {str(last_mod)[:10]})")
    finish(fig, "stage3_recent_months", "Completeness of the latest months in the snapshot", attribution,
           "Last 36 reported months. A drop in the last bars would suggest late filings; "
           "see reports/profile/ev_recent_months.csv for the filing lag per month.")


# --------------------------------------------------------------------------- 7. areas and operators


def stability_evidence(cand: pd.DataFrame, attribution: str) -> pd.DataFrame:
    """Sampling stability of P10 / P90 of a simple proxy (adjustment 6)."""
    p = cand.loc[(cand.longitud_rama_horizontal_m >= PROXY_MIN_LATERAL_M)
                 & cand.oil_m3_first12_complete.notna()].copy()
    p["proxy"] = p.oil_m3_first12_complete / p.longitud_rama_horizontal_m * 1000
    rng = np.random.default_rng(SEED)
    groups = {"all candidate wells (pooled)": p.proxy.values}
    sizes = p.areapermisoconcesion_norm.value_counts()
    for area in sizes[sizes >= STABILITY_MIN_AREA_WELLS].index:
        groups[area] = p.loc[p.areapermisoconcesion_norm == area, "proxy"].values
    rows = []
    for g, v in groups.items():
        ref_p10, ref_p90 = np.quantile(v, 0.9), np.quantile(v, 0.1)
        for n in STABILITY_SAMPLE_SIZES:
            draws = rng.choice(v, size=(BOOTSTRAP_B, n), replace=True)
            p10 = np.quantile(draws, 0.9, axis=1)  # P10 = high case = 90th percentile
            p90 = np.quantile(draws, 0.1, axis=1)  # P90 = low case = 10th percentile
            rows.append({
                "group": g, "group_wells": len(v), "sample_size": n,
                "p10_ref": ref_p10, "p90_ref": ref_p90,
                "p10_rel_halfwidth_95": (np.quantile(p10, 0.975) - np.quantile(p10, 0.025)) / 2 / ref_p10,
                "p90_rel_halfwidth_95": (np.quantile(p90, 0.975) - np.quantile(p90, 0.025)) / 2 / ref_p90,
                "p10_rel_bias": np.mean(p10) / ref_p10 - 1, "p90_rel_bias": np.mean(p90) / ref_p90 - 1,
            })
    st = pd.DataFrame(rows)
    save_csv(st, "p10_p90_stability")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    names = list(groups)
    for ax, col, lab in zip(axes, ["p10_rel_halfwidth_95", "p90_rel_halfwidth_95"],
                            ["P10 (high case = 90th percentile)", "P90 (low case = 10th percentile)"]):
        for i, g in enumerate(names):
            d = st.loc[st.group == g]
            color = INK if i == 0 else SERIES[(i - 1) % len(SERIES)]
            ax.plot(d.sample_size, d[col] * 100, marker="o", markersize=4, color=color,
                    linewidth=2.5 if i == 0 else 1.5, label=f"{g} (n={len(groups[g])})")
        for ref in (20, 25):
            ax.axhline(ref, color=MUTED, linestyle="--", linewidth=1)
        ax.set_title(lab, loc="left")
        ax.set_xlabel("wells in the group")
    axes[0].set_ylabel("95% bootstrap half-width, % of the full-group value")
    axes[1].legend(loc="upper left", bbox_to_anchor=(1.02, 1.0))
    finish(fig, "stage3_p10p90_stability", "How many wells does a stable P10 / P90 need?", attribution,
           f"Proxy: oil over the first 12 producing months per 1,000 m of lateral (wells with lateral ≥ "
           f"{PROXY_MIN_LATERAL_M} m; assumes oil scales linearly with lateral). Bootstrap B={BOOTSTRAP_B}, "
           "resampling each group's own distribution. P10 = high case, P90 = low case.")
    return p


def area_operator_evidence(proxy_pop: pd.DataFrame, cand: pd.DataFrame, attribution: str) -> None:
    counts = proxy_pop.areapermisoconcesion_norm.value_counts()
    rows, feas = [], []
    for k in MIN_WELL_OPTIONS:
        keep = counts[counts >= k]
        rows.append({"min_wells_per_area": k, "areas_with_own_type_curve": len(keep),
                     "wells_in_own_areas": int(keep.sum()), "areas_pooled_as_other": int((counts < k).sum()),
                     "wells_pooled_as_other": int(counts[counts < k].sum()),
                     "pooled_areas": "; ".join(f"{a} ({c})" for a, c in counts[counts < k].items())})
        ops = (proxy_pop.loc[proxy_pop.areapermisoconcesion_norm.isin(keep.index)]
               .groupby(["areapermisoconcesion_norm", "operator_at_first_production"]).size())
        for area in keep.index:
            o = ops.loc[area]
            qualifying = o[o >= k]
            feas.append({"min_wells_per_area": k, "area": area, "area_wells": int(keep[area]),
                         "operators": len(o), "operators_with_min_wells": len(qualifying),
                         "secondary_split_feasible": len(qualifying) >= 2,
                         "operator_counts": "; ".join(f"{a} ({c})" for a, c in o.sort_values(ascending=False).items())})
    save_csv(pd.DataFrame(rows), "area_min_wells_options")
    save_csv(pd.DataFrame(feas), "operator_split_feasibility")

    changed = cand.assign(changed=cand.n_operators > 1)
    op = pd.DataFrame([{
        "candidate_wells": len(cand), "operator_changed": int(changed.changed.sum()),
        "first_equals_last_operator": int((cand.operator_at_first_production == cand.operator_last).sum()),
        "proxy_population_wells": len(proxy_pop),
        "proxy_population_operator_changed": int((proxy_pop.n_operators > 1).sum()),
    }])
    save_csv(op, "operator_changes")

    # History length by area (areas with >= 10 proxy wells).
    big = counts[counts >= 10].index.tolist()
    data = [cand.loc[(cand.areapermisoconcesion_norm == a) & (cand.longitud_rama_horizontal_m > 0),
                     "n_producing_months"].values for a in big]
    fig, ax = plt.subplots(figsize=(9, 0.32 * len(big) + 1.5))
    ax.boxplot(data, orientation="horizontal", widths=0.55, patch_artist=True, showfliers=False,
               boxprops=dict(facecolor="#cde2fb", edgecolor=SERIES[0]),
               medianprops=dict(color=INK, linewidth=2), whiskerprops=dict(color=SERIES[0]),
               capprops=dict(color=SERIES[0]))
    ax.set_yticks(range(1, len(big) + 1), [f"{a} (n={len(d)})" for a, d in zip(big, data)])
    ax.invert_yaxis()
    ax.set_xlabel("Producing months in the snapshot (tef > 0 and prod_pet > 0); whiskers 1.5·IQR, outliers hidden")
    ax.grid(axis="y", visible=False)
    for ref in (12, 36):
        ax.axvline(ref, color=INK_2, linestyle="--", linewidth=1)
    finish(fig, "stage3_history_by_area", "History length by concession area", attribution,
           "Candidate wells with lateral > 0, areas with at least 10 wells in the P10/P90 proxy population. "
           "Dashed lines: 12 (fit) and 36 (hindcast) months.")


# --------------------------------------------------------------------------- main


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    setup_style()
    con = connect()
    try:
        attribution = attribution_text(con)
        views = export_views(con)
        print(f"Exported {len(views) - 1} evidence views to {OUT_DIR.relative_to(REPO_ROOT).as_posix()}/")

        # Explicit ORDER BY: DuckDB returns rows in no guaranteed order, and the
        # seeded sampling (and line plots) must not depend on it.
        cand = df(con, "SELECT * FROM ev_candidate_wells ORDER BY idpozo")
        months = df(con, """SELECT * FROM well_month
                            WHERE idpozo IN (SELECT idpozo FROM ev_candidate_wells)
                            ORDER BY idpozo, period_month""")
        print(f"Candidate wells: {len(cand):,}; their monthly rows: {len(months):,}")

        lateral_evidence(con, cand, attribution)
        gor_evidence(con, cand, attribution)
        month_evidence(con, cand, months, attribution)

        sample = pick_samples(cand)
        save_csv(sample, "inspection_sample")
        plot_wells(sample.loc[sample.selection == "random"], months, "stage3_sample_random",
                   f"Visual inspection: {N_RANDOM_SAMPLE} random wells stratified by start cohort and area",
                   6, attribution)
        plot_wells(sample.loc[sample.selection != "random"], months, "stage3_sample_anomalous",
                   "Visual inspection: most-flagged and latest-peak wells", 4, attribution)

        shutin_evidence(con, months, attribution)
        gate2b_evidence(con, attribution)
        final_universe_evidence(con)
        save_csv(df(con, "SELECT * FROM universe_funnel ORDER BY step_number"), "universe_funnel")
        save_csv(df(con, "SELECT * FROM universe_exclusion_overlap ORDER BY wells DESC, counted_at_step"),
                 "universe_exclusion_overlap")
        recent_months_figure(con, attribution)
        proxy_pop = stability_evidence(cand, attribution)
        area_operator_evidence(proxy_pop, cand, attribution)
    finally:
        con.close()

    outs = sorted(p.name for p in OUT_DIR.glob("*.csv"))
    figs = sorted(p.name for p in FIG_DIR.glob("stage3_*.png"))
    print(f"\n{len(outs)} CSV files in reports/profile/: {', '.join(outs)}")
    print(f"{len(figs)} figures in reports/figures/: {', '.join(figs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
