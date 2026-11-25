"""Tests for src/fit_rules.py: the approved stage 4 rules (5.10-5.14), read from
the real config/analysis_params.csv through an in-memory DuckDB table."""

import csv
import sys
import unittest
from pathlib import Path

import duckdb
import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
import arps  # noqa: E402
import decline_fit as dfit  # noqa: E402
import fit_rules  # noqa: E402


def params_connection(overrides=None):
    con = duckdb.connect()
    con.execute("CREATE TABLE analysis_params (decision VARCHAR, name VARCHAR, value VARCHAR, unit VARCHAR, "
                "status VARCHAR, description VARCHAR)")
    with open(REPO / "config" / "analysis_params.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            value = (overrides or {}).get((r["decision"], r["name"]), r["value"])
            con.execute("INSERT INTO analysis_params VALUES (?, ?, ?, ?, ?, ?)",
                        [r["decision"], r["name"], value, r["unit"], r["status"], r["description"]])
    return con


def synthetic(n, b=1.2, di=2.0, qi=150.0, dmin=0.08):
    t = np.arange(n, dtype=float)
    return t, arps.rate_m3_per_day(t / 12.0, qi, di, b, dmin)


class TestRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = fit_rules.load_rules(params_connection())

    def test_approved_values(self):
        r = self.rules
        self.assertEqual((r.fit.b_lower, r.fit.b_upper), (0.0, 2.0))
        self.assertEqual(r.fit.loss, "soft_l1")
        self.assertAlmostEqual(r.fit.d_min_per_year, 0.08)
        self.assertEqual(r.short_history_max_usable_months, 23)
        self.assertAlmostEqual(r.b_fixed_short_history, 1.06)
        self.assertEqual((r.eur_horizon_years, r.econ_limit_m3_per_day), (30.0, 1.0))
        self.assertAlmostEqual(r.reject_log_rmse, np.log(2), places=5)
        self.assertAlmostEqual(r.reject_last_third_resid, np.log(1.5), places=5)

    def test_short_history_gets_fixed_b(self):
        cfg, mode = fit_rules.config_for_well(23, self.rules)
        self.assertEqual((mode, cfg.b_fixed), ("fixed", 1.06))
        cfg, mode = fit_rules.config_for_well(24, self.rules)
        self.assertEqual((mode, cfg.b_fixed), ("free", None))

    def test_fixed_b_fit_on_short_series(self):
        t, q = synthetic(18, b=1.06)
        cfg, _ = fit_rules.config_for_well(len(t), self.rules)
        r = dfit.fit_well(t, q, cfg)
        self.assertTrue(r.converged)
        self.assertEqual(r.b, 1.06)
        self.assertAlmostEqual(r.di_per_year, 2.0, delta=0.05)

    def test_clean_fit_is_accepted_and_stable(self):
        t, q = synthetic(60)
        r = dfit.fit_well(t, q, self.rules.fit)
        part = dfit.fit_well(t[:-3], q[:-3], self.rules.fit)
        change = fit_rules.stability_change(r, part, t[-1] / 12, 5.0)
        self.assertLess(abs(change), 0.01)
        self.assertIsNone(fit_rules.rejection_reason(r, change, self.rules))

    def test_rejection_order_first_failing_reason(self):
        base = dfit.FitResult(converged=True, qi_over_observed_peak=1.0, log_rmse=0.1, last_third_mean_resid=0.0)
        self.assertEqual(fit_rules.rejection_reason(dfit.FitResult(converged=False), np.nan, self.rules),
                         "not converged")
        bad = dfit.FitResult(converged=True, qi_over_observed_peak=5.0, log_rmse=1.0, last_third_mean_resid=1.0)
        self.assertEqual(fit_rules.rejection_reason(bad, 0.9, self.rules), "non-physical qi")
        poor = dfit.FitResult(converged=True, qi_over_observed_peak=1.0, log_rmse=0.8, last_third_mean_resid=1.0)
        self.assertEqual(fit_rules.rejection_reason(poor, 0.9, self.rules), "poor fit")
        mis = dfit.FitResult(converged=True, qi_over_observed_peak=1.0, log_rmse=0.3, last_third_mean_resid=-0.5)
        self.assertEqual(fit_rules.rejection_reason(mis, 0.9, self.rules), "systematic misfit")
        self.assertEqual(fit_rules.rejection_reason(base, 0.30, self.rules), "unstable forecast")
        self.assertIsNone(fit_rules.rejection_reason(base, 0.20, self.rules))
        self.assertIsNone(fit_rules.rejection_reason(base, np.nan, self.rules))  # no stability refit: not rejected

    def test_flag_b0_no_terminal_decline(self):
        r = dfit.FitResult(converged=True, b=0.0, b_at_lower=True, di_per_year=0.7, d_min_per_year=0.08)
        self.assertTrue(fit_rules.flags(r)["flag_b0_no_terminal_decline"])
        r2 = dfit.FitResult(converged=True, b=0.0, b_at_lower=True, di_per_year=0.05, d_min_per_year=0.08)
        self.assertFalse(fit_rules.flags(r2)["flag_b0_no_terminal_decline"])

    def test_model_version_tracks_parameters(self):
        v1 = self.rules.model_version
        v2 = fit_rules.load_rules(params_connection({("5.12", "d_min_nominal_per_year"): "0.10"})).model_version
        self.assertNotEqual(v1, v2)
        self.assertTrue(v1.startswith("modified-hyperbolic-arps 5.10-5.14 params:"))

    def test_missing_parameter_fails_loudly(self):
        con = params_connection()
        con.execute("DELETE FROM analysis_params WHERE decision = '5.12'")
        with self.assertRaises(KeyError):
            fit_rules.load_rules(con)


if __name__ == "__main__":
    unittest.main()
