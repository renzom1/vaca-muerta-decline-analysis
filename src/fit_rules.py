"""Approved stage 4 rules (decisions 5.10-5.14), shared by the full fit and stage 6.

Everything a rule needs comes from the analysis_params table (loaded from
config/analysis_params.csv by src/load.py); nothing is hardcoded here. No I/O
beyond reading that table.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace

import numpy as np

import arps
import decline_fit as dfit

MODEL_NAME = "modified-hyperbolic-arps"


@dataclass(frozen=True)
class ModelRules:
    fit: dfit.FitConfig                   # free-b configuration (5.10, 5.11, 5.12)
    short_history_max_usable_months: int  # 5.11b
    b_fixed_short_history: float          # 5.11b
    eur_horizon_years: float              # 5.13
    econ_limit_m3_per_day: float          # 5.13
    reject_qi_ratio: tuple[float, float]  # 5.14
    reject_log_rmse: float
    reject_last_third_resid: float
    reject_drop3_change: float
    stability_drop_months: int
    stability_forecast_years: float
    model_version: str


def _params(con) -> dict[tuple[str, str], str]:
    rows = con.execute("SELECT decision, name, value FROM analysis_params ORDER BY decision, name").fetchall()
    return {(d, n): v for d, n, v in rows}


# Decisions whose parameters are used only after the fit (stage 5: EUR, groups, type curves,
# uncertainty, the lateral-unverified flag). They cannot change a fit, so they are left out of
# model_version: editing them must not force a refit, and well_fit stays byte-identical to
# stage 4. The list is explicit and recorded in docs/decisions.md (5.17, note on model_version).
POST_FIT_DECISIONS = ("5.15", "5.16", "5.17", "5.18", "5.19", "5.20", "5.21", "5.22", "5.23", "5.24", "5.25")


def params_hash(con) -> str:
    """Short SHA-256 of the analysis parameters (decision, name, value), sorted, that can affect
    a fit: every decision except the post-fit ones (POST_FIT_DECISIONS)."""
    rows = con.execute("SELECT decision, name, value FROM analysis_params "
                       "WHERE decision NOT IN (SELECT unnest(?)) ORDER BY decision, name",
                       [list(POST_FIT_DECISIONS)]).fetchall()
    text = "\n".join("\t".join(r) for r in rows)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def load_rules(con) -> ModelRules:
    p = _params(con)
    num = lambda d, n: float(p[(d, n)])  # noqa: E731  (KeyError = missing parameter: fail loudly)
    fit = dfit.FitConfig(
        b_lower=num("5.11", "b_lower"),
        b_upper=num("5.11", "b_upper"),
        d_min_per_year=num("5.12", "d_min_nominal_per_year"),
        loss=p[("5.10", "loss")],
        f_scale=num("5.10", "loss_f_scale"),
        b_starts=tuple(float(x) for x in p[("5.10", "b_start_values")].split()),
        di_bounds_per_year=(num("5.10", "di_min_per_year"), num("5.10", "di_max_per_year")),
        qi_bound_factor=num("5.10", "qi_bound_factor"),
    )
    return ModelRules(
        fit=fit,
        short_history_max_usable_months=int(num("5.11b", "short_history_max_usable_months")),
        b_fixed_short_history=num("5.11b", "b_fixed_short_history"),
        eur_horizon_years=num("5.13", "eur_horizon_years"),
        econ_limit_m3_per_day=num("5.13", "econ_limit_m3_per_day"),
        reject_qi_ratio=(num("5.14", "reject_qi_ratio_min"), num("5.14", "reject_qi_ratio_max")),
        reject_log_rmse=num("5.14", "reject_log_rmse"),
        reject_last_third_resid=num("5.14", "reject_last_third_resid"),
        reject_drop3_change=num("5.14", "reject_drop3_change"),
        stability_drop_months=int(num("5.14", "stability_drop_months")),
        stability_forecast_years=num("5.14", "stability_forecast_years"),
        model_version=f"{MODEL_NAME} 5.10-5.14 params:{params_hash(con)}",
    )


def config_for_well(n_usable_months: int, rules: ModelRules) -> tuple[dfit.FitConfig, str]:
    """5.11b: fixed b for short histories, free b otherwise. Returns (config, b_mode)."""
    if n_usable_months <= rules.short_history_max_usable_months:
        return replace(rules.fit, b_fixed=rules.b_fixed_short_history), "fixed"
    return rules.fit, "free"


def stability_change(full: dfit.FitResult, part: dfit.FitResult, t_end_years: float,
                     forecast_years: float) -> float:
    """Relative change of the forecast volume over `forecast_years` from the end of the full
    window when the last months are dropped (5.14). NaN if either fit failed."""
    if not (full.converged and part.converged):
        return np.nan
    v_full = arps.forecast_volume_m3(t_end_years, t_end_years + forecast_years, full.qi_m3_per_day,
                                     full.di_per_year, full.b, full.d_min_per_year)
    v_part = arps.forecast_volume_m3(t_end_years, t_end_years + forecast_years, part.qi_m3_per_day,
                                     part.di_per_year, part.b, part.d_min_per_year)
    return (v_part - v_full) / v_full if v_full > 0 else np.nan


def flags(r: dfit.FitResult) -> dict[str, bool]:
    """5.11 flags (not rejections)."""
    return {
        "flag_b_at_lower": bool(r.b_at_lower),
        "flag_b_at_upper": bool(r.b_at_upper),
        "flag_di_at_bound": bool(r.di_at_bound),
        "flag_start_dependent": bool(r.start_dependent),
        # b at 0 with di above Dmin: the decline never falls to Dmin, no terminal switch.
        "flag_b0_no_terminal_decline": bool(r.converged and r.b_at_lower and r.di_per_year > r.d_min_per_year),
    }


def rejection_reason(r: dfit.FitResult, drop_change: float, rules: ModelRules) -> str | None:
    """5.14: first failing reason, or None if the fit is accepted."""
    if not r.converged:
        return "not converged"
    lo, hi = rules.reject_qi_ratio
    if not (lo <= r.qi_over_observed_peak <= hi):
        return "non-physical qi"
    if r.log_rmse > rules.reject_log_rmse:
        return "poor fit"
    if abs(r.last_third_mean_resid) > rules.reject_last_third_resid:
        return "systematic misfit"
    if np.isfinite(drop_change) and abs(drop_change) > rules.reject_drop3_change:
        return "unstable forecast"
    return None
