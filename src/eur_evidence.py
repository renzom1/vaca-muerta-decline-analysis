"""Stage 5, gate 2 evidence: group minimum, type-curve definition, the b distribution
for the fixed-b propagation, and the linearity of EUR with lateral length.

Reports WIDTHS, SHAPES, RATIOS and COVERAGE only, never EUR levels by area: the
open decisions must not be chosen by their EUR outcome. The criteria were written
before this ran: docs/plans/stage-5-plan.md, sections 3, 4 and 5.

Run from the repository root, after src/load.py and src/fit.py:

    .venv\\Scripts\\python src\\eur_evidence.py

Reads the database read-only (well_fit through fit.read_well_fit()). Writes
reports/eur/gate2_*.csv and reports/figures/stage5_gate2_*.png.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eur  # noqa: E402
import fit  # noqa: E402
import fit_rules  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "eur"
FIG_DIR = REPO_ROOT / "reports" / "figures"

# Evidence settings, stated in the plan before computing (sections 3-5).
SEED = 20261127
B_EVIDENCE = 2_000
# Area minimum in force when the gate 2 evidence was computed (the provisional
# 5.6 value, which stays 20 for the stage 3-4 reports). Pinned here so the gate 2
# record reproduces whatever those parameters become; the stage 5 runner reads the
# approved 5.16 value (25) from analysis_params.
GATE2_MIN_WELLS = 20
START_YEAR_BANDS = ((2013, 2016), (2017, 2020), (2021, 2100))  # report-only checks
LARGE_AREA_MIN_ACCEPTED = 60
SUBSAMPLE_SIZES = (20, 25, 30, 40)
MIN_CRITERION = {"P50": 0.20, "P10": 0.30}          # max median relative 95% half-width at n = 20
F12_SPREAD_MAX = 1.5                                  # Q75/Q25 of F12
F12_RHO_MIN = 0.3                                     # |Spearman rho| of F12 vs EUR per 1,000 m
SHAPE_RATIO_MONTHS = (6, 12, 24, 48)
B1_CONTRIB_MONTHS = (12, 24, 36, 48, 72, 96, 120)
B_QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)


def rng_for(*keys: int) -> np.random.Generator:
    """Independent, order-free stream per (block, area, n): reproducible whatever runs first."""
    return np.random.default_rng([SEED, *keys])


# --------------------------------------------------------------------------- inputs


def load_inputs():
    import duckdb
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        wf = fit.read_well_fit(con)
        rules = fit_rules.load_rules(con)
        dpm = con.execute("SELECT param_num('5.3', 'days_per_month')").fetchone()[0]
        min_wells = GATE2_MIN_WELLS
        # Model-free inputs for the two report-only checks added after gate 2:
        # oil over the first 12 producing months of usable history, and the
        # observed rate at the 12th and 24th fit-usable months (month 1 = peak).
        obs = con.execute("""
            WITH r AS (
                SELECT idpozo, oil_rate_m3_per_day,
                       row_number() OVER (PARTITION BY idpozo ORDER BY period_month) AS usable_month
                FROM well_month_fit WHERE is_fit_usable)
            SELECT u.idpozo,
                   (SELECT sum(f.prod_pet) FROM well_month_fit AS f
                    WHERE f.idpozo = u.idpozo AND f.in_usable_history AND f.is_producing
                      AND f.producing_month_number <= 12)                         AS cum_oil_first12_producing_m3,
                   (SELECT count(*) FROM well_month_fit AS f
                    WHERE f.idpozo = u.idpozo AND f.in_usable_history AND f.is_producing
                      AND f.producing_month_number <= 12)                         AS n_first12_producing,
                   max(r.oil_rate_m3_per_day) FILTER (WHERE r.usable_month = 12)  AS rate_usable_month_12,
                   max(r.oil_rate_m3_per_day) FILTER (WHERE r.usable_month = 24)  AS rate_usable_month_24
            FROM well_universe AS u LEFT JOIN r USING (idpozo)
            WHERE u.in_fit_universe
            GROUP BY u.idpozo ORDER BY u.idpozo""").df()
        b_spread = con.execute("SELECT param_num('5.11b', 'b_fixed_spread')").fetchone()[0]
        months = con.execute("""
            SELECT f.idpozo, f.period_month, coalesce(f.prod_pet, 0) AS prod_pet, f.effective_days,
                   f.t_eff_months, f.fit_start_month, f.is_fit_usable, f.oil_rate_m3_per_day
            FROM well_month_fit AS f
            JOIN well_universe AS u USING (idpozo)
            WHERE u.in_fit_universe AND f.in_usable_history AND f.period_month >= f.first_producing_month
            ORDER BY f.idpozo, f.period_month""").df()
        snap = con.execute("SELECT snapshot_date, source_last_modified FROM snapshot_log "
                           "WHERE source = 'production'").fetchone()
    finally:
        con.close()
    wf = wf.merge(obs, on="idpozo", how="left", validate="one_to_one")
    return wf, rules, float(dpm), min_wells, float(b_spread), months, snap


# --------------------------------------------------------------------------- per-well EUR and curves


def per_well(wf: pd.DataFrame, months: pd.DataFrame, rules, dpm: float):
    """EUR, unit shapes (r_i), observed (B1) rates per bin, F12 and the end-of-history rate gap."""
    out, wc = eur.per_well(wf, months, rules.eur_horizon_years, rules.econ_limit_m3_per_day, dpm)
    return out, wc.shapes, wc.rate_per_1000m, wc.obs_rate_per_1000m


def checks(df: pd.DataFrame, n_universe: int) -> None:
    fit.check(len(df) == n_universe, f"EUR for every fit-universe well ({len(df):,})",
              f"EUR rows {len(df)} != fit universe {n_universe}")
    fit.check(bool(np.allclose(df.eur_m3, df.observed_m3 + df.forecast_m3, rtol=0, atol=1e-6)),
              "EUR = observed + forecast for every well", "EUR != observed + forecast")
    fit.check(bool(np.allclose(df.observed_m3, df.observed_from_months_m3, rtol=1e-12, atol=1e-6)),
              "observed volume = sum of usable-history months (well_fit vs well_month_fit)",
              "observed volume mismatch between well_fit and well_month_fit")
    fit.check(bool((df.forecast_m3 >= 0).all() and (df.eur_m3 > 0).all()), "forecast >= 0 and EUR > 0",
              "negative forecast or non-positive EUR")


# --------------------------------------------------------------------------- evidence 1: group minimum


def group_minimum(base: pd.DataFrame, areas_large: list[str], type_areas: list[str]):
    rows = []
    for ai, area in enumerate(areas_large):
        x = base.loc[base.areapermisoconcesion_norm.eq(area), "eur_per_1000m_m3"].to_numpy()
        full = eur.percentiles(x)
        for n in SUBSAMPLE_SIZES:
            reps = eur.bootstrap_percentiles(x, B_EVIDENCE, rng_for(1, ai, n), n_draw=n)
            lo, hi = eur.interval(reps)
            for k, lab in enumerate(eur.PERCENTILE_LABELS):
                rows.append({"area": area, "accepted_wells": len(x), "n": n, "percentile": lab,
                             "rel_half_width_95": (hi[k] - lo[k]) / 2.0 / full[k]})
    sub = pd.DataFrame(rows)
    summ = (sub.groupby(["n", "percentile"], sort=True).rel_half_width_95
            .agg(median="median", min="min", max="max", areas="size").reset_index())
    summ["criterion_max"] = summ.percentile.map(MIN_CRITERION)
    summ["meets_criterion"] = np.where(summ.criterion_max.isna(), "",
                                       np.where(summ["median"] <= summ.criterion_max, "yes", "no"))
    own = []
    for ai, area in enumerate(type_areas):
        x = base.loc[base.areapermisoconcesion_norm.eq(area), "eur_per_1000m_m3"].to_numpy()
        full = eur.percentiles(x)
        lo, hi = eur.interval(eur.bootstrap_percentiles(x, B_EVIDENCE, rng_for(2, ai)))
        for k, lab in enumerate(eur.PERCENTILE_LABELS):
            own.append({"area": area, "accepted_wells": len(x), "percentile": lab,
                        "rel_half_width_95": (hi[k] - lo[k]) / 2.0 / full[k]})
    return sub, summ, pd.DataFrame(own)


# --------------------------------------------------------------------------- evidence 2: type curves


def spearman_rows(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Row-wise Spearman correlation of 2-D arrays (ties get average ranks)."""
    rx, ry = rankdata(x, axis=1), rankdata(y, axis=1)
    rx -= rx.mean(axis=1, keepdims=True)
    ry -= ry.mean(axis=1, keepdims=True)
    return (rx * ry).sum(axis=1) / np.sqrt((rx ** 2).sum(axis=1) * (ry ** 2).sum(axis=1))


