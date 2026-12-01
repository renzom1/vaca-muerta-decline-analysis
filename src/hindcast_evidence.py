"""Stage 6, gate 2 evidence: holdout DATA QUALITY and TRUNCATED-FIT BEHAVIOUR only.
No forecast is compared with an actual here: no hindcast error, by any group.

Reports, for the hindcast set (811), the 18-month sensitivity set (949) and the GOR
356 / 900 sets:
* holdout months: rows present, tef below the calendar, tef = 0, months with no oil,
  well uptime (sum tef / calendar days), wells shut in, wells with no holdout oil;
* the E-vs-V criterion of the plan (share of wells with uptime below 0.9);
* the distribution of actual holdout oil (the low-actual problem of relative errors);
* the truncated fits (history up to T - 12): convergence, 5.14 acceptance, reasons,
  b mode, fit-start changes vs full history;
* cell sizes per history bin, group, start year and b mode;
* pads (wellheads within 100 m) for the bootstrap choice;
* whether the naive benchmark has its 3 fit-usable months;
* survivorship: wells that stopped producing before the holdout and stayed shut in.

Run from the repository root, after src/load.py, src/fit.py and src/type_curves.py:

    .venv\\Scripts\\python src\\hindcast_evidence.py

Writes the working tables well_history_t12, well_universe_gor356/_gor900 (stage 6 only)
and reports/hindcast/gate2_*.csv. Criteria: docs/plans/stage-6-plan.md (written before).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fit  # noqa: E402
import fit_rules  # noqa: E402
import hindcast as hc  # noqa: E402
import type_curves as tc  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "hindcast"

# Evidence settings stated in the plan before computing (proposals for gate 2).
UPTIME_THRESHOLD = 0.9
UPTIME_SHARE_CRITERION = 0.10
PAD_RADIUS_M = 100.0
BENCHMARK_MONTHS = 3
LOW_ACTUAL_M3 = (100.0, 500.0, 1000.0, 2000.0)
HISTORY_BINS = ([17, 23, 47, 95, 10_000], ["18-23", "24-47", "48-95", "96+"])
TRUNC_HISTORY = "well_history_t12"


def q(s, p):
    s = pd.Series(s).dropna()
    return float(np.quantile(s, p, method="linear")) if len(s) else np.nan


def truncated_inputs(con, cut, universes=("well_universe",)) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Truncated usable history and fit inputs (5.9, 5.20): the same rules on data up to `cut` (T - 12).

    Writes the table well_history_t12 = well_history_asof(long_shutin_months, cut) (sql/13) and returns
    (fit points, per-well context) read by fit.read_points / fit.read_wells from it, for the fit-universe
    wells of each universe table (the fit universe differs by GOR variant), de-duplicated and sorted.
    Used by load() and by the leakage test (tests/test_hindcast_pipeline.py).
    """
    con.execute(f"CREATE OR REPLACE TABLE {TRUNC_HISTORY} AS SELECT * FROM "
                f"well_history_asof(param_num('5.3', 'long_shutin_months'), DATE '{cut}')")
    pts, wells = [], []
    for uni in universes:
        pts.append(fit.read_points(con, TRUNC_HISTORY, uni))
        wells.append(fit.read_wells(con, TRUNC_HISTORY, uni))
    pts = pd.concat(pts).drop_duplicates(["idpozo", "period_month"]).sort_values(["idpozo", "period_month"])
    wells = pd.concat(wells).drop_duplicates("idpozo").sort_values("idpozo")
    return pts, wells


