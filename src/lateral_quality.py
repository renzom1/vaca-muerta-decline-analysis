"""Data-quality check of lateral length against production (report only; nothing is
filtered or changed). Prompted by idpozo 164941, whose short lateral makes its EUR per
1,000 m the highest of the fit universe.

For the fit universe it reports:
* the distribution of oil in the first 12 producing months per 1,000 m and of qi per 1,000 m;
* the 15 highest wells on each, with lateral, area, fracture jobs and stage spacing, other
  idpozo of the same sigla, and pad neighbours (wellheads within PAD_RADIUS_M) with their
  laterals and first-year oil per 1,000 m;
* descriptive indicators of a possibly wrong lateral or of production from several wellbores
  reported under one idpozo, counted over the whole fit universe.

Run from the repository root, after src/fit.py:

    .venv\\Scripts\\python src\\lateral_quality.py

Reads the database read-only; writes reports/eur/quality_*.csv. It led to decision 5.19:
the rule itself (flag_lateral_unverified) is computed in SQL (sql/17_lateral_flag.sql, whose
pad median counts only neighbours with a valid lateral) and only shown here. The pad columns of
this report are descriptive and count every neighbour with an Adjunto IV record.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fit  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
OUT_DIR = REPO_ROOT / "reports" / "eur"
N_TOP = 15
PAD_RADIUS_M = 100.0  # descriptive: wellheads of one pad sit within tens of metres
QUANTILES = (0.0, 0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99, 1.0)
EARTH_M_PER_DEG = 111_320.0


def load(con):
    wf = fit.read_well_fit(con)
    wells = con.execute("""
        WITH first12 AS (
            SELECT f.idpozo, sum(f.prod_pet) AS oil_first12_producing_m3
            FROM well_month_fit AS f JOIN well_universe AS u USING (idpozo)
            WHERE u.in_fit_universe AND f.in_usable_history AND f.is_producing AND f.producing_month_number <= 12
            GROUP BY f.idpozo),
        jobs AS (
            SELECT idpozo, count(*) AS n_fracture_jobs,
                   min(longitud_rama_horizontal_m) AS job_lateral_min_m,
                   max(longitud_rama_horizontal_m) AS job_lateral_max_m,
                   count(DISTINCT sigla) AS n_job_siglas
            FROM fracture_job GROUP BY idpozo),
        prod_sigla AS (
            SELECT idpozo, count(DISTINCT sigla) AS n_production_siglas FROM production GROUP BY idpozo)
        SELECT u.idpozo, s.sigla, s.sigla_suffix, u.areapermisoconcesion_norm, s.coordenadax, s.coordenaday,
               s.longitud_rama_horizontal_m, s.cantidad_fracturas,
               coalesce(fp.arena_bombeada_nacional_tn, 0) + coalesce(fp.arena_bombeada_importada_tn, 0) AS proppant_t,
               j.n_fracture_jobs, j.job_lateral_min_m, j.job_lateral_max_m, j.n_job_siglas,
               ps.n_production_siglas, f.oil_first12_producing_m3, u.first_producing_month,
               lf.flag_lateral_unverified
        FROM well_universe AS u
        JOIN well_lateral_flag AS lf USING (idpozo)
        JOIN well_summary AS s USING (idpozo)
        LEFT JOIN fracture_per_well AS fp USING (idpozo)
        LEFT JOIN jobs AS j USING (idpozo)
        LEFT JOIN prod_sigla AS ps USING (idpozo)
        LEFT JOIN first12 AS f USING (idpozo)
        WHERE u.in_fit_universe
        ORDER BY u.idpozo""").df()
    # Every Vaca Muerta production idpozo, as candidate pad neighbours / same-sigla wells.
    vm = con.execute("""
        SELECT s.idpozo, s.sigla, s.coordenadax, s.coordenaday, s.longitud_rama_horizontal_m,
               s.has_fracture_record, s.oil_m3_first12, s.first_producing_month,
               coalesce(u.in_fit_universe, FALSE) AS in_fit_universe
        FROM well_summary AS s LEFT JOIN well_universe AS u USING (idpozo)
        WHERE s.formacion_norm = param_text('1', 'formation_norm')
        ORDER BY s.idpozo""").df()
    return wf, wells, vm


def distance_m(x0, y0, x, y):
    """Equirectangular distance between (lon, lat) degrees; fine at pad scale."""
    dx = (x - x0) * EARTH_M_PER_DEG * np.cos(np.radians(y0))
    dy = (y - y0) * EARTH_M_PER_DEG
    return np.sqrt(dx ** 2 + dy ** 2)


def describe_others(rows: pd.DataFrame) -> str:
    out = []
    for r in rows.itertuples(index=False):
        lat = "no Adjunto IV" if not r.has_fracture_record else f"{r.longitud_rama_horizontal_m:,.0f} m"
        oil = (f"{r.oil_m3_first12:,.0f} m3 first 12 prod. months" if pd.notna(r.oil_m3_first12)
               else "no 12-month oil")
        out.append(f"{r.idpozo} {r.sigla} ({lat}; {oil})")
    return "; ".join(out)


def enrich(top: pd.DataFrame, vm: pd.DataFrame, spacing_q: tuple[float, float]) -> pd.DataFrame:
    rows = []
    for w in top.itertuples(index=False):
        same = vm.loc[vm.sigla.eq(w.sigla) & vm.idpozo.ne(w.idpozo)]
        d = distance_m(w.coordenadax, w.coordenaday, vm.coordenadax.to_numpy(), vm.coordenaday.to_numpy())
        pad = vm.loc[(d <= PAD_RADIUS_M) & vm.idpozo.ne(w.idpozo)].copy()
        pad_lat = pad.loc[pad.has_fracture_record.astype(bool), "longitud_rama_horizontal_m"]
        pad_med = float(pad_lat.median()) if len(pad_lat) else np.nan
        spacing = w.longitud_rama_horizontal_m / w.cantidad_fracturas if w.cantidad_fracturas else np.nan
        notes = []
        if w.job_lateral_min_m != w.job_lateral_max_m:
            notes.append("its own fracture jobs report different laterals")
        if len(same) and (same.has_fracture_record.astype(bool)).any():
            sl = same.loc[same.has_fracture_record.astype(bool), "longitud_rama_horizontal_m"]
            if (abs(sl / w.longitud_rama_horizontal_m - 1) > 0.2).any():
                notes.append("another idpozo of the same sigla reports a lateral >20% different")
        if w.n_production_siglas > 1 or w.n_job_siglas > 1:
            notes.append("more than one sigla under this idpozo")
        if np.isfinite(pad_med) and w.longitud_rama_horizontal_m < 0.6 * pad_med:
            notes.append(f"lateral below 60% of the pad median ({pad_med:,.0f} m)")
        if (~pad.has_fracture_record.astype(bool)).any():
            notes.append("a pad neighbour produces with no Adjunto IV record")
        if np.isfinite(spacing):
            if spacing < spacing_q[0]:
                notes.append(f"stage spacing {spacing:.0f} m below the universe 5th percentile")
            elif spacing > spacing_q[1]:
                notes.append(f"stage spacing {spacing:.0f} m above the universe 95th percentile")
            else:
                notes.append(f"stage spacing {spacing:.0f} m is within the universe 5-95% range "
                             "(lateral consistent with its stage count)")
        rows.append({"other_idpozo_same_sigla": describe_others(same) if len(same) else "",
                     "pad_neighbours_within_100m": len(pad), "pad_neighbours": describe_others(pad),
                     "pad_median_lateral_m": pad_med, "stage_spacing_m": spacing,
                     "observations": "; ".join(notes)})
    return pd.concat([top.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def indicators(wells: pd.DataFrame, vm: pd.DataFrame, spacing_q) -> pd.DataFrame:
    """Counts of each descriptive indicator over the whole fit universe (no filtering)."""
    pad_med, pad_nofrac = [], []
    for w in wells.itertuples(index=False):
        d = distance_m(w.coordenadax, w.coordenaday, vm.coordenadax.to_numpy(), vm.coordenaday.to_numpy())
        pad = vm.loc[(d <= PAD_RADIUS_M) & vm.idpozo.ne(w.idpozo)]
        lat = pad.loc[pad.has_fracture_record.astype(bool), "longitud_rama_horizontal_m"]
        pad_med.append(float(lat.median()) if len(lat) else np.nan)
        pad_nofrac.append(bool((~pad.has_fracture_record.astype(bool)).any()))
    w = wells.assign(pad_median_lateral_m=pad_med, pad_neighbour_without_frac=pad_nofrac)
    flags = {
        "own fracture jobs report different laterals": w.job_lateral_min_m.ne(w.job_lateral_max_m),
        "more than one sigla under the idpozo (production or Adjunto IV)":
            (w.n_production_siglas > 1) | (w.n_job_siglas > 1),
        "lateral below 60% of the pad median lateral": w.longitud_rama_horizontal_m < 0.6 * w.pad_median_lateral_m,
        "a pad neighbour (<=100 m) produces with no Adjunto IV record": w.pad_neighbour_without_frac,
        "stage spacing outside the universe 5-95% range":
            ~w.stage_spacing_m.between(spacing_q[0], spacing_q[1]) & w.stage_spacing_m.notna(),
    }
    top1 = w.oil_first12_per_1000m_m3.rank(ascending=False, method="first") <= N_TOP
    top2 = w.qi_per_1000m_m3_per_day.rank(ascending=False, method="first") <= N_TOP
    rows = [{"indicator": k, "wells_fit_universe": int(v.sum()), "share_fit_universe": float(v.mean()),
             "wells_in_top15_first12": int((v & top1).sum()), "wells_in_top15_qi": int((v & top2).sum())}
            for k, v in flags.items()]
    return pd.DataFrame(rows), w


def main() -> int:
    import duckdb
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        wf, wells, vm = load(con)
    finally:
        con.close()
    fit.check(len(wells) == len(wf) and set(wells.idpozo) == set(wf.idpozo),
              f"{len(wells):,} fit-universe wells, one row each", "wells do not match well_fit")
    wells = wells.merge(wf[["idpozo", "qi_m3_per_day", "accepted", "n_fit_usable_months", "cum_oil_usable_m3"]],
                        on="idpozo", how="left", validate="one_to_one")
    km = wells.longitud_rama_horizontal_m / 1000.0
    wells["oil_first12_per_1000m_m3"] = wells.oil_first12_producing_m3 / km
    wells["qi_per_1000m_m3_per_day"] = wells.qi_m3_per_day / km
    wells["stage_spacing_m"] = wells.longitud_rama_horizontal_m / wells.cantidad_fracturas
    wells["proppant_t_per_m"] = wells.proppant_t / wells.longitud_rama_horizontal_m
    spacing_q = tuple(np.quantile(wells.stage_spacing_m.dropna(), [0.05, 0.95], method="linear"))
    for col, zcol in (("oil_first12_per_1000m_m3", "robust_z_log_first12_per_1000m"),
                      ("qi_per_1000m_m3_per_day", "robust_z_log_qi_per_1000m")):
        lv = np.log(wells[col])
        wells[zcol] = (lv - lv.median()) / (1.4826 * (lv - lv.median()).abs().median())
    # Rank on ABSOLUTE first-year oil (not normalized): a high rank here does not depend on the lateral.
    wells["rank_absolute_oil_first12"] = wells.oil_first12_producing_m3.rank(ascending=False, method="min").astype(int)

    dist = []
    for col in ["oil_first12_per_1000m_m3", "qi_per_1000m_m3_per_day", "longitud_rama_horizontal_m",
                "stage_spacing_m", "proppant_t_per_m"]:
        v = wells[col].dropna()
        q = np.quantile(v, QUANTILES, method="linear")
        lv = np.log(v[v > 0])
        mad = 1.4826 * np.median(np.abs(lv - np.median(lv)))
        dist.append({"metric": col, "wells": len(v), **{f"q{int(p * 100):02d}": x for p, x in zip(QUANTILES, q)},
                     "max_over_median": q[-1] / q[5],
                     "wells_above_3_robust_sd_log": int(((lv - np.median(lv)) / mad > 3).sum())})
    dist = pd.DataFrame(dist)

    ind, wells = indicators(wells, vm, spacing_q)
    cols = ["idpozo", "sigla", "areapermisoconcesion_norm", "first_producing_month", "accepted",
            "flag_lateral_unverified",
            "n_fit_usable_months", "longitud_rama_horizontal_m", "cantidad_fracturas", "proppant_t_per_m",
            "n_fracture_jobs", "job_lateral_min_m", "job_lateral_max_m", "n_job_siglas", "n_production_siglas",
            "oil_first12_producing_m3", "rank_absolute_oil_first12", "oil_first12_per_1000m_m3",
            "robust_z_log_first12_per_1000m", "qi_m3_per_day", "qi_per_1000m_m3_per_day", "robust_z_log_qi_per_1000m",
            "cum_oil_usable_m3", "coordenadax", "coordenaday"]
    out = {}
    for name, col in (("quality_top15_first12_per_1000m", "oil_first12_per_1000m_m3"),
                      ("quality_top15_qi_per_1000m", "qi_per_1000m_m3_per_day")):
        top = wells.sort_values([col, "idpozo"], ascending=[False, True]).head(N_TOP)[cols]
        top.insert(0, "rank", range(1, N_TOP + 1))
        out[name] = enrich(top, vm, spacing_q).drop(columns=["coordenadax", "coordenaday"])
    out["quality_lateral_distribution"] = dist
    out["quality_lateral_indicators"] = ind.assign(
        stage_spacing_q05_m=spacing_q[0], stage_spacing_q95_m=spacing_q[1], pad_radius_m=PAD_RADIUS_M)
    for name, frame in out.items():
        frame.to_csv(OUT_DIR / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n",
                     float_format="%.6g", date_format="%Y-%m-%d")
    print(f"Wrote {len(out)} CSVs to {OUT_DIR}: {', '.join(out)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except fit.CheckFailed as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        sys.exit(1)
