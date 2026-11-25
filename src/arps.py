"""Modified hyperbolic Arps decline (stage 4 plan, section 1; decision 5.10 once approved).

Time is EFFECTIVE time in years since the fit start (t = 0 at the middle of the
peak month). Rates are in m3 per effective day. Declines are NOMINAL per year.

    hyperbolic:   q(t) = qi * (1 + b*di*t)^(-1/b)          for t <= t_switch
    exponential:  q(t) = q(t_switch) * exp(-d_min*(t - t_switch))   afterwards

The switch happens where the instantaneous decline di / (1 + b*di*t) falls to
d_min: t_switch = (di/d_min - 1) / (b*di). Special cases:
* di <= d_min: the decline is already at or below terminal, so the curve is
  exponential at di from the start (no switch);
* b -> 0: the hyperbola tends to an exponential at di, whose decline never
  falls, so there is no switch either.
Volumes integrate rate over effective time with 365.25 days per effective
year, consistent with 5.3 (forecasts assume tef = days in the month).

No I/O here: functions are pure and vectorized over t.
"""

from __future__ import annotations

import numpy as np

DAYS_PER_YEAR = 365.25
B_EXPONENTIAL = 1e-6  # below this b, use the exponential limit to avoid 1/b overflow


def nominal_from_effective(d_effective_per_year: float) -> float:
    """Nominal (continuous) annual decline from an effective annual decline (e.g. 0.08)."""
    return -np.log1p(-d_effective_per_year)


def effective_from_nominal(d_nominal_per_year: float) -> float:
    return -np.expm1(-d_nominal_per_year)


def switch_time_years(di_per_year: float, b: float, d_min_per_year: float) -> float:
    """Effective years from the fit start to the hyperbolic -> exponential switch.

    0 when the curve is exponential from the start (di <= d_min, or b ~ 0, in
    which case the decline never falls and the curve stays exponential at di).
    """
    if di_per_year <= d_min_per_year:
        return 0.0
    if b < B_EXPONENTIAL:
        return np.inf  # pure exponential at di: decline stays at di > d_min forever
    return (di_per_year / d_min_per_year - 1.0) / (b * di_per_year)


def _hyperbolic_rate(t, qi, di, b):
    if b < B_EXPONENTIAL:
        return qi * np.exp(-di * t)
    return qi * np.power(1.0 + b * di * t, -1.0 / b)


def _hyperbolic_cum_m3(t, qi, di, b):
    """Cumulative volume (m3) of the hyperbolic part from 0 to t (years)."""
    t = np.asarray(t, dtype=float)
    if b < B_EXPONENTIAL:
        cum_day_years = qi / di * (-np.expm1(-di * t))
    elif abs(b - 1.0) < 1e-9:
        cum_day_years = qi / di * np.log1p(di * t)
    else:
        cum_day_years = qi / ((1.0 - b) * di) * (1.0 - np.power(1.0 + b * di * t, 1.0 - 1.0 / b))
    return cum_day_years * DAYS_PER_YEAR


def _parts(di, b, d_min):
    """(t_switch, use_initial_exponential_at)."""
    if di <= d_min:
        return 0.0, di          # exponential from the start at di (di <= d_min)
    return switch_time_years(di, b, d_min), None


def rate_m3_per_day(t_years, qi_m3_per_day, di_per_year, b, d_min_per_year):
    """Model rate at effective time t (years since fit start)."""
    t = np.asarray(t_years, dtype=float)
    t_sw, d_initial = _parts(di_per_year, b, d_min_per_year)
    if d_initial is not None:
        return qi_m3_per_day * np.exp(-d_initial * t)
    q = _hyperbolic_rate(t, qi_m3_per_day, di_per_year, b)
    if np.isfinite(t_sw):
        q_sw = _hyperbolic_rate(t_sw, qi_m3_per_day, di_per_year, b)
        # np.where evaluates both branches: clamp the tail's exponent at 0 before
        # the switch so the unused branch cannot overflow.
        q = np.where(t <= t_sw, q, q_sw * np.exp(-d_min_per_year * np.maximum(t - t_sw, 0.0)))
    return q


def cumulative_m3(t_years, qi_m3_per_day, di_per_year, b, d_min_per_year):
    """Model cumulative volume (m3) from the fit start (t = 0) to t (years)."""
    t = np.asarray(t_years, dtype=float)
    t_sw, d_initial = _parts(di_per_year, b, d_min_per_year)
    if d_initial is not None:
        return qi_m3_per_day / d_initial * (-np.expm1(-d_initial * t)) * DAYS_PER_YEAR
    if not np.isfinite(t_sw):
        return _hyperbolic_cum_m3(t, qi_m3_per_day, di_per_year, b)
    cum_hyp = _hyperbolic_cum_m3(np.minimum(t, t_sw), qi_m3_per_day, di_per_year, b)
    q_sw = _hyperbolic_rate(t_sw, qi_m3_per_day, di_per_year, b)
    tail = q_sw / d_min_per_year * (-np.expm1(-d_min_per_year * np.maximum(t - t_sw, 0.0))) * DAYS_PER_YEAR
    return cum_hyp + tail


def time_to_rate_years(q_limit_m3_per_day, qi_m3_per_day, di_per_year, b, d_min_per_year):
    """Effective years from the fit start until the model rate falls to q_limit (0 if qi <= limit)."""
    if qi_m3_per_day <= q_limit_m3_per_day:
        return 0.0
    t_sw, d_initial = _parts(di_per_year, b, d_min_per_year)
    if d_initial is not None:
        return np.log(qi_m3_per_day / q_limit_m3_per_day) / d_initial
    if b < B_EXPONENTIAL:
        t_hyp = np.log(qi_m3_per_day / q_limit_m3_per_day) / di_per_year
    else:
        t_hyp = (np.power(qi_m3_per_day / q_limit_m3_per_day, b) - 1.0) / (b * di_per_year)
    if not np.isfinite(t_sw) or t_hyp <= t_sw:
        return float(t_hyp)
    q_sw = _hyperbolic_rate(t_sw, qi_m3_per_day, di_per_year, b)
    return float(t_sw + np.log(q_sw / q_limit_m3_per_day) / d_min_per_year)


def forecast_volume_m3(t_from_years, t_to_years, qi_m3_per_day, di_per_year, b, d_min_per_year,
                       q_limit_m3_per_day: float = 0.0) -> float:
    """Model volume between two effective times, stopping at the economic limit rate."""
    t_end = t_to_years
    if q_limit_m3_per_day > 0:
        t_end = min(t_end, time_to_rate_years(q_limit_m3_per_day, qi_m3_per_day, di_per_year, b, d_min_per_year))
    if t_end <= t_from_years:
        return 0.0
    c = cumulative_m3(np.array([t_from_years, t_end]), qi_m3_per_day, di_per_year, b, d_min_per_year)
    return float(c[1] - c[0])
