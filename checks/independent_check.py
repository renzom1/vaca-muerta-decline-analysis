"""Independent re-computation of EUR and hindcast numbers for a seeded sample of wells.

Written by the tracking session from decisions 5.3, 5.5, 5.10-5.13 and 5.15 only, WITHOUT
importing anything from src/ and without reading its code. It reads the raw production file and
compares with the saved outputs in reports/.

Levels
  1. Observed volumes and the time axis from the raw rows (usable history, fit months, peak).
  2. EUR from the STORED parameters, integrated with my own numerical integration.
  3. A full re-fit from the raw rows with scipy, compared with the stored parameters and EUR.
  4. Hindcast: truncated re-fit (history up to 2025-08) and the 12-month forecast volumes (E and V).

Constants below are copied from the decisions (not read from analysis_params.csv), so this check
goes stale if a decision changes.

Run:  .venv\\Scripts\\python checks\\independent_check.py
"""
from __future__ import annotations

import calendar
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "production_unconventional_2026-10-31.csv"
SEED = 20261201

T_MI = 2026 * 12 + 7            # 2026-08 (5.5), as year*12 + month - 1
HOLD_FIRST_MI = T_MI - 11       # 2025-09
TRUNC_END_MI = T_MI - 12        # 2025-08
DAYS_PER_MONTH = 30.4375        # 5.3
MIN_TEF_FRACTION = 0.5          # 5.3 rule 4
PEAK_SEARCH_MONTHS = 12         # 5.3 rule 5
LONG_SHUTIN = 24                # 5.3 rule 6
B_LO, B_HI = 0.0, 2.0           # 5.11
B_FIXED, SHORT_MAX = 1.06, 23   # 5.11b
DMIN = 0.08                     # 5.12, nominal per year
HORIZON_MONTHS = 360.0          # 5.13, effective months from the first producing month
ECON_LIMIT = 1.0                # 5.13, m3 per effective day
DAYS_PER_YEAR = 365.25          # 5.10
F_SCALE = 0.3                   # 5.10
B_STARTS = (0.3, 0.8, 1.3, 1.8)


# ---------------------------------------------------------------------------------------------
# Model (5.10)
# ---------------------------------------------------------------------------------------------
def rate(t_years, qi, di, b, dmin=DMIN):
    """Modified hyperbolic Arps rate, m3 per effective day; t in effective years from the peak."""
    t = np.asarray(t_years, dtype=float)
    if b <= 1e-9:                               # exponential at di, never switches
        return qi * np.exp(-di * t)
    if di <= dmin:                              # exponential at di from the start
        return qi * np.exp(-di * t)
    t_star = (di / dmin - 1.0) / (b * di)
    tt = np.minimum(t, t_star)                  # guard: only evaluate the hyperbola up to t*
    hyp = qi * (1.0 + b * di * tt) ** (-1.0 / b)
    q_star = qi * (1.0 + b * di * t_star) ** (-1.0 / b)
    exp_part = q_star * np.exp(-dmin * np.maximum(t - t_star, 0.0))   # guard: np.where evaluates both branches
    return np.where(t < t_star, hyp, exp_part)


def volume(t0, t1, qi, di, b, limit=ECON_LIMIT, n=400_001):
    """Oil volume (m3) between t0 and t1 (effective years), stopping at the economic limit."""
    if t1 <= t0:
        return 0.0
    grid = np.linspace(t0, t1, n)
    q = rate(grid, qi, di, b)
    if limit is not None:
        below = np.nonzero(q < limit)[0]
        if below.size:
            cut = below[0]
            if cut == 0:
                return 0.0
            grid, q = grid[:cut], q[:cut]
    return float(np.trapezoid(q, grid) * DAYS_PER_YEAR)


# ---------------------------------------------------------------------------------------------
# Well history from raw rows (5.3)
# ---------------------------------------------------------------------------------------------
def load_raw(ids):
    df = pd.read_csv(RAW, usecols=["idpozo", "anio", "mes", "prod_pet", "tef"], encoding="utf-8-sig")
    df = df[df["idpozo"].isin(ids)].copy()
    df["mi"] = df["anio"] * 12 + df["mes"] - 1
    df["days"] = [calendar.monthrange(int(a), int(m))[1] for a, m in zip(df["anio"], df["mes"])]
    return df.sort_values(["idpozo", "mi"]).reset_index(drop=True)


