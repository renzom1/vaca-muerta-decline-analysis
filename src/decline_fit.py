"""Fit the modified hyperbolic Arps model (src/arps.py) to one well's usable months.

Reusable by stage 6: `fit_well` takes a well's fit-usable months (effective
time since the fit start and rate) and an optional cut-off, and returns
parameters and metrics. No I/O.

Fitting (stage 4 plan, 5.10):
* parameters: ln(qi), ln(di) and b (b omitted when fixed); di nominal per year;
* residuals: ln(observed rate) - ln(model rate), so errors are multiplicative
  and early high rates do not dominate;
* scipy.optimize.least_squares (trf, bounds), several starting values of b,
  lowest cost kept; start dependence is reported;
* optional Gaussian penalty pulling b toward a typical value (short-history
  option C), added as one extra residual scaled by the data's residual SD.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
from scipy.optimize import least_squares

import arps

MONTHS_PER_YEAR = 12.0


@dataclass(frozen=True)
class FitConfig:
    b_lower: float = 0.0
    b_upper: float = 2.0
    d_min_per_year: float = arps.nominal_from_effective(0.08)
    loss: str = "linear"              # "linear" or "soft_l1"
    f_scale: float = 0.3              # soft_l1 scale, in ln-rate units
    b_starts: tuple[float, ...] = (0.3, 0.8, 1.3, 1.8)
    b_fixed: float | None = None      # option B: fix b
    b_prior: tuple[float, float] | None = None  # option C: (typical b, spread)
    di_bounds_per_year: tuple[float, float] = (0.01, 50.0)
    qi_bound_factor: float = 10.0     # qi within [max rate / f, max rate * f]
    start_tol_cost: float = 1e-3      # relative cost tolerance for start dependence
    start_tol_b: float = 0.2


@dataclass
class FitResult:
    converged: bool
    qi_m3_per_day: float = np.nan
    di_per_year: float = np.nan
    b: float = np.nan
    d_min_per_year: float = np.nan
    n_points: int = 0
    window_months: float = np.nan
    sse_log: float = np.nan
    log_rmse: float = np.nan
    lag1_autocorr: float = np.nan
    last_third_mean_resid: float = np.nan
    qi_over_observed_peak: float = np.nan
    b_at_lower: bool = False
    b_at_upper: bool = False
    di_at_bound: bool = False
    se_b: float = np.nan
    se_ln_di: float = np.nan
    corr_b_ln_di: float = np.nan
    start_dependent: bool = False
    residuals: np.ndarray = field(default_factory=lambda: np.array([]), repr=False)


def _model_ln_rate(p, t_years, cfg: FitConfig):
    ln_qi, ln_di = p[0], p[1]
    b = cfg.b_fixed if cfg.b_fixed is not None else p[2]
    q = arps.rate_m3_per_day(t_years, np.exp(ln_qi), np.exp(ln_di), b, cfg.d_min_per_year)
    return np.log(np.maximum(q, 1e-300))


def _residuals(p, t_years, ln_q, cfg: FitConfig, prior_scale: float):
    r = ln_q - _model_ln_rate(p, t_years, cfg)
    if cfg.b_prior is not None and cfg.b_fixed is None:
        b0, sd = cfg.b_prior
        r = np.append(r, prior_scale * (p[2] - b0) / sd)
    return r


def _start_values(t_years, q, cfg: FitConfig):
    n = min(len(t_years), 12)
    slope = np.polyfit(t_years[:n], np.log(q[:n]), 1)[0] if n >= 2 else -1.0
    di0 = float(np.clip(-slope, 0.05, 20.0))
    qi0 = float(q[: min(3, len(q))].max())
    if cfg.b_fixed is not None:
        b_list = [None]
    else:
        b_list = sorted({float(np.clip(b, cfg.b_lower + 1e-6, cfg.b_upper - 1e-6)) for b in cfg.b_starts})
    return qi0, di0, b_list


def _bounds(q, cfg: FitConfig):
    qmax = float(q.max())
    lo = [np.log(qmax / cfg.qi_bound_factor), np.log(cfg.di_bounds_per_year[0])]
    hi = [np.log(qmax * cfg.qi_bound_factor), np.log(cfg.di_bounds_per_year[1])]
    if cfg.b_fixed is None:
        lo.append(cfg.b_lower)
        hi.append(cfg.b_upper)
    return np.array(lo), np.array(hi)


def _numeric_jacobian(p, t_years, ln_q, cfg):
    """Central-difference Jacobian of the RAW ln-rate residuals (no loss, no prior)."""
    p = np.asarray(p, dtype=float)
    base = ln_q - _model_ln_rate(p, t_years, cfg)
    jac = np.empty((len(base), len(p)))
    for k in range(len(p)):
        h = 1e-6 * max(1.0, abs(p[k]))
        up, dn = p.copy(), p.copy()
        up[k] += h
        dn[k] -= h
        jac[:, k] = ((ln_q - _model_ln_rate(up, t_years, cfg)) - (ln_q - _model_ln_rate(dn, t_years, cfg))) / (2 * h)
    return jac


def fit_well(t_months: np.ndarray, rate_m3_per_day: np.ndarray, cfg: FitConfig = FitConfig(),
             cutoff_months: float | None = None) -> FitResult:
    """Fit one well.

    t_months: effective months since the fit start (t_eff - t_eff at the peak
    month), one value per fit-usable month, ascending. rate_m3_per_day: oil
    rate per effective day for those months (> 0). cutoff_months: if given,
    only points with t <= cutoff are used (stage 6 truncation).
    """
    t_months = np.asarray(t_months, dtype=float)
    q = np.asarray(rate_m3_per_day, dtype=float)
    if cutoff_months is not None:
        keep = t_months <= cutoff_months
        t_months, q = t_months[keep], q[keep]
    n_free = 2 if cfg.b_fixed is not None else 3
    if len(q) <= n_free or np.any(q <= 0):
        return FitResult(converged=False, n_points=len(q))

    t_years = t_months / MONTHS_PER_YEAR
    ln_q = np.log(q)
    qi0, di0, b_list = _start_values(t_years, q, cfg)
    lo, hi = _bounds(q, cfg)

    # Prior scale: residual SD of a free fit, so the penalty is weighed like data.
    prior_scale = 1.0
    if cfg.b_prior is not None and cfg.b_fixed is None:
        free = fit_well(t_months, q, replace(cfg, b_prior=None))
        if free.converged and free.n_points > 3:
            prior_scale = max(np.sqrt(free.sse_log / (free.n_points - 3)), 1e-3)

    results = []
    for b0 in b_list:
        p0 = [np.log(qi0), np.log(di0)] + ([] if b0 is None else [b0])
        p0 = np.clip(p0, lo + 1e-9, hi - 1e-9)
        try:
            res = least_squares(_residuals, p0, bounds=(lo, hi), method="trf", loss=cfg.loss,
                                f_scale=cfg.f_scale, args=(t_years, ln_q, cfg, prior_scale),
                                x_scale="jac", max_nfev=2000)
        except (ValueError, FloatingPointError):
            continue
        if res.success and np.all(np.isfinite(res.x)):
            results.append(res)
    if not results:
        return FitResult(converged=False, n_points=len(q))

    best = min(results, key=lambda r: r.cost)
    p = best.x
    start_dependent = False
    if cfg.b_fixed is None:
        for r in results:
            if r.cost <= best.cost * (1 + cfg.start_tol_cost) and abs(r.x[2] - p[2]) > cfg.start_tol_b:
                start_dependent = True

    b = cfg.b_fixed if cfg.b_fixed is not None else float(p[2])
    resid = ln_q - _model_ln_rate(p, t_years, cfg)
    sse = float(np.sum(resid ** 2))
    n = len(resid)
    third = max(1, n // 3)

    # Parameter covariance from the raw residual Jacobian (Gauss-Newton).
    se_b = se_ln_di = corr = np.nan
    dof = n - len(p)
    if dof > 0:
        jac = _numeric_jacobian(p, t_years, ln_q, cfg)
        try:
            cov = np.linalg.inv(jac.T @ jac) * (sse / dof)
            se_ln_di = float(np.sqrt(max(cov[1, 1], 0)))
            if cfg.b_fixed is None:
                se_b = float(np.sqrt(max(cov[2, 2], 0)))
                denom = np.sqrt(cov[1, 1] * cov[2, 2])
                corr = float(cov[1, 2] / denom) if denom > 0 else np.nan
        except np.linalg.LinAlgError:
            pass

    tol = 1e-3
    return FitResult(
        converged=True,
        qi_m3_per_day=float(np.exp(p[0])), di_per_year=float(np.exp(p[1])), b=b,
        d_min_per_year=cfg.d_min_per_year, n_points=n,
        window_months=float(t_months[-1] - t_months[0]),
        sse_log=sse, log_rmse=float(np.sqrt(sse / n)),
        lag1_autocorr=float(np.corrcoef(resid[:-1], resid[1:])[0, 1]) if n > 2 and np.std(resid) > 0 else np.nan,
        last_third_mean_resid=float(np.mean(resid[-third:])),
        qi_over_observed_peak=float(np.exp(p[0]) / q.max()),
        b_at_lower=cfg.b_fixed is None and b <= cfg.b_lower + tol,
        b_at_upper=cfg.b_fixed is None and b >= cfg.b_upper - tol,
        di_at_bound=bool(p[1] <= lo[1] + tol or p[1] >= hi[1] - tol),
        se_b=se_b, se_ln_di=se_ln_di, corr_b_ln_di=corr,
        start_dependent=start_dependent, residuals=resid,
    )


def profile_b(t_months, rate_m3_per_day, cfg: FitConfig, b_grid: np.ndarray) -> np.ndarray:
    """SSE of ln-rate residuals at each fixed b (qi and di refitted)."""
    out = np.full(len(b_grid), np.nan)
    for i, b in enumerate(b_grid):
        r = fit_well(t_months, rate_m3_per_day, replace(cfg, b_fixed=float(b), b_prior=None, loss="linear"))
        if r.converged:
            out[i] = r.sse_log
    return out


def profile_interval(b_grid: np.ndarray, sse: np.ndarray, sse_best: float, n: int, n_par: int = 3,
                     chi2_95: float = 3.841) -> tuple[float, float]:
    """95% profile interval for b: grid points where (SSE - SSE_best) / s^2 <= chi2(1, 0.95)."""
    s2 = sse_best / max(n - n_par, 1)
    ok = np.isfinite(sse) & ((sse - sse_best) / s2 <= chi2_95)
    if not ok.any():
        return np.nan, np.nan
    return float(b_grid[ok].min()), float(b_grid[ok].max())