def type_curve_evidence(df: pd.DataFrame, shapes, r_rates, obs_rates, type_areas: list[str], dpm: float):
    disp, b_rows, contrib = [], [], []
    for ai, area in enumerate(type_areas):
        m = (df.areapermisoconcesion_norm.eq(area) & df.accepted).to_numpy()
        g = df.loc[m]
        f12 = g.f12.to_numpy()
        e1000 = g.eur_per_1000m_m3.to_numpy()
        q25, q75 = np.quantile(f12, [0.25, 0.75], method=eur.QUANTILE_METHOD)
        rho = spearman_rows(f12[None, :], e1000[None, :])[0]
        idx = rng_for(3, ai).integers(0, len(f12), size=(B_EVIDENCE, len(f12)))
        rho_lo, rho_hi = np.quantile(spearman_rows(f12[idx], e1000[idx]), [0.025, 0.975],
                                     method=eur.QUANTILE_METHOD)
        row = {"area": area, "accepted_wells": int(m.sum()), "f12_q25": q25,
               "f12_median": np.quantile(f12, 0.5, method=eur.QUANTILE_METHOD), "f12_q75": q75,
               "f12_spread_q75_over_q25": q75 / q25,
               "spread_exceeds": bool(q75 / q25 > F12_SPREAD_MAX),
               "spearman_f12_vs_eur1000": rho, "spearman_lo95": rho_lo, "spearman_hi95": rho_hi,
               "dependence_exceeds": bool(abs(rho) >= F12_RHO_MIN and (rho_lo > 0 or rho_hi < 0))}
        s = shapes[m]
        for t in SHAPE_RATIO_MONTHS:
            q10, q90 = np.quantile(s[:, t], [0.10, 0.90], method=eur.QUANTILE_METHOD)
            row[f"shape_q90_over_q10_t{t}"] = q90 / q10 if q10 > 0 else np.inf
        disp.append(row)

        # B2 (model curves to the horizon) and B1 (observed rates) against volume percentiles.
        b2, _ = eur.type_curve_b(r_rates[m])
        b2_vol = np.nansum(b2, axis=1) * dpm
        v_pct = eur.percentiles(g.curve_volume_per_1000m_m3.to_numpy())
        e_pct = eur.percentiles(e1000)
        b1, n1 = eur.type_curve_b(obs_rates[m])
        w_win = int(np.floor(g.t_eff_end_usable_months.min()))          # every well fully observed
        obs_win = np.nansum(obs_rates[m][:, :w_win], axis=1) * dpm
        b1_win = np.nansum(b1[:, :w_win], axis=1) * dpm
        o_pct = eur.percentiles(obs_win)
        for k, lab in enumerate(eur.PERCENTILE_LABELS):
            b_rows.append({"area": area, "percentile": lab,
                           "b2_volume_over_curve_volume_pctl": b2_vol[k] / v_pct[k],
                           "b2_volume_over_eur_pctl": b2_vol[k] / e_pct[k],
                           "common_window_months": w_win,
                           "b1_window_volume_over_window_volume_pctl": b1_win[k] / o_pct[k]})
        for t in B1_CONTRIB_MONTHS:
            contrib.append({"area": area, "effective_month": t, "wells_contributing_b1": int(n1[t]),
                            "share_contributing_b1": n1[t] / m.sum()})
    disp = pd.DataFrame(disp)
    n_areas = len(disp)
    verdict = pd.DataFrame([{
        "type_curve_areas": n_areas,
        "areas_spread_exceeds": int(disp.spread_exceeds.sum()),
        "areas_dependence_exceeds": int(disp.dependence_exceeds.sum()),
        "majority_spread": bool(disp.spread_exceeds.sum() > n_areas / 2),
        "majority_dependence": bool(disp.dependence_exceeds.sum() > n_areas / 2),
    }])
    v = verdict.iloc[0]
    verdict["criterion_outcome"] = ("A-local" if v.majority_dependence else
                                    "A with shape band" if v.majority_spread else "A")
    return disp, pd.DataFrame(b_rows), pd.DataFrame(contrib), verdict


