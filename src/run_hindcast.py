"""Stage 6 (hindcast): refit the frozen model on history up to T - 12, forecast the 12
hidden months, and compare with what was produced (decisions 5.9, 5.20-5.24).

Run from the repository root, after src/load.py, src/fit.py and src/type_curves.py:

    .venv\\Scripts\\python src\\run_hindcast.py

Nothing here changes a model rule: the truncated fits use fit.fit_one with the stage 4
rules (5.10-5.14, 5.11b on the truncated count). The base well_fit and every stage 4-5
table are only read.

Writes, in data/processed/vaca_muerta.duckdb: well_hindcast (one row per well of any
hindcast set, with set membership), hindcast_monthly (well x holdout month),
hindcast_summary (set x population x shut-in scope x breakdown x method x comparison),
hindcast_funnel, hindcast_vs_eur_spread, and the working tables well_history_t12,
well_universe_gor356 / _gor900; reports/hindcast/*.csv; figures reports/figures/stage6_*.png.

Conventions: error = forecast - actual (positive = over-forecast); error quantiles are
q10 / q90 (P10 / P90 are reserved for EUR). E = model over the holdout's actual effective
days (uses holdout information, to isolate decline error from downtime); V = calendar days.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eur as eur_mod  # noqa: E402  (aliased: several functions here use a local frame named eur)
import fit  # noqa: E402
import hindcast as hc  # noqa: E402
import hindcast_evidence as ev  # noqa: E402
import type_curves as tc  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "hindcast"
EUR_DIR = REPO_ROOT / "reports" / "eur"
check = fit.check

SET_ORDER = ["base", "min18", "gor356", "gor900"]  # replaced in main() from the parameters
POP_ORDER = ["accepted_truncated", "all_hindcast", "accepted_truncated_without_b0"]
SCOPES = ["all wells", "without shut-in wells"]
METHODS = ["model", "benchmark"]
COMPARISONS = ["E", "V"]
BANDS = ([2012, 2016, 2020, 2100], ["2013-2016", "2017-2020", "2021+"])


def params(con) -> dict:
    num = lambda d, n: float(con.execute("SELECT param_num(?, ?)", [d, n]).fetchone()[0])  # noqa: E731
    txt = lambda d, n: con.execute("SELECT param_text(?, ?)", [d, n]).fetchone()[0]  # noqa: E731
    expect = {("5.20", "hindcast_primary_comparison"): "E", ("5.21", "hindcast_shutin_rule"): "tef0_or_no_oil",
              ("5.24", "hindcast_headline_population"): "accepted_truncated",
              ("5.25", "eur_revision_headline_population"): "accepted_truncated"}
    for (d, n), v in expect.items():
        if txt(d, n) != v:
            raise fit.CheckFailed(f"{d} {n} = {txt(d, n)!r}; this runner implements {v!r}")
    return {"dpm": num("5.3", "days_per_month"), "bench_months": int(num("5.20", "hindcast_benchmark_months")),
            "n_boot": int(num("5.22", "hindcast_bootstrap_draws")), "seed": int(num("5.22", "hindcast_bootstrap_seed")),
            "level": num("5.22", "hindcast_interval_level"), "pad_radius": num("5.22", "hindcast_pad_radius_m"),
            "min_cell": int(num("5.23", "hindcast_min_wells_interpreted")),
            "min_group": int(num("5.16", "type_curve_min_accepted_wells_per_group")),
            "min_sens": int(num("5.9", "hindcast_sensitivity_min_usable_months_before_holdout")),
            "reconcile_tol": num("5.25", "eur_revision_reconcile_tol_m3")}


# --------------------------------------------------------------------------- per-well forecasts


def holdout_grid(hold: pd.DataFrame, ids: list, first, t_end) -> pd.DataFrame:
    """One row per well x holdout calendar month; missing rows = zero oil and zero effective days (5.21)."""
    months = pd.period_range(pd.Timestamp(first), pd.Timestamp(t_end), freq="M")
    grid = pd.MultiIndex.from_product([ids, months.to_timestamp()], names=["idpozo", "period_month"]).to_frame(index=False)
    h = hold.copy()
    h["period_month"] = pd.to_datetime(h.period_month)
    g = grid.merge(h[["idpozo", "period_month", "prod_pet", "effective_days"]], on=["idpozo", "period_month"],
                   how="left", validate="one_to_one")
    g["cal_days"] = g.period_month.dt.days_in_month.astype(float)
    g["missing_row"] = g.prod_pet.isna()
    g["prod_pet"] = g.prod_pet.fillna(0.0)
    g["effective_days"] = g.effective_days.fillna(0.0)
    return g


def forecasts(fits: pd.DataFrame, grid: pd.DataFrame, pts: pd.DataFrame, rules, p) -> tuple[pd.DataFrame, pd.DataFrame]:
    last = pts.groupby("idpozo", sort=True).tail(p["bench_months"]).groupby("idpozo").oil_rate_m3_per_day
    bench_rate = last.apply(lambda s: hc.benchmark_rate_m3_per_day(s.to_numpy()))
    n_bench = last.size()
    gm = {w: g for w, g in grid.groupby("idpozo", sort=True)}
    monthly, wells = [], []
    for w in fits.itertuples(index=False):
        g = gm[w.idpozo]
        eff, cal, act = g.effective_days.to_numpy(), g.cal_days.to_numpy(), g.prod_pet.to_numpy()
        t0 = w.t_eff_end_usable_months - w.t_eff_fit_start_months  # effective months since the fit start
        if w.converged:
            fe = hc.model_volumes_m3(w.qi_m3_per_day, w.di_per_year, w.b, w.d_min_per_year, t0, eff, p["dpm"],
                                     rules.econ_limit_m3_per_day)
            fv = hc.model_volumes_m3(w.qi_m3_per_day, w.di_per_year, w.b, w.d_min_per_year, t0, cal, p["dpm"],
                                     rules.econ_limit_m3_per_day)
        else:
            fe = fv = np.full(len(g), np.nan)
        br = bench_rate.get(w.idpozo, np.nan)
        be, bv = hc.benchmark_volumes_m3(br, eff), hc.benchmark_volumes_m3(br, cal)
        monthly.append(pd.DataFrame({"idpozo": w.idpozo, "period_month": g.period_month.to_numpy(),
                                     "effective_days": eff, "calendar_days": cal, "actual_m3": act,
                                     "model_E_m3": fe, "model_V_m3": fv, "benchmark_E_m3": be, "benchmark_V_m3": bv,
                                     "missing_row": g.missing_row.to_numpy()}))
        wells.append({"idpozo": w.idpozo, "t_forecast_start_months_from_fit_start": t0,
                      "benchmark_rate_m3_per_day": br, "benchmark_months_used": int(n_bench.get(w.idpozo, 0)),
                      "holdout_months_compared": len(g), "holdout_missing_rows": int(g.missing_row.sum()),
                      "actual_m3": act.sum(), "effective_days": eff.sum(), "calendar_days": cal.sum(),
                      "model_E_m3": fe.sum(), "model_V_m3": fv.sum(), "benchmark_E_m3": be.sum(),
                      "benchmark_V_m3": bv.sum(),
                      "shut_in_holdout": bool(((eff <= 0) | (act <= 0)).any()), "no_holdout_oil": bool(act.sum() <= 0)})
    per = pd.DataFrame(wells)
    for m in METHODS:
        for c in COMPARISONS:
            rel, lr = hc.signed_errors(per[f"{m}_{c}_m3"], per.actual_m3)
            per[f"{m}_{c}_rel_error"] = rel
            per[f"{m}_{c}_log_ratio"] = lr
    per["uptime"] = per.effective_days / per.calendar_days
    return per, pd.concat(monthly, ignore_index=True)


# --------------------------------------------------------------------------- summaries


def q(x, p_):
    x = pd.Series(x).dropna()
    return float(np.quantile(x, p_, method="linear")) if len(x) else np.nan


def summarize(df: pd.DataFrame, pad_col: str, keys: tuple, p: dict, label: dict) -> list[dict]:
    rows = []
    zero = df.loc[df.no_holdout_oil, "idpozo"]
    for mi, m in enumerate(METHODS):
        for ci, c in enumerate(COMPARISONS):
            f, a = df[f"{m}_{c}_m3"].to_numpy(), df.actual_m3.to_numpy()
            lr, rel = df[f"{m}_{c}_log_ratio"], df[f"{m}_{c}_rel_error"]
            r = dict(label, method=m, comparison=c, wells=len(df), pads=int(df[pad_col].nunique()),
                     wells_log_defined=int(lr.notna().sum()), wells_no_holdout_oil=len(zero),
                     no_holdout_oil_ids="; ".join(str(w) for w in sorted(zero)),
                     interpreted=bool(len(df) >= p["min_cell"]),
                     median_log_ratio=q(lr, 0.5), q10_log_ratio=q(lr, 0.10), q25_log_ratio=q(lr, 0.25),
                     q75_log_ratio=q(lr, 0.75), q90_log_ratio=q(lr, 0.90), median_abs_log_ratio=q(lr.abs(), 0.5),
                     median_rel_error=q(rel, 0.5), mean_rel_error=float(rel.mean()) if rel.notna().any() else np.nan,
                     aggregate_bias=hc.aggregate_bias(f, a))
            if len(df) >= 2 and df[pad_col].nunique() >= 2:
                rng = np.random.default_rng([p["seed"], *keys, mi, ci])
                med, agg = hc.pad_bootstrap(lr.to_numpy(), f, a, df[pad_col].to_numpy(), p["n_boot"], rng)
                lo_q, hi_q = (1 - p["level"]) / 2, 1 - (1 - p["level"]) / 2
                r.update(median_log_ratio_lo=q(med, lo_q), median_log_ratio_hi=q(med, hi_q),
                         aggregate_bias_lo=q(agg, lo_q), aggregate_bias_hi=q(agg, hi_q))
            rows.append(r)
    return rows


def breakdowns(df: pd.DataFrame) -> list[tuple[str, pd.Series]]:
    return [("overall", pd.Series("all", index=df.index)),
            ("history bin (truncated usable months)", df.history_bin_t12),
            ("group (5.16)", df.group),
            ("first producing year", df.first_producing_year.astype(int).astype(str)),
            ("start band", pd.cut(df.first_producing_year, BANDS[0], labels=BANDS[1]).astype(str)),
            ("b mode", df.b_mode)]


def population_masks(df: pd.DataFrame) -> dict:
    acc = df.accepted.astype(bool)
    return {"accepted_truncated": acc, "all_hindcast": df.converged.astype(bool),
            "accepted_truncated_without_b0": acc & ~df.flag_b0_no_terminal_decline.astype(bool)}


def summary_table(wh: pd.DataFrame, p: dict) -> pd.DataFrame:
    rows = []
    for si, s in enumerate(SET_ORDER):
        d_set = wh.loc[wh[f"in_{s}"]]
        for pi, (pop, pm) in enumerate(population_masks(d_set).items()):
            for sci, scope in enumerate(SCOPES):
                d = d_set.loc[pm & (True if scope == "all wells" else ~d_set.shut_in_holdout)]
                for di, (dim, cells) in enumerate(breakdowns(d)):
                    for ki, cell in enumerate(sorted(cells.unique())):
                        rows += summarize(d.loc[cells == cell], f"pad_{s}", (si, pi, sci, di, ki), p,
                                          {"set": s, "population": pop, "shut_in_scope": scope, "breakdown": dim,
                                           "cell": cell})
                # Model vs benchmark on the SAME wells: those whose four log ratios (model / benchmark,
                # E / V) are all defined, so differences between methods are not differences of wells.
                both = d[[f"{m}_{c}_log_ratio" for m in METHODS for c in COMPARISONS]].notna().all(axis=1)
                dcm = d.loc[both]
                for di, (dim, cells) in enumerate(breakdowns(dcm)[:2]):  # overall and history bin
                    for ki, cell in enumerate(sorted(cells.unique())):
                        rows += summarize(dcm.loc[cells == cell], f"pad_{s}", (si, pi, sci, 70 + di, ki), p,
                                          {"set": s, "population": pop, "shut_in_scope": scope,
                                           "breakdown": f"model-benchmark common set: {dim}", "cell": cell})
                # Sensitivities on the common set with the base (so set change and model change separate).
                if s != "base":
                    for side, sset in ((s, s), ("base", "base")):
                        dc = wh.loc[wh.in_base & wh[f"in_{s}"]]
                        dc = dc.loc[population_masks(dc)[pop] & (True if scope == "all wells" else ~dc.shut_in_holdout)]
                        rows += summarize(dc, f"pad_{sset}", (si, pi, sci, 90 + (side == "base"), 0), p,
                                          {"set": side, "population": pop, "shut_in_scope": scope,
                                           "breakdown": f"common set: base and {s}", "cell": "all"})
    return pd.DataFrame(rows)


def funnel_table(wh: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for s in SET_ORDER:
        d = wh.loc[wh[f"in_{s}"]]
        n, conv, acc = len(d), int(d.converged.sum()), int(d.accepted.sum())
        rej = d.loc[d.converged & ~d.accepted, "rejection_reason"].value_counts()
        b0 = int((d.accepted & d.flag_b0_no_terminal_decline).sum())
        zero = sorted(d.loc[d.no_holdout_oil, "idpozo"])
        rows += [
            {"set": s, "step_number": 0, "step_name": "hindcast set", "wells_in": n, "wells_excluded": 0,
             "wells_out": n, "reasons": ""},
            {"set": s, "step_number": 1, "step_name": "truncated fit converged", "wells_in": n,
             "wells_excluded": n - conv, "wells_out": conv, "reasons": f"not converged: {n - conv}" if n - conv else ""},
            {"set": s, "step_number": 2, "step_name": "accepted on the truncated fit (5.14) = headline (5.24)",
             "wells_in": conv, "wells_excluded": conv - acc, "wells_out": acc,
             "reasons": "; ".join(f"{r}: {k}" for r, k in sorted(rej.items(), key=lambda x: (-x[1], x[0])))},
            {"set": s, "step_number": 3, "step_name": "accepted without the b = 0 flag", "wells_in": acc,
             "wells_excluded": b0, "wells_out": acc - b0, "reasons": f"flag_b0_no_terminal_decline: {b0}"},
            {"set": s, "step_number": 4, "step_name": "shut in during the holdout (reported with and without)",
             "wells_in": n, "wells_excluded": int(d.shut_in_holdout.sum()),
             "wells_out": n - int(d.shut_in_holdout.sum()), "reasons": "5.21: a holdout month with tef = 0 or no oil"},
            {"set": s, "step_number": 5, "step_name": "no holdout oil (listed; out of log metrics)", "wells_in": n,
             "wells_excluded": len(zero), "wells_out": n - len(zero), "reasons": "; ".join(str(w) for w in zero)},
        ]
        # Wells with holdout oil whose MODEL forecast is zero (economic limit reached, or no effective
        # days): their model log ratio is undefined while the benchmark's may be defined.
        for c in COMPARISONS:
            zf = sorted(d.loc[(d.actual_m3 > 0) & ~(d[f"model_{c}_m3"] > 0), "idpozo"])
            rows.append({"set": s, "step_number": 6 if c == "E" else 7,
                         "step_name": f"holdout oil but zero model forecast, {c} (model log ratio undefined)",
                         "wells_in": n - len(zero), "wells_excluded": len(zf), "wells_out": n - len(zero) - len(zf),
                         "reasons": "; ".join(str(w) for w in zf)})
    return pd.DataFrame(rows)


def eur_spread_table(summ: pd.DataFrame) -> pd.DataFrame:
    """Description only: stage 5 EUR spread ln(P10/P90) next to the 12-month error spread (q90 - q10)."""
    eur = pd.read_csv(EUR_DIR / "eur_percentiles.csv", keep_default_na=False)
    eur = eur.loc[eur.sensitivity.eq("base") & eur.population.eq("base") & eur.metric.eq("eur_per_1000m_m3")]
    h = summ.loc[summ.set.eq("base") & summ.population.eq("accepted_truncated") & summ.shut_in_scope.eq("all wells")
                 & summ.method.eq("model") & summ.comparison.eq("E")
                 & summ.breakdown.isin(["group (5.16)", "overall"])].copy()
    h["group"] = np.where(h.breakdown.eq("overall"), tc.ALL, h.cell)
    out = h[["group", "wells", "pads", "interpreted", "q10_log_ratio", "q90_log_ratio", "q25_log_ratio",
             "q75_log_ratio"]].merge(eur[["group", "wells", "P10", "P90"]].rename(columns={"wells": "stage5_wells"}),
                                     on="group", how="left", validate="one_to_one")
    out["hindcast_q90_minus_q10_log"] = out.q90_log_ratio - out.q10_log_ratio
    out["hindcast_iqr_log"] = out.q75_log_ratio - out.q25_log_ratio
    out["stage5_ln_P10_over_P90"] = np.log(out.P10 / out.P90)
    out["note"] = ("description only: 12-month error spread vs 30-year EUR spread across wells; "
                   "not a measure of EUR accuracy")
    return out


# --------------------------------------------------------------------------- figures


def figures(wh, monthly, summ, p, attribution) -> list[str]:
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from profile_data import INK, INK_2, MUTED, SERIES, finish, setup_style
    setup_style()
    sign = ("Error = forecast - actual (log ratio ln F/A; positive = over-forecast); q10/q90 = error quantiles "
            "(P10/P90 are reserved for EUR).")
    edef = ("E = model over the holdout's actual effective days (uses holdout tef: decline error only); "
            "V = full uptime (calendar days).")
    young = "No hindcast well started in 2024-2025: accuracy cannot be assumed for them."
    out = []
    head = wh.loc[wh.in_base & wh.accepted]

    # 1. Cumulative forecast vs actual over the 12 months, headline population.
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.3), sharey=False)
    for ax, (title, ids) in zip(axes, [("All headline wells", head.idpozo),
                                       ("Without wells shut in during the holdout",
                                        head.loc[~head.shut_in_holdout, "idpozo"])]):
        m = monthly.loc[monthly.idpozo.isin(ids)].groupby("period_month", sort=True).sum(numeric_only=True)
        x = np.arange(1, len(m) + 1)
        for col, lab, color, ls in (("actual_m3", "actual", INK, "-"), ("model_E_m3", "model, E", SERIES[0], "-"),
                                    ("model_V_m3", "model, V", SERIES[0], "--"),
                                    ("benchmark_E_m3", "flat benchmark, E", SERIES[1], "-"),
                                    ("benchmark_V_m3", "flat benchmark, V", SERIES[1], "--")):
            ax.plot(x, m[col].cumsum() / 1e6, color=color, linestyle=ls, label=lab, linewidth=1.8)
        ax.set_title(f"{title} (n={len(ids)})", loc="left")
        ax.set_xlabel("holdout month (1 = 2025-09)")
        ax.set_ylabel("cumulative oil (million m3)")
        ax.set_xticks(x)
    axes[0].legend(loc="upper left")
    finish(fig, "stage6_cumulative", "Hindcast: 12 hidden months, forecast vs actual (sum over wells)", attribution,
           f"Base set (811), wells accepted on the truncated fit (5.24). {edef}\n{young}")
    out.append("stage6_cumulative.png")

    # 2. Per well forecast vs actual (E), model and benchmark.
    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharex=True, sharey=True)
    bins = ["24-47", "48-95", "96+"]
    for ax, m, title in zip(axes, ["model", "benchmark"], ["Model (truncated fit)", "Flat benchmark"]):
        d = head.loc[head.actual_m3 > 0]
        for i, b in enumerate(bins):
            g = d.loc[d.history_bin_t12.eq(b)]
            ax.scatter(g.actual_m3, g[f"{m}_E_m3"], s=8, alpha=0.5, color=SERIES[i], linewidths=0,
                       label=f"{b} usable months")
        lim = [max(d.actual_m3.min(), 10), d[["actual_m3", f"{m}_E_m3"]].max().max() * 1.2]
        ax.plot(lim, lim, color=INK_2, linewidth=1)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_title(title + ", E", loc="left")
        ax.set_xlabel("actual holdout oil (m3, log)")
    axes[0].set_ylabel("forecast holdout oil (m3, log)")
    axes[0].legend(loc="upper left")
    finish(fig, "stage6_wells_forecast_vs_actual", "Per well: 12-month forecast vs actual (line = perfect forecast)",
           attribution, f"Headline wells with holdout oil > 0. Above the line = over-forecast. {edef}\n{sign}")
    out.append("stage6_wells_forecast_vs_actual.png")

    # 3. Error by history length (base set bins + the 18-23 stratum of the 18-month set).
    fig, ax = plt.subplots(figsize=(10, 4.5))
    sens = SET_ORDER[1]
    cols = [("18-23", wh.loc[wh[f"in_{sens}"] & wh.accepted & wh.history_bin_t12.eq("18-23")], f"pad_{sens}")]
    cols += [(b, head.loc[head.history_bin_t12.eq(b)], "pad_base") for b in bins]
    data, labels = [], []
    for b, g, pc in cols:
        for m in METHODS:
            data.append(g[f"{m}_E_log_ratio"].dropna())
            labels.append(f"{b}\n{m}\nn={len(g)}, pads={g[pc].nunique()}")
    bp = ax.boxplot(data, tick_labels=labels, whis=(10, 90), showfliers=False, patch_artist=True,
                    medianprops={"color": INK})
    for i, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(SERIES[0] if i % 2 == 0 else SERIES[1])
        patch.set_alpha(0.35)
    ax.axhline(0, color=INK_2, linewidth=1)
    ax.set_ylabel("log ratio ln(F/A), E")
    ax.tick_params(axis="x", labelsize=7)
    ax.grid(axis="x", visible=False)
    finish(fig, "stage6_error_by_history", "Hindcast error by usable months before the holdout (E)", attribution,
           f"Headline population. Box = q25-q75, whiskers = q10-q90. 18-23 comes from the 18-month sensitivity set "
           f"(b fixed at 1.06, 5.11b). {sign}\n{young}")
    out.append("stage6_error_by_history.png")

    # 4. Error by group.
    s = summ.loc[summ.set.eq("base") & summ.population.eq("accepted_truncated") & summ.shut_in_scope.eq("all wells")
                 & summ.breakdown.eq("group (5.16)") & summ.method.eq("model") & summ.comparison.eq("E")]
    order = s.sort_values(["wells", "cell"], ascending=[False, True]).cell.tolist()
    fig, ax = plt.subplots(figsize=(12, 4.8))
    data = [head.loc[head.group.eq(g), "model_E_log_ratio"].dropna() for g in order]
    labs = []
    for g in order:
        r = s.loc[s.cell.eq(g)].iloc[0]
        labs.append(f"{g}\nn={r.wells}, pads={r.pads}" + ("" if r.interpreted else "\n(not interpreted)"))
    ax.boxplot(data, tick_labels=labs, whis=(10, 90), showfliers=False, medianprops={"color": INK})
    for i, g in enumerate(order, start=1):
        r = s.loc[s.cell.eq(g)].iloc[0]
        if pd.notna(r.get("median_log_ratio_lo")):
            ax.plot([i + 0.3] * 2, [r.median_log_ratio_lo, r.median_log_ratio_hi], color=SERIES[0], linewidth=2.5)
    ax.axhline(0, color=INK_2, linewidth=1)
    ax.set_ylabel("log ratio ln(F/A), E")
    ax.tick_params(axis="x", labelsize=7)
    ax.grid(axis="x", visible=False)
    ax.legend(handles=[Line2D([], [], color=SERIES[0], linewidth=2.5, label="95% pad-bootstrap interval of the median")],
              loc="upper right")
    finish(fig, "stage6_error_by_group", "Hindcast error by area group (5.16), model, E", attribution,
           f"Headline population, base set. Box = q25-q75, whiskers = q10-q90. Cells under {p['min_cell']} wells "
           f"are not interpreted (5.23). {sign}")
    out.append("stage6_error_by_group.png")
    return out


# --------------------------------------------------------------------------- EUR revision (5.25)

REV_METRICS = {"revision": ("revision_log", "eur_full_m3", "eur_trunc_m3"),
               "tail_revision": ("tail_revision_log", "forecast_full_tail_m3", "forecast_trunc_tail_m3")}
YARDSTICKS = {"horizon 20 y": "yardstick_horizon20", "Dmin 0.05": "yardstick_dmin005", "Dmin 0.1": "yardstick_dmin010"}


def revision_wells(wh, fits, wf, eur_full, p, rules) -> pd.DataFrame:
    """Per-well EUR_trunc, EUR_full, revision and its decomposition (5.25), for the base and 18-month sets."""
    sens = SET_ORDER[1]
    d = wh.loc[wh.in_base | wh[f"in_{sens}"]].merge(
        fits[["idpozo", "cum_oil_usable_m3"]].rename(columns={"cum_oil_usable_m3": "observed_trunc_m3"}),
        on="idpozo", how="left", validate="one_to_one")
    full = wf[["idpozo", "t_eff_end_usable_months", "accepted"]].rename(
        columns={"t_eff_end_usable_months": "tau_f_months", "accepted": "accepted_full_history"})
    n0 = len(d)
    d = d.merge(full, on="idpozo", how="left", validate="one_to_one").merge(
        eur_full.rename(columns={"eur_m3": "eur_full_m3", "observed_m3": "observed_full_m3",
                                 "forecast_m3": "forecast_full_tail_m3", "model_version": "model_version_full"}),
        on="idpozo", how="left", validate="one_to_one")
    check(len(d) == n0 and d.eur_full_m3.notna().all(), f"EUR revision: {n0:,} wells, each with EUR_full (well_eur)",
          "EUR revision: a well lacks its full-history EUR")
    check(bool((d.model_version_full == d.model_version).all()), "EUR_full and EUR_trunc share the model_version",
          "model_version differs between full and truncated EUR")
    # 5.25 defines EUR_trunc only for a converged truncated fit. Fail explicitly rather than let NaN
    # forecasts surface later as a misleading mismatch (code review F2).
    nc = sorted(d.loc[~d.converged.astype(bool), "idpozo"])
    check(not nc, f"EUR revision: all {n0:,} wells have a converged truncated fit",
          f"EUR revision (5.25): {len(nc)} wells have no converged truncated fit, so EUR_trunc is undefined "
          f"({'; '.join(str(w) for w in nc)}). 5.25 does not define their revision: decide their treatment first.")
    rows = []
    for w in d.itertuples(index=False):
        rows.append(hc.eur_revision(w.qi_m3_per_day, w.di_per_year, w.b, w.d_min_per_year, w.t_eff_fit_start_months,
                                    w.t_eff_end_usable_months, w.tau_f_months, w.observed_trunc_m3, w.actual_m3,
                                    w.eur_full_m3, w.forecast_full_tail_m3, rules.eur_horizon_years,
                                    rules.econ_limit_m3_per_day))
    d = pd.concat([d.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    tol = p["reconcile_tol"]
    check(bool(np.allclose(d.observed_full_m3 - d.observed_trunc_m3, d.actual_m3, rtol=0, atol=tol)),
          "O_full - O_trunc = actual holdout oil for every well", "observed volumes do not reconcile with the holdout")
    check(bool(np.allclose(d.tau_f_months - d.t_eff_end_usable_months, d.effective_days / p["dpm"], rtol=0, atol=1e-9)),
          "tau_f - tau_t = holdout effective days for every well", "effective-time split does not reconcile")
    check(bool(np.allclose(d.forecast_trunc_holdout_m3, d.model_E_m3, rtol=0, atol=tol)),
          "holdout term uses exactly the stored E hindcast forecast", "holdout forecast differs from model_E_m3")
    # Sanity only: reconcile_residual_m3 equals O_full - O_trunc - A_h algebraically (EUR_trunc is built
    # from the same two forecast pieces the terms subtract), so this repeats the observed-volume check
    # above. Kept on the UNROUNDED value with its 5.25 tolerance (code review F8).
    check(bool((d.reconcile_residual_m3.abs() <= tol).all()),
          f"(sanity, = observed-volume check) decomposition identity within {tol:g} m3 for every well",
          "decomposition does not reconcile")
    # Independent checks (code review F8): recompute through the stage 5 EUR function (eur.eur_well, the
    # 5.15 definition), not through hindcast.eur_revision's split at tau_f.
    #   EUR_trunc = eur_well(truncated fit, from tau_t, observed O_t);
    #   F_t[tau_f -> H] = eur_well(truncated fit, from tau_f, observed 0).forecast, so the tail term is
    #   F_f[tau_f -> H] - that. A wrong split of F_t at tau_f would fail one of the two.
    eur_t, tail_t = [], []
    for w in d.itertuples(index=False):
        args = (w.qi_m3_per_day, w.di_per_year, w.b, w.d_min_per_year, w.t_eff_fit_start_months)
        eur_t.append(eur_mod.eur_well(*args, w.t_eff_end_usable_months, w.observed_trunc_m3,
                                      rules.eur_horizon_years, rules.econ_limit_m3_per_day).eur_m3)
        tail_t.append(eur_mod.eur_well(*args, w.tau_f_months, 0.0,
                                       rules.eur_horizon_years, rules.econ_limit_m3_per_day).forecast_m3)
    check(bool(np.allclose(d.eur_trunc_m3, eur_t, rtol=0, atol=tol)),
          f"EUR_trunc = the 5.15 EUR of the truncated fit (eur.eur_well) within {tol:g} m3 for every well",
          "EUR_trunc differs from the 5.15 EUR of the truncated fit")
    check(bool(np.allclose(d.tail_term_m3, d.forecast_full_tail_m3 - np.array(tail_t), rtol=0, atol=tol)),
          f"tail term = F_full - F_trunc[tau_f -> H] recomputed by eur.eur_well, within {tol:g} m3 for every well",
          "tail term differs from its independent recomputation")
    # Written rounded to 1e-6 m3: the residual is algebraically 0 and its last bits come from DuckDB's
    # parallel float sums, which are not bit-stable between runs. + 0.0 turns -0.0 into 0.0.
    d["reconcile_residual_m3"] = d.reconcile_residual_m3.round(6) + 0.0
    d["observed_share_trunc"] = d.observed_trunc_m3 / d.eur_trunc_m3
    return d


def revision_populations(d: pd.DataFrame) -> dict:
    acc = d.accepted.astype(bool)
    return {"accepted_truncated": acc, "all_hindcast": d.converged.astype(bool),
            "accepted_both_fits": acc & d.accepted_full_history.astype(bool),
            "accepted_truncated_without_b0": acc & ~d.flag_b0_no_terminal_decline.astype(bool)}


def summarize_revision(df, pad_col, keys, p, label, yard) -> list[dict]:
    rows = []
    for mi, (name, (col, num, den)) in enumerate(REV_METRICS.items()):
        r_ = df[col]
        r = dict(label, metric=name, wells=len(df), pads=int(df[pad_col].nunique()),
                 wells_defined=int(r_.notna().sum()), interpreted=bool(len(df) >= p["min_cell"]),
                 median=q(r_, 0.5), q10=q(r_, 0.10), q25=q(r_, 0.25), q75=q(r_, 0.75), q90=q(r_, 0.90),
                 median_abs=q(r_.abs(), 0.5), aggregate=hc.aggregate_bias(df[num], df[den]),
                 median_d_hold=q(df.d_hold, 0.5), median_d_tail=q(df.d_tail, 0.5))
        if len(df) >= 2 and df[pad_col].nunique() >= 2:
            rng = np.random.default_rng([p["seed"], *keys, mi])
            med, agg = hc.pad_bootstrap(r_.to_numpy(), df[num].to_numpy(), df[den].to_numpy(), df[pad_col].to_numpy(),
                                        p["n_boot"], rng)
            lo_q, hi_q = (1 - p["level"]) / 2, 1 - (1 - p["level"]) / 2
            r.update(median_lo=q(med, lo_q), median_hi=q(med, hi_q), aggregate_lo=q(agg, lo_q),
                     aggregate_hi=q(agg, hi_q))
            r["interval_includes_zero"] = bool(r["median_lo"] <= 0 <= r["median_hi"])
        for sens_name, key in YARDSTICKS.items():
            r[f"abs_median_vs_{key}"] = ("smaller" if abs(r["median"]) < yard[sens_name] else "larger") \
                if pd.notna(r["median"]) else ""
        rows.append(r)
    return rows


def revision_tables(d: pd.DataFrame, p: dict):
    ys = pd.read_csv(EUR_DIR / "eur_sensitivity.csv", keep_default_na=False)
    ys = ys.loc[ys.population.eq("base") & ys.group.eq(tc.ALL) & ys.percentile.eq("P50")
                & ys.sensitivity.isin(list(YARDSTICKS))]
    check(set(ys.sensitivity) == set(YARDSTICKS), "yardsticks read from eur_sensitivity.csv",
          "a yardstick is missing from eur_sensitivity.csv")
    yard = {r.sensitivity: abs(float(np.log(r.ratio_own))) for r in ys.itertuples()}
    yard_tab = pd.DataFrame([{"sensitivity": k, "all_areas_P50_ratio_to_base": float(ys.loc[ys.sensitivity.eq(k),
                              "ratio_own"].iloc[0]), "abs_log_ratio": v, "source": "reports/eur/eur_sensitivity.csv"}
                             for k, v in yard.items()])
    head = d.loc[d.in_base & d.accepted.astype(bool)]
    c1, c2 = q(head.observed_share_trunc, 1 / 3), q(head.observed_share_trunc, 2 / 3)
    labels = [f"T1 lowest observed share (<= {c1:.3f})", f"T2 ({c1:.3f}-{c2:.3f}]", f"T3 highest (> {c2:.3f})"]
    d = d.copy()
    d["observed_share_tertile"] = pd.cut(d.observed_share_trunc, [-np.inf, c1, c2, np.inf], labels=labels).astype(str)
    rows = []
    for si, s in enumerate(SET_ORDER[:2]):
        d_set = d.loc[d[f"in_{s}"]]
        for pi, (pop, pm) in enumerate(revision_populations(d_set).items()):
            for sci, scope in enumerate(SCOPES):
                dd = d_set.loc[pm & (True if scope == "all wells" else ~d_set.shut_in_holdout)]
                dims = breakdowns(dd) + [("observed share tertile (of EUR_trunc)", dd.observed_share_tertile)]
                for di, (dim, cells) in enumerate(dims):
                    for ki, cell in enumerate(sorted(cells.unique())):
                        rows += summarize_revision(dd.loc[cells == cell], f"pad_{s}", (100 + si, pi, sci, di, ki), p,
                                                   {"set": s, "population": pop, "shut_in_scope": scope,
                                                    "breakdown": dim, "cell": cell}, yard)
    summ = pd.DataFrame(rows)
    # Description only: spread of R per group next to the stage 5 EUR spread.
    eur = pd.read_csv(EUR_DIR / "eur_percentiles.csv", keep_default_na=False)
    eur = eur.loc[eur.sensitivity.eq("base") & eur.population.eq("base") & eur.metric.eq("eur_per_1000m_m3")]
    h = summ.loc[summ.set.eq("base") & summ.population.eq("accepted_truncated") & summ.shut_in_scope.eq("all wells")
                 & summ.metric.eq("revision") & summ.breakdown.isin(["group (5.16)", "overall"])].copy()
    h["group"] = np.where(h.breakdown.eq("overall"), tc.ALL, h.cell)
    spread = h[["group", "wells", "pads", "interpreted", "q10", "q90"]].merge(
        eur[["group", "P10", "P90"]], on="group", how="left", validate="one_to_one")
    spread["revision_q90_minus_q10"] = spread.q90 - spread.q10
    spread["stage5_ln_P10_over_P90"] = np.log(spread.P10 / spread.P90)
    spread["note"] = "description only: stability of EUR estimates vs EUR spread across wells; not EUR accuracy"
    keep = ["idpozo", "in_base", f"in_{SET_ORDER[1]}", "group", "first_producing_year", "history_bin_t12", "b_mode",
            "accepted", "accepted_full_history", "flag_b0_no_terminal_decline", "shut_in_holdout", "no_holdout_oil",
            f"pad_base", f"pad_{SET_ORDER[1]}", "observed_trunc_m3", "forecast_trunc_holdout_m3",
            "forecast_trunc_tail_m3", "eur_trunc_m3", "actual_m3", "observed_full_m3", "forecast_full_tail_m3",
            "eur_full_m3", "holdout_term_m3", "tail_term_m3", "d_hold", "d_tail", "revision_log", "tail_revision_log",
            "reconcile_residual_m3", "observed_share_trunc", "observed_share_tertile", "model_version"]
    return d[keep].sort_values("idpozo").reset_index(drop=True), summ, spread, yard_tab


def revision_figure(d, yard_tab, p, attribution) -> str:
    import matplotlib.pyplot as plt
    from profile_data import INK, INK_2, MUTED, SERIES, finish, setup_style
    setup_style()
    sens = SET_ORDER[1]
    head = d.loc[d.in_base & d.accepted]
    stratum = d.loc[d[f"in_{sens}"] & d.accepted & d.history_bin_t12.eq("18-23")]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.6), sharey=True)
    groups_h = [("18-23*", stratum, f"pad_{sens}")] + [(b, head.loc[head.history_bin_t12.eq(b)], "pad_base")
                                                       for b in ["24-47", "48-95", "96+"]]
    tert = sorted(head.observed_share_tertile.unique())
    panels = [("revision_log", "R = ln(EUR_full / EUR_trunc)", groups_h),
              ("tail_revision_log", "R_tail = tail forecast, full / truncated", groups_h),
              ("tail_revision_log", "R_tail by observed share of EUR_trunc",
               [(t.split(" ")[0], head.loc[head.observed_share_tertile.eq(t)], "pad_base") for t in tert])]
    for ax, (col, title, groups) in zip(axes, panels):
        data = [g[col].dropna() for _, g, _ in groups]
        ax.boxplot(data, tick_labels=[f"{lab}\nn={len(g)}, pads={g[pc].nunique()}" for lab, g, pc in groups],
                   whis=(10, 90), showfliers=False, medianprops={"color": INK})
        ax.axhline(0, color=INK_2, linewidth=1)
        for i, r in enumerate(yard_tab.itertuples()):
            for sgn in (1, -1):
                ax.axhline(sgn * r.abs_log_ratio, color=SERIES[i + 2], linewidth=0.9, linestyle="--",
                           label=f"+/- stage 5 {r.sensitivity} effect" if (sgn == 1 and ax is axes[0]) else None)
        ax.set_title(title, loc="left", fontsize=9)
        ax.tick_params(axis="x", labelsize=7)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("log ratio (positive = EUR up when 12 months are added)")
    axes[0].legend(loc="lower left", fontsize=7)
    finish(fig, "stage6_eur_revision", "How much the EUR estimate moves when 12 months of history are added",
           attribution,
           "Stability, NOT accuracy: true ultimate recovery is unknown; both fits share data up to T-12; the late "
           "decline (Dmin, b) stays an assumption. Headline: accepted on the truncated fit (5.25); box = q25-q75, "
           "whiskers = q10-q90 (error quantiles; P10/P90 reserved for EUR).\n*18-23: 18-month sensitivity set, b fixed "
           "in the truncated fit and free in the full fit. EUR: 30 effective years, 1 m3/d, tef = days in the month "
           "(5.15). No 2024-2025 wells.")
    return "stage6_eur_revision.png"


# --------------------------------------------------------------------------- main


def write_csv(name, frame):
    frame.to_csv(OUT_DIR / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n",
                 float_format="%.6g", date_format="%Y-%m-%d")


def main() -> int:
    import duckdb
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))  # writes stage 6 tables only
    try:
        p = params(con)
        (sets, hold, info, pts, wells, rules, wf, _, (cut, first, t_end), snap, long_shutin) = ev.load(con)
        global SET_ORDER
        SET_ORDER = ["base", f"min{p['min_sens']}", "gor356", "gor900"]  # labels from the parameters
        check(set(sets) == set(SET_ORDER), f"sets: {', '.join(SET_ORDER)}", f"unexpected sets {sorted(sets)}")
        check(len(sets["base"]) == int(con.execute("SELECT count(*) FROM well_universe WHERE in_hindcast").fetchone()[0]),
              f"base hindcast set = well_universe.in_hindcast ({len(sets['base']):,})", "base set mismatch")
        print(f"Model: {rules.model_version}; holdout {first} .. {t_end}; truncated history up to {cut}")
        print("Sets: " + ", ".join(f"{k} {len(v):,}" for k, v in sets.items()))

        # ---- truncated fits (frozen rules) and forecasts
        fits = fit.assemble(fit.fit_all(pts, wells, rules), wells, rules, cut, long_shutin)
        check(len(fits) == len(wells) and fits.idpozo.is_unique,
              f"truncated fits: {len(fits):,} wells, one row each", "truncated fit rows mismatch")
        for s, ids in sets.items():
            d = fits.loc[fits.idpozo.isin(ids)]
            n_conv = int(d.converged.sum())
            check(n_conv + int((~d.converged).sum()) == len(ids),
                  f"{s}: fitted {n_conv:,} + not fitted {len(ids) - n_conv:,} = hindcast set {len(ids):,}",
                  f"{s}: fitted + not fitted != set size")
        ids_all = sorted(fits.idpozo)
        grid = holdout_grid(hold, ids_all, first, t_end)
        check(len(grid) == 12 * len(ids_all), f"holdout months compared: 12 per well ({len(grid):,} rows)",
              "holdout grid size mismatch")
        per, monthly = forecasts(fits, grid, pts, rules, p)
        check(len(per) == len(fits), "one forecast row per truncated fit", "forecast rows mismatch")

        # ---- well table
        mapping, _groups = tc.group_map(wf, p["min_group"])
        keep = ["idpozo", "areapermisoconcesion_norm", "first_producing_year", "converged", "accepted",
                "rejection_reason", "b_mode", "qi_m3_per_day", "di_per_year", "b", "d_min_per_year",
                "n_fit_usable_months", "log_rmse", "drop3_forecast_change", "flag_b0_no_terminal_decline",
                "t_eff_fit_start_months", "t_eff_end_usable_months", "fit_window_first_month", "fit_window_last_month"]
        wh = fits[keep].merge(per, on="idpozo", how="left", validate="one_to_one")
        check(len(wh) == len(fits), "well table: row count unchanged by the join", "well table join changed rows")
        wh["history_bin_t12"] = pd.cut(wh.n_fit_usable_months, ev.HISTORY_BINS[0], labels=ev.HISTORY_BINS[1]).astype(str)
        wh["group"] = wh.areapermisoconcesion_norm.map(mapping).fillna(tc.OTHER)
        coords = info.set_index("idpozo")[["coordenadax", "coordenaday"]]
        for s in SET_ORDER:
            wh[f"in_{s}"] = wh.idpozo.isin(sets[s])
            d = wh.loc[wh[f"in_{s}"]].sort_values("idpozo")
            c = coords.loc[d.idpozo]
            pads = hc.pad_clusters(d.idpozo.to_numpy(), c.coordenadax.to_numpy(), c.coordenaday.to_numpy(),
                                   p["pad_radius"])
            wh[f"pad_{s}"] = wh.idpozo.map(dict(zip(d.idpozo, pads)))
        wh["truncated_history_end_month"] = cut
        wh["holdout_first_month"] = first
        wh["holdout_last_month"] = t_end
        wh["model_version"] = rules.model_version
        wh["snapshot_date"] = snap[0]

        print("Summaries and pad bootstrap ...")
        summ = summary_table(wh, p)
        funnel = funnel_table(wh)
        spread = eur_spread_table(summ)

        # ---- EUR revision (5.25): new tables only; nothing above depends on it.
        print("EUR revision (5.25) ...")
        eur_full = con.execute("""SELECT idpozo, eur_m3, observed_m3, forecast_m3, model_version FROM well_eur
                                  WHERE sensitivity = 'base' ORDER BY idpozo""").df()
        rev_wells = revision_wells(wh, fits, wf, eur_full, p, rules)
        rev_wells, rev_summ, rev_spread, rev_yard = revision_tables(rev_wells, p)
        for s in SET_ORDER[:2]:
            for pop, m in revision_populations(rev_wells.loc[rev_wells[f"in_{s}"]].merge(
                    wh[["idpozo", "converged"]], on="idpozo", how="left")).items():
                row = rev_summ.loc[rev_summ.set.eq(s) & rev_summ.population.eq(pop) & rev_summ.shut_in_scope.eq(
                    "all wells") & rev_summ.breakdown.eq("overall") & rev_summ.metric.eq("revision")]
                check(int(row.wells.iloc[0]) == int(m.sum()),
                      f"EUR revision {s} / {pop}: {int(m.sum()):,} wells with both EUR values",
                      f"EUR revision {s} / {pop}: well count mismatch")

        con.execute("BEGIN TRANSACTION")
        for name, frame in {"well_hindcast": wh, "hindcast_monthly": monthly, "hindcast_summary": summ,
                            "hindcast_funnel": funnel, "hindcast_vs_eur_spread": spread}.items():
            fit.write_table(con, name, frame)
        for name, frame in {"eur_revision_wells": rev_wells, "eur_revision_summary": rev_summ,
                            "eur_revision_vs_eur_spread": rev_spread, "eur_revision_yardsticks": rev_yard}.items():
            fit.write_table(con, name, frame)
        con.execute("COMMIT")
    except BaseException:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        con.close()
        raise
    con.close()
    for name, frame in {"well_hindcast": wh, "hindcast_monthly": monthly, "hindcast_summary": summ,
                        "hindcast_funnel": funnel, "hindcast_vs_eur_spread": spread}.items():
        write_csv(name, frame)
    attribution = (f"Source: Secretaría de Energía, datos.energia.gob.ar (CC-BY 4.0). Snapshot {snap[0]:%Y-%m-%d} "
                   f"(production file modified {str(snap[1])[:10]}).")
    figs = figures(wh, monthly, summ, p, attribution)
    for name, frame in {"eur_revision_wells": rev_wells, "eur_revision_summary": rev_summ,
                        "eur_revision_vs_eur_spread": rev_spread, "eur_revision_yardsticks": rev_yard}.items():
        write_csv(name, frame)
    figs.append(revision_figure(rev_wells, rev_yard, p, attribution))
    h = summ.loc[summ.set.eq("base") & summ.population.eq("accepted_truncated") & summ.shut_in_scope.eq("all wells")
                 & summ.breakdown.eq("overall")]
    for r in h.itertuples():
        print(f"  {r.method:9s} {r.comparison}: wells {r.wells}, median ln(F/A) {r.median_log_ratio:+.3f} "
              f"[{r.median_log_ratio_lo:+.3f}, {r.median_log_ratio_hi:+.3f}], aggregate bias {r.aggregate_bias:+.3f}")
    print(f"Wrote 5 tables, 5 CSVs in reports/hindcast/ and figures: {', '.join(figs)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except fit.CheckFailed as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        sys.exit(1)