def load(con):
    p = lambda d, n: con.execute("SELECT param_num(?, ?)", [d, n]).fetchone()[0]  # noqa: E731
    t_month = pd.Timestamp(con.execute("SELECT CAST(param_text('5.5', 'last_complete_month') AS DATE)").fetchone()[0])
    holdout = int(p("1", "hindcast_holdout_months"))
    cut = (t_month - pd.DateOffset(months=holdout)).date()
    first = (t_month - pd.DateOffset(months=holdout - 1)).date()
    min_sens = int(p("5.9", "hindcast_sensitivity_min_usable_months_before_holdout"))
    for tag, name in (("gor356", "gor_sensitivity_low_m3_per_m3"), ("gor900", "gor_sensitivity_high_m3_per_m3")):
        con.execute(f"CREATE OR REPLACE TABLE well_universe_{tag} AS SELECT * FROM "
                    f"well_universe_for(param_num('5.2', '{name}'))")
    sets = {}
    sets["base"] = set(con.execute("SELECT idpozo FROM well_universe WHERE in_hindcast").df().idpozo)
    sets[f"min{min_sens}"] = set(con.execute(f"""
        SELECT idpozo FROM well_universe
        WHERE in_fit_universe AND NOT refrac_cut AND NOT has_long_shutin
          AND n_fit_usable_months_before_holdout >= {min_sens}""").df().idpozo)
    for tag in ("gor356", "gor900"):
        sets[tag] = set(con.execute(f"SELECT idpozo FROM well_universe_{tag} WHERE in_hindcast").df().idpozo)
    allw = sorted(set().union(*sets.values()))
    ids_sql = ",".join(str(int(w)) for w in allw)
    # Truncated usable history (table well_history_t12) and fit inputs: same rules, data up to T - 12 only.
    pts, wells = truncated_inputs(con, cut, ("well_universe", "well_universe_gor900"))
    hold = con.execute(f"""
        SELECT idpozo, period_month, coalesce(prod_pet, 0) AS prod_pet, effective_days, days_in_month,
               is_producing, oil_rate_m3_per_day
        FROM well_month_fit
        WHERE idpozo IN ({ids_sql}) AND period_month BETWEEN DATE '{first}' AND DATE '{t_month.date()}'
        ORDER BY idpozo, period_month""").df()
    info = con.execute(f"""
        SELECT u.idpozo, u.areapermisoconcesion_norm, year(u.first_producing_month) AS first_producing_year,
               s.coordenadax, s.coordenaday, s.last_producing_month,
               h.fit_start_month AS fit_start_full, t.fit_start_month AS fit_start_t12
        FROM well_universe AS u JOIN well_summary AS s USING (idpozo)
        JOIN well_history AS h USING (idpozo) JOIN {TRUNC_HISTORY} AS t USING (idpozo)
        WHERE u.idpozo IN ({ids_sql}) ORDER BY u.idpozo""").df()
    pts = pts.loc[pts.idpozo.isin(allw)].reset_index(drop=True)
    wells = wells.loc[wells.idpozo.isin(allw)].reset_index(drop=True)
    fit.check(bool((pd.to_datetime(pts.period_month) <= pd.Timestamp(cut)).all()),
              f"every truncated fit point is on or before T - 12 ({cut})", "a truncated fit point is in the holdout")
    fit.check(set(wells.idpozo) == set(allw), f"truncated inputs for all {len(allw):,} wells of every set",
              "truncated inputs missing for some wells")
    # Leakage control: the truncated fit points must equal the full-history fit points restricted
    # to months up to T - 12 (same months, same rates, same time axis), for every well.
    full = []
    for uni in ("well_universe", "well_universe_gor900"):
        full.append(fit.read_points(con, "well_history", uni))
    full = pd.concat(full).drop_duplicates(["idpozo", "period_month"])
    full = full.loc[full.idpozo.isin(allw) & (pd.to_datetime(full.period_month) <= pd.Timestamp(cut))]
    key = ["idpozo", "period_month"]
    a = pts[key + ["t_months", "oil_rate_m3_per_day"]].sort_values(key).reset_index(drop=True)
    b = full[key + ["t_months", "oil_rate_m3_per_day"]].sort_values(key).reset_index(drop=True)
    same = len(a) == len(b) and a[key].equals(b[key]) and np.allclose(a.t_months, b.t_months) \
        and np.allclose(a.oil_rate_m3_per_day, b.oil_rate_m3_per_day)
    fit.check(bool(same), f"truncated fit points ({len(a):,}) = full-history fit points up to T - 12: no holdout leak",
              f"truncated points {len(a):,} differ from the full-history points up to T - 12 ({len(b):,})")
    rules = fit_rules.load_rules(con)
    wf = fit.read_well_fit(con)
    min_group = int(con.execute("SELECT param_num('5.16', 'type_curve_min_accepted_wells_per_group')").fetchone()[0])
    snap = con.execute("SELECT snapshot_date, source_last_modified FROM snapshot_log "
                       "WHERE source = 'production'").fetchone()
    long_shutin = p("5.3", "long_shutin_months")
    return sets, hold, info, pts, wells, rules, wf, min_group, (cut, first, t_month.date()), snap, long_shutin


def holdout_quality(sets, hold, n_months):
    hold = hold.copy()
    hold["eff"] = hold.effective_days.fillna(0)
    per = hold.groupby("idpozo").agg(
        rows=("period_month", "size"), oil_m3=("prod_pet", "sum"), eff_days=("eff", "sum"),
        cal_days_rows=("days_in_month", "sum"),
        months_tef_below_days=("eff", lambda s: int((s < hold.loc[s.index, "days_in_month"]).sum())),
        months_tef_zero=("eff", lambda s: int((s <= 0).sum())),
        months_no_oil=("prod_pet", lambda s: int((s <= 0).sum())))
    return per


