"""Stage 6 (hindcast): pure functions. No I/O.

Plan: docs/plans/stage-6-plan.md. The model and rules are frozen (5.3, 5.10-5.14,
5.11b): this module only forecasts the holdout from a truncated fit, builds the naive
benchmark, measures errors and clusters wells into pads for the bootstrap.

Time: effective months since the first producing month (t_eff, 5.3); one effective
month = days_per_month effective days. The fitted model runs on effective years since
its fit start (arps.py).

Sign convention of every error: forecast minus actual, so positive = over-forecast.
Error quantiles are labelled q10 / q90 (P10 / P90 are reserved for EUR).
"""

from __future__ import annotations

import numpy as np

import arps


# --------------------------------------------------------------------------- forecasts


def model_volumes_m3(qi_m3_per_day: float, di_per_year: float, b: float, d_min_per_year: float,
                     t_start_months: float, durations_days: np.ndarray, days_per_month: float,
                     econ_limit_m3_per_day: float = 0.0) -> np.ndarray:
    """Model oil (m3) over consecutive effective-time spans that start at t_start_months.

    t_start_months: effective months since the FIT START where the first span begins
    (the end of the truncated usable history, relative to the fit start).
    durations_days: effective days of each consecutive span (actual tef for comparison E,
    calendar days for comparison V). A span of 0 days gets 0 m3.
    The forecast stops at the economic limit (5.13); 0 disables the limit.
    """
    d = np.asarray(durations_days, dtype=float)
    edges_months = t_start_months + np.r_[0.0, np.cumsum(d)] / days_per_month
    t_years = edges_months / 12.0
    if econ_limit_m3_per_day > 0:
        t_lim = arps.time_to_rate_years(econ_limit_m3_per_day, qi_m3_per_day, di_per_year, b, d_min_per_year)
        t_years = np.minimum(t_years, t_lim)
    cum = arps.cumulative_m3(np.maximum(t_years, 0.0), qi_m3_per_day, di_per_year, b, d_min_per_year)
    return np.diff(cum)


def benchmark_rate_m3_per_day(last_rates_m3_per_day: np.ndarray) -> float:
    """Naive benchmark: median effective-day rate of the last fit-usable months (no fitting)."""
    r = np.asarray(last_rates_m3_per_day, dtype=float)
    return float(np.median(r)) if len(r) else np.nan


def benchmark_volumes_m3(rate_m3_per_day: float, durations_days: np.ndarray) -> np.ndarray:
    """Flat-rate volumes over the same spans as the model (E: actual tef; V: calendar days)."""
    return rate_m3_per_day * np.asarray(durations_days, dtype=float)


# --------------------------------------------------------------------------- EUR revision (5.25)


def eur_revision(qi_m3_per_day: float, di_per_year: float, b: float, d_min_per_year: float,
                 t_fit_start_months: float, tau_t_months: float, tau_f_months: float, observed_trunc_m3: float,
                 actual_holdout_m3: float, eur_full_m3: float, forecast_full_m3: float,
                 horizon_years: float, econ_limit_m3_per_day: float) -> dict:
    """EUR revision of one well when the holdout is added (decision 5.25). Pure.

    The truncated fit (qi, di, b, d_min; t = 0 at t_fit_start_months) gives
    EUR_trunc = O_t + F_t[tau_t -> H]. EUR_full and its forecast F_f[tau_f -> H] come from the
    full-history EUR (stage 5). tau: effective months since first production; tau_f = tau_t + the
    holdout's actual effective days. Forecasts stop at the economic limit and at H = horizon.

    Returns EUR_trunc, the split of F_t at tau_f, the holdout and tail terms (m3 and as shares of
    EUR_trunc), R = ln(EUR_full / EUR_trunc), R_tail = ln(F_f / F_t[tau_f -> H]) and the
    reconciliation residual EUR_full - EUR_trunc - holdout term - tail term.
    """
    h_months = horizon_years * 12.0

    def vol(a_months, b_months):
        a = (a_months - t_fit_start_months) / 12.0
        z = (min(b_months, h_months) - t_fit_start_months) / 12.0
        return arps.forecast_volume_m3(a, z, qi_m3_per_day, di_per_year, b, d_min_per_year, econ_limit_m3_per_day)

    f_hold = vol(tau_t_months, tau_f_months)
    f_tail_t = vol(tau_f_months, h_months)
    eur_trunc = observed_trunc_m3 + f_hold + f_tail_t
    d_hold = actual_holdout_m3 - f_hold
    d_tail = forecast_full_m3 - f_tail_t
    with np.errstate(divide="ignore", invalid="ignore"):
        r = float(np.log(eur_full_m3 / eur_trunc)) if eur_full_m3 > 0 and eur_trunc > 0 else np.nan
        r_tail = (float(np.log(forecast_full_m3 / f_tail_t)) if forecast_full_m3 > 0 and f_tail_t > 0 else np.nan)
    return {"eur_trunc_m3": eur_trunc, "forecast_trunc_holdout_m3": f_hold, "forecast_trunc_tail_m3": f_tail_t,
            "holdout_term_m3": d_hold, "tail_term_m3": d_tail,
            "d_hold": d_hold / eur_trunc if eur_trunc > 0 else np.nan,
            "d_tail": d_tail / eur_trunc if eur_trunc > 0 else np.nan,
            "revision_log": r, "tail_revision_log": r_tail,
            "reconcile_residual_m3": eur_full_m3 - eur_trunc - d_hold - d_tail}