# --------------------------------------------------------------------------- evidence 3: b distribution


def b_candidates(df: pd.DataFrame, b_fixed: float, b_spread: float, b_upper: float):
    acc_free = df.loc[df.accepted & df.b_mode.eq("free")]
    bins = ["24-47", "48-95", "96+"]
    medians = {hb: float(np.quantile(acc_free.loc[acc_free.history_bin.eq(hb), "b"], 0.5,
                                     method=eur.QUANTILE_METHOD)) for hb in bins}
    lo_need, hi_need = min(medians.values()), max(medians.values())
    subsets = {"accepted free-b, 24-47 usable months (proposed)": acc_free.loc[acc_free.history_bin.eq("24-47")],
               "accepted free-b, all history bins": acc_free}
    cands = {name: g.b for name, g in subsets.items()}
    rows = []
    for name, g in subsets.items():
        v = g.b.to_numpy()
        q = np.quantile(v, B_QUANTILES, method=eur.QUANTILE_METHOD)
        # Bound shares from the fit's own 5.11 flags (b within tolerance of a bound).
        rows.append({"candidate": name, "wells": len(v), **{f"q{int(p * 100):02d}": x for p, x in zip(B_QUANTILES, q)},
                     "share_at_upper_bound": float(g.flag_b_at_upper.mean()),
                     "share_at_lower_bound": float(g.flag_b_at_lower.mean()),
                     "iqr_covers_bin_medians": bool(q[2] <= lo_need and q[4] >= hi_need)})
    from scipy.stats import norm
    q = norm.ppf(B_QUANTILES, loc=b_fixed, scale=b_spread)
    rows.append({"candidate": f"normal around {b_fixed:g}, sd {b_spread:g} (well-identified spread)", "wells": np.nan,
                 **{f"q{int(p * 100):02d}": x for p, x in zip(B_QUANTILES, q)},
                 "share_at_upper_bound": np.nan, "share_at_lower_bound": np.nan,
                 "iqr_covers_bin_medians": bool(q[2] <= lo_need and q[4] >= hi_need)})
    out = pd.DataFrame(rows)
    out["bin_medians_range"] = f"{lo_need:.3f}-{hi_need:.3f}"
    med = pd.DataFrame([{"history_bin": hb, "accepted_free_b_wells": int(acc_free.history_bin.eq(hb).sum()),
                         "median_b": medians[hb]} for hb in bins])
    fixed = df.loc[df.b_mode.eq("fixed")]
    med = pd.concat([med, pd.DataFrame([{"history_bin": "12-23 (fixed b)", "accepted_free_b_wells": np.nan,
                                         "median_b": b_fixed, "fixed_b_wells_all": len(fixed),
                                         "fixed_b_wells_accepted": int(fixed.accepted.sum())}])],
                    ignore_index=True)
    return out, med, cands