def mi_str(mi):
    return f"{mi // 12}-{mi % 12 + 1:02d}"


def build(well, end_mi_cap):
    """Usable history, time axis and fit points for one well, ending no later than end_mi_cap."""
    w = well.copy()
    w["producing"] = (w["tef"] > 0) & (w["prod_pet"] > 0)
    prod_mi = w.loc[w["producing"], "mi"].tolist()
    fpm = prod_mi[0]
    end = min(T_MI, end_mi_cap)
    for a, b_ in zip(prod_mi[:-1], prod_mi[1:]):          # rule A: cut before the first long shut-in
        if b_ - a - 1 >= LONG_SHUTIN and a < end:
            end = min(end, a)
            break
    w = w[(w["mi"] >= fpm)].copy()
    w["tefc"] = np.minimum(w["tef"], w["days"])
    w["cum_prev"] = w["tefc"].cumsum() - w["tefc"]
    w["t_mid"] = (w["cum_prev"] + w["tefc"] / 2.0) / DAYS_PER_MONTH          # months
    u = w[w["mi"] <= end].copy()
    t_end = float(u["tefc"].sum() / DAYS_PER_MONTH)
    observed = float(u["prod_pet"].sum())
    u["rate"] = np.where(u["tef"] > 0, u["prod_pet"] / u["tef"].where(u["tef"] > 0, np.nan), np.nan)
    ok = (u["producing"] & (u["tef"] <= u["days"]) & (u["tef"] / u["days"] >= MIN_TEF_FRACTION))
    first12 = u[u["producing"]].head(PEAK_SEARCH_MONTHS)
    cand = first12[ok.loc[first12.index]]
    peak = cand.loc[cand["rate"].idxmax()]
    fit = u[ok & (u["mi"] >= peak["mi"])]
    return dict(fpm=fpm, end=end, t_end=t_end, observed=observed, peak_mi=int(peak["mi"]),
                t_peak=float(peak["t_mid"]), fit=fit)


def fit_model(fit, t_peak, b_free):
    t = ((fit["t_mid"].to_numpy() - t_peak) / 12.0)
    y = np.log(fit["rate"].to_numpy())
    qmax = float(np.exp(y.max()))
    slope = np.polyfit(t[:12], y[:12], 1)[0] if len(t) >= 2 else -1.0
    di0 = float(np.clip(-slope, 0.02, 40.0))
    qi0 = float(np.exp(y[:3].mean()))
    lo_q, hi_q = np.log(qmax / 10.0), np.log(qmax * 10.0)
    lo_d, hi_d = np.log(0.01), np.log(50.0)
    best = None
    starts = B_STARTS if b_free else (B_FIXED,)
    for b0 in starts:
        if b_free:
            x0 = [np.clip(np.log(qi0), lo_q, hi_q), np.clip(np.log(di0), lo_d, hi_d), b0]
            lo, hi = [lo_q, lo_d, B_LO], [hi_q, hi_d, B_HI]

            def res(x):
                return y - np.log(rate(t, np.exp(x[0]), np.exp(x[1]), x[2]))
        else:
            x0 = [np.clip(np.log(qi0), lo_q, hi_q), np.clip(np.log(di0), lo_d, hi_d)]
            lo, hi = [lo_q, lo_d], [hi_q, hi_d]

            def res(x):
                return y - np.log(rate(t, np.exp(x[0]), np.exp(x[1]), B_FIXED))
        sol = least_squares(res, x0, bounds=(lo, hi), loss="soft_l1", f_scale=F_SCALE, method="trf")
        if best is None or sol.cost < best.cost:
            best = sol
    x = best.x
    return dict(qi=float(np.exp(x[0])), di=float(np.exp(x[1])), b=float(x[2]) if b_free else B_FIXED,
                cost=float(best.cost), n=len(t))


def eur_from(h, p):
    t0 = (h["t_end"] - h["t_peak"]) / 12.0
    t1 = (HORIZON_MONTHS - h["t_peak"]) / 12.0
    fc = volume(t0, t1, p["qi"], p["di"], p["b"])
    return fc, h["observed"] + fc


def rel(a, b):
    return float("nan") if b == 0 else (a - b) / abs(b)