# --------------------------------------------------------------------------- errors


def signed_errors(forecast_m3, actual_m3) -> tuple[np.ndarray, np.ndarray]:
    """(relative error (F - A) / A, log ratio ln(F / A)); NaN where undefined (A <= 0 or F <= 0)."""
    f = np.asarray(forecast_m3, dtype=float)
    a = np.asarray(actual_m3, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = np.where(a > 0, (f - a) / a, np.nan)
        logr = np.where((a > 0) & (f > 0), np.log(f / a), np.nan)
    return rel, logr


def aggregate_bias(forecast_m3, actual_m3) -> float:
    """Volume-weighted bias of a group: sum(F) / sum(A) - 1.

    A well whose forecast or actual is undefined (NaN, e.g. no converged fit) is dropped from BOTH
    sums, so it cannot add its actual without its forecast (code review F2).
    """
    f = np.asarray(forecast_m3, dtype=float)
    a = np.asarray(actual_m3, dtype=float)
    ok = ~(np.isnan(f) | np.isnan(a))
    s_a = float(np.sum(a[ok]))
    return float(np.sum(f[ok])) / s_a - 1.0 if s_a > 0 else np.nan


# --------------------------------------------------------------------------- pad bootstrap


def weighted_linear_quantile(sorted_values: np.ndarray, weights: np.ndarray, q: float) -> np.ndarray:
    """numpy 'linear' quantile of the multiset where sorted_values[j] appears weights[:, j] times.

    sorted_values: (m,) ascending. weights: (B, m) non-negative integer counts. Returns (B,),
    NaN where a row has no values. Identical to np.quantile(expanded sample, q, method='linear').
    """
    w = np.asarray(weights)
    n = w.sum(axis=1)
    cum = np.cumsum(w, axis=1)
    h = (n - 1) * q
    lo = np.floor(h).astype(int)
    hi = np.ceil(h).astype(int)
    out = np.full(len(n), np.nan)
    ok = n > 0
    # Element of 0-based rank k = first position whose cumulative count exceeds k.
    i_lo = (cum[ok] > lo[ok, None]).argmax(axis=1)
    i_hi = (cum[ok] > hi[ok, None]).argmax(axis=1)
    v_lo, v_hi = sorted_values[i_lo], sorted_values[i_hi]
    out[ok] = v_lo + (h[ok] - lo[ok]) * (v_hi - v_lo)
    return out


def pad_bootstrap(log_ratio: np.ndarray, forecast_m3: np.ndarray, actual_m3: np.ndarray, pad_ids: np.ndarray,
                  n_boot: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Bootstrap replicates of (median log ratio, aggregate bias) resampling PADS with replacement.

    Every well of a drawn pad enters the replicate. Wells with an undefined log ratio (NaN) still
    count in the aggregate bias; a well whose forecast or actual is NaN is left out of both sums, as in
    aggregate_bias. Returns two arrays of shape (n_boot,).
    """
    pads, idx = np.unique(np.asarray(pad_ids), return_inverse=True)
    counts = rng.multinomial(len(pads), np.full(len(pads), 1.0 / len(pads)), size=n_boot)  # (B, P)
    w = counts[:, idx]                                                                       # (B, n)
    f = np.asarray(forecast_m3, float)
    a = np.asarray(actual_m3, float)
    undefined = np.isnan(f) | np.isnan(a)
    f = np.where(undefined, 0.0, f)
    a = np.where(undefined, 0.0, a)
    with np.errstate(divide="ignore", invalid="ignore"):
        agg = (w @ f) / (w @ a) - 1.0
    lr = np.asarray(log_ratio, float)
    ok = ~np.isnan(lr)
    order = np.argsort(lr[ok], kind="stable")
    med = weighted_linear_quantile(lr[ok][order], w[:, ok][:, order], 0.5)
    return med, agg


# --------------------------------------------------------------------------- pads


def pad_clusters(ids: np.ndarray, lon_deg: np.ndarray, lat_deg: np.ndarray, radius_m: float) -> np.ndarray:
    """Pad id per well: connected components of the 'wellheads within radius_m' graph.

    The id of a pad is the smallest well id in it, so it does not depend on input order.
    Distances: equirectangular approximation (111,320 m per degree), as in 5.19.
    """
    ids = np.asarray(ids)
    x = np.asarray(lon_deg, dtype=float)
    y = np.asarray(lat_deg, dtype=float)
    n = len(ids)
    parent = np.arange(n)

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    m_per_deg = 111_320.0
    for i in range(n):
        dx = (x - x[i]) * m_per_deg * np.cos(np.radians(y[i]))
        dy = (y - y[i]) * m_per_deg
        for j in np.nonzero(np.sqrt(dx ** 2 + dy ** 2) <= radius_m)[0]:
            ri, rj = find(i), find(int(j))
            if ri != rj:
                parent[max(ri, rj)] = min(ri, rj)
    roots = np.array([find(i) for i in range(n)])
    smallest = {}
    for r, w in zip(roots, ids):
        smallest[r] = min(smallest.get(r, w), w)
    return np.array([smallest[r] for r in roots])