# --------------------------------------------------------------------------- evidence 4: linearity


def slopes_rows(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    xc = x - x.mean(axis=1, keepdims=True)
    yc = y - y.mean(axis=1, keepdims=True)
    return (xc * yc).sum(axis=1) / (xc ** 2).sum(axis=1)


def linearity(base: pd.DataFrame, type_areas: list[str]) -> pd.DataFrame:
    rows = []
    for ai, area in enumerate(type_areas):
        g = base.loc[base.areapermisoconcesion_norm.eq(area)]
        x, y = np.log(g.longitud_rama_horizontal_m.to_numpy()), np.log(g.eur_m3.to_numpy())
        b = slopes_rows(x[None], y[None])[0]
        idx = rng_for(4, ai).integers(0, len(x), size=(B_EVIDENCE, len(x)))
        lo, hi = np.quantile(slopes_rows(x[idx], y[idx]), [0.025, 0.975], method=eur.QUANTILE_METHOD)
        rows.append({"scope": area, "wells": len(x), "lateral_min_m": float(np.exp(x.min())),
                     "lateral_max_m": float(np.exp(x.max())), "elasticity": b, "lo95": lo, "hi95": hi,
                     "interval_excludes_1": bool(lo > 1 or hi < 1)})
    # Pooled within-area slope over the type-curve areas: demean by area, resample wells.
    g = base.loc[base.areapermisoconcesion_norm.isin(type_areas)].reset_index(drop=True)
    x, y = np.log(g.longitud_rama_horizontal_m.to_numpy()), np.log(g.eur_m3.to_numpy())
    codes = pd.factorize(g.areapermisoconcesion_norm, sort=True)[0]

    def within(ix):
        xs, ys, cs = x[ix], y[ix], codes[ix]
        k = codes.max() + 1
        cnt = np.bincount(cs, minlength=k)
        xm = np.bincount(cs, xs, minlength=k) / np.maximum(cnt, 1)
        ym = np.bincount(cs, ys, minlength=k) / np.maximum(cnt, 1)
        xc, yc = xs - xm[cs], ys - ym[cs]
        return (xc * yc).sum() / (xc ** 2).sum()
    b = within(np.arange(len(x)))
    r = rng_for(4, 999)
    reps = np.array([within(r.integers(0, len(x), len(x))) for _ in range(B_EVIDENCE)])
    lo, hi = np.quantile(reps, [0.025, 0.975], method=eur.QUANTILE_METHOD)
    rows.append({"scope": "pooled within-area (type-curve areas)", "wells": len(x),
                 "lateral_min_m": float(np.exp(x.min())), "lateral_max_m": float(np.exp(x.max())),
                 "elasticity": b, "lo95": lo, "hi95": hi, "interval_excludes_1": bool(lo > 1 or hi < 1)})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- report-only checks (after gate 2)


def within_slope(x: np.ndarray, y: np.ndarray, codes: np.ndarray) -> float:
    """OLS slope of y on x after demeaning both within each code (fixed effects)."""
    k = codes.max() + 1
    cnt = np.maximum(np.bincount(codes, minlength=k), 1)
    xc = x - (np.bincount(codes, x, minlength=k) / cnt)[codes]
    yc = y - (np.bincount(codes, y, minlength=k) / cnt)[codes]
    den = (xc ** 2).sum()
    return float((xc * yc).sum() / den) if den > 0 else np.nan


def _band(years: pd.Series) -> pd.Series:
    out = pd.Series("", index=years.index)
    for lo, hi in START_YEAR_BANDS:
        out[years.between(lo, hi)] = f"{lo}-{hi}" if hi < 2100 else f"{lo}+"
    return out


def lateral_modelfree(df: pd.DataFrame, type_areas: list[str]) -> pd.DataFrame:
    """Elasticity vs lateral of oil in the first 12 producing months (no model) and of EUR (model),
    within area, within area x start-year band, and per band. Report only."""
    rows = []
    pops = {"base (accepted)": df.accepted, "all fitted": pd.Series(True, index=df.index)}
    metrics = {"cum oil first 12 producing months (no model)": "cum_oil_first12_producing_m3",
               "EUR (model)": "eur_m3"}
    for mi, (mname, col) in enumerate(metrics.items()):
        for pi, (pname, mask) in enumerate(pops.items()):
            g = df.loc[mask & df.areapermisoconcesion_norm.isin(type_areas)].reset_index(drop=True)
            g["band"] = _band(g.first_producing_year)
            x, y = np.log(g.longitud_rama_horizontal_m.to_numpy()), np.log(g[col].to_numpy())
            area_c = pd.factorize(g.areapermisoconcesion_norm, sort=True)[0]
            cell_c = pd.factorize(g.areapermisoconcesion_norm + "|" + g.band, sort=True)[0]
            scopes = [("pooled within area", np.ones(len(g), bool), area_c),
                      ("pooled within area x start-year band", np.ones(len(g), bool), cell_c)]
            scopes += [(f"band {b}, pooled within area", (g.band == b).to_numpy(), area_c)
                       for b in sorted(g.band.unique())]
            if pi == 0:
                scopes += [(f"area: {a}", (g.areapermisoconcesion_norm == a).to_numpy(), area_c) for a in type_areas]
            for si, (sname, sel, codes) in enumerate(scopes):
                xs, ys = x[sel], y[sel]
                cs = pd.factorize(codes[sel])[0]
                est = within_slope(xs, ys, cs)
                r = rng_for(5, mi, pi, si)
                reps = np.array([within_slope(xs[ix], ys[ix], cs[ix])
                                 for ix in r.integers(0, len(xs), size=(B_EVIDENCE, len(xs)))])
                lo, hi = np.nanquantile(reps, [0.025, 0.975], method=eur.QUANTILE_METHOD)
                rows.append({"metric": mname, "population": pname, "scope": sname, "wells": int(sel.sum()),
                             "elasticity": est, "lo95": lo, "hi95": hi,
                             "interval_excludes_1": bool(lo > 1 or hi < 1), "interval_below_1": bool(hi < 1)})
    return pd.DataFrame(rows)


def shape_decoupled(base: pd.DataFrame, type_areas: list[str]) -> pd.DataFrame:
    """Observed rate at usable month 24 / usable month 12 (month 1 = peak), wells with >= 24 usable
    months, and its Spearman correlation with EUR per 1,000 m by area. No shared denominator with EUR.
    Report only: it does not change the type-curve decision."""
    rows = []
    for ai, area in enumerate(type_areas):
        g = base.loc[base.areapermisoconcesion_norm.eq(area) & (base.n_fit_usable_months >= 24)
                     & (base.rate_usable_month_12 > 0) & (base.rate_usable_month_24 > 0)]
        ratio = (g.rate_usable_month_24 / g.rate_usable_month_12).to_numpy()
        e = g.eur_per_1000m_m3.to_numpy()
        row = {"area": area, "wells_24plus_usable_months": len(g),
               "share_of_accepted": len(g) / int(base.areapermisoconcesion_norm.eq(area).sum())}
        if len(g) >= 5:
            rho = spearman_rows(ratio[None], e[None])[0]
            idx = rng_for(6, ai).integers(0, len(g), size=(B_EVIDENCE, len(g)))
            lo, hi = np.nanquantile(spearman_rows(ratio[idx], e[idx]), [0.025, 0.975], method=eur.QUANTILE_METHOD)
            q = np.quantile(ratio, [0.25, 0.5, 0.75], method=eur.QUANTILE_METHOD)
            row.update({"rate24_over_rate12_q25": q[0], "rate24_over_rate12_median": q[1],
                        "rate24_over_rate12_q75": q[2], "spearman_vs_eur1000": rho, "lo95": lo, "hi95": hi,
                        "interval_excludes_0": bool(lo > 0 or hi < 0)})
        rows.append(row)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- groups and EUR behaviour


def group_table(df: pd.DataFrame, min_wells: int) -> pd.DataFrame:
    acc = df.loc[df.accepted].groupby("areapermisoconcesion_norm").size()
    rows = []
    for area, g in df.groupby("areapermisoconcesion_norm", sort=True):
        a = g.loc[g.accepted]
        yrs = a.first_producing_year if len(a) else g.first_producing_year
        rows.append({"area": area, "wells_all_fitted": len(g), "wells_base_accepted": len(a),
                     "wells_base_without_b0_flag": int((g.accepted & ~g.flag_b0_no_terminal_decline).sum()),
                     "rejected_share": 1 - len(a) / len(g),
                     "own_type_curve": bool(acc.get(area, 0) >= min_wells),
                     "base_usable_months_median": float(a.n_fit_usable_months.median()) if len(a) else np.nan,
                     "base_share_12_23_months": float(a.history_bin.eq("12-23").mean()) if len(a) else np.nan,
                     "base_first_year_q25": float(np.quantile(yrs, 0.25, method=eur.QUANTILE_METHOD)),
                     "base_first_year_median": float(np.quantile(yrs, 0.5, method=eur.QUANTILE_METHOD)),
                     "base_first_year_q75": float(np.quantile(yrs, 0.75, method=eur.QUANTILE_METHOD)),
                     "base_share_2013_2016": float(yrs.between(2013, 2016).mean()),
                     "base_share_2017_2020": float(yrs.between(2017, 2020).mean()),
                     "base_share_2021_plus": float((yrs >= 2021).mean()),
                     "base_forecast_share_median": float((1 - a.observed_share).median()) if len(a) else np.nan})
    out = pd.DataFrame(rows)
    return out.sort_values(["own_type_curve", "wells_base_accepted", "area"], ascending=[False, False, True])


def eur_behaviour(df: pd.DataFrame) -> pd.DataFrame:
    pops = {"base (accepted)": df.accepted, "all fitted": pd.Series(True, index=df.index),
            "base without b0 flag": df.accepted & ~df.flag_b0_no_terminal_decline}
    rows = []
    for pname, mask in pops.items():
        for hb in ["12-23", "24-47", "48-95", "96+", "all"]:
            g = df.loc[mask & (df.history_bin.eq(hb) if hb != "all" else True)]
            q = lambda s, p: float(np.quantile(s.dropna(), p, method=eur.QUANTILE_METHOD))  # noqa: E731
            rows.append({"population": pname, "history_bin": hb, "wells": len(g),
                         "observed_share_q10": q(g.observed_share, 0.10),
                         "observed_share_median": q(g.observed_share, 0.50),
                         "observed_share_q90": q(g.observed_share, 0.90),
                         "rate_gap_ln_median": q(g.rate_gap_at_end_ln, 0.50),
                         "abs_rate_gap_ln_q90": q(g.rate_gap_at_end_ln.abs(), 0.90),
                         "wells_forecast_zero": int((g.forecast_m3 == 0).sum()),
                         "wells_cut_history": int(g.usable_history_end_reason.ne("T (5.5)").sum()),
                         "wells_negative_curve_bins": int((g.negative_bins > 0).sum())})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- figures


def figures(df, shapes, sub, type_areas, cands, med, attribution) -> list[str]:
    import matplotlib.pyplot as plt
    from profile_data import INK, INK_2, MUTED, SERIES, finish, setup_style
    setup_style()
    out = []
    # Unit shapes: median and 10-90% band per type-curve area (no EUR levels).
    n = len(type_areas)
    cols = 4
    rws = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rws, cols, figsize=(13, 3.0 * rws), sharex=True, sharey=True)
    t = np.arange(shapes.shape[1]) + 0.5
    for ax, area in zip(axes.flat, type_areas):
        m = (df.areapermisoconcesion_norm.eq(area) & df.accepted).to_numpy()
        q10, q50, q90 = np.quantile(shapes[m], [0.10, 0.50, 0.90], axis=0, method=eur.QUANTILE_METHOD)
        ax.fill_between(t, np.maximum(q10, 1e-6), np.maximum(q90, 1e-6), color=SERIES[0], alpha=0.18,
                        linewidth=0, label="10-90% of wells")
        ax.plot(t, np.maximum(q50, 1e-6), color=SERIES[0], linewidth=1.6, label="median shape")
        ax.set_yscale("log")
        ax.set_ylim(1e-4, 0.1)
        ax.set_title(f"{area} (n={int(m.sum())})", loc="left", fontsize=9)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    for ax in axes[-1]:
        ax.set_xlabel("effective months since first production")
    for ax in axes[:, 0]:
        ax.set_ylabel("share of volume per month")
    axes.flat[0].legend(loc="upper right")
    finish(fig, "stage5_gate2_shapes", "Normalized well shapes by area: how much do they differ?", attribution,
           "Accepted fits. Shape = each well's monthly volume / its volume to 30 years (observed before the peak, "
           "model after). Unit-free: no EUR levels.")
    out.append("stage5_gate2_shapes.png")

    # Relative bootstrap half-width vs subsample size.
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), sharey=True)
    for ax, lab in zip(axes, eur.PERCENTILE_LABELS):
        for i, (area, g) in enumerate(sub.loc[sub.percentile.eq(lab)].groupby("area", sort=True)):
            ax.plot(g.n, g.rel_half_width_95 * 100, marker="o", color=SERIES[i], linewidth=1.4, label=area)
        if lab in MIN_CRITERION:
            ax.axhline(MIN_CRITERION[lab] * 100, color=INK_2, linewidth=1, linestyle="--")
            ax.text(SUBSAMPLE_SIZES[-1], MIN_CRITERION[lab] * 100, " criterion", va="bottom", ha="right",
                    fontsize=7, color=INK_2)
        ax.set_title(f"{lab} ({'high' if lab == 'P10' else 'low' if lab == 'P90' else 'mid'} case)", loc="left")
        ax.set_xlabel("wells in the group (n)")
        ax.set_xticks(SUBSAMPLE_SIZES)
    axes[0].set_ylabel("relative 95% half-width (%)")
    axes[-1].legend(loc="lower left")
    finish(fig, "stage5_gate2_group_widths", "How wide is a percentile's bootstrap interval with n wells?",
           attribution, "EUR per 1,000 m (assumes EUR scales linearly with lateral). Areas with >= 60 accepted wells; "
           "B = 2,000. P10 = high case, P90 = low case. P90 is not used in the criterion.")
    out.append("stage5_gate2_group_widths.png")

    # b candidates.
    fig, ax = plt.subplots(figsize=(7.5, 4))
    bins = np.linspace(0, 2, 41)
    for i, (name, v) in enumerate(cands.items()):
        ax.hist(v, bins=bins, density=True, histtype="step", linewidth=1.6, color=SERIES[i], label=name)
    for _, r in med.iterrows():
        ax.axvline(r.median_b, color=INK if "fixed" in r.history_bin else MUTED, linewidth=1,
                   linestyle="-" if "fixed" in r.history_bin else ":")
        ax.text(r.median_b, ax.get_ylim()[1] * 0.97, f" {r.history_bin}", rotation=90, va="top", fontsize=7,
                color=INK_2)
    ax.set_xlabel("b")
    ax.set_ylabel("density")
    ax.legend(loc="upper left")
    finish(fig, "stage5_gate2_b_candidates", "Candidate b distributions for the fixed-b wells", attribution,
           "Dotted: median b of accepted free-b fits per history bin; solid: the fixed b (5.11b). "
           "Includes estimation noise (b-di trade-off, b = 2 cap): an upper bound on the true spread.")
    out.append("stage5_gate2_b_candidates.png")
    return out