# ---------------------------------------------------------------------------------------------
def pick_sample():
    hind = pd.read_csv(ROOT / "reports/hindcast/well_hindcast.csv")
    fitt = pd.read_csv(ROOT / "reports/fit/well_fit.csv")
    rng = np.random.default_rng(SEED)
    base = hind[(hind["in_base"]) & (hind["accepted"])].sort_values("idpozo")
    ids, tags = [], {}

    def add(i, tag):
        if int(i) not in tags:
            ids.append(int(i))
            tags[int(i)] = tag

    for bin_, n in (("24-47", 4), ("48-95", 4), ("96+", 2)):
        pool = base[base["history_bin_t12"] == bin_]
        for i in rng.choice(pool["idpozo"].to_numpy(), size=n, replace=False):
            add(i, f"hindcast {bin_}")
    shut = base[base["shut_in_holdout"] & (base["no_holdout_oil"] == 0)]
    add(rng.choice(shut["idpozo"].to_numpy()), "hindcast shut-in in holdout")
    add(rng.choice(base[base["no_holdout_oil"] == 1]["idpozo"].to_numpy()), "hindcast no holdout oil")
    add(146887, "hindcast zero model forecast")
    fixed = fitt[(fitt["b_mode"] == "fixed") & (fitt["accepted"])].sort_values("idpozo")
    for i in rng.choice(fixed["idpozo"].to_numpy(), size=2, replace=False):
        add(i, "full only, fixed b")
    cut = fitt[fitt["usable_history_end_reason"] == "long shut-in (5.3)"].sort_values("idpozo")
    for i in rng.choice(cut["idpozo"].to_numpy(), size=2, replace=False):
        add(i, "full only, cut by long shut-in")
    return ids, tags, hind, fitt


