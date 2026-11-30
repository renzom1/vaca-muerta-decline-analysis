"""Stage 5: EUR per well, well rate curves, percentiles, bootstrap and type curves.

Pure functions, no I/O. Definitions: docs/plans/stage-5-plan.md (section 1, EUR;
section 4, rate curves and type curves; section 5, percentiles).

Time axis: EFFECTIVE months since the first producing month (t_eff_months, 5.3),
one effective month = days_per_month effective days. The fitted model (arps.py)
runs on effective YEARS since the fit start (t_eff_fit_start_months, the middle
of the peak month).

Percentiles follow the petroleum convention: P10 = high case = 0.90 quantile,
P90 = low case = 0.10 quantile. Every quantile uses numpy's "linear" method
(Hyndman-Fan type 7, numpy's default), stated explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

import arps

QUANTILE_METHOD = "linear"
PERCENTILE_LABELS = ("P10", "P50", "P90")
PERCENTILE_QUANTILES = (0.90, 0.50, 0.10)  # P10 high, P90 low


# --------------------------------------------------------------------------- EUR per well


def _time_to_limit_years(q_limit, qi, di, b, d_min) -> float:
    """Model years to the economic limit; no limit (inf) when q_limit <= 0."""
    return np.inf if q_limit <= 0 else arps.time_to_rate_years(q_limit, qi, di, b, d_min)


@dataclass(frozen=True)
class WellEUR:
    observed_m3: float
    forecast_m3: float
    eur_m3: float
    observed_share: float
    model_rate_at_end_m3_per_day: float
    t_forecast_end_months: float  # effective months since first production where the forecast stops


def eur_well(qi_m3_per_day: float, di_per_year: float, b: float, d_min_per_year: float,
             t_eff_fit_start_months: float, t_eff_end_usable_months: float, observed_m3: float,
             horizon_years: float, econ_limit_m3_per_day: float) -> WellEUR:
    """EUR = observed volume over usable history + model forecast to min(horizon, economic limit).

    The horizon counts from the first producing month (5.13); the model's t = 0 is the fit start.
    """
    t_from = (t_eff_end_usable_months - t_eff_fit_start_months) / 12.0
    t_horizon = (horizon_years * 12.0 - t_eff_fit_start_months) / 12.0
    t_econ = _time_to_limit_years(econ_limit_m3_per_day, qi_m3_per_day, di_per_year, b, d_min_per_year)
    t_to = min(t_horizon, t_econ)
    forecast = arps.forecast_volume_m3(t_from, t_to, qi_m3_per_day, di_per_year, b, d_min_per_year)
    eur = observed_m3 + forecast
    q_end = float(arps.rate_m3_per_day(t_from, qi_m3_per_day, di_per_year, b, d_min_per_year))
    t_stop = max(t_to, t_from) * 12.0 + t_eff_fit_start_months
    return WellEUR(observed_m3, forecast, eur, observed_m3 / eur if eur > 0 else np.nan, q_end, t_stop)


# --------------------------------------------------------------------------- rate curves


def _spread_cumulative(edges: np.ndarray, starts: np.ndarray, ends: np.ndarray, volumes: np.ndarray) -> np.ndarray:
    """Volume per bin when each volume is spread uniformly over [start, end] (effective months).

    A volume with no effective time (end == start) is placed in the bin containing start.
    """
    out = np.zeros(len(edges) - 1)
    for a, b, v in zip(starts, ends, volumes):
        if b - a <= 0:
            k = np.searchsorted(edges, a, side="right") - 1
            if 0 <= k < len(out):
                out[k] += v
            continue
        overlap = np.clip(np.minimum(b, edges[1:]) - np.maximum(a, edges[:-1]), 0.0, None)
        out += v * overlap / (b - a)
    return out


def observed_bin_volumes(edges: np.ndarray, t_start_months: np.ndarray, t_end_months: np.ndarray,
                         oil_m3: np.ndarray) -> np.ndarray:
    """Observed oil per effective-time bin (m3); months given as their effective-time spans."""
    return _spread_cumulative(edges, np.asarray(t_start_months, float), np.asarray(t_end_months, float),
                              np.asarray(oil_m3, float))


def model_bin_volumes(edges: np.ndarray, qi_m3_per_day: float, di_per_year: float, b: float,
                      d_min_per_year: float, t_eff_fit_start_months: float, horizon_years: float,
                      econ_limit_m3_per_day: float) -> np.ndarray:
    """Model oil per effective-time bin (m3), from the fit start to min(horizon, economic limit).

    Zero before the fit start (the model is never extrapolated before its t = 0).
    """
    t_econ = _time_to_limit_years(econ_limit_m3_per_day, qi_m3_per_day, di_per_year, b, d_min_per_year)
    t_cut = min((horizon_years * 12.0 - t_eff_fit_start_months) / 12.0, t_econ)
    t_model = np.clip((edges - t_eff_fit_start_months) / 12.0, 0.0, max(t_cut, 0.0))
    cum = arps.cumulative_m3(t_model, qi_m3_per_day, di_per_year, b, d_min_per_year)
    return np.diff(cum)


def well_curve_volumes(edges: np.ndarray, pre_start: np.ndarray, pre_end: np.ndarray, pre_oil: np.ndarray,
                       qi_m3_per_day: float, di_per_year: float, b: float, d_min_per_year: float,
                       t_eff_fit_start_months: float, horizon_years: float,
                       econ_limit_m3_per_day: float) -> np.ndarray:
    """r_i(t) as volume per bin (plan section 4): observed before the fit start, model after.

    pre_* describe the observed segment up to t_eff_fit_start (months before the peak month,
    plus the first half of the peak month), as effective-time spans and volumes.
    """
    return (observed_bin_volumes(edges, pre_start, pre_end, pre_oil)
            + model_bin_volumes(edges, qi_m3_per_day, di_per_year, b, d_min_per_year,
                                t_eff_fit_start_months, horizon_years, econ_limit_m3_per_day))


def unit_shape(volumes: np.ndarray) -> np.ndarray:
    """s_i: bin volumes divided by their total, so the shape sums to 1."""
    total = volumes.sum()
    return volumes / total if total > 0 else np.full_like(volumes, np.nan)


@dataclass
class WellCurves:
    """Per-well curves on the effective-month grid, rows in the order of the wells frame."""
    shapes: np.ndarray            # unit shapes s_i (sum 1)
    rate_per_1000m: np.ndarray    # r_i(t) in m3 per effective day per 1,000 m (observed pre-peak, model after)
    obs_rate_per_1000m: np.ndarray  # observed rate per bin per 1,000 m; NaN beyond the usable history (B1)


def per_well(wells: pd.DataFrame, months: pd.DataFrame, horizon_years: float, econ_limit_m3_per_day: float,
             days_per_month: float, curves: bool = True) -> tuple[pd.DataFrame, WellCurves | None]:
    """EUR per well (section 1) and, optionally, its rate curves (section 4).

    wells: one row per well with qi_m3_per_day, di_per_year, b, d_min_per_year,
      t_eff_fit_start_months, t_eff_end_usable_months, cum_oil_usable_m3, longitud_rama_horizontal_m.
    months: usable-history months from the first producing month, with prod_pet, effective_days,
      t_eff_months, fit_start_month, is_fit_usable, oil_rate_m3_per_day (sorted by idpozo, period_month).
    Returns the wells frame with EUR columns added (same row order) and the curves.
    """
    n_bins = int(round(horizon_years * 12))
    edges = np.arange(n_bins + 1, dtype=float)
    m = months.copy()
    half = m.effective_days.fillna(0) / 2.0 / days_per_month
    m["t_a"] = m.t_eff_months - half
    m["t_b"] = m.t_eff_months + half
    groups = {w: g for w, g in m.groupby("idpozo", sort=True)}
    rows, shapes, r_vol, obs = [], [], [], []
    for w in wells.itertuples(index=False):
        g = groups[w.idpozo]
        e = eur_well(w.qi_m3_per_day, w.di_per_year, w.b, w.d_min_per_year, w.t_eff_fit_start_months,
                     w.t_eff_end_usable_months, w.cum_oil_usable_m3, horizon_years, econ_limit_m3_per_day)
        last = g.loc[g.is_fit_usable].tail(3).oil_rate_m3_per_day.median()
        row = {"observed_m3": e.observed_m3, "forecast_m3": e.forecast_m3, "eur_m3": e.eur_m3,
               "observed_share": e.observed_share, "observed_from_months_m3": float(g.prod_pet.sum()),
               "rate_gap_at_end_ln": float(np.log(e.model_rate_at_end_m3_per_day / last))
               if last > 0 and e.model_rate_at_end_m3_per_day > 0 else np.nan}
        if curves:
            # Observed segment up to the fit start: months before the peak month, plus its first half.
            pre = g.loc[g.period_month < g.fit_start_month]
            peak = g.loc[g.period_month == g.fit_start_month]
            vol = well_curve_volumes(edges, np.r_[pre.t_a.to_numpy(), peak.t_a.to_numpy()],
                                     np.r_[pre.t_b.to_numpy(), peak.t_eff_months.to_numpy()],
                                     np.r_[pre.prod_pet.to_numpy(), peak.prod_pet.to_numpy() / 2.0],
                                     w.qi_m3_per_day, w.di_per_year, w.b, w.d_min_per_year,
                                     w.t_eff_fit_start_months, horizon_years, econ_limit_m3_per_day)
            s = unit_shape(vol)
            ob = observed_bin_volumes(edges, g.t_a.to_numpy(), g.t_b.to_numpy(), g.prod_pet.to_numpy())
            obs.append(np.where(edges[1:] <= w.t_eff_end_usable_months, ob, np.nan))
            row.update({"curve_volume_m3": float(vol.sum()), "f12": float(s[:12].sum()),
                        "negative_bins": int((vol < 0).sum())})
            shapes.append(s)
            r_vol.append(vol)
        rows.append(row)
    out = pd.concat([wells.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    lat_km = out.longitud_rama_horizontal_m.to_numpy() / 1000.0
    out["eur_per_1000m_m3"] = out.eur_m3 / lat_km
    if not curves:
        return out, None
    out["curve_volume_per_1000m_m3"] = out.curve_volume_m3 / lat_km
    wc = WellCurves(np.array(shapes), np.array(r_vol) / days_per_month / lat_km[:, None],
                    np.array(obs) / days_per_month / lat_km[:, None])
    return out, wc


# --------------------------------------------------------------------------- percentiles


def percentiles(x: np.ndarray, axis: int | None = None) -> np.ndarray:
    """(P10, P50, P90) = quantiles (0.90, 0.50, 0.10), numpy 'linear' method."""
    return np.quantile(x, PERCENTILE_QUANTILES, axis=axis, method=QUANTILE_METHOD)


def bootstrap_percentiles(x: np.ndarray, n_boot: int, rng: np.random.Generator,
                          n_draw: int | None = None) -> np.ndarray:
    """Bootstrap replicates of (P10, P50, P90): array (n_boot, 3).

    Resamples n_draw values (default len(x)) with replacement in each replicate.
    """
    x = np.asarray(x, float)
    n = len(x) if n_draw is None else n_draw
    idx = rng.integers(0, len(x), size=(n_boot, n))
    return np.quantile(x[idx], PERCENTILE_QUANTILES, axis=1, method=QUANTILE_METHOD).T


def interval(replicates: np.ndarray, level: float = 0.95) -> tuple[np.ndarray, np.ndarray]:
    """Percentile interval of bootstrap replicates along axis 0."""
    a = (1.0 - level) / 2.0
    lo, hi = np.quantile(replicates, [a, 1.0 - a], axis=0, method=QUANTILE_METHOD)
    return lo, hi


# --------------------------------------------------------------------------- type curves


def type_curve_a(shapes: np.ndarray, eur_values: np.ndarray) -> np.ndarray:
    """Type curve A: median unit shape (rescaled to sum 1) times each EUR percentile.

    shapes: (wells, bins) unit shapes; eur_values: per-well EUR (same normalization as the
    output). Returns (3, bins) volumes per bin for P10, P50, P90; each row sums to its EUR
    percentile exactly.
    """
    median = np.quantile(shapes, 0.5, axis=0, method=QUANTILE_METHOD)
    median = median / median.sum()
    return np.outer(percentiles(eur_values), median)


def type_curve_a_local(shapes: np.ndarray, eur_values: np.ndarray, half_window: float = 0.10) -> np.ndarray:
    """Fallback A-local: each percentile's shape from the wells within +/- half_window quantile
    points of it (by EUR), scaled to that EUR percentile. Rows sum to their EUR percentile."""
    ranks = (np.argsort(np.argsort(eur_values, kind="stable"), kind="stable") + 0.5) / len(eur_values)
    out = []
    for q, p in zip(PERCENTILE_QUANTILES, percentiles(eur_values)):
        sel = np.abs(ranks - q) <= half_window
        m = np.quantile(shapes[sel], 0.5, axis=0, method=QUANTILE_METHOD)
        out.append(p * m / m.sum())
    return np.array(out)


def type_curve_b(rates: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Type curve B: (P10, P50, P90) across wells at each bin, ignoring NaN (no data).

    Returns ((3, bins) curves, wells contributing per bin). Bins with no well are NaN.
    """
    n = np.sum(~np.isnan(rates), axis=0)
    curves = np.full((3, rates.shape[1]), np.nan)
    ok = n > 0
    curves[:, ok] = np.nanquantile(rates[:, ok], PERCENTILE_QUANTILES, axis=0, method=QUANTILE_METHOD)
    return curves, n
