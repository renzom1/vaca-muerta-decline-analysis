"""Stage 4 (fit): fit the approved modified hyperbolic Arps model (decisions
5.10-5.14) to every fit-universe well, and run the committed long shut-in
sensitivity (5.3).

Run from the repository root, after src/load.py:

    .venv\\Scripts\\python src\\fit.py

Outputs:
* table well_fit in data/processed/vaca_muerta.duckdb, and reports/fit/well_fit.csv:
  one row per fit-universe well (accepted AND rejected), with parameters,
  units, fit window, metrics, flags, rejection reason, snapshot date and
  model_version. No EUR: stage 5 computes it from these parameters.
* table fit_funnel and reports/fit/fit_funnel.csv: fit universe -> converged -> accepted.
* table well_fit_shutin12, reports/fit/shutin12_sensitivity.csv and
  reports/fit/shutin12_changed_wells.csv: the 12-month long shut-in sensitivity.
* figures reports/figures/stage4_fit_*.png.

src/load.py rebuilds the database from scratch, which drops these tables: run
this script again after every load. read_well_fit() checks, when the table is
read back, that its snapshot date and model_version match the database.
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decline_fit as dfit  # noqa: E402
import fit_rules  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "fit"
FIG_DIR = REPO_ROOT / "reports" / "figures"
HISTORY_BINS = ([0, 23, 47, 95, 10_000], ["12-23", "24-47", "48-95", "96+"])
SENSITIVITY_HISTORY_TABLE = "well_history_shutin12"


class CheckFailed(Exception):
    pass


def check(condition: bool, ok: str, fail: str) -> None:
    if not condition:
        raise CheckFailed(fail)
    print(f"  OK  {ok}")


# --------------------------------------------------------------------------- inputs


def read_points(con, history_table: str, universe_table: str = "well_universe") -> pd.DataFrame:
    """Fit-usable months of fit-universe wells, from the given usable-history and universe tables."""
    pts = con.execute(f"""
        SELECT f.idpozo, f.period_month, f.t_eff_months, f.oil_rate_m3_per_day, f.in_usable_history
        FROM well_month_fit_for('{history_table}') AS f
        JOIN {universe_table} AS u USING (idpozo)
        WHERE u.in_fit_universe AND f.is_fit_usable
        ORDER BY f.idpozo, f.period_month""").df()
    t0 = pts.groupby("idpozo").t_eff_months.transform("min")
    pts["t_months"] = pts.t_eff_months - t0
    return pts


def read_wells(con, history_table: str, universe_table: str = "well_universe") -> pd.DataFrame:
    """Per-well context stage 5 needs alongside the parameters (no EUR here)."""
    return con.execute(f"""
        WITH m AS (
            SELECT idpozo,
                   min(t_eff_months) FILTER (WHERE is_fit_usable)              AS t_eff_fit_start_months,
                   max(t_eff_months + effective_days / 2 / param_num('5.3', 'days_per_month'))
                       FILTER (WHERE in_usable_history AND t_eff_months IS NOT NULL) AS t_eff_end_usable_months,
                   sum(prod_pet) FILTER (WHERE in_usable_history
                                           AND period_month >= first_producing_month) AS cum_oil_usable_m3,
                   min(period_month) FILTER (WHERE is_fit_usable)              AS fit_window_first_month,
                   max(period_month) FILTER (WHERE is_fit_usable)              AS fit_window_last_month,
                   count(*) FILTER (WHERE is_fit_usable)                       AS n_fit_usable_months
            FROM well_month_fit_for('{history_table}')
            GROUP BY idpozo)
        SELECT u.idpozo, u.areapermisoconcesion_norm, u.operator_at_first_production,
               u.first_producing_month, year(u.first_producing_month) AS first_producing_year,
               u.longitud_rama_horizontal_m, u.in_hindcast,
               h.usable_history_end_month, h.usable_history_end_reason, h.has_long_shutin, h.refrac_cut,
               m.n_fit_usable_months, m.fit_window_first_month, m.fit_window_last_month,
               m.t_eff_fit_start_months, m.t_eff_end_usable_months, m.cum_oil_usable_m3
        FROM {universe_table} AS u
        JOIN query_table('{history_table}') AS h USING (idpozo)
        JOIN m USING (idpozo)
        WHERE u.in_fit_universe
        ORDER BY u.idpozo""").df()


# --------------------------------------------------------------------------- fitting


def fit_one(args) -> dict:
    """Fit one well with the approved rules (worker process)."""
    idpozo, t, q, n_usable, rules = args
    cfg, b_mode = fit_rules.config_for_well(n_usable, rules)
    r = dfit.fit_well(t, q, cfg)
    k = rules.stability_drop_months
    part = dfit.fit_well(t[:-k], q[:-k], cfg) if len(t) > k else dfit.FitResult(converged=False)
    change = (fit_rules.stability_change(r, part, t[-1] / 12.0, rules.stability_forecast_years)
              if len(t) else np.nan)
    reason = fit_rules.rejection_reason(r, change, rules)
    return {
        "idpozo": idpozo, "b_mode": b_mode, "converged": r.converged,
        "qi_m3_per_day": r.qi_m3_per_day, "di_per_year": r.di_per_year, "b": r.b,
        "d_min_per_year": r.d_min_per_year, "n_fit_points": r.n_points,
        "fit_window_eff_months": r.window_months, "log_rmse": r.log_rmse,
        "lag1_autocorr": r.lag1_autocorr, "last_third_mean_resid": r.last_third_mean_resid,
        "qi_over_observed_peak": r.qi_over_observed_peak, "se_b": r.se_b, "se_ln_di": r.se_ln_di,
        "corr_b_ln_di": r.corr_b_ln_di, "drop3_forecast_change": change,
        **fit_rules.flags(r),
        "accepted": reason is None, "rejection_reason": reason or "",
    }


def fit_all(pts: pd.DataFrame, wells: pd.DataFrame, rules) -> pd.DataFrame:
    groups = {w: g for w, g in pts.groupby("idpozo")}
    empty = np.array([], dtype=float)
    # A well with no fit points (possible in the sensitivity) gets a not-converged row.
    tasks = [(w, groups[w].t_months.to_numpy() if w in groups else empty,
              groups[w].oil_rate_m3_per_day.to_numpy() if w in groups else empty, int(n), rules)
             for w, n in zip(wells.idpozo, wells.n_fit_usable_months)]
    workers = max(1, min(8, (os.cpu_count() or 2) - 1))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        out = list(ex.map(fit_one, tasks, chunksize=8))  # input order preserved
    return pd.DataFrame(out)


def assemble(fits: pd.DataFrame, wells: pd.DataFrame, rules, snapshot_date, long_shutin_months: float):
    df = wells.merge(fits, on="idpozo", how="left", validate="one_to_one")
    df.insert(1, "snapshot_date", snapshot_date)
    df.insert(2, "model_version", rules.model_version)
    df.insert(3, "long_shutin_months", int(long_shutin_months))
    df["history_bin"] = pd.cut(df.n_fit_usable_months, HISTORY_BINS[0], labels=HISTORY_BINS[1]).astype(str)
    return df.sort_values("idpozo").reset_index(drop=True)


# --------------------------------------------------------------------------- outputs


def fit_funnel(df: pd.DataFrame) -> pd.DataFrame:
    """Fit universe -> converged -> accepted; each well counted once, at its first failing reason."""
    n = len(df)
    conv = int(df.converged.sum())
    acc = int(df.accepted.sum())
    rows = [{"step_number": 0, "step_name": "fit universe (stage 3)", "wells_in": n, "wells_excluded": 0,
             "wells_out": n, "exclusion_reasons": ""},
            {"step_number": 1, "step_name": "fit converged", "wells_in": n, "wells_excluded": n - conv,
             "wells_out": conv, "exclusion_reasons": f"not converged: {n - conv}" if n - conv else ""}]
    rej = df.loc[df.converged & ~df.accepted, "rejection_reason"].value_counts()
    rows.append({"step_number": 2, "step_name": "fit accepted (5.14)", "wells_in": conv,
                 "wells_excluded": conv - acc, "wells_out": acc,
                 "exclusion_reasons": "; ".join(f"{r}: {k}" for r, k in sorted(rej.items(), key=lambda x: (-x[1], x[0])))})
    return pd.DataFrame(rows)


def write_table(con, name: str, frame: pd.DataFrame) -> None:
    con.register("frame_to_write", frame)
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM frame_to_write")
    con.unregister("frame_to_write")


def read_well_fit(con, table: str = "well_fit") -> pd.DataFrame:
    """Read a fit table back, checking it belongs to this database and these rules."""
    rules = fit_rules.load_rules(con)
    snap = con.execute("SELECT snapshot_date FROM snapshot_log WHERE source = 'production'").fetchone()[0]
    df = con.execute(f"SELECT * FROM {table} ORDER BY idpozo").df()
    versions = set(df.model_version)
    snaps = {pd.Timestamp(x).date() for x in df.snapshot_date}
    if versions != {rules.model_version}:
        raise CheckFailed(f"{table}: model_version {versions} != current {rules.model_version}; re-run src/fit.py")
    if snaps != {pd.Timestamp(snap).date()}:
        raise CheckFailed(f"{table}: snapshot {snaps} != database snapshot {snap}; re-run src/fit.py")
    return df


def summaries(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Fit-behaviour summaries for findings (parameters and quality; no EUR)."""
    out = {}
    by_bin = []
    for hb, g in list(df.groupby("history_bin", sort=False)) + [("all", df)]:
        acc = g.loc[g.accepted]
        by_bin.append({
            "history_bin": hb, "wells": len(g), "accepted": int(g.accepted.sum()),
            "rejected_share": round(float(1 - g.accepted.mean()), 4),
            **{f"rejected_{r.replace(' ', '_')}": int((g.rejection_reason == r).sum())
               for r in ["not converged", "non-physical qi", "poor fit", "systematic misfit", "unstable forecast"]},
            "b_fixed": int((g.b_mode == "fixed").sum()),
            "flag_b0_no_terminal_decline": int(g.flag_b0_no_terminal_decline.sum()),
            "flag_b_at_upper": int(g.flag_b_at_upper.sum()),
            "flag_di_at_bound": int(g.flag_di_at_bound.sum()),
            "accepted_b_median": round(float(acc.b.median()), 3) if len(acc) else np.nan,
            "accepted_di_per_year_median": round(float(acc.di_per_year.median()), 3) if len(acc) else np.nan,
            "accepted_log_rmse_median": round(float(acc.log_rmse.median()), 3) if len(acc) else np.nan,
        })
    order = {k: i for i, k in enumerate(HISTORY_BINS[1] + ["all"])}
    out["fit_summary_by_history"] = pd.DataFrame(by_bin).sort_values("history_bin", key=lambda s: s.map(order))
    # Flags split by acceptance, and the hindcast set (stage 5-6 must report with/without flagged wells).
    flag_cols = ["flag_b0_no_terminal_decline", "flag_b_at_upper", "flag_b_at_lower", "flag_di_at_bound",
                 "flag_start_dependent"]
    rows = []
    for label, g in [("accepted", df.loc[df.accepted]), ("rejected", df.loc[~df.accepted]), ("all", df)]:
        rows.append({"group": label, "wells": len(g), "in_hindcast_set": int(g.in_hindcast.sum()),
                     **{c: int(g[c].sum()) for c in flag_cols}})
    out["fit_flags_summary"] = pd.DataFrame(rows)
    q = (df.loc[df.accepted & (df.b_mode == "free")].groupby("history_bin").b
         .quantile([0.25, 0.5, 0.75]).unstack().rename(columns=lambda p: f"b_q{int(p * 100)}").reset_index())
    out["fit_accepted_b_quantiles"] = q.sort_values("history_bin", key=lambda s: s.map(order)).round(3)
    for col, name in [("areapermisoconcesion_norm", "fit_rejection_by_area"),
                      ("first_producing_year", "fit_rejection_by_start_year")]:
        g = (df.groupby(col).agg(wells=("idpozo", "size"), accepted=("accepted", "sum"),
                                 flag_b0_no_terminal_decline=("flag_b0_no_terminal_decline", "sum"))
             .reset_index().sort_values(["wells", col] if col.startswith("area") else col,
                                        ascending=[False, True] if col.startswith("area") else True))
        g["rejected_share"] = (1 - g.accepted / g.wells).round(4)
        out[name] = g
    return out


