"""Unit tests for src/decline_fit.py on synthetic series with known parameters."""

import sys
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import arps  # noqa: E402
import decline_fit as df  # noqa: E402

DMIN = arps.nominal_from_effective(0.08)
CFG = df.FitConfig(d_min_per_year=DMIN)


def synthetic(n_months, qi=150.0, di=2.0, b=1.2, noise_sd=0.0, seed=0):
    t_months = np.arange(n_months, dtype=float)  # one point per effective month from the peak
    q = arps.rate_m3_per_day(t_months / 12.0, qi, di, b, DMIN)
    if noise_sd:
        q = q * np.exp(np.random.default_rng(seed).normal(0, noise_sd, n_months))
    return t_months, q


class TestFit(unittest.TestCase):
    def test_recovers_parameters_without_noise(self):
        t, q = synthetic(96)
        r = df.fit_well(t, q, CFG)
        self.assertTrue(r.converged)
        self.assertAlmostEqual(r.qi_m3_per_day, 150.0, delta=0.5)
        self.assertAlmostEqual(r.di_per_year, 2.0, delta=0.02)
        self.assertAlmostEqual(r.b, 1.2, delta=0.02)
        self.assertLess(r.log_rmse, 1e-4)

    def test_noisy_series_recovers_within_uncertainty(self):
        t, q = synthetic(96, noise_sd=0.1, seed=1)
        r = df.fit_well(t, q, CFG)
        self.assertTrue(r.converged)
        self.assertLess(abs(r.b - 1.2), 3 * r.se_b + 0.05)
        self.assertAlmostEqual(r.log_rmse, 0.1, delta=0.03)

    def test_b_at_upper_bound_is_flagged(self):
        t, q = synthetic(60, b=1.8)
        r = df.fit_well(t, q, replace(CFG, b_upper=1.0))
        self.assertTrue(r.b_at_upper)
        self.assertAlmostEqual(r.b, 1.0, delta=1e-3)

    def test_fixed_b(self):
        t, q = synthetic(36, b=0.9)
        r = df.fit_well(t, q, replace(CFG, b_fixed=0.9))
        self.assertAlmostEqual(r.b, 0.9)
        self.assertAlmostEqual(r.di_per_year, 2.0, delta=0.01)

    def test_prior_pulls_b_toward_typical_value(self):
        t, q = synthetic(14, b=1.8, noise_sd=0.15, seed=2)
        free = df.fit_well(t, q, CFG)
        pen = df.fit_well(t, q, replace(CFG, b_prior=(0.8, 0.2)))
        self.assertLess(abs(pen.b - 0.8), abs(free.b - 0.8) + 1e-9)

    def test_very_short_series_fits_but_b_is_uncertain(self):
        t, q = synthetic(12, noise_sd=0.1, seed=3)
        r = df.fit_well(t, q, CFG)
        self.assertTrue(r.converged)
        self.assertTrue(np.isnan(r.se_b) or r.se_b > 0.2)

    def test_too_few_points(self):
        r = df.fit_well(np.array([0.0, 1.0, 2.0]), np.array([10.0, 9.0, 8.0]), CFG)
        self.assertFalse(r.converged)

    def test_cutoff_uses_only_earlier_points(self):
        t, q = synthetic(48)
        r = df.fit_well(t, q, CFG, cutoff_months=23.0)
        self.assertEqual(r.n_points, 24)

    def test_profile_minimum_near_true_b(self):
        t, q = synthetic(96, noise_sd=0.05, seed=4)
        grid = np.round(np.arange(0.0, 2.0001, 0.05), 2)
        sse = df.profile_b(t, q, CFG, grid)
        self.assertAlmostEqual(float(grid[np.nanargmin(sse)]), 1.2, delta=0.2)


if __name__ == "__main__":
    unittest.main()
