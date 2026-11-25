"""Stage 4, gate 2 evidence: fit candidate model definitions to all fit-universe
wells and report FIT BEHAVIOUR only (convergence, bound hits, identifiability,
quality metrics, stability). By the author's instruction: no EUR distribution,
no EUR by area or group, no forecast-volume ranking, no hindcast.

Run from the repository root, after src/load.py:

    .venv\\Scripts\\python src\\fit_evidence.py

Reads the database read-only. Writes reports/fit/gate2_*.csv and
reports/figures/stage4_*.png. The criteria each decision is judged by were
written before this ran: docs/plans/stage-4-plan.md, section 2.
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arps  # noqa: E402
import decline_fit as dfit  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "fit"
FIG_DIR = REPO_ROOT / "reports" / "figures"

SEED = 20261124
HISTORY_BINS = [(12, 23, "12-23"), (24, 47, "24-47"), (48, 95, "48-95"), (96, 10_000, "96+")]
AREA_GROUPS = ["loma campana", "la amarga chica", "bandurria sur", "bajada del palo oeste"]
SAMPLE_PER_CELL = 4
D_MIN_BASE = 0.08                       # nominal per year, plan midpoint (decision pending)
D_MIN_CANDIDATES = (0.05, 0.08, 0.10, 0.15)  # nominal per year
B_UPPER_CANDIDATES = (1.0, 1.5, 2.0)
LOSSES = ("linear", "soft_l1")
B_GRID = np.round(np.arange(0.0, 2.0001, 0.05), 2)
STABILITY_DROP = 3
STABILITY_YEARS = 5.0
HORIZONS_YEARS = (20.0, 30.0)
ECON_LIMITS = (0.5, 1.0, 2.0)            # m3 per effective day
# Rejection thresholds, stated in the plan BEFORE any fit (section 2, 5.14).
REJECT_LOG_RMSE = np.log(2.0)
REJECT_LAST_THIRD = np.log(1.5)
REJECT_DROP3 = 0.25
REJECT_QI_RATIO = (1 / 3, 3.0)


# --------------------------------------------------------------------------- inputs


def load_inputs():
    import duckdb
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        pts = con.execute("""
            SELECT f.idpozo, f.period_month, f.t_eff_months, f.oil_rate_m3_per_day
            FROM well_month_fit AS f
            JOIN well_universe AS u USING (idpozo)
            WHERE u.in_fit_universe AND f.is_fit_usable
            ORDER BY f.idpozo, f.period_month""").df()
        wells = con.execute("""
            WITH m AS (
                SELECT idpozo,
                       count(*) FILTER (WHERE in_usable_history AND is_producing)            AS n_producing_usable,
                       count(*) FILTER (WHERE fit_exclusion_reason = 'tef below minimum fraction') AS n_low_tef,
                       max(t_eff_months + effective_days / 2 / param_num('5.3', 'days_per_month'))
                           FILTER (WHERE in_usable_history AND t_eff_months IS NOT NULL)      AS t_eff_end_months
                FROM well_month_fit GROUP BY idpozo)
            SELECT u.idpozo, u.areapermisoconcesion_norm, u.first_producing_month,
                   u.n_fit_usable_months, u.usable_history_end_reason, u.has_long_shutin, u.refrac_cut,
                   u.fit_start_producing_month_number,
                   m.n_low_tef / m.n_producing_usable AS low_tef_share, m.t_eff_end_months
            FROM well_universe AS u JOIN m USING (idpozo)
            WHERE u.in_fit_universe ORDER BY u.idpozo""").df()
        shutin12 = set(con.execute("""
            SELECT DISTINCT e.idpozo FROM well_shutin_episode AS e
            JOIN well_universe AS u USING (idpozo)
            WHERE u.in_fit_universe
              AND e.shutin_months >= param_num('5.3', 'long_shutin_sensitivity_months')
              AND e.shutin_months <  param_num('5.3', 'long_shutin_months')
              AND e.restart_month <= u.usable_history_end_month""").df().idpozo)
        hist = con.execute("""
            SELECT f.idpozo, f.period_month, f.t_eff_months, f.oil_rate_m3_per_day, f.is_fit_usable
            FROM well_month_fit AS f JOIN well_universe AS u USING (idpozo)
            WHERE u.in_fit_universe AND f.in_usable_history AND f.is_producing
            ORDER BY f.idpozo, f.period_month""").df()
        snap = con.execute("SELECT snapshot_date, source_last_modified FROM snapshot_log "
                           "WHERE source = 'production'").fetchone()
    finally:
        con.close()
    wells["history_bin"] = pd.cut(wells.n_fit_usable_months, [0, 23, 47, 95, 10_000],
                                  labels=[b[2] for b in HISTORY_BINS]).astype(str)
    wells["area_group"] = np.where(wells.areapermisoconcesion_norm.isin(AREA_GROUPS),
                                   wells.areapermisoconcesion_norm, "other areas")
    wells["shutin12_changes"] = wells.idpozo.isin(shutin12)
    # t since the fit start, months: first fit-usable point is the peak month.
    t0 = pts.groupby("idpozo").t_eff_months.transform("min")
    pts["t_months"] = pts.t_eff_months - t0
    wells = wells.merge(pts.groupby("idpozo").t_eff_months.min().rename("t_eff_fit_start_months"),
                        left_on="idpozo", right_index=True)
    return pts, wells, hist, snap


# --------------------------------------------------------------------------- per-well work


def _five_year_change(full: dfit.FitResult, part: dfit.FitResult, t_end_years: float) -> float:
    """Relative change of the 5-year forecast volume from the end of the full window."""
    if not (full.converged and part.converged):
        return np.nan
    v_full = arps.forecast_volume_m3(t_end_years, t_end_years + STABILITY_YEARS, full.qi_m3_per_day,
                                     full.di_per_year, full.b, full.d_min_per_year)
    v_part = arps.forecast_volume_m3(t_end_years, t_end_years + STABILITY_YEARS, part.qi_m3_per_day,
                                     part.di_per_year, part.b, part.d_min_per_year)
    return (v_part - v_full) / v_full if v_full > 0 else np.nan


def _summarize(name: str, r: dfit.FitResult, drop: dfit.FitResult, t_end_years: float) -> dict:
    d = {k: v for k, v in asdict(r).items() if k != "residuals"}
    d = {f"{name}__{k}": v for k, v in d.items()}
    d[f"{name}__drop3_change"] = _five_year_change(r, drop, t_end_years)
    return d


def work_on_well(args):
    """All fits for one well (run in a worker process)."""
    idpozo, t, q, configs, b_typ, do_profile = args
    out = {"idpozo": idpozo}
    t_end_years = t[-1] / 12.0
    resid_tail = {}
    for name, cfg in configs.items():
        r = dfit.fit_well(t, q, cfg)
        drop = dfit.fit_well(t[:-STABILITY_DROP], q[:-STABILITY_DROP], cfg)
        out.update(_summarize(name, r, drop, t_end_years))
        if do_profile and name == "free_b2_linear" and r.converged:
            res = r.residuals
            mad = np.median(np.abs(res - np.median(res)))
            resid_tail = {"n_resid": len(res),
                          "n_resid_beyond_3rsd": int(np.sum(np.abs(res - np.median(res)) > 3 * 1.4826 * mad))
                          if mad > 0 else 0}
            sse = dfit.profile_b(t, q, cfg, B_GRID)
            best = min(r.sse_log, np.nanmin(sse)) if np.isfinite(sse).any() else r.sse_log
            lo, hi = dfit.profile_interval(B_GRID, sse, best, r.n_points)
            out.update({"profile_b_low": lo, "profile_b_high": hi})
    out.update(resid_tail)
    if b_typ is not None:
        base = configs["free_b2_linear"]
        for name, cfg in {"optB_fixed": replace(base, b_fixed=b_typ[0]),
                          "optC_penalized": replace(base, b_prior=b_typ)}.items():
            r = dfit.fit_well(t, q, cfg)
            drop = dfit.fit_well(t[:-STABILITY_DROP], q[:-STABILITY_DROP], cfg)
            out.update(_summarize(name, r, drop, t_end_years))
    return out


def run_parallel(tasks):
    workers = max(1, min(8, (os.cpu_count() or 2) - 1))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(work_on_well, tasks, chunksize=8))


# --------------------------------------------------------------------------- evidence tables


def rejection_reasons(fr: pd.DataFrame, name: str) -> pd.Series:
    """First failing reason per well, in the order of the plan (5.14)."""
    c = lambda k: fr[f"{name}__{k}"]  # noqa: E731
    reason = pd.Series("accepted", index=fr.index)
    ratio = c("qi_over_observed_peak")
    rules = [
        ("not converged", ~c("converged").astype(bool)),
        ("non-physical qi", (ratio < REJECT_QI_RATIO[0]) | (ratio > REJECT_QI_RATIO[1])),
        ("poor fit (log-RMSE > ln 2)", c("log_rmse") > REJECT_LOG_RMSE),
        ("systematic misfit (|last-third resid| > ln 1.5)", c("last_third_mean_resid").abs() > REJECT_LAST_THIRD),
        ("unstable forecast (drop-3 change > 25%)", c("drop3_change").abs() > REJECT_DROP3),
    ]
    for label, mask in reversed(rules):  # earlier rules overwrite later ones = first failing wins
        reason = reason.mask(mask.fillna(False), label)
    return reason


def build_tables(fr: pd.DataFrame, wells: pd.DataFrame, run_names: list[str]):
    fr = fr.merge(wells, on="idpozo")
    bins = [b[2] for b in HISTORY_BINS]

    # 1. Candidate summary by history bin (behaviour only).
    rows = []
    for name in run_names:
        reason = rejection_reasons(fr, name)
        for hb in bins + ["all"]:
            m = fr.history_bin.eq(hb) if hb != "all" else pd.Series(True, index=fr.index)
            g = fr.loc[m]
            conv = g[f"{name}__converged"].astype(bool)
            rows.append({
                "candidate": name, "history_bin": hb, "wells": int(m.sum()),
                "converged": int(conv.sum()),
                "b_at_upper_share": round(float(g.loc[conv, f"{name}__b_at_upper"].mean()), 4),
                "b_at_lower_share": round(float(g.loc[conv, f"{name}__b_at_lower"].mean()), 4),
                "di_at_bound_share": round(float(g.loc[conv, f"{name}__di_at_bound"].mean()), 4),
                "b_median": round(float(g.loc[conv, f"{name}__b"].median()), 3),
                "log_rmse_median": round(float(g.loc[conv, f"{name}__log_rmse"].median()), 3),
                "lag1_autocorr_median": round(float(g.loc[conv, f"{name}__lag1_autocorr"].median()), 3),
                "start_dependent_share": round(float(g.loc[conv, f"{name}__start_dependent"].mean()), 4),
                "drop3_abs_change_median": round(float(g.loc[conv, f"{name}__drop3_change"].abs().median()), 4),
                "rejected": int((reason[m] != "accepted").sum()),
            })
    summary = pd.DataFrame(rows)

    # 2. Rejection counts by reason (first failing) and every rule on its own.
    rej = []
    for name in run_names:
        reason = rejection_reasons(fr, name)
        for r, n in reason.value_counts().sort_index().items():
            rej.append({"candidate": name, "count_type": "first failing reason", "reason": r, "wells": int(n)})
    rejections = pd.DataFrame(rej)

    # 3. Identifiability of b (free b in [0, 2], plain loss).
    width = fr.profile_b_high - fr.profile_b_low
    fr["profile_width"] = width
    fr["profile_touches_lower"] = fr.profile_b_low <= B_GRID[0] + 1e-9
    fr["profile_touches_upper"] = fr.profile_b_high >= B_GRID[-1] - 1e-9
    fr["unidentified"] = width > 0.5 * (B_GRID[-1] - B_GRID[0])
    ident = (fr.groupby("history_bin")
             .agg(wells=("idpozo", "size"),
                  profile_width_median=("profile_width", "median"),
                  share_width_over_half_range=("unidentified", "mean"),
                  share_touching_lower=("profile_touches_lower", "mean"),
                  share_touching_upper=("profile_touches_upper", "mean"),
                  se_b_median=("free_b2_linear__se_b", "median"),
                  corr_b_ln_di_median=("free_b2_linear__corr_b_ln_di", "median"))
             .reindex(bins).reset_index().round(4))

    # 4. Upper-bound criterion: well-identified fits = 48+ usable months and a
    # profile interval touching neither bound.
    wid = fr.n_fit_usable_months.ge(48) & ~fr.profile_touches_lower & ~fr.profile_touches_upper
    fr["well_identified"] = wid
    bound_rows = []
    for ub in B_UPPER_CANDIDATES:
        name = f"free_b{ub:g}_linear"
        at_up = fr.loc[wid, f"{name}__b_at_upper"].astype(bool)
        bound_rows.append({"b_upper_candidate": ub, "well_identified_fits": int(wid.sum()),
                           "at_upper_bound": int(at_up.sum()),
                           "share_at_upper_bound": round(float(at_up.mean()), 4)})
    bounds = pd.DataFrame(bound_rows)

    # 5. Plain vs robust loss: pooled residual tails of the plain fits.
    tails = pd.DataFrame([{
        "residuals": int(fr.n_resid.sum()), "beyond_3_robust_sd": int(fr.n_resid_beyond_3rsd.sum()),
        "share": round(float(fr.n_resid_beyond_3rsd.sum() / fr.n_resid.sum()), 5),
        "normal_expectation": 0.0027, "criterion_threshold": 0.01}])
    return fr, summary, rejections, ident, bounds, tails


def b_typical(fr: pd.DataFrame) -> tuple[float, float]:
    """Typical b and spread from well-identified fits (median, 1.4826 x MAD)."""
    b = fr.loc[fr.well_identified, "free_b2_linear__b"]
    med = float(b.median())
    return med, float(1.4826 * np.median(np.abs(b - med)))


def short_history_table(fr: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, label in [("free_b2_linear", "A free b (0-2)"), ("optB_fixed", "B fixed b"),
                        ("optC_penalized", "C penalized b")]:
        reason = rejection_reasons(fr, name)
        for hb in [b[2] for b in HISTORY_BINS]:
            g = fr.loc[fr.history_bin.eq(hb)]
            conv = g[f"{name}__converged"].astype(bool)
            rows.append({
                "option": label, "history_bin": hb, "wells": len(g), "converged": int(conv.sum()),
                "b_median": round(float(g.loc[conv, f"{name}__b"].median()), 3),
                "b_iqr": round(float(g.loc[conv, f"{name}__b"].quantile(0.75)
                                     - g.loc[conv, f"{name}__b"].quantile(0.25)), 3),
                "b_at_a_bound_share": round(float((g.loc[conv, f"{name}__b_at_upper"].astype(bool)
                                                   | g.loc[conv, f"{name}__b_at_lower"].astype(bool)).mean()), 4),
                "se_ln_di_median": round(float(g.loc[conv, f"{name}__se_ln_di"].median()), 3),
                "log_rmse_median": round(float(g.loc[conv, f"{name}__log_rmse"].median()), 3),
                "drop3_abs_change_median": round(float(g.loc[conv, f"{name}__drop3_change"].abs().median()), 4),
                "drop3_over_25pct_share": round(float((g.loc[conv, f"{name}__drop3_change"].abs() > REJECT_DROP3).mean()), 4),
                "rejected_share": round(float((reason[g.index] != "accepted").mean()), 4),
            })
    return pd.DataFrame(rows)


def dmin_horizon_econ(fr: pd.DataFrame, hist: pd.DataFrame, wells: pd.DataFrame):
    """Dmin, horizon and economic-limit evidence (fit/forecast behaviour, no EUR totals)."""
    # Late-life decline of the longest histories: exponential fit to the last 24 usable months.
    long_ids = wells.loc[wells.n_fit_usable_months >= 96, "idpozo"]
    fit_pts = hist.loc[hist.is_fit_usable & hist.idpozo.isin(long_ids)]
    late = []
    for w, g in fit_pts.groupby("idpozo"):
        g = g.tail(24)
        slope = np.polyfit(g.t_eff_months / 12.0, np.log(g.oil_rate_m3_per_day), 1)[0]
        late.append({"idpozo": w, "late_decline_nominal_per_year": -slope,
                     "last12_median_rate_m3_per_day": float(g.tail(12).oil_rate_m3_per_day.median())})
    late = pd.DataFrame(late)
    q = late.late_decline_nominal_per_year.quantile([0.1, 0.25, 0.5, 0.75, 0.9])
    late_summary = pd.DataFrame([{
        "wells_96plus": len(late), **{f"late_decline_q{int(p * 100)}": round(float(v), 4) for p, v in q.items()},
        "median_effective_per_year": round(float(arps.effective_from_nominal(q.loc[0.5])), 4)}])
    econ = pd.DataFrame([{
        "wells_96plus": len(late),
        **{f"share_last12_rate_below_{lim:g}": round(float((late.last12_median_rate_m3_per_day < lim).mean()), 4)
           for lim in ECON_LIMITS}}])

    # Forecast behaviour of the baseline fits (free b in [0, 2], plain loss).
    rows = []
    name = "free_b2_linear"
    for _, w in fr.loc[fr[f"{name}__converged"].astype(bool)].iterrows():
        qi, di, b = w[f"{name}__qi_m3_per_day"], w[f"{name}__di_per_year"], w[f"{name}__b"]
        t_start = w.t_eff_fit_start_months / 12.0          # fit start, years since first production
        t_end = w.t_eff_end_months / 12.0 - t_start          # end of usable history, years since fit start
        rec = {"idpozo": w.idpozo, "history_bin": w.history_bin}
        for dmin in D_MIN_CANDIDATES:
            t_sw = arps.switch_time_years(di, b, dmin)
            h30 = HORIZONS_YEARS[1] - t_start
            total = arps.forecast_volume_m3(t_end, h30, qi, di, b, dmin)
            after = arps.forecast_volume_m3(max(t_end, t_sw), h30, qi, di, b, dmin) if np.isfinite(t_sw) else 0.0
            rec[f"share_forecast_after_switch_dmin{dmin:g}"] = after / total if total > 0 else np.nan
        dmin = D_MIN_BASE
        f30 = arps.forecast_volume_m3(t_end, HORIZONS_YEARS[1] - t_start, qi, di, b, dmin)
        f20_30 = arps.forecast_volume_m3(max(t_end, HORIZONS_YEARS[0] - t_start), HORIZONS_YEARS[1] - t_start,
                                         qi, di, b, dmin)
        rec["share_forecast_in_years_20_30"] = f20_30 / f30 if f30 > 0 else np.nan
        for lim in ECON_LIMITS:
            rec[f"years_to_rate_{lim:g}"] = t_start + arps.time_to_rate_years(lim, qi, di, b, dmin)
        rows.append(rec)
    fb = pd.DataFrame(rows)
    dmin_sens = []
    for dmin in D_MIN_CANDIDATES:
        s = fb[f"share_forecast_after_switch_dmin{dmin:g}"]
        dmin_sens.append({"d_min_nominal_per_year": dmin,
                          "d_min_effective_per_year": round(float(arps.effective_from_nominal(dmin)), 4),
                          "median_share_of_30y_forecast_after_switch": round(float(s.median()), 4),
                          "q25": round(float(s.quantile(0.25)), 4), "q75": round(float(s.quantile(0.75)), 4)})
    horizon = (fb.groupby("history_bin").share_forecast_in_years_20_30
               .describe(percentiles=[0.25, 0.5, 0.75]).reset_index())
    horizon.loc[len(horizon)] = ["all", *fb.share_forecast_in_years_20_30.describe(percentiles=[0.25, 0.5, 0.75]).values]
    econ_time = pd.DataFrame([{
        "econ_limit_m3_per_day": lim,
        "median_years_since_first_production": round(float(fb[f"years_to_rate_{lim:g}"].median()), 2),
        "share_reached_before_20y": round(float((fb[f"years_to_rate_{lim:g}"] < 20).mean()), 4),
        "share_reached_before_30y": round(float((fb[f"years_to_rate_{lim:g}"] < 30).mean()), 4)}
        for lim in ECON_LIMITS])
    return late, late_summary, econ, pd.DataFrame(dmin_sens), horizon.round(4), econ_time


# --------------------------------------------------------------------------- sample and figures


def pick_sample(wells: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    chosen, cells = [], []
    for hb in [b[2] for b in HISTORY_BINS]:
        for ag in AREA_GROUPS + ["other areas"]:
            pool = wells.loc[wells.history_bin.eq(hb) & wells.area_group.eq(ag)].sort_values("idpozo")
            k = min(SAMPLE_PER_CELL, len(pool))
            cells.append({"history_bin": hb, "area_group": ag, "wells_available": len(pool),
                          "sampled": k, "short_of_target": SAMPLE_PER_CELL - k})
            if k:
                idx = rng.choice(len(pool), size=k, replace=False)
                chosen += [(w, "random", f"{hb} / {ag}") for w in pool.iloc[sorted(idx)].idpozo]
    taken = {w for w, _, _ in chosen}
    rest = wells.loc[~wells.idpozo.isin(taken)].sort_values("idpozo")
    purposive = [
        ("late peak", rest.loc[rest.fit_start_producing_month_number > 6]
         .sort_values(["fit_start_producing_month_number", "idpozo"], ascending=[False, True])),
        ("high low-tef share", rest.sort_values(["low_tef_share", "idpozo"], ascending=[False, True])),
        ("history cut (long shut-in / re-frac)", rest.loc[rest.usable_history_end_reason != "T (5.5)"]),
        ("shortest history", rest.sort_values(["n_fit_usable_months", "idpozo"])),
        ("changes with 12-month shut-in rule", rest.loc[rest.shutin12_changes]),
    ]
    for label, pool in purposive:
        pool = pool.loc[~pool.idpozo.isin(taken)]
        for w in pool.head(4).idpozo:
            chosen.append((w, label, ""))
            taken.add(w)
    s = pd.DataFrame(chosen, columns=["idpozo", "selection", "cell"])
    return s.merge(wells, on="idpozo", how="left"), pd.DataFrame(cells)


def sample_figures(sample: pd.DataFrame, fr: pd.DataFrame, hist: pd.DataFrame, attribution: str) -> list[str]:
    import matplotlib.pyplot as plt
    from profile_data import SERIES, INK_2, MUTED, finish, plain_log_ticks, setup_style
    setup_style()
    names = []
    per_page = 20
    lines = [("free_b1_linear", "b ≤ 1.0", SERIES[0]), ("free_b1.5_linear", "b ≤ 1.5", SERIES[1]),
             ("free_b2_linear", "b ≤ 2.0", SERIES[2]), ("optB_fixed", "fixed b", INK_2)]
    frx = fr.set_index("idpozo")
    for page, start in enumerate(range(0, len(sample), per_page), start=1):
        chunk = sample.iloc[start:start + per_page]
        fig, axes = plt.subplots(4, 5, figsize=(17, 12), squeeze=False)
        for ax, (_, w) in zip(axes.flat, chunk.iterrows()):
            h = hist.loc[hist.idpozo == w.idpozo]
            x = h.t_eff_months / 12.0
            ax.scatter(x[~h.is_fit_usable], h.oil_rate_m3_per_day[~h.is_fit_usable], s=8, color=MUTED, alpha=0.5)
            ax.scatter(x[h.is_fit_usable], h.oil_rate_m3_per_day[h.is_fit_usable], s=8, color=SERIES[0], zorder=3)
            t_start = w.t_eff_fit_start_months / 12.0
            tt = np.linspace(0, 30 - t_start, 300)
            for name, label, color in lines:
                f = frx.loc[w.idpozo]
                if not bool(f[f"{name}__converged"]):
                    continue
                qq = arps.rate_m3_per_day(tt, f[f"{name}__qi_m3_per_day"], f[f"{name}__di_per_year"],
                                          f[f"{name}__b"], D_MIN_BASE)
                ax.plot(tt + t_start, qq, color=color, linewidth=1.2,
                        linestyle="--" if name == "optB_fixed" else "-", label=label)
            ax.axvline(w.t_eff_end_months / 12.0, color=INK_2, linestyle=":", linewidth=1)
            ax.set_yscale("log")
            plain_log_ticks(ax)
            ax.set_xlim(0, 30)
            f = frx.loc[w.idpozo]
            ax.set_title(f"{w.idpozo} · {str(w.areapermisoconcesion_norm)[:18]} · {int(w.n_fit_usable_months)} mo\n"
                         f"{w.selection}; b(0-2) = {f['free_b2_linear__b']:.2f}", fontsize=7, loc="left")
            ax.tick_params(labelsize=6)
        for ax in list(axes.flat)[len(chunk):]:
            ax.set_visible(False)
        axes.flat[0].legend(fontsize=6, loc="lower left")
        fig.supxlabel("Effective years since first producing month (forecasts assume tef = days in month)",
                      fontsize=8, color=INK_2)
        fig.supylabel("Oil rate, prod_pet / tef (m³ per effective day, log)", fontsize=8, color=INK_2, x=-0.005)
        name = f"stage4_sample_fits_{page}"
        finish(fig, name, f"Stage 4 candidate fits, sample page {page}", attribution,
               "Blue dots: fit-usable months; grey: producing months excluded from the fit; dotted line: end of usable "
               "history. Curves: free b with upper bound 1.0 / 1.5 / 2.0, and b fixed at the typical value (dashed); "
               "Dmin 8%/yr nominal for display.")
        names.append(f"{name}.png")
    return names


def summary_figures(fr: pd.DataFrame, attribution: str) -> list[str]:
    import matplotlib.pyplot as plt
    from profile_data import SERIES, INK, INK_2, finish, setup_style
    setup_style()
    bins = [b[2] for b in HISTORY_BINS]
    out = []
    # b by history bin (free b in [0, 2]) and profile width.
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    rng = np.random.default_rng(SEED)
    for i, hb in enumerate(bins):
        g = fr.loc[fr.history_bin.eq(hb) & fr["free_b2_linear__converged"].astype(bool)]
        for ax, col in zip(axes, ["free_b2_linear__b", "profile_width"]):
            v = g[col].dropna()
            ax.scatter(i + rng.uniform(-0.25, 0.25, len(v)), v, s=6, alpha=0.35, color=SERIES[0], linewidths=0)
            ax.plot([i - 0.3, i + 0.3], [v.median()] * 2, color=INK, linewidth=2)
    axes[0].set_title("Fitted b (bounds 0-2); black = median", loc="left")
    axes[0].set_ylabel("b")
    axes[1].set_title("Width of the 95% profile interval of b", loc="left")
    axes[1].set_ylabel("width (b units; full range = 2)")
    for ax in axes:
        ax.set_xticks(range(len(bins)), [f"{b}\nn={int(fr.history_bin.eq(b).sum())}" for b in bins])
        ax.set_xlabel("Fit-usable months")
        ax.grid(axis="x", visible=False)
    finish(fig, "stage4_b_identifiability", "Is b identifiable? Fitted b and its profile width by history length",
           attribution, "All 1,471 fit-universe wells; log-rate least squares, b free in [0, 2], Dmin 8%/yr nominal.")
    out.append("stage4_b_identifiability.png")

    # b vs di correlation.
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    for i, hb in enumerate(bins):
        g = fr.loc[fr.history_bin.eq(hb)]
        ax.scatter(g["free_b2_linear__b"], g["free_b2_linear__di_per_year"], s=6, alpha=0.4,
                   color=SERIES[i], label=f"{hb} months", linewidths=0)
    ax.set_yscale("log")
    ax.set_xlabel("b")
    ax.set_ylabel("di (nominal per year, log)")
    ax.legend(loc="upper left")
    finish(fig, "stage4_b_di_tradeoff", "b and initial decline trade off against each other", attribution,
           "Free b in [0, 2]. Within-well correlation of b and ln di is in reports/fit/gate2_identifiability.csv.")
    out.append("stage4_b_di_tradeoff.png")
    return out


# --------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Stage 4 gate 2 evidence (fit behaviour only)")
    parser.add_argument("--limit", type=int, help="smoke test: only the first N wells; outputs go to a scratch dir")
    parser.add_argument("--out", type=Path, help="override the CSV output directory")
    args = parser.parse_args(argv)
    global OUT_DIR, FIG_DIR
    if args.out:
        OUT_DIR = FIG_DIR = args.out
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pts, wells, hist, snap = load_inputs()
    if args.limit:
        if not args.out:
            raise SystemExit("--limit needs --out, so smoke tests never overwrite reports/")
        wells = wells.head(args.limit)
        pts = pts.loc[pts.idpozo.isin(wells.idpozo)]
    print(f"Fit universe: {len(wells):,} wells; fit-usable points: {len(pts):,}")
    attribution = (f"Source: Secretaría de Energía, datos.energia.gob.ar (CC-BY 4.0). Snapshot {snap[0]:%Y-%m-%d} "
                   f"(production file modified {str(snap[1])[:10]}).")

    configs = {}
    for ub in B_UPPER_CANDIDATES:
        for loss in LOSSES:
            configs[f"free_b{ub:g}_{loss}"] = dfit.FitConfig(b_upper=ub, d_min_per_year=D_MIN_BASE, loss=loss)
    groups = {w: g for w, g in pts.groupby("idpozo")}
    tasks = [(w, groups[w].t_months.to_numpy(), groups[w].oil_rate_m3_per_day.to_numpy(), configs, None, True)
             for w in wells.idpozo]
    print("Pass 1: candidate bounds and losses, profiles ...")
    fr = pd.DataFrame(run_parallel(tasks))
    run_names = list(configs)
    fr, summary, rejections, ident, bounds, tails = build_tables(fr, wells, run_names)

    b_typ = b_typical(fr)
    print(f"Typical b from {int(fr.well_identified.sum())} well-identified fits: {b_typ[0]:.3f} (spread {b_typ[1]:.3f})")
    print("Pass 2: short-history options B (fixed b) and C (penalized b) ...")
    tasks2 = [(w, groups[w].t_months.to_numpy(), groups[w].oil_rate_m3_per_day.to_numpy(),
               {"free_b2_linear": configs["free_b2_linear"]}, b_typ, False) for w in wells.idpozo]
    fr2 = pd.DataFrame(run_parallel(tasks2))
    keep = ["idpozo"] + [c for c in fr2.columns if c.startswith(("optB_", "optC_"))]
    fr = fr.merge(fr2[keep], on="idpozo")
    short = short_history_table(fr)
    sh_rej = []
    for name in ("optB_fixed", "optC_penalized"):
        for r, n in rejection_reasons(fr, name).value_counts().sort_index().items():
            sh_rej.append({"candidate": name, "count_type": "first failing reason", "reason": r, "wells": int(n)})
    rejections = pd.concat([rejections, pd.DataFrame(sh_rej)], ignore_index=True)

    late, late_summary, econ, dmin_sens, horizon, econ_time = dmin_horizon_econ(fr, hist, wells)
    sample, cells = pick_sample(wells)
    # Rejection reason of each sample well under the main candidates, so the
    # rejection rule can be checked by eye against the sample figures.
    for name in ("free_b2_linear", "free_b2_soft_l1", "optB_fixed", "optC_penalized"):
        reasons = pd.Series(rejection_reasons(fr, name).values, index=fr.idpozo)
        sample[f"reason__{name}"] = sample.idpozo.map(reasons)

    out = {
        "gate2_candidate_summary": summary, "gate2_rejections": rejections,
        "gate2_identifiability": ident, "gate2_b_upper_bound": bounds, "gate2_residual_tails": tails,
        "gate2_short_history_options": short,
        "gate2_typical_b": pd.DataFrame([{"b_typical_median": b_typ[0], "b_spread_1p4826_mad": b_typ[1],
                                          "well_identified_fits": int(fr.well_identified.sum())}]),
        "gate2_dmin_late_decline": late_summary, "gate2_dmin_sensitivity": dmin_sens,
        "gate2_horizon": horizon, "gate2_econ_limit_observed": econ, "gate2_econ_limit_timing": econ_time,
        "gate2_sample": sample[["idpozo", "selection", "cell", "areapermisoconcesion_norm", "history_bin",
                                "n_fit_usable_months", "fit_start_producing_month_number",
                                "low_tef_share", "usable_history_end_reason", "shutin12_changes"]
                               + [c for c in sample.columns if c.startswith("reason__")]],
        "gate2_sample_cells": cells,
    }
    per_well_cols = (["idpozo", "history_bin", "area_group", "n_fit_usable_months", "well_identified",
                      "profile_b_low", "profile_b_high", "profile_width"]
                     + [c for c in fr.columns if "__" in c])
    out["gate2_fit_runs"] = fr[per_well_cols].sort_values("idpozo")
    for name, frame in out.items():
        frame.to_csv(OUT_DIR / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n",
                     float_format="%.6g")

    figs = summary_figures(fr, attribution) + sample_figures(sample, fr, hist, attribution)
    print(f"Wrote {len(out)} CSVs to reports/fit/ and {len(figs)} figures: {', '.join(figs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