REASONS = ["poor fit", "unstable forecast", "systematic misfit", "non-physical qi", "not converged"]
# Areas the author asked to compare by name (2026-11-25 review). By share, the top three
# are computed below; La Amarga Chica ranks fourth (41.0%) behind El Trapial Este (45.8%,
# 24 wells) but was named for its size, so both are shown.
AREAS_NAMED_FOR_COMPARISON = ("aguada del chañar", "bandurria sur", "la amarga chica")


def area_reason_table(df: pd.DataFrame, peak: pd.DataFrame, min_wells: int, n_top: int = 3) -> pd.DataFrame:
    """Data description of rejections by area (no rule): for areas with at least `min_wells`
    fit-universe wells, rejections by first failing reason; for the `n_top` areas with the
    highest rejected share plus the areas named by the author, rejected vs accepted wells
    on start year, usable months, lateral and peak rate."""
    d = df.merge(peak, on="idpozo", how="left", validate="one_to_one")
    sizes = d.groupby("areapermisoconcesion_norm").size()
    big = sizes[sizes >= min_wells].index
    rows = []
    for area in sorted(big):
        g = d.loc[d.areapermisoconcesion_norm == area]
        rows.append({"section": "rejections by reason", "area": area, "group": "all", "wells": len(g),
                     "rejected": int((~g.accepted).sum()),
                     "rejected_share": round(float(1 - g.accepted.mean()), 4),
                     **{r.replace(" ", "_").replace("-", "_"): int((g.rejection_reason == r).sum()) for r in REASONS}})
    shares = pd.DataFrame(rows).sort_values(["rejected_share", "area"], ascending=[False, True])
    top = shares.head(n_top).area.tolist()
    compare = top + [a for a in AREAS_NAMED_FOR_COMPARISON if a not in top and a in set(big)]
    for area in compare:
        g = d.loc[d.areapermisoconcesion_norm == area]
        why = ("top 3 by rejected share" if area in top else "named by the author")
        for label, s in [("rejected", g.loc[~g.accepted]), ("accepted", g.loc[g.accepted])]:
            rows.append({"section": "accepted vs rejected (highest rejected shares)", "area": area,
                         "selected_because": why, "group": label, "wells": len(s),
                         "start_year_median": float(s.first_producing_year.median()),
                         "usable_months_median": float(s.n_fit_usable_months.median()),
                         "lateral_m_median": round(float(s.longitud_rama_horizontal_m.median()), 1),
                         "peak_rate_m3_per_day_median": round(float(s.peak_oil_rate_m3_per_day.median()), 1)})
    out = pd.DataFrame(rows)
    order = {"rejections by reason": 0, "accepted vs rejected (highest rejected shares)": 1}
    return out.sort_values(["section", "area", "group"], key=lambda s: s.map(order) if s.name == "section" else s,
                           kind="stable").reset_index(drop=True)