def main():
    ids, tags, hind, fitt = pick_sample()
    eur = pd.read_csv(ROOT / "reports/eur/well_eur.csv").set_index("idpozo")
    fitt = fitt.set_index("idpozo")
    hind = hind[hind["in_base"]].set_index("idpozo")
    raw = load_raw(ids)
    rows = []
    for i in ids:
        well = raw[raw["idpozo"] == i]
        rec = dict(idpozo=i, tag=tags[i])
        # --- full history ---
        h = build(well, T_MI)
        s = fitt.loc[i]
        rec["end_mine"], rec["end_saved"] = mi_str(h["end"]), str(s["usable_history_end_month"])[:7]
        rec["n_fit_mine"], rec["n_fit_saved"] = len(h["fit"]), int(s["n_fit_points"])
        rec["t_end_mine"], rec["t_end_saved"] = h["t_end"], float(s["t_eff_end_usable_months"])
        rec["t_peak_mine"], rec["t_peak_saved"] = h["t_peak"], float(s["t_eff_fit_start_months"])
        rec["obs_mine"], rec["obs_saved"] = h["observed"], float(s["cum_oil_usable_m3"])
        # level 2: EUR from stored parameters
        stored = dict(qi=float(s["qi_m3_per_day"]), di=float(s["di_per_year"]), b=float(s["b"]))
        fc2, eur2 = eur_from(h, stored)
        rec["fc_storedparams_mine"], rec["fc_saved"] = fc2, float(eur.loc[i, "forecast_m3"])
        rec["eur_storedparams_mine"], rec["eur_saved"] = eur2, float(eur.loc[i, "eur_m3"])
        # level 3: re-fit
        b_free = len(h["fit"]) > SHORT_MAX
        p = fit_model(h["fit"], h["t_peak"], b_free)
        fc3, eur3 = eur_from(h, p)
        rec.update(qi_mine=p["qi"], qi_saved=stored["qi"], di_mine=p["di"], di_saved=stored["di"],
                   b_mine=p["b"], b_saved=stored["b"], eur_refit_mine=eur3)
        # --- hindcast ---
        if i in hind.index and tags[i].startswith("hindcast"):
            ht = build(well, TRUNC_END_MI)
            r = hind.loc[i]
            rec["trunc_n_mine"], rec["trunc_n_saved"] = len(ht["fit"]), int(r["n_fit_usable_months"])
            rec["trunc_tend_mine"], rec["trunc_tend_saved"] = ht["t_end"], float(r["t_eff_end_usable_months"])
            pt = fit_model(ht["fit"], ht["t_peak"], len(ht["fit"]) > SHORT_MAX)
            rec.update(trunc_qi_mine=pt["qi"], trunc_qi_saved=float(r["qi_m3_per_day"]),
                       trunc_b_mine=pt["b"], trunc_b_saved=float(r["b"]))
            hold = well[(well["mi"] >= HOLD_FIRST_MI) & (well["mi"] <= T_MI)]
            rec["actual_mine"], rec["actual_saved"] = float(hold["prod_pet"].sum()), float(r["actual_m3"])
            eff_days = float(np.minimum(hold["tef"], hold["days"]).sum())
            cal_days = float(hold["days"].sum())
            ts = (ht["t_end"] - ht["t_peak"]) / 12.0
            for tag, d, key in (("E", eff_days, "model_E_m3"), ("V", cal_days, "model_V_m3")):
                v_lim = volume(ts, ts + d / DAYS_PER_YEAR, pt["qi"], pt["di"], pt["b"])
                v_nolim = volume(ts, ts + d / DAYS_PER_YEAR, pt["qi"], pt["di"], pt["b"], limit=None)
                rec[f"hold_{tag}_mine"] = v_lim
                rec[f"hold_{tag}_mine_nolimit"] = v_nolim
                rec[f"hold_{tag}_saved"] = float(r[key])
                # same window but with MY parameters replaced by the STORED truncated parameters
                v_st = volume(ts, ts + d / DAYS_PER_YEAR, float(r["qi_m3_per_day"]), float(r["di_per_year"]), float(r["b"]))
                rec[f"hold_{tag}_storedparams"] = v_st
        rows.append(rec)
    out = pd.DataFrame(rows)
    out_path = ROOT / "checks" / "independent_check_results.csv"
    out.to_csv(out_path, index=False)
    pd.set_option("display.width", 250, "display.max_columns", 60, "display.float_format", "{:,.4f}".format)

    def cmp(a, b):
        return out[a] / out[b] - 1.0

    print(f"sample: {len(ids)} wells, seed {SEED}")
    print("\n[1] time axis and observed volume (relative difference mine vs saved)")
    t1 = pd.DataFrame({"idpozo": out["idpozo"], "tag": out["tag"], "end": out["end_mine"] + " / " + out["end_saved"],
                       "n_fit": out["n_fit_mine"].astype(str) + " / " + out["n_fit_saved"].astype(str),
                       "t_end": cmp("t_end_mine", "t_end_saved"), "t_peak_abs": out["t_peak_mine"] - out["t_peak_saved"],
                       "observed": cmp("obs_mine", "obs_saved")})
    print(t1.to_string(index=False))
    print("\n[2] forecast and EUR from STORED parameters (mine vs saved)")
    t2 = pd.DataFrame({"idpozo": out["idpozo"], "forecast_m3 mine": out["fc_storedparams_mine"], "saved": out["fc_saved"],
                       "fc rel diff": cmp("fc_storedparams_mine", "fc_saved"), "EUR rel diff": cmp("eur_storedparams_mine", "eur_saved")})
    print(t2.to_string(index=False))
    print("\n[3] full re-fit (mine vs saved parameters, EUR from my parameters vs saved EUR)")
    t3 = pd.DataFrame({"idpozo": out["idpozo"], "qi mine": out["qi_mine"], "qi saved": out["qi_saved"],
                       "di mine": out["di_mine"], "di saved": out["di_saved"], "b mine": out["b_mine"], "b saved": out["b_saved"],
                       "EUR rel diff": cmp("eur_refit_mine", "eur_saved")})
    print(t3.to_string(index=False))
    h = out[out["trunc_n_mine"].notna()]
    if len(h):
        print("\n[4] hindcast: truncated history, actual and model volumes over the 12 holdout months")
        t4 = pd.DataFrame({"idpozo": h["idpozo"], "n trunc": h["trunc_n_mine"].astype(int).astype(str) + " / " + h["trunc_n_saved"].astype(int).astype(str),
                           "actual": h["actual_mine"] - h["actual_saved"],
                           "E mine": h["hold_E_mine"], "E saved": h["hold_E_saved"], "E w/ saved params": h["hold_E_storedparams"],
                           "V mine": h["hold_V_mine"], "V saved": h["hold_V_saved"], "V w/ saved params": h["hold_V_storedparams"]})
        print(t4.to_string(index=False))
    print(f"\nfull results: {out_path}")


if __name__ == "__main__":
    main()