def main() -> int:
    import duckdb
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))  # writes stage 6 working tables only
    try:
        sets, hold, info, pts, wells, rules, wf, min_group, (cut, first, t_end), snap, long_shutin = load(con)
    finally:
        con.close()
    n_hold = 12
    cal_days_total = float(sum(pd.Period(m, "M").days_in_month
                               for m in pd.period_range(pd.Timestamp(first), pd.Timestamp(t_end), freq="M")))
    print(f"Holdout {first} .. {t_end}; truncated history up to {cut}; sets: "
          + ", ".join(f"{k} {len(v):,}" for k, v in sets.items()))

    # ---- per-well holdout data quality
    per = holdout_quality(sets, hold, n_hold).reindex(sorted(set().union(*sets.values())))
    per["rows"] = per.rows.fillna(0).astype(int)
    per = per.fillna({"oil_m3": 0.0, "eff_days": 0.0, "months_tef_below_days": 0, "months_tef_zero": 0,
                      "months_no_oil": 0})
    per["missing_rows"] = n_hold - per.rows
    # Missing rows count as zero effective days and zero oil (plan section 3).
    per["months_tef_zero"] += per.missing_rows
    per["months_no_oil"] += per.missing_rows
    per["months_tef_below_days"] += per.missing_rows
    per["uptime"] = per.eff_days / cal_days_total
    per["shut_in_holdout"] = (per.months_tef_zero > 0) | (per.months_no_oil > 0)
    per["no_holdout_oil"] = per.oil_m3 <= 0
    per = per.reset_index().rename(columns={"index": "idpozo"}).merge(info, on="idpozo", how="left",
                                                                       validate="one_to_one")
    per["stopped_before_holdout"] = pd.to_datetime(per.last_producing_month) < pd.Timestamp(first)

    rows, vol_rows = [], []
    for name, ids in sets.items():
        g = per.loc[per.idpozo.isin(ids)]
        months = len(g) * n_hold
        rows.append({
            "set": name, "wells": len(g), "holdout_months": months,
            "wells_missing_rows": int((g.missing_rows > 0).sum()), "missing_months": int(g.missing_rows.sum()),
            "share_months_tef_below_days": g.months_tef_below_days.sum() / months,
            "share_months_tef_zero": g.months_tef_zero.sum() / months,
            "share_months_no_oil": g.months_no_oil.sum() / months,
            "uptime_q10": q(g.uptime, 0.10), "uptime_q25": q(g.uptime, 0.25), "uptime_median": q(g.uptime, 0.5),
            "uptime_q75": q(g.uptime, 0.75),
            "wells_uptime_below_threshold": int((g.uptime < UPTIME_THRESHOLD).sum()),
            "share_wells_uptime_below_threshold": float((g.uptime < UPTIME_THRESHOLD).mean()),
            "uptime_threshold": UPTIME_THRESHOLD, "criterion_share": UPTIME_SHARE_CRITERION,
            "criterion_outcome_primary": "E" if (g.uptime < UPTIME_THRESHOLD).mean() > UPTIME_SHARE_CRITERION else "V",
            "wells_shut_in_holdout": int(g.shut_in_holdout.sum()),
            "wells_no_holdout_oil": int(g.no_holdout_oil.sum()),
            "wells_stopped_before_holdout_no_restart": int((g.stopped_before_holdout).sum()),
        })
        a = g.oil_m3
        r = {"set": name, "wells": len(g), **{f"oil_q{int(x * 100):02d}": q(a, x)
                                               for x in (0.0, 0.01, 0.05, 0.10, 0.25, 0.5)}}
        for thr in LOW_ACTUAL_M3:
            r[f"wells_below_{int(thr)}_m3"] = int((a < thr).sum())
        r["wells_zero"] = int((a <= 0).sum())
        vol_rows.append(r)
    quality = pd.DataFrame(rows)
    vols = pd.DataFrame(vol_rows)

    # ---- truncated fits (behaviour only)
    print(f"Truncated fits: {len(wells):,} wells ...")
    fits = fit.assemble(fit.fit_all(pts, wells, rules), wells, rules, cut, long_shutin)
    fits = fits.merge(info[["idpozo", "fit_start_full", "fit_start_t12"]], on="idpozo", how="left",
                      validate="one_to_one")
    fits["fit_start_changed"] = pd.to_datetime(fits.fit_start_full) != pd.to_datetime(fits.fit_start_t12)
    full_acc = wf.set_index("idpozo").accepted
    fits["full_history_accepted"] = fits.idpozo.map(full_acc)
    # Benchmark inputs: last 3 fit-usable months of the truncated history.
    n_last = pts.groupby("idpozo").size()
    fits["benchmark_months_available"] = fits.idpozo.map(n_last).fillna(0).clip(upper=BENCHMARK_MONTHS).astype(int)
    fits["history_bin_t12"] = pd.cut(fits.n_fit_usable_months, HISTORY_BINS[0], labels=HISTORY_BINS[1]).astype(str)
    mapping, groups = tc.group_map(wf, min_group)
    fits["group"] = fits.areapermisoconcesion_norm.map(mapping).fillna(tc.OTHER)

    f_rows, c_rows, x_rows = [], [], []
    for name, ids in sets.items():
        g = fits.loc[fits.idpozo.isin(ids)]
        rej = g.loc[g.converged & ~g.accepted, "rejection_reason"].value_counts()
        f_rows.append({"set": name, "wells": len(g), "converged": int(g.converged.sum()),
                       "accepted_truncated": int(g.accepted.sum()),
                       "rejected_truncated": int((g.converged & ~g.accepted).sum()),
                       "reasons": "; ".join(f"{r}: {k}" for r, k in sorted(rej.items(), key=lambda x: (-x[1], x[0]))),
                       "b_fixed": int(g.b_mode.eq("fixed").sum()), "b_free": int(g.b_mode.eq("free").sum()),
                       "flag_b0_truncated": int(g.flag_b0_no_terminal_decline.sum()),
                       "accepted_truncated_without_b0": int((g.accepted & ~g.flag_b0_no_terminal_decline).sum()),
                       "fit_start_changed_vs_full": int(g.fit_start_changed.sum()),
                       "benchmark_with_3_months": int((g.benchmark_months_available >= BENCHMARK_MONTHS).sum())})
        ct = pd.crosstab(g.full_history_accepted, g.accepted)
        for fa in (True, False):
            for ta in (True, False):
                x_rows.append({"set": name, "full_history_accepted": fa, "truncated_accepted": ta,
                               "wells": int(ct.loc[fa, ta]) if fa in ct.index and ta in ct.columns else 0})
        for pop, m in (("all truncated fits", g.converged), ("accepted on truncated fit", g.accepted)):
            gg = g.loc[m]
            bands = pd.cut(gg.first_producing_year, [2012, 2016, 2020, 2100], labels=["2013-2016", "2017-2020", "2021+"])
            for dim, s in (("history bin (truncated usable months)", gg.history_bin_t12),
                           ("group (5.16)", gg.group), ("first producing year", gg.first_producing_year.astype(str)),
                           ("start band", bands.astype(str)), ("b mode", gg.b_mode)):
                for k, v in s.value_counts().sort_index().items():
                    c_rows.append({"set": name, "population": pop, "dimension": dim, "cell": k, "wells": int(v)})
    funnel = pd.DataFrame(f_rows)
    cross = pd.DataFrame(x_rows)
    cells = pd.DataFrame(c_rows)

    # ---- pads
    p_rows, pad_ids = [], {}
    for name, ids in sets.items():
        g = per.loc[per.idpozo.isin(ids)].sort_values("idpozo")
        pads = hc.pad_clusters(g.idpozo.to_numpy(), g.coordenadax.to_numpy(), g.coordenaday.to_numpy(), PAD_RADIUS_M)
        size = pd.Series(pads).value_counts()
        pad_ids[name] = dict(zip(g.idpozo, pads))
        p_rows.append({"set": name, "wells": len(g), "pads": len(size), "pads_single_well": int((size == 1).sum()),
                       "wells_in_multiwell_pads": int(size[size > 1].sum()),
                       "share_wells_in_multiwell_pads": float(size[size > 1].sum() / len(g)),
                       "wells_per_pad_median": q(size, 0.5), "wells_per_pad_q90": q(size, 0.9),
                       "wells_per_pad_max": int(size.max()), "radius_m": PAD_RADIUS_M})
    pads_tab = pd.DataFrame(p_rows)

    # ---- per-well evidence (no forecast, no error)
    wells_out = per.merge(fits[["idpozo", "converged", "accepted", "rejection_reason", "b_mode", "n_fit_usable_months",
                                "history_bin_t12", "group", "fit_start_changed", "full_history_accepted",
                                "benchmark_months_available"]], on="idpozo", how="left", validate="one_to_one")
    for name in sets:
        wells_out[f"in_{name}"] = wells_out.idpozo.isin(sets[name])
    wells_out["pad_id_base"] = wells_out.idpozo.map(pad_ids["base"])
    wells_out = wells_out.drop(columns=["coordenadax", "coordenaday"]).sort_values("idpozo")

    out = {"gate2_holdout_quality": quality, "gate2_holdout_actual_oil": vols, "gate2_truncated_funnel": funnel,
           "gate2_truncated_vs_full_acceptance": cross, "gate2_cell_sizes": cells, "gate2_pads": pads_tab,
           "gate2_wells": wells_out}
    for name, frame in out.items():
        frame.to_csv(OUT_DIR / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n",
                     float_format="%.6g", date_format="%Y-%m-%d")
    print(f"Wrote {len(out)} CSVs to {OUT_DIR}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except fit.CheckFailed as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        sys.exit(1)