def sensitivity_shutin12(main: pd.DataFrame, sens: pd.DataFrame, min_fit_months: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    m = main.set_index("idpozo")
    s = sens.set_index("idpozo")
    changed = s.index[(s.n_fit_usable_months != m.n_fit_usable_months)
                      | (s.fit_window_first_month != m.fit_window_first_month)
                      | (s.fit_window_last_month != m.fit_window_last_month)]
    c = pd.DataFrame({
        "idpozo": changed,
        "usable_months_main": m.loc[changed, "n_fit_usable_months"].values,
        "usable_months_shutin12": s.loc[changed, "n_fit_usable_months"].values,
        "would_leave_fit_universe": (s.loc[changed, "n_fit_usable_months"] < min_fit_months).values,
        "b_mode_main": m.loc[changed, "b_mode"].values, "b_mode_shutin12": s.loc[changed, "b_mode"].values,
        "b_main": m.loc[changed, "b"].values, "b_shutin12": s.loc[changed, "b"].values,
        "di_main": m.loc[changed, "di_per_year"].values, "di_shutin12": s.loc[changed, "di_per_year"].values,
        "qi_main": m.loc[changed, "qi_m3_per_day"].values, "qi_shutin12": s.loc[changed, "qi_m3_per_day"].values,
        "accepted_main": m.loc[changed, "accepted"].values, "accepted_shutin12": s.loc[changed, "accepted"].values,
        "reason_main": m.loc[changed, "rejection_reason"].values,
        "reason_shutin12": s.loc[changed, "rejection_reason"].values,
    })
    both = c.loc[~c.would_leave_fit_universe]
    summ = pd.DataFrame([{
        "fit_universe_wells": len(main),
        "wells_whose_fit_data_change": len(c),
        "would_leave_fit_universe_below_min_usable_months": int(c.would_leave_fit_universe.sum()),
        "changed_and_still_fittable": len(both),
        "b_mode_changes": int((both.b_mode_main != both.b_mode_shutin12).sum()),
        "b_abs_change_median": round(float((both.b_shutin12 - both.b_main).abs().median()), 4) if len(both) else np.nan,
        "di_rel_change_median": round(float(((both.di_shutin12 / both.di_main) - 1).abs().median()), 4) if len(both) else np.nan,
        "qi_rel_change_median": round(float(((both.qi_shutin12 / both.qi_main) - 1).abs().median()), 4) if len(both) else np.nan,
        "accepted_main": int(both.accepted_main.sum()), "accepted_shutin12": int(both.accepted_shutin12.sum()),
        "acceptance_changes": int((both.accepted_main != both.accepted_shutin12).sum()),
        "accepted_wells_main_all": int(main.accepted.sum()),
        "accepted_wells_shutin12_all": int(sens.loc[sens.n_fit_usable_months >= min_fit_months, "accepted"].sum()),
    }])
    return summ, c


def figures(df: pd.DataFrame, attribution: str) -> list[str]:
    import matplotlib.pyplot as plt
    from profile_data import SERIES, INK, finish, setup_style
    setup_style()
    bins = HISTORY_BINS[1]
    reasons = ["poor fit", "systematic misfit", "unstable forecast", "non-physical qi", "not converged"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    bottom = np.zeros(len(bins))
    for i, r in enumerate(reasons):
        vals = np.array([(df.loc[df.history_bin == hb, "rejection_reason"] == r).mean() for hb in bins])
        if vals.sum() == 0:
            continue
        axes[0].bar(bins, vals * 100, bottom=bottom * 100, color=SERIES[i], label=r, width=0.6,
                    edgecolor="#fcfcfb", linewidth=1)
        bottom += vals
    for x, tot in zip(range(len(bins)), bottom):
        axes[0].text(x, tot * 100 + 1, f"{tot:.0%}", ha="center", fontsize=8, color=INK)
    axes[0].set_ylim(0, bottom.max() * 100 * 1.25)  # headroom: labels never touch the title
    axes[0].set_ylabel("rejected wells, % of the history bin")
    axes[0].set_xlabel("Fit-usable months")
    axes[0].set_title("Rejected by reason (5.14; first failing reason)", loc="left")
    axes[0].legend(loc="upper right")
    rng = np.random.default_rng(20261125)
    acc = df.loc[df.accepted & (df.b_mode == "free")]
    for i, hb in enumerate(bins):
        v = acc.loc[acc.history_bin == hb, "b"]
        axes[1].scatter(i + rng.uniform(-0.25, 0.25, len(v)), v, s=6, alpha=0.4, color=SERIES[0], linewidths=0)
        if len(v):
            axes[1].plot([i - 0.3, i + 0.3], [v.median()] * 2, color=INK, linewidth=2)
    axes[1].set_xticks(range(len(bins)), bins)
    axes[1].set_title("b of accepted free-b fits (12-23 months: b fixed at 1.06)", loc="left")
    axes[1].set_ylabel("b")
    axes[1].set_xlabel("Fit-usable months")
    axes[1].grid(axis="x", visible=False)
    finish(fig, "stage4_fit_quality", "Stage 4 fits: rejections and fitted b by history length", attribution,
           f"All {len(df):,} fit-universe wells; robust log-rate least squares, b in [0, 2], Dmin 8%/yr nominal "
           "(decisions 5.10-5.14). Rejected wells are kept in well_fit with their reason.")
    return ["stage4_fit_quality.png"]


# --------------------------------------------------------------------------- main


def main() -> int:
    import duckdb
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))  # read-write: writes the stage 4 tables
    try:
        rules = fit_rules.load_rules(con)
        snapshot_date = con.execute("SELECT snapshot_date FROM snapshot_log WHERE source = 'production'").fetchone()[0]
        long_main = con.execute("SELECT param_num('5.3', 'long_shutin_months')").fetchone()[0]
        long_sens = con.execute("SELECT param_num('5.3', 'long_shutin_sensitivity_months')").fetchone()[0]
        min_fit = int(con.execute("SELECT param_num('1', 'min_usable_months_fit')").fetchone()[0])
        print(f"Model: {rules.model_version}; snapshot {snapshot_date}")

        # ---- main fit
        pts = read_points(con, "well_history")
        wells = read_wells(con, "well_history")
        n_universe = con.execute("SELECT count(*) FROM well_universe WHERE in_fit_universe").fetchone()[0]
        n_usable = con.execute("""SELECT count(*) FROM well_month_fit AS f JOIN well_universe AS u USING (idpozo)
                                  WHERE u.in_fit_universe AND f.is_fit_usable""").fetchone()[0]
        print("\nInputs:")
        check(len(wells) == n_universe == pts.idpozo.nunique(),
              f"{len(wells):,} wells = fit universe; every well has fit points",
              f"wells {len(wells):,}, fit universe {n_universe:,}, wells with points {pts.idpozo.nunique():,}")
        check(len(pts) == n_usable, f"{len(pts):,} input months = is_fit_usable months of the fit universe",
              f"input months {len(pts):,} != is_fit_usable months {n_usable:,}")
        check(bool(pts.in_usable_history.all()), "no fit point outside its well's usable history",
              f"{int((~pts.in_usable_history).sum())} fit points outside usable history")

        print("\nFitting (approved rules) ...")
        df = assemble(fit_all(pts, wells, rules), wells, rules, snapshot_date, long_main)
        funnel = fit_funnel(df)
        print("\nControl totals:")
        check(len(df) == n_universe and df.idpozo.is_unique, f"well_fit: {len(df):,} rows, one per fit-universe well",
              f"well_fit rows {len(df):,} vs fit universe {n_universe:,}")
        n_acc, n_rej = int(df.accepted.sum()), int((~df.accepted).sum())
        check(n_acc + n_rej == n_universe, f"accepted {n_acc:,} + rejected {n_rej:,} = {n_universe:,}",
              f"accepted {n_acc} + rejected {n_rej} != {n_universe}")
        # Converged fits only (code review F8): the old form passed vacuously whenever any well failed.
        conv_ids = df.loc[df.converged, "idpozo"]
        n_used, n_in = int(df.loc[df.converged, "n_fit_points"].sum()), int(pts.idpozo.isin(conv_ids).sum())
        check(n_used == n_in,
              f"converged fits ({len(conv_ids):,}) use all {n_in:,} of their input months",
              f"converged fits use {n_used:,} points != their input months {n_in:,}")
        check(bool(((df.b_mode == "fixed") == (df.n_fit_usable_months <= rules.short_history_max_usable_months)).all()),
              "b fixed exactly for wells with at most "
              f"{rules.short_history_max_usable_months} usable months (5.11b)", "b_mode does not follow 5.11b")
        check(bool((df.accepted == (df.rejection_reason == "")).all()), "every rejected well has a reason",
              "accepted / rejection_reason inconsistent")

        # ---- 12-month long shut-in sensitivity (5.3)
        print(f"\nSensitivity: long shut-in threshold {long_sens:g} months ...")
        con.execute(f"CREATE OR REPLACE TABLE {SENSITIVITY_HISTORY_TABLE} AS "
                    f"SELECT * FROM well_history_for({long_sens})")
        pts_s = read_points(con, SENSITIVITY_HISTORY_TABLE)
        wells_s = read_wells(con, SENSITIVITY_HISTORY_TABLE)
        main_sig = pts.groupby("idpozo").period_month.agg(["min", "max", "size"])
        sens_sig = pts_s.groupby("idpozo").period_month.agg(["min", "max", "size"]).reindex(main_sig.index)
        changed_ids = main_sig.index[(main_sig != sens_sig).any(axis=1)]
        to_fit = wells_s.loc[wells_s.idpozo.isin(changed_ids)]
        fits_s = fit_all(pts_s.loc[pts_s.idpozo.isin(changed_ids)], to_fit, rules) if len(to_fit) else pd.DataFrame()
        unchanged = df.loc[~df.idpozo.isin(changed_ids)]
        refit = assemble(fits_s, to_fit, rules, snapshot_date, long_sens) if len(to_fit) else unchanged.iloc[0:0]
        sens = pd.concat([unchanged.assign(long_shutin_months=int(long_sens)), refit[unchanged.columns]],
                         ignore_index=True).sort_values("idpozo").reset_index(drop=True)
        check(len(sens) == len(df) and set(sens.idpozo) == set(df.idpozo),
              f"well_fit_shutin12: {len(sens):,} rows, same wells as well_fit ({len(changed_ids):,} refitted)",
              "sensitivity table does not cover the fit universe")
        sens_summary, sens_changed = sensitivity_shutin12(df, sens, min_fit)

        # ---- write (all checks passed)
        con.execute("BEGIN TRANSACTION")
        write_table(con, "well_fit", df)
        write_table(con, "fit_funnel", funnel)
        write_table(con, "well_fit_shutin12", sens)
        con.execute("COMMIT")
        back = read_well_fit(con)
        check(len(back) == len(df), "well_fit read back: snapshot date and model_version match the database",
              "well_fit read-back failed")

        peak = con.execute("""SELECT idpozo, peak_oil_rate_m3_per_day FROM well_history
                              WHERE idpozo IN (SELECT idpozo FROM well_universe WHERE in_fit_universe)
                              ORDER BY idpozo""").df()
        min_area = int(con.execute("SELECT param_num('5.6', 'min_wells_per_area')").fetchone()[0])
        csvs = {"well_fit": df, "fit_funnel": funnel, "shutin12_sensitivity": sens_summary,
                "shutin12_changed_wells": sens_changed, **summaries(df),
                "fit_rejection_by_area_reason": area_reason_table(df, peak, min_area)}
        for name, frame in csvs.items():
            frame.to_csv(OUT_DIR / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n",
                         float_format="%.6g", date_format="%Y-%m-%d")
        snap = con.execute("SELECT snapshot_date, source_last_modified FROM snapshot_log "
                           "WHERE source = 'production'").fetchone()
    except BaseException:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        con.close()
        raise
    con.close()
    attribution = (f"Source: Secretaría de Energía, datos.energia.gob.ar (CC-BY 4.0). Snapshot {snap[0]:%Y-%m-%d} "
                   f"(production file modified {str(snap[1])[:10]}).")
    figs = figures(df, attribution)

    print("\nFit funnel:")
    for _, r in funnel.iterrows():
        print(f"  {r.step_number} {r.step_name:28s} in {r.wells_in:>5,}  excluded {r.wells_excluded:>4,}  "
              f"out {r.wells_out:>5,}  {r.exclusion_reasons}")
    s = sens_summary.iloc[0]
    print(f"\n12-month shut-in sensitivity: {s.wells_whose_fit_data_change} wells change, "
          f"{s.would_leave_fit_universe_below_min_usable_months} would leave the fit universe, "
          f"{s.acceptance_changes} change acceptance")
    print(f"\nWrote tables well_fit, fit_funnel, well_fit_shutin12; {len(csvs)} CSVs in reports/fit/; "
          f"figures: {', '.join(figs)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except CheckFailed as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        sys.exit(1)
