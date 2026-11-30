"""Unit tests for src/eur.py (EUR per well, rate curves, percentiles, type curves).
Run from the repository root:

    .venv\\Scripts\\python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.integrate import quad

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import arps  # noqa: E402
import eur  # noqa: E402

QI, DI, B, DMIN = 150.0, 2.0, 1.2, arps.nominal_from_effective(0.08)
DPM = 365.25 / 12  # days per effective month


class TestEURWell(unittest.TestCase):
    def test_known_curve_matches_numeric_integral(self):
        t0, t_end, observed = 2.0, 26.0, 50_000.0  # fit start and end of history, effective months
        e = eur.eur_well(QI, DI, B, DMIN, t0, t_end, observed, horizon_years=30, econ_limit_m3_per_day=0.0)
        f = lambda t: float(arps.rate_m3_per_day(t, QI, DI, B, DMIN)) * 365.25  # noqa: E731
        num, _ = quad(f, (t_end - t0) / 12, (360 - t0) / 12, limit=200)
        self.assertAlmostEqual(e.forecast_m3 / num, 1.0, places=6)
        self.assertAlmostEqual(e.eur_m3, observed + e.forecast_m3)
        self.assertAlmostEqual(e.observed_share, observed / e.eur_m3)

    def test_horizon_counts_from_first_production(self):
        a = eur.eur_well(QI, DI, B, DMIN, 0.0, 24.0, 0.0, 20, 0.0)
        b = eur.eur_well(QI, DI, B, DMIN, 6.0, 30.0, 0.0, 20, 0.0)  # same curve shifted 6 months
        # Later fit start -> on the model axis the window is (30 - 6) / 12 to (240 - 6) / 12 years.
        exp = arps.forecast_volume_m3(24 / 12, (240 - 6) / 12, QI, DI, B, DMIN)
        self.assertLess(b.forecast_m3, a.forecast_m3)
        self.assertAlmostEqual(b.forecast_m3, exp, places=3)

    def test_economic_limit_cuts_and_zero_when_below(self):
        full = eur.eur_well(QI, DI, B, DMIN, 0.0, 12.0, 0.0, 30, 0.0)
        cut = eur.eur_well(QI, DI, B, DMIN, 0.0, 12.0, 0.0, 30, 5.0)
        self.assertLess(cut.forecast_m3, full.forecast_m3)
        t_lim = arps.time_to_rate_years(5.0, QI, DI, B, DMIN)
        self.assertAlmostEqual(cut.t_forecast_end_months, t_lim * 12, places=6)
        below = eur.eur_well(QI, DI, B, DMIN, 0.0, 12.0, 1000.0, 30, QI * 2)
        self.assertEqual(below.forecast_m3, 0.0)
        self.assertEqual(below.eur_m3, 1000.0)


class TestCurves(unittest.TestCase):
    edges = np.arange(361, dtype=float)

    def test_observed_volume_is_conserved_and_spread_by_overlap(self):
        v = eur.observed_bin_volumes(self.edges, [0.0, 0.5, 2.0], [0.5, 1.5, 2.0], [10.0, 20.0, 7.0])
        self.assertAlmostEqual(v.sum(), 37.0)
        self.assertAlmostEqual(v[0], 10.0 + 10.0)  # first span + half of the second
        self.assertAlmostEqual(v[1], 10.0)
        self.assertAlmostEqual(v[2], 7.0)  # zero-length span goes to the bin containing it

    def test_model_volumes_start_at_fit_start_and_match_eur(self):
        t0 = 3.5
        v = eur.model_bin_volumes(self.edges, QI, DI, B, DMIN, t0, 30, 1.0)
        self.assertTrue(np.all(v[:3] == 0))
        e = eur.eur_well(QI, DI, B, DMIN, t0, t0, 0.0, 30, 1.0)  # no history after the fit start
        self.assertAlmostEqual(v.sum() / e.forecast_m3, 1.0, places=9)

    def test_unit_shape_sums_to_one(self):
        v = eur.well_curve_volumes(self.edges, [0.0], [1.0], [500.0], QI, DI, B, DMIN, 1.0, 30, 1.0)
        self.assertAlmostEqual(eur.unit_shape(v).sum(), 1.0)
        self.assertAlmostEqual(v[0], 500.0)  # the model starts at t = 1.0, the end of bin 0
        self.assertGreater(v[1], 0.0)


class TestPercentilesAndTypeCurves(unittest.TestCase):
    def setUp(self):
        r = np.random.default_rng(1)
        self.x = r.lognormal(11, 0.5, 200)
        raw = r.uniform(0.5, 1.5, (200, 360)) * np.exp(-np.arange(360) / r.uniform(20, 80, (200, 1)))
        self.shapes = raw / raw.sum(axis=1, keepdims=True)

    def test_convention_p10_high(self):
        p10, p50, p90 = eur.percentiles(self.x)
        self.assertGreaterEqual(p10, p50)
        self.assertGreaterEqual(p50, p90)
        self.assertAlmostEqual(p10, np.quantile(self.x, 0.9, method="linear"))

    def test_bootstrap_reproducible_and_ordered(self):
        a = eur.bootstrap_percentiles(self.x, 300, np.random.default_rng(7))
        b = eur.bootstrap_percentiles(self.x, 300, np.random.default_rng(7))
        np.testing.assert_array_equal(a, b)
        self.assertTrue(np.all(a[:, 0] >= a[:, 1]) and np.all(a[:, 1] >= a[:, 2]))
        lo, hi = eur.interval(a)
        self.assertTrue(np.all(lo <= hi))

    def test_type_curve_a_and_local_volume_equals_eur_percentile(self):
        for curves in (eur.type_curve_a(self.shapes, self.x), eur.type_curve_a_local(self.shapes, self.x, 0.10)):
            np.testing.assert_allclose(curves.sum(axis=1), eur.percentiles(self.x), rtol=1e-12)

    def test_a_local_reduces_to_a_when_shapes_do_not_depend_on_eur(self):
        same = np.tile(self.shapes[0], (200, 1))
        np.testing.assert_allclose(eur.type_curve_a_local(same, self.x), eur.type_curve_a(same, self.x), rtol=1e-12)

    def test_type_curve_b_ignores_missing(self):
        rates = np.array([[1.0, 2.0, np.nan], [3.0, np.nan, np.nan]])
        curves, n = eur.type_curve_b(rates)
        np.testing.assert_array_equal(n, [2, 1, 0])
        self.assertTrue(np.isnan(curves[:, 2]).all())
        self.assertAlmostEqual(curves[1, 0], 2.0)


class TestPerWell(unittest.TestCase):
    def test_per_well_identity_and_curve(self):
        wells = pd.DataFrame([{"idpozo": 1, "qi_m3_per_day": QI, "di_per_year": DI, "b": B, "d_min_per_year": DMIN,
                               "t_eff_fit_start_months": 1.5, "t_eff_end_usable_months": 3.0,
                               "cum_oil_usable_m3": 9000.0, "longitud_rama_horizontal_m": 2000.0}])
        months = pd.DataFrame({
            "idpozo": 1, "period_month": pd.to_datetime(["2020-01-01", "2020-02-01", "2020-03-01"]),
            "prod_pet": [2000.0, 4000.0, 3000.0], "effective_days": [DPM, DPM, DPM],
            "t_eff_months": [0.5, 1.5, 2.5], "fit_start_month": pd.Timestamp("2020-02-01"),
            "is_fit_usable": [False, True, True], "oil_rate_m3_per_day": [2000 / DPM, 4000 / DPM, 3000 / DPM]})
        out, wc = eur.per_well(wells, months, 30, 1.0, DPM)
        r = out.iloc[0]
        self.assertAlmostEqual(r.eur_m3, r.observed_m3 + r.forecast_m3)
        self.assertAlmostEqual(r.observed_m3, r.observed_from_months_m3)
        self.assertAlmostEqual(r.eur_per_1000m_m3, r.eur_m3 / 2.0)
        # Bin 0 holds the whole pre-peak month; bin 1 holds half the peak month plus model from t = 1.5.
        vol = wc.rate_per_1000m[0] * DPM * 2.0
        self.assertAlmostEqual(vol[0], 2000.0)
        self.assertGreater(vol[1], 2000.0)
        self.assertTrue(np.isnan(wc.obs_rate_per_1000m[0, 3]))  # beyond the usable history
        self.assertAlmostEqual(wc.shapes[0].sum(), 1.0)


if __name__ == "__main__":
    unittest.main()
