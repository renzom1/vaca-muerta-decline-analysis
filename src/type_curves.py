"""Stage 5 (type curves): EUR per well, P10/P50/P90 of EUR by group with bootstrap
intervals, type curves, the committed sensitivities and the fixed-b propagation
(decisions 5.15-5.19).

Run from the repository root, after src/load.py and src/fit.py:

    .venv\\Scripts\\python src\\type_curves.py

Reads well_fit only through fit.read_well_fit() (snapshot and model_version
checked). Never overwrites well_fit. Writes, in data/processed/vaca_muerta.duckdb:
  well_eur (one row per well and sensitivity), eur_percentiles, type_curves,
  type_curve_volumes, eur_sensitivity, eur_fixed_b, eur_groups, eur_funnel,
  well_fit_sens (refits of the sensitivities), well_universe_gor356 / _gor900;
and reports/eur/*.csv (type_curves.csv and well_eur.csv for the base case only)
and reports/figures/stage5_*.png.

Wells flagged "lateral unverified" (5.19, table well_lateral_flag) are left out of every
per-1,000 m statistic, sensitivity ratio, fixed-b table and type curve, kept in per-well
results and populations, and named in the tables; the population "base_without_lateral_flag"
shows per-well statistics without them.

Conventions: EUR is a statistical forecast from production data, never a
reserves estimate. P10 = high case (0.90 quantile), P90 = low case (0.10
quantile), numpy "linear" method. EUR per 1,000 m assumes EUR scales linearly
with lateral, which the data do not fully support (5.15).
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eur  # noqa: E402
import fit  # noqa: E402
import fit_rules  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "eur"
FIG_DIR = REPO_ROOT / "reports" / "figures"

OTHER = "Other"
ALL = "All areas"
POPULATIONS = ("base", "all_fitted", "base_without_b0", "base_without_lateral_flag")
METRICS = {"eur_per_1000m_m3": "EUR per 1,000 m (m3)", "eur_m3": "EUR per well (m3)"}
NORMALIZED = "eur_per_1000m_m3"  # per-1,000 m statistics exclude lateral-unverified wells (5.19)
FLAG = "flag_lateral_unverified"
DEFINITIONS = ("A_local", "A", "B1", "B2")
check = fit.check


# --------------------------------------------------------------------------- inputs


def load_params(con) -> dict:
    num = lambda d, n: float(con.execute("SELECT param_num(?, ?)", [d, n]).fetchone()[0])  # noqa: E731
    txt = lambda d, n: con.execute("SELECT param_text(?, ?)", [d, n]).fetchone()[0]  # noqa: E731
    method = txt("5.18", "percentile_method")
    if method != eur.QUANTILE_METHOD:
        raise fit.CheckFailed(f"5.18 percentile_method {method!r} != eur.QUANTILE_METHOD {eur.QUANTILE_METHOD!r}")
    definition = txt("5.17", "type_curve_definition")
    if definition != "a_local":
        raise fit.CheckFailed(f"5.17 type_curve_definition {definition!r} is not implemented as the published curve")
    return {
        "days_per_month": num("5.3", "days_per_month"),
        "min_wells": int(num("5.16", "type_curve_min_accepted_wells_per_group")),
        "gor_low": num("5.2", "gor_sensitivity_low_m3_per_m3"),
        "gor_high": num("5.2", "gor_sensitivity_high_m3_per_m3"),
        "gor_base": num("5.2", "gor_threshold_m3_per_m3"),
        "b_upper_sens": num("5.11", "b_upper_sensitivity"),
        "dmin_low": num("5.12", "d_min_sensitivity_low"),
        "dmin_high": num("5.12", "d_min_sensitivity_high"),
        "horizon_sens": num("5.13", "eur_horizon_sensitivity_years"),
        "econ_low": num("5.13", "econ_limit_sensitivity_low"),
        "econ_high": num("5.13", "econ_limit_sensitivity_high"),
        "half_window": num("5.17", "a_local_half_window"),
        "n_boot": int(num("5.18", "bootstrap_draws")),
        "seed": int(num("5.18", "bootstrap_seed")),
        "level": num("5.18", "bootstrap_interval_level"),
        "b_grid": (num("5.18", "fixed_b_grid_min"), num("5.18", "fixed_b_grid_max"), num("5.18", "fixed_b_grid_step")),
        "b_common": tuple(float(x) for x in txt("5.18", "fixed_b_common_values").split()),
        "b_dist_months": (int(num("5.18", "fixed_b_dist_min_usable_months")),
                          int(num("5.18", "fixed_b_dist_max_usable_months"))),
    }


def read_months(con, universe_table: str) -> pd.DataFrame:
    """Usable-history months from the first producing month, for the wells of a universe table."""
    return con.execute(f"""
        SELECT f.idpozo, f.period_month, coalesce(f.prod_pet, 0) AS prod_pet, f.effective_days,
               f.t_eff_months, f.fit_start_month, f.is_fit_usable, f.oil_rate_m3_per_day
        FROM well_month_fit AS f
        JOIN {universe_table} AS u USING (idpozo)
        WHERE u.in_fit_universe AND f.in_usable_history AND f.period_month >= f.first_producing_month
        ORDER BY f.idpozo, f.period_month""").df()


def read_cum12(con, universe_table: str) -> pd.DataFrame:
    """Oil over the first 12 producing months of usable history (model-free; figure only)."""
    return con.execute(f"""
        SELECT f.idpozo, sum(f.prod_pet) AS cum_oil_first12_producing_m3
        FROM well_month_fit AS f JOIN {universe_table} AS u USING (idpozo)
        WHERE u.in_fit_universe AND f.in_usable_history AND f.is_producing AND f.producing_month_number <= 12
        GROUP BY f.idpozo ORDER BY f.idpozo""").df()


def rng(p: dict, *keys: int) -> np.random.Generator:
    """One reproducible stream per (block, sensitivity, population, group, metric): order-free."""
    return np.random.default_rng([p["seed"], *keys])


# --------------------------------------------------------------------------- groups and populations


def group_map(base_fit: pd.DataFrame, min_wells: int) -> tuple[dict, list[str]]:
    """5.16: own group if the area has >= min_wells accepted wells; fixed from the base population."""
    acc = base_fit.loc[base_fit.accepted].groupby("areapermisoconcesion_norm").size()
    own = sorted(acc[acc >= min_wells].index, key=lambda a: (a != "loma campana", -acc[a], a))
    return {a: a for a in own}, own + [OTHER]


def with_group(df: pd.DataFrame, mapping: dict, flags: pd.Series) -> pd.DataFrame:
    """Add the fixed group (5.16) and the lateral-unverified flag (5.19, from well_lateral_flag)."""
    df = df.copy()
    df["group"] = df.areapermisoconcesion_norm.map(mapping).fillna(OTHER)
    df[FLAG] = df.idpozo.map(flags)
    if df[FLAG].isna().any():
        raise fit.CheckFailed(f"{int(df[FLAG].isna().sum())} wells have no row in well_lateral_flag")
    df[FLAG] = df[FLAG].astype(bool)
    return df


def population_masks(df: pd.DataFrame) -> dict[str, pd.Series]:
    acc = df.accepted.astype(bool)
    return {"base": acc,
            "all_fitted": pd.Series(True, index=df.index),
            "base_without_b0": acc & ~df.flag_b0_no_terminal_decline.astype(bool),
            "base_without_lateral_flag": acc & ~df[FLAG]}


def flagged_ids(df: pd.DataFrame) -> str:
    """Names of the lateral-unverified wells in a selection, for the tables (5.19)."""
    return "; ".join(str(w) for w in sorted(df.loc[df[FLAG], "idpozo"]))


def group_selectors(df: pd.DataFrame, groups: list[str]) -> list[tuple[str, pd.Series]]:
    return [(g, df.group.eq(g)) for g in groups] + [(ALL, pd.Series(True, index=df.index))]


# --------------------------------------------------------------------------- percentiles


def percentile_table(df: pd.DataFrame, groups: list[str], sens_i: int, sens: str, p: dict) -> pd.DataFrame:
    rows = []
    for pi, (pop, pmask) in enumerate(population_masks(df).items()):
        for gi, (grp, gmask) in enumerate(group_selectors(df, groups)):
            sel = df.loc[pmask & gmask]
            if sel.empty:
                continue
            for mi, (metric, label) in enumerate(METRICS.items()):
                use = sel.loc[~sel[FLAG]] if metric == NORMALIZED else sel
                x = use[metric].to_numpy()
                pct = eur.percentiles(x)
                lo, hi = eur.interval(eur.bootstrap_percentiles(x, p["n_boot"], rng(p, 1, sens_i, pi, gi, mi)),
                                      p["level"])
                row = {"sensitivity": sens, "population": pop, "group": grp, "metric": metric, "wells": len(x),
                       "excluded_lateral_unverified": flagged_ids(sel) if metric == NORMALIZED else "",
                       "median_lateral_m": float(np.quantile(use.longitud_rama_horizontal_m, 0.5,
                                                             method=eur.QUANTILE_METHOD))}
                for k, lab in enumerate(eur.PERCENTILE_LABELS):
                    row.update({lab: pct[k], f"{lab}_lo": lo[k], f"{lab}_hi": hi[k]})
                row.update({"p90_rel_half_width": (hi[2] - lo[2]) / 2 / pct[2], "n_boot": p["n_boot"],
                            "seed": p["seed"]})
                rows.append(row)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- type curves


def type_curve_tables(df: pd.DataFrame, wc: eur.WellCurves, groups: list[str], p: dict):
    dpm = p["days_per_month"]
    n_bins = wc.shapes.shape[1]
    long, vols = [], []
    for pop, pmask in population_masks(df).items():
        for grp in groups:
            in_grp = pmask & df.group.eq(grp)
            excluded = flagged_ids(df.loc[in_grp])
            m = (in_grp & ~df[FLAG]).to_numpy()  # type curves are per 1,000 m: lateral must be verified (5.19)
            if m.sum() == 0:
                continue
            e = df.eur_per_1000m_m3.to_numpy()[m]
            pct = eur.percentiles(e)
            v_pct = eur.percentiles(df.curve_volume_per_1000m_m3.to_numpy()[m])
            ranks = (np.argsort(np.argsort(e, kind="stable"), kind="stable") + 0.5) / len(e)
            n_local = [int((np.abs(ranks - q) <= p["half_window"]).sum()) for q in eur.PERCENTILE_QUANTILES]
            curves = {
                "A_local": (eur.type_curve_a_local(wc.shapes[m], e, p["half_window"]) / dpm, np.array(n_local)),
                "A": (eur.type_curve_a(wc.shapes[m], e) / dpm, np.full(3, m.sum())),
            }
            b1, n1 = eur.type_curve_b(wc.obs_rate_per_1000m[m])
            b2, _ = eur.type_curve_b(wc.rate_per_1000m[m])
            curves["B1"] = (b1, None)
            curves["B2"] = (b2, np.full(3, m.sum()))
            for d, (c, n_used) in curves.items():
                vol = np.nansum(c, axis=1) * dpm
                for k, lab in enumerate(eur.PERCENTILE_LABELS):
                    long.append(pd.DataFrame({
                        "population": pop, "group": grp, "definition": d, "percentile": lab,
                        "effective_month": np.arange(n_bins), "rate_m3_per_day_per_1000m": c[k],
                        "wells_contributing": n1 if d == "B1" else np.full(n_bins, n_used[k])}))
                    vols.append({"population": pop, "group": grp, "definition": d, "percentile": lab,
                                 "wells_in_group": int(m.sum()), "excluded_lateral_unverified": excluded,
                                 "wells_used": int(n_used[k]) if n_used is not None else np.nan,
                                 "curve_volume_per_1000m_m3": vol[k], "eur_percentile_per_1000m_m3": pct[k],
                                 "curve_volume_over_eur_percentile": vol[k] / pct[k],
                                 "curve_volume_over_rate_curve_volume_percentile": vol[k] / v_pct[k],
                                 "note": "B1 volume covers only the bins observed in at least one well"
                                 if d == "B1" else ""})
    return pd.concat(long, ignore_index=True), pd.DataFrame(vols)


# --------------------------------------------------------------------------- sensitivities


def refit(wells: pd.DataFrame, pts: pd.DataFrame, rules, snapshot, long_main) -> pd.DataFrame:
    pts = pts.loc[pts.idpozo.isin(wells.idpozo)]
    return fit.assemble(fit.fit_all(pts, wells, rules), wells, rules, snapshot, long_main)


def sensitivity_ratios(base: pd.DataFrame, var: pd.DataFrame, groups: list[str], sens: str) -> pd.DataFrame:
    """Ratios of EUR per 1,000 m: lateral-unverified wells (5.19) are left out on both sides."""
    rows = []
    bmasks, vmasks = population_masks(base), population_masks(var)
    for pop in POPULATIONS:
        b_ids = set(base.loc[bmasks[pop] & ~base[FLAG], "idpozo"])
        v_ids = set(var.loc[vmasks[pop] & ~var[FLAG], "idpozo"])
        common = b_ids & v_ids
        for grp, _ in group_selectors(base, groups):
            gb = base.loc[base.idpozo.isin(b_ids) & (base.group.eq(grp) if grp != ALL else True)]
            gv = var.loc[var.idpozo.isin(v_ids) & (var.group.eq(grp) if grp != ALL else True)]
            if gb.empty or gv.empty:
                continue
            cb = gb.loc[gb.idpozo.isin(common)].sort_values("idpozo")
            cv = gv.loc[gv.idpozo.isin(common)].sort_values("idpozo")
            own_b, own_v = eur.percentiles(gb.eur_per_1000m_m3), eur.percentiles(gv.eur_per_1000m_m3)
            com_b = eur.percentiles(cb.eur_per_1000m_m3) if len(cb) else np.full(3, np.nan)
            com_v = eur.percentiles(cv.eur_per_1000m_m3) if len(cv) else np.full(3, np.nan)
            gsel_b = bmasks[pop] & (base.group.eq(grp) if grp != ALL else True)
            gsel_v = vmasks[pop] & (var.group.eq(grp) if grp != ALL else True)
            excluded = "; ".join(sorted(set(flagged_ids(base.loc[gsel_b]).split("; "))
                                        | set(flagged_ids(var.loc[gsel_v]).split("; ")) - {""}))
            for k, lab in enumerate(eur.PERCENTILE_LABELS):
                rows.append({"sensitivity": sens, "population": pop, "group": grp, "percentile": lab,
                             "excluded_lateral_unverified": excluded,
                             "wells_base": len(gb), "wells_variant": len(gv), "wells_common": len(cb),
                             "wells_entering": int((~gv.idpozo.isin(b_ids)).sum()),
                             "wells_leaving": int((~gb.idpozo.isin(v_ids)).sum()),
                             "base_own": own_b[k], "variant_own": own_v[k], "ratio_own": own_v[k] / own_b[k],
                             "base_common": com_b[k], "variant_common": com_v[k],
                             "ratio_common": com_v[k] / com_b[k]})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- fixed-b propagation


def b_grid(p: dict, b_fixed: float) -> np.ndarray:
    lo, hi, step = p["b_grid"]
    g = np.round(np.arange(lo, hi + step / 2, step), 6)
    return np.unique(np.round(np.r_[g, p["b_common"], b_fixed], 6))


def interp_eur(e_grid: np.ndarray, grid: np.ndarray, rows: np.ndarray, b: np.ndarray) -> np.ndarray:
    """EUR of fixed-b wells `rows` at b values `b` (same shape), linear between grid points."""
    j = np.clip(np.searchsorted(grid, b, side="right") - 1, 0, len(grid) - 2)
    w = (b - grid[j]) / (grid[j + 1] - grid[j])
    return e_grid[rows, j] * (1 - w) + e_grid[rows, j + 1] * w


def fixed_b_tables(df: pd.DataFrame, e_grid: np.ndarray, acc_grid: np.ndarray, grid: np.ndarray,
                   fixed_ids: np.ndarray, b_dist: np.ndarray, groups: list[str], p: dict) -> pd.DataFrame:
    pos = {w: i for i, w in enumerate(fixed_ids)}
    rows = []
    for pi, (pop, pmask) in enumerate(population_masks(df).items()):
        for gi, (grp, gmask) in enumerate(group_selectors(df, groups)):
            excluded = flagged_ids(df.loc[pmask & gmask])
            sel = df.loc[pmask & gmask & ~df[FLAG]]  # per 1,000 m: lateral must be verified (5.19)
            if sel.empty:
                continue
            x = sel.eur_per_1000m_m3.to_numpy()
            is_f = sel.idpozo.isin(pos).to_numpy()
            frow = np.array([pos.get(w, 0) for w in sel.idpozo])
            lat = sel.longitud_rama_horizontal_m.to_numpy() / 1000.0
            e_g = e_grid / 1.0  # per well, m3; normalized below with each well's lateral
            base_pct = eur.percentiles(x)
            common = {"population": pop, "group": grp, "wells": len(x), "fixed_b_wells": int(is_f.sum()),
                      "excluded_lateral_unverified": excluded}

            def add(scenario, b_value, reps=None, point=None, failing=np.nan):
                r = dict(common, scenario=scenario, b_value=b_value, fixed_b_wells_failing_5_14=failing)
                est = point if point is not None else np.quantile(reps, 0.5, axis=0, method=eur.QUANTILE_METHOD)
                lo, hi = eur.interval(reps, p["level"])
                for k, lab in enumerate(eur.PERCENTILE_LABELS):
                    r.update({lab: est[k], f"{lab}_lo": lo[k], f"{lab}_hi": hi[k],
                              f"{lab}_ratio_to_base": est[k] / base_pct[k]})
                rows.append(r)

            # Scenario 2: common b (population held at the base).
            for bi, bv in enumerate(p["b_common"]):
                j = int(np.where(np.isclose(grid, bv))[0][0])
                xv = x.copy()
                xv[is_f] = e_g[frow[is_f], j] / lat[is_f]
                reps = eur.bootstrap_percentiles(xv, p["n_boot"], rng(p, 3, pi, gi, bi))
                fail = int((~acc_grid[frow[is_f], j]).sum())
                add("common b", bv, reps, eur.percentiles(xv), fail)
            if not is_f.any():
                continue
            # Scenario 1a: independent draws of b only (wells fixed).
            r1 = rng(p, 4, pi, gi)
            fr, fl = frow[is_f], lat[is_f]
            reps = np.empty((p["n_boot"], 3))
            for k in range(p["n_boot"]):
                xv = x.copy()
                xv[is_f] = interp_eur(e_g, grid, fr, r1.choice(b_dist, size=len(fr))) / fl
                reps[k] = eur.percentiles(xv)
            add("independent draws, b only", np.nan, reps)
            # Scenario 1b: independent draws of b combined with the well bootstrap.
            r2 = rng(p, 5, pi, gi)
            idx = r2.integers(0, len(x), size=(p["n_boot"], len(x)))
            bdraw = r2.choice(b_dist, size=idx.shape)
            vals = x[idx]
            fmask = is_f[idx]
            vals[fmask] = interp_eur(e_g, grid, frow[idx][fmask], bdraw[fmask]) / lat[idx][fmask]
            add("independent draws + well bootstrap", np.nan, eur.percentiles(vals, axis=1).T)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- group and funnel tables


def group_table(df: pd.DataFrame, groups: list[str], mapping: dict) -> pd.DataFrame:
    masks = population_masks(df)
    rows = []
    for grp, gmask in group_selectors(df, groups):
        g = df.loc[gmask]
        a = g.loc[masks["base"][gmask]]
        yrs = a.first_producing_year
        q = lambda s, v: float(np.quantile(s, v, method=eur.QUANTILE_METHOD)) if len(s) else np.nan  # noqa: E731
        areas = sorted(set(g.areapermisoconcesion_norm)) if grp == OTHER else []
        rows.append({
            "group": grp, "areas_pooled": len(areas), "areas_pooled_list": "; ".join(areas),
            "wells_all_fitted": len(g), "wells_base": len(a),
            "wells_base_without_b0": int(masks["base_without_b0"][gmask].sum()),
            "wells_base_without_lateral_flag": int(masks["base_without_lateral_flag"][gmask].sum()),
            "lateral_unverified_wells": flagged_ids(g),
            "rejected_share": 1 - len(a) / len(g) if len(g) else np.nan,
            "median_lateral_m_base": q(a.longitud_rama_horizontal_m, 0.5),
            "usable_months_q25": q(a.n_fit_usable_months, 0.25), "usable_months_median": q(a.n_fit_usable_months, 0.5),
            "usable_months_q75": q(a.n_fit_usable_months, 0.75),
            "share_12_23_months": float(a.history_bin.eq("12-23").mean()),
            "share_96plus_months": float(a.history_bin.eq("96+").mean()),
            "first_year_median": q(yrs, 0.5),
            "share_2013_2016": float(yrs.between(2013, 2016).mean()),
            "share_2017_2020": float(yrs.between(2017, 2020).mean()),
            "share_2021_plus": float((yrs >= 2021).mean()),
            "forecast_share_median": q(1 - a.observed_share, 0.5),
            "wells_cut_history_base": int(a.usable_history_end_reason.ne("T (5.5)").sum()),
            "fixed_b_wells_base": int(a.b_mode.eq("fixed").sum()),
        })
    return pd.DataFrame(rows)


def funnel_table(universes: dict[str, pd.DataFrame], frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for variant, uni in universes.items():
        d = frames[variant]
        n0 = len(d)
        acc = int(d.accepted.sum())
        rej = d.loc[~d.accepted, "rejection_reason"].value_counts()
        flagged = int((d.accepted & d.flag_b0_no_terminal_decline).sum())
        own = int((d.accepted & d.group.ne(OTHER)).sum())
        rows += [
            {"universe": variant, "step_number": 0, "step_name": "fit universe (stage 3 rules)", "wells_in": n0,
             "wells_excluded": 0, "wells_out": n0, "reasons": f"oil-window exclusions at this GOR: "
             f"{int((uni.exclusion_step == 5).sum())}"},
            {"universe": variant, "step_number": 1, "step_name": "accepted fit (5.14) = base population",
             "wells_in": n0, "wells_excluded": n0 - acc, "wells_out": acc,
             "reasons": "; ".join(f"{r}: {k}" for r, k in sorted(rej.items(), key=lambda x: (-x[1], x[0])))},
            {"universe": variant, "step_number": 2, "step_name": "without the b = 0 flag = base without flagged",
             "wells_in": acc, "wells_excluded": flagged, "wells_out": acc - flagged,
             "reasons": f"flag_b0_no_terminal_decline: {flagged}"},
            {"universe": variant, "step_number": 3, "step_name": "base wells in an own group (rest pooled as Other)",
             "wells_in": acc, "wells_excluded": acc - own, "wells_out": own,
             "reasons": f"pooled as Other (kept, not dropped): {acc - own}"},
            {"universe": variant, "step_number": 4,
             "step_name": "base wells in per-1,000 m statistics and type curves (lateral verified, 5.19)",
             "wells_in": acc, "wells_excluded": int((d.accepted & d[FLAG]).sum()),
             "wells_out": acc - int((d.accepted & d[FLAG]).sum()),
             "reasons": "lateral unverified (kept in per-well results): " + (flagged_ids(d.loc[d.accepted]) or "none")},
        ]
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- figures


def normalization_note() -> str:
    """The measured elasticity (5.15), read from the saved gate 2 evidence."""
    lin = pd.read_csv(OUT_DIR / "gate2_lateral_linearity.csv")
    pooled = lin.loc[lin.scope.str.startswith("pooled")].iloc[0]
    areas = lin.loc[~lin.scope.str.startswith("pooled")]
    below = int((areas.hi95 < 1).sum())
    return (f"Per 1,000 m assumes EUR scales linearly with lateral; measured within-area elasticity "
            f"{pooled.elasticity:.2f} ({pooled.lo95:.2f}-{pooled.hi95:.2f}), {below} of {len(areas)} areas below 1 "
            f"(gate2_lateral_linearity.csv).")


def figures(df, tcl, pct, sens, fixb, groups, cum12, attribution) -> list[str]:
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from profile_data import INK, INK_2, MUTED, SERIES, finish, setup_style
    setup_style()
    norm = normalization_note()
    spread = "The spread mixes well-to-well variability with each well's forecast error (stage 6 measures the 12-month forecast error, not the EUR error)."
    conv = "P10 = high case, P90 = low case. EUR is a production-data forecast, not a reserves estimate."
    bins = ["12-23", "24-47", "48-95", "96+"]
    out = []

    excl = flagged_ids(df.loc[df.accepted])
    norm += f" Lateral unverified (5.19), excluded from per-1,000 m results: {excl or 'none'}."
    acc = df.loc[df.accepted]  # per-well figures keep every accepted well

    # 1. EUR per 1,000 m by group, coloured by history length, with percentiles and intervals.
    base = df.loc[df.accepted & ~df[FLAG]]  # per-1,000 m figures: lateral verified only (5.19)
    fig, ax = plt.subplots(figsize=(12, 5))
    r = np.random.default_rng(0)  # jitter only
    pb = pct.loc[pct.sensitivity.eq("base") & pct.population.eq("base") & pct.metric.eq("eur_per_1000m_m3")]
    for i, grp in enumerate(groups):
        g = base.loc[base.group.eq(grp)]
        for hi, hb in enumerate(bins):
            v = g.loc[g.history_bin.eq(hb), "eur_per_1000m_m3"]
            ax.scatter(i + r.uniform(-0.3, 0.3, len(v)), v, s=7, alpha=0.55, color=SERIES[hi], linewidths=0)
        row = pb.loc[pb.group.eq(grp)].iloc[0]
        for lab, ls in zip(eur.PERCENTILE_LABELS, ("--", "-", ":")):
            ax.plot([i - 0.38, i + 0.38], [row[lab]] * 2, color=INK, linewidth=1.6, linestyle=ls)
            ax.plot([i + 0.42] * 2, [row[f"{lab}_lo"], row[f"{lab}_hi"]], color=INK_2, linewidth=2.5)
    ax.set_xticks(range(len(groups)), [f"{g}\nn={int(base.group.eq(g).sum())}" for g in groups], fontsize=7)
    ax.set_yscale("log")
    ax.set_ylabel("EUR per 1,000 m of lateral (m3, log)")
    ax.grid(axis="x", visible=False)
    handles = [Line2D([], [], marker="o", linestyle="", color=SERIES[i], label=f"{b} usable months")
               for i, b in enumerate(bins)]
    handles += [Line2D([], [], color=INK, linestyle=ls, label=lab)
                for lab, ls in zip(eur.PERCENTILE_LABELS, ("--", "-", ":"))]
    handles.append(Line2D([], [], color=INK_2, linewidth=2.5, label="95% bootstrap interval"))
    ax.legend(handles=handles, loc="upper right", ncol=2)
    finish(fig, "stage5_eur_by_group", "EUR per 1,000 m of lateral by group (accepted fits)", attribution,
           f"{conv} {norm}\n{spread} Groups: areas with >= 25 accepted wells (5.16); colour = usable-history length.")
    out.append("stage5_eur_by_group.png")

    # 2. Type curves: A-local (published) with A and B1 for reference.
    n = len(groups)
    cols = 4
    rws = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rws, cols, figsize=(13, 3.1 * rws), sharex=True, sharey=True)
    t = np.arange(tcl.effective_month.max() + 1) + 0.5
    tb = tcl.loc[tcl.population.eq("base")]
    for ax, grp in zip(axes.flat, groups):
        g = tb.loc[tb.group.eq(grp)]
        for k, lab in enumerate(eur.PERCENTILE_LABELS):
            c = SERIES[k]
            ax.plot(t, g.loc[g.definition.eq("A_local") & g.percentile.eq(lab)].rate_m3_per_day_per_1000m,
                    color=c, linewidth=1.6, label=f"{lab} A-local")
            ax.plot(t, g.loc[g.definition.eq("A") & g.percentile.eq(lab)].rate_m3_per_day_per_1000m,
                    color=c, linewidth=0.8, linestyle="--")
        b1 = g.loc[g.definition.eq("B1") & g.percentile.eq("P50")]
        ax.plot(t, b1.rate_m3_per_day_per_1000m, color=MUTED, linewidth=1, label="P50 of observed rates (B1)")
        ax.set_yscale("log")
        ax.set_ylim(0.3, 300)
        ax.set_title(f"{grp} (n={int(base.group.eq(grp).sum())})", loc="left", fontsize=9)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    for ax in axes[-1]:
        ax.set_xlabel("effective months since first production")
    for ax in axes[:, 0]:
        ax.set_ylabel("m3/day per 1,000 m")
    axes.flat[0].legend(loc="upper right", fontsize=7)
    finish(fig, "stage5_type_curves", "Type curves by group: A-local (published), A dashed, observed P50 grey",
           attribution, f"{conv} Volume of each A-local / A curve to 30 years = its EUR percentile (5.17). "
           f"{norm}\n{spread} Forecast assumes tef = days in the month; months before the peak are observed.")
    out.append("stage5_type_curves.png")

    # 3. Sensitivities: ratio to base, own population (filled) and common set (hollow), all areas.
    s = sens.loc[sens.population.eq("base")]
    order = list(dict.fromkeys(s.sensitivity))
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2), sharey=True)
    for ax, lab in zip(axes, eur.PERCENTILE_LABELS):
        for yi, sn in enumerate(order):
            g = s.loc[s.sensitivity.eq(sn) & s.percentile.eq(lab)]
            per = g.loc[g.group.ne(ALL)]
            ax.scatter(per.ratio_own, [yi] * len(per), s=10, color=MUTED, alpha=0.5, linewidths=0)
            a = g.loc[g.group.eq(ALL)].iloc[0]
            ax.scatter(a.ratio_own, yi, s=40, color=SERIES[0], zorder=3)
            ax.scatter(a.ratio_common, yi, s=40, facecolors="none", edgecolors=SERIES[1], linewidths=1.5, zorder=3)
        ax.axvline(1, color=INK_2, linewidth=1)
        ax.set_title(f"{lab}", loc="left")
        ax.set_xlabel("ratio to base")
    axes[0].set_yticks(range(len(order)), order)
    handles = [Line2D([], [], marker="o", linestyle="", color=SERIES[0], label="all areas, own population"),
               Line2D([], [], marker="o", linestyle="", markerfacecolor="none", color=SERIES[1],
                      label="all areas, common set"),
               Line2D([], [], marker="o", linestyle="", color=MUTED, label="each group, own population")]
    fig.legend(handles=handles, loc="upper right", ncol=3, bbox_to_anchor=(0.99, 1.0))
    finish(fig, "stage5_sensitivity", "How much each committed assumption moves EUR per 1,000 m (base population)",
           attribution, f"{conv} Common set = wells accepted in both base and variant (separates model change from "
           f"population change).\n{norm}")
    out.append("stage5_sensitivity.png")

    # 4. Observed share of EUR by history length.
    fig, ax = plt.subplots(figsize=(7, 4))
    data = [acc.loc[acc.history_bin.eq(b), "observed_share"] for b in bins]
    ax.boxplot(data, tick_labels=[f"{b}\nn={len(d)}" for b, d in zip(bins, data)], whis=(10, 90), showfliers=False,
               medianprops={"color": INK})
    ax.set_ylim(0, 1)
    ax.set_xlabel("usable months")
    ax.set_ylabel("observed volume / EUR")
    ax.grid(axis="x", visible=False)
    finish(fig, "stage5_observed_share", "How much of each EUR is already produced?", attribution,
           "Accepted fits. Box = quartiles, whiskers = 10th-90th percentile. The rest of EUR is model forecast.")
    out.append("stage5_observed_share.png")

    # 5. EUR (model) and first-12-month oil (no model) vs lateral, by start-year band.
    d = acc.merge(cum12, on="idpozo", how="left", validate="one_to_one")
    bands = [((2013, 2016), "2013-2016"), ((2017, 2020), "2017-2020"), ((2021, 2100), "2021+")]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, col, title in zip(axes, ["eur_m3", "cum_oil_first12_producing_m3"],
                              ["EUR (model)", "Oil in the first 12 producing months (no model)"]):
        for i, ((lo, hi), lab) in enumerate(bands):
            g = d.loc[d.first_producing_year.between(lo, hi)]
            ax.scatter(g.longitud_rama_horizontal_m, g[col], s=6, alpha=0.45, color=SERIES[i], linewidths=0,
                       label=f"first production {lab}")
        xs = np.array([500, 4500])
        mid = np.exp(np.log(d[col]).median()) / np.exp(np.log(d.longitud_rama_horizontal_m).median())
        ax.plot(xs, mid * xs, color=INK_2, linewidth=1, linestyle="--", label="slope 1 (linear scaling)")
        fl = d.loc[d[FLAG]]
        ax.scatter(fl.longitud_rama_horizontal_m, fl[col], s=40, facecolors="none", edgecolors=INK, linewidths=1.2,
                   label="lateral unverified (5.19)")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("lateral length (m, log)")
        ax.set_ylabel("m3 (log)")
        ax.set_title(title, loc="left")
    axes[0].legend(loc="lower right")
    finish(fig, "stage5_eur_vs_lateral", "Does oil scale linearly with lateral length?", attribution,
           f"Accepted fits, all areas pooled (the elasticities in the CSVs are within area). {norm}\n"
           "Model-free check by start year: gate2_lateral_modelfree.csv.")
    out.append("stage5_eur_vs_lateral.png")

    # 6. Fixed-b propagation: P50 ratio to base by group.
    fb = fixb.loc[fixb.population.eq("base")]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    gl = groups + [ALL]
    for i, grp in enumerate(gl):
        g = fb.loc[fb.group.eq(grp)]
        for k, (_, r_) in enumerate(g.loc[g.scenario.eq("common b")].iterrows()):
            ax.scatter(i - 0.2 + 0.1 * k, r_.P50_ratio_to_base, color=SERIES[k], s=25, zorder=3,
                       label=f"common b = {r_.b_value:g}" if i == 0 else None)
        ind = g.loc[g.scenario.eq("independent draws, b only")]
        if len(ind):
            r_ = ind.iloc[0]
            base_p50 = r_.P50 / r_.P50_ratio_to_base
            ax.plot([i + 0.25] * 2, [r_.P50_lo / base_p50, r_.P50_hi / base_p50], color=INK_2, linewidth=2.5,
                    label="independent draws, 95% (b only)" if i == 0 else None)
    ax.axhline(1, color=INK_2, linewidth=1)
    ax.set_xticks(range(len(gl)), gl, fontsize=7, rotation=20, ha="right")
    ax.set_ylabel("P50 EUR per 1,000 m / base")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=3)
    finish(fig, "stage5_fixed_b", "If the fixed b = 1.06 is wrong: P50 under other b for the short-history wells",
           attribution, "Base population held fixed (5.18). Draws come from accepted free-b fits with 24-47 usable "
           "months; their spread is an upper bound on the true spread.\n" + norm)
    out.append("stage5_fixed_b.png")
    return out


# --------------------------------------------------------------------------- main


def write_csv(name: str, frame: pd.DataFrame) -> None:
    frame.to_csv(OUT_DIR / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n",
                 float_format="%.6g", date_format="%Y-%m-%d")


def main() -> int:
    import duckdb
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))  # read-write: writes the stage 5 tables
    try:
        rules = fit_rules.load_rules(con)
        p = load_params(con)
        wf = fit.read_well_fit(con)
        snapshot = con.execute("SELECT snapshot_date FROM snapshot_log WHERE source = 'production'").fetchone()[0]
        long_main = con.execute("SELECT param_num('5.3', 'long_shutin_months')").fetchone()[0]
        print(f"Model: {rules.model_version}; snapshot {snapshot}; well_fit {len(wf):,} wells")

        # GOR universes (5.2 sensitivities) through the sql/15 table macro.
        for tag, thr in (("gor356", p["gor_low"]), ("gor900", p["gor_high"])):
            con.execute(f"CREATE OR REPLACE TABLE well_universe_{tag} AS SELECT * FROM well_universe_for({thr})")
        uni = {"base": con.execute("SELECT * FROM well_universe ORDER BY idpozo").df(),
               "gor356": con.execute("SELECT * FROM well_universe_gor356 ORDER BY idpozo").df(),
               "gor900": con.execute("SELECT * FROM well_universe_gor900 ORDER BY idpozo").df()}
        # Rule outcomes must match exactly; the GOR itself only within float tolerance, because
        # DuckDB's parallel floating-point sums can differ in the last bits between evaluations.
        diff = con.execute(f"""
            SELECT count(*) FROM well_universe AS a
            FULL JOIN well_universe_for({p['gor_base']}) AS b USING (idpozo)
            WHERE a.idpozo IS NULL OR b.idpozo IS NULL
               OR a.exclusion_step IS DISTINCT FROM b.exclusion_step
               OR a.exclusion_reason IS DISTINCT FROM b.exclusion_reason
               OR a.in_fit_universe IS DISTINCT FROM b.in_fit_universe
               OR a.in_hindcast IS DISTINCT FROM b.in_hindcast
               OR (a.gor_window_m3_per_m3 IS NULL) <> (b.gor_window_m3_per_m3 IS NULL)
               OR abs(a.gor_window_m3_per_m3 - b.gor_window_m3_per_m3)
                  > 1e-9 * greatest(1, abs(a.gor_window_m3_per_m3))""").fetchone()[0]
        check(diff == 0, "well_universe_for(approved GOR) reproduces well_universe (rules exact, GOR to 1e-9)",
              f"macro != well_universe for {diff} wells")
        ids = {k: set(v.loc[v.in_fit_universe, "idpozo"]) for k, v in uni.items()}
        check(set(wf.idpozo) == ids["base"], "well_fit covers the fit universe", "well_fit != fit universe")
        check(ids["gor356"] <= ids["base"] <= ids["gor900"],
              f"GOR universes nest: {len(ids['gor356']):,} <= {len(ids['base']):,} <= {len(ids['gor900']):,}",
              "GOR universes do not nest")

        months = read_months(con, "well_universe_gor900")  # superset of every variant
        pts = fit.read_points(con, "well_history", "well_universe_gor900")
        wells_in = fit.read_wells(con, "well_history", "well_universe_gor900")
        cum12 = read_cum12(con, "well_universe")
        flag_tab = con.execute("SELECT idpozo, flag_lateral_unverified FROM well_lateral_flag ORDER BY idpozo").df()
        flags = flag_tab.set_index("idpozo").flag_lateral_unverified
        print(f"Lateral unverified (5.19): {', '.join(str(w) for w in flags[flags].index) or 'none'}")

        mapping, groups = group_map(wf, p["min_wells"])
        print(f"Groups (>= {p['min_wells']} accepted wells): {len(groups) - 1} own + Other")
        dpm = p["days_per_month"]
        H, E = rules.eur_horizon_years, rules.econ_limit_m3_per_day

        # ---- base EUR and curves
        base, wc = eur.per_well(wf, months, H, E, dpm, curves=True)
        base = with_group(base, mapping, flags)

        # ---- sensitivities: fits and EUR
        fits = {}
        print("Refits: b <= 1.5 (free-b wells), Dmin low/high (all wells), GOR 900 additions ...")
        free = wells_in.loc[wells_in.idpozo.isin(wf.loc[wf.b_mode.eq("free"), "idpozo"])]
        r_b = replace(rules, fit=replace(rules.fit, b_upper=p["b_upper_sens"]))
        fits["b_upper_1.5"] = pd.concat([wf.loc[wf.b_mode.eq("fixed")], refit(free, pts, r_b, snapshot, long_main)],
                                        ignore_index=True)
        base_wells = wells_in.loc[wells_in.idpozo.isin(ids["base"])]
        for tag, d in (("dmin_low", p["dmin_low"]), ("dmin_high", p["dmin_high"])):
            fits[tag] = refit(base_wells, pts, replace(rules, fit=replace(rules.fit, d_min_per_year=d)),
                              snapshot, long_main)
        new900 = wells_in.loc[wells_in.idpozo.isin(ids["gor900"] - ids["base"])]
        fits["gor900"] = pd.concat([wf, refit(new900, pts, rules, snapshot, long_main)], ignore_index=True)
        fits["gor356"] = wf.loc[wf.idpozo.isin(ids["gor356"])]
        names = {"horizon_20": f"horizon {p['horizon_sens']:g} y", "econ_low": f"econ limit {p['econ_low']:g} m3/d",
                 "econ_high": f"econ limit {p['econ_high']:g} m3/d", "b_upper_1.5": f"b <= {p['b_upper_sens']:g}",
                 "dmin_low": f"Dmin {p['dmin_low']:g}", "dmin_high": f"Dmin {p['dmin_high']:g}",
                 "gor356": f"GOR {p['gor_low']:g}", "gor900": f"GOR {p['gor_high']:g}"}
        frames = {"base": base}
        for key, label in names.items():
            f_ = fits.get(key, wf).sort_values("idpozo").reset_index(drop=True)
            h = p["horizon_sens"] if key == "horizon_20" else H
            e_ = p["econ_low"] if key == "econ_low" else p["econ_high"] if key == "econ_high" else E
            frames[label] = with_group(eur.per_well(f_, months, h, e_, dpm, curves=False)[0], mapping, flags)

        # ---- control totals per variant
        print("\nControl totals:")
        expect = {"base": len(ids["base"]), names["gor356"]: len(ids["gor356"]), names["gor900"]: len(ids["gor900"])}
        for name, d in frames.items():
            n_exp = expect.get(name, len(ids["base"]))
            check(len(d) == n_exp and d.idpozo.is_unique, f"{name}: EUR for {len(d):,} wells = its fit universe",
                  f"{name}: {len(d)} EUR rows vs {n_exp} wells")
            check(bool(np.allclose(d.eur_m3, d.observed_m3 + d.forecast_m3, rtol=0, atol=1e-6)
                       and (d.forecast_m3 >= 0).all()),
                  f"{name}: EUR = observed + forecast, forecast >= 0", f"{name}: EUR identity fails")
            # Sanity only (code review F8): both sides sum prod_pet over the same well_month_fit filter
            # (fit.read_wells in DuckDB vs read_months in pandas); it guards the plumbing, not the definition.
            check(bool(np.allclose(d.observed_m3, d.observed_from_months_m3, rtol=1e-12, atol=1e-6)),
                  f"{name}: (sanity) observed volume = sum of usable-history months, DuckDB vs pandas",
                  f"{name}: observed volume mismatch")
            for pop, m in population_masks(d).items():
                check(int(d.loc[m].groupby("group").size().sum()) == int(m.sum()),
                      f"{name} / {pop}: groups sum to the population ({int(m.sum()):,})", "groups do not sum")

        # ---- percentiles, type curves, sensitivities
        print("\nPercentiles and bootstrap ...")
        pct = pd.concat([percentile_table(d, groups, si, name, p) for si, (name, d) in enumerate(frames.items())],
                        ignore_index=True)
        # Sanity only (code review F8): quantiles are monotone, so this holds by construction; it guards
        # against a swap of the P10 / P90 labels.
        check(bool((pct.P10 >= pct.P50).all() and (pct.P50 >= pct.P90).all()),
              "(sanity) P10 >= P50 >= P90 everywhere: labels not swapped", "percentile order violated")
        key = ["sensitivity", "population", "group"]
        w_norm = pct.loc[pct.metric.eq(NORMALIZED)].set_index(key).wells
        w_well = pct.loc[pct.metric.eq("eur_m3")].set_index(key).wells
        n_ex = pct.loc[pct.metric.eq(NORMALIZED)].set_index(key).excluded_lateral_unverified.map(
            lambda s: len(s.split("; ")) if s else 0)
        check(bool((w_norm == w_well - n_ex).all()),
              "per-1,000 m wells = per-well wells minus the named lateral-unverified wells, in every row",
              "per-1,000 m exclusion does not reconcile")
        tcl, tcv = type_curve_tables(base, wc, groups, p)
        av = tcv.loc[tcv.definition.isin(["A_local", "A"])]
        check(bool(np.allclose(av.curve_volume_over_eur_percentile, 1.0, rtol=0, atol=1e-9)),
              f"type curves A-local and A: volume = EUR percentile ({len(av)} curves)", "type-curve volume mismatch")
        sens = pd.concat([sensitivity_ratios(base, d, groups, name) for name, d in frames.items() if name != "base"],
                         ignore_index=True)

        # ---- fixed-b propagation (5.18)
        fixed_ids = wf.loc[wf.b_mode.eq("fixed"), "idpozo"].to_numpy()
        grid = b_grid(p, rules.b_fixed_short_history)
        print(f"Fixed-b propagation: {len(fixed_ids)} wells x {len(grid)} b values ...")
        fw = wells_in.loc[wells_in.idpozo.isin(fixed_ids)].sort_values("idpozo")
        e_grid = np.empty((len(fixed_ids), len(grid)))
        acc_grid = np.empty((len(fixed_ids), len(grid)), dtype=bool)
        refits = []
        for j, bv in enumerate(grid):
            fr = refit(fw, pts, replace(rules, b_fixed_short_history=float(bv)), snapshot, long_main)
            fr = fr.set_index("idpozo").loc[fixed_ids].reset_index()
            ev = eur.per_well(fr, months, H, E, dpm, curves=False)[0]
            e_grid[:, j] = ev.eur_m3.to_numpy()
            acc_grid[:, j] = fr.accepted.to_numpy()
            refits.append(fr.assign(sensitivity=f"fixed b = {bv:g}"))
        j0 = int(np.where(np.isclose(grid, rules.b_fixed_short_history))[0][0])
        base_fixed = base.set_index("idpozo").loc[fixed_ids]
        check(bool(np.allclose(e_grid[:, j0], base_fixed.eur_m3, rtol=1e-9, atol=1e-6)
                   and (acc_grid[:, j0] == base_fixed.accepted.to_numpy()).all()),
              f"refit at b = {rules.b_fixed_short_history:g} reproduces the base EUR and acceptance",
              "fixed-b grid does not reproduce the base")
        lo_m, hi_m = p["b_dist_months"]
        b_dist = np.sort(wf.loc[wf.accepted & wf.b_mode.eq("free") & wf.n_fit_usable_months.between(lo_m, hi_m),
                                "b"].to_numpy())
        fixb = fixed_b_tables(base, e_grid, acc_grid, grid, fixed_ids, b_dist, groups, p)

        # ---- tables
        grp_tab = group_table(base, groups, mapping)
        funnel = funnel_table({"base": uni["base"], "gor356": uni["gor356"], "gor900": uni["gor900"]},
                              {"base": base, "gor356": frames[names["gor356"]], "gor900": frames[names["gor900"]]})
        keep = ["idpozo", "areapermisoconcesion_norm", "group", "accepted", "rejection_reason",
                "flag_b0_no_terminal_decline", FLAG, "b_mode", "qi_m3_per_day", "di_per_year", "b", "d_min_per_year",
                "history_bin", "n_fit_usable_months", "first_producing_year", "longitud_rama_horizontal_m",
                "usable_history_end_reason", "observed_m3", "forecast_m3", "eur_m3", "eur_per_1000m_m3",
                "observed_share", "rate_gap_at_end_ln"]
        well_eur = pd.concat([d[keep].assign(sensitivity=name) for name, d in frames.items()], ignore_index=True)
        well_eur.insert(0, "sensitivity", well_eur.pop("sensitivity"))
        well_eur["snapshot_date"] = snapshot
        well_eur["model_version"] = rules.model_version
        base_csv = base[keep + ["f12", "curve_volume_m3"]].copy()
        well_fit_sens = pd.concat(
            [fits[k].assign(sensitivity=names[k]) for k in ("b_upper_1.5", "dmin_low", "dmin_high")]
            + [fits["gor900"].loc[~fits["gor900"].idpozo.isin(ids["base"])].assign(sensitivity=names["gor900"])]
            + refits, ignore_index=True)
        well_fit_sens["snapshot_date"] = pd.to_datetime(well_fit_sens.snapshot_date).dt.date
        well_fit_sens.insert(0, "sensitivity", well_fit_sens.pop("sensitivity"))

        con.execute("BEGIN TRANSACTION")
        for name, frame in {"well_eur": well_eur, "eur_percentiles": pct, "type_curves": tcl,
                            "type_curve_volumes": tcv, "eur_sensitivity": sens, "eur_fixed_b": fixb,
                            "eur_groups": grp_tab, "eur_funnel": funnel, "well_fit_sens": well_fit_sens}.items():
            fit.write_table(con, name, frame)
        con.execute("COMMIT")
        n_back = con.execute("SELECT count(*) FROM well_eur").fetchone()[0]
        check(n_back == len(well_eur), f"well_eur written: {n_back:,} rows", "well_eur write failed")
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

    csvs = {"well_eur": base_csv, "eur_percentiles": pct, "type_curves": tcl.loc[tcl.population.eq("base")],
            "type_curve_volumes": tcv, "eur_sensitivity": sens, "eur_fixed_b": fixb, "eur_groups": grp_tab,
            "eur_funnel": funnel}
    for name, frame in csvs.items():
        write_csv(name, frame)
    attribution = (f"Source: Secretaría de Energía, datos.energia.gob.ar (CC-BY 4.0). Snapshot {snap[0]:%Y-%m-%d} "
                   f"(production file modified {str(snap[1])[:10]}).")
    figs = figures(base, tcl, pct, sens, fixb, groups, cum12, attribution)
    print(f"\nWrote 9 tables, {len(csvs)} CSVs in reports/eur/ and figures: {', '.join(figs)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except fit.CheckFailed as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        sys.exit(1)