# --------------------------------------------------------------------------- main


def write(frames: dict[str, pd.DataFrame]) -> None:
    for name, frame in frames.items():
        frame.to_csv(OUT_DIR / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n", float_format="%.6g")


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Stage 5 gate 2 evidence (widths, shapes, coverage)")
    parser.add_argument("--out", type=Path, help="write CSVs and figures to this directory instead")
    args = parser.parse_args(argv)
    global OUT_DIR, FIG_DIR
    if args.out:
        OUT_DIR = FIG_DIR = args.out
        import profile_data
        profile_data.FIG_DIR = args.out
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    wf, rules, dpm, min_wells, b_spread, months, snap = load_inputs()
    attribution = (f"Source: Secretaría de Energía, datos.energia.gob.ar (CC-BY 4.0). Snapshot {snap[0]:%Y-%m-%d} "
                   f"(production file modified {str(snap[1])[:10]}).")
    print(f"well_fit: {len(wf):,} wells ({int(wf.accepted.sum()):,} accepted); months: {len(months):,}")
    df, shapes, r_rates, obs_rates = per_well(wf, months, rules, dpm)
    checks(df, len(wf))

    base = df.loc[df.accepted]
    acc_counts = base.groupby("areapermisoconcesion_norm").size()
    type_areas = sorted(acc_counts[acc_counts >= min_wells].index,
                        key=lambda a: (a != "loma campana", -acc_counts[a], a))
    areas_large = sorted(acc_counts[acc_counts >= LARGE_AREA_MIN_ACCEPTED].index,
                         key=lambda a: (a != "loma campana", -acc_counts[a], a))
    print(f"Type-curve areas (>= {min_wells} accepted): {len(type_areas)}; large areas (>= "
          f"{LARGE_AREA_MIN_ACCEPTED}): {', '.join(areas_large)}")

    sub, summ, own = group_minimum(base, areas_large, type_areas)
    disp, bmis, contrib, verdict = type_curve_evidence(df, shapes, r_rates, obs_rates, type_areas, dpm)
    bc, bmed, cands = b_candidates(df, rules.b_fixed_short_history, b_spread, rules.fit.b_upper)
    lin = linearity(base, type_areas)
    groups = group_table(df, min_wells)
    beh = eur_behaviour(df)
    fit.check(bool((df.n_first12_producing == 12).all() and (df.cum_oil_first12_producing_m3 > 0).all()),
              "every fit-universe well has 12 producing months with oil in its usable history",
              "a well lacks 12 producing months for the model-free lateral check")
    write({"gate2_shape_decoupled": shape_decoupled(base, type_areas),
           "gate2_lateral_modelfree": lateral_modelfree(df, type_areas)})
    write({"gate2_group_min_subsample": sub, "gate2_group_min_summary": summ, "gate2_group_own_width": own,
           "gate2_shape_dispersion": disp, "gate2_shape_verdict": verdict, "gate2_typecurve_b_mismatch": bmis,
           "gate2_typecurve_b1_contributing": contrib, "gate2_b_candidates": bc, "gate2_b_bin_medians": bmed,
           "gate2_lateral_linearity": lin, "gate2_groups": groups, "gate2_eur_behaviour": beh})
    figs = figures(df, shapes, sub, type_areas, cands, bmed, attribution)
    print(f"Wrote 14 CSVs to {OUT_DIR} and {len(figs)} figures: {', '.join(figs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
