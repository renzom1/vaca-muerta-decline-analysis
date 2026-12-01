"""Unit tests for src/hindcast.py and the truncated fit (stage 6). Run from the repository root:

    .venv\\Scripts\\python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import arps  # noqa: E402
import decline_fit as dfit  # noqa: E402
import hindcast as hc  # noqa: E402

QI, DI, B, DMIN = 300.0, 1.5, 1.1, arps.nominal_from_effective(0.08)
DPM = 365.25 / 12


def synthetic(n_months: int):
    t = np.arange(n_months) + 0.5
    return t, arps.rate_m3_per_day(t / 12, QI, DI, B, DMIN)


class TestForecast(unittest.TestCase):
    def test_volumes_equal_model_integral(self):
        days = np.full(12, DPM)
        v = hc.model_volumes_m3(QI, DI, B, DMIN, 36.0, days, DPM)
        exp = arps.cumulative_m3(np.array([48.0, 36.0]) / 12, QI, DI, B, DMIN)
        self.assertAlmostEqual(v.sum(), exp[0] - exp[1], places=6)
        self.assertEqual(len(v), 12)

    def test_zero_effective_days_give_zero_and_shift_nothing(self):
        e = hc.model_volumes_m3(QI, DI, B, DMIN, 36.0, np.array([DPM, 0.0, DPM]), DPM)
        v = hc.model_volumes_m3(QI, DI, B, DMIN, 36.0, np.array([DPM, DPM]), DPM)
        self.assertEqual(e[1], 0.0)
        self.assertAlmostEqual(e[2], v[1])  # a shut-in month does not advance effective time

    def test_economic_limit_stops_forecast(self):
        v = hc.model_volumes_m3(QI, DI, B, DMIN, 36.0, np.full(12, DPM), DPM, econ_limit_m3_per_day=1e6)
        self.assertTrue(np.all(v == 0))

    def test_benchmark(self):
        self.assertEqual(hc.benchmark_rate_m3_per_day(np.array([10.0, 30.0, 20.0])), 20.0)
        np.testing.assert_allclose(hc.benchmark_volumes_m3(20.0, [30.0, 0.0]), [600.0, 0.0])


class TestErrors(unittest.TestCase):
    def test_sign_convention_over_forecast_positive(self):
        rel, logr = hc.signed_errors([120.0, 80.0], [100.0, 100.0])
        np.testing.assert_allclose(rel, [0.2, -0.2])
        self.assertGreater(logr[0], 0)
        self.assertLess(logr[1], 0)

    def test_undefined_errors_are_nan(self):
        rel, logr = hc.signed_errors([10.0, 0.0], [0.0, 5.0])
        self.assertTrue(np.isnan(rel[0]) and np.isnan(logr[0]) and np.isnan(logr[1]))
        self.assertEqual(rel[1], -1.0)

    def test_bias_on_constructed_case(self):
        a = np.array([100.0, 200.0, 300.0, 400.0])
        f = a * 1.1  # every well over-forecast by 10%
        _, logr = hc.signed_errors(f, a)
        self.assertAlmostEqual(float(np.median(logr)), np.log(1.1))
        self.assertAlmostEqual(hc.aggregate_bias(f, a), 0.1)

    def test_low_actual_dominates_mean_relative_error(self):
        a = np.array([1000.0, 1000.0, 1000.0, 1.0])
        f = np.array([1000.0, 1000.0, 1000.0, 20.0])
        rel, logr = hc.signed_errors(f, a)
        self.assertGreater(np.mean(rel), 4.0)          # one tiny well: mean +475%
        self.assertEqual(float(np.median(logr)), 0.0)  # median log ratio unaffected

    def test_undefined_forecast_drops_forecast_and_actual_together(self):
        """Code review F2: a NaN forecast (no converged fit) must not leave its actual in the sum."""
        f = np.array([110.0, 220.0, np.nan])
        a = np.array([100.0, 200.0, 5000.0])
        self.assertAlmostEqual(hc.aggregate_bias(f, a), 0.1)
        self.assertAlmostEqual(hc.aggregate_bias(f[:2], a[:2]), hc.aggregate_bias(f, a), places=15)

    def test_pad_bootstrap_drops_undefined_forecast_from_both_sums(self):
        f = np.array([110.0, 220.0, np.nan, 330.0])
        a = np.array([100.0, 200.0, 5000.0, 300.0])
        lr = np.log(f / a)
        _, agg = hc.pad_bootstrap(lr, f, a, np.array([1, 2, 3, 4]), 200, np.random.default_rng(0))
        ok = ~np.isnan(agg)  # NaN only in a replicate that drew pad 3 alone (no defined well)
        self.assertGreater(ok.sum(), 150)
        np.testing.assert_allclose(agg[ok], 0.1, atol=1e-12)  # every replicate: +10% on defined wells only


class TestTruncatedFit(unittest.TestCase):
    def test_known_curve_recovered_from_truncated_history(self):
        t, q = synthetic(48)
        r = dfit.fit_well(t, q, dfit.FitConfig(d_min_per_year=DMIN), cutoff_months=36.0)
        self.assertTrue(r.converged)
        self.assertEqual(r.n_points, 36)
        f = hc.model_volumes_m3(r.qi_m3_per_day, r.di_per_year, r.b, r.d_min_per_year, 36.0, np.full(12, DPM), DPM)
        a = hc.model_volumes_m3(QI, DI, B, DMIN, 36.0, np.full(12, DPM), DPM)
        self.assertLess(abs(f.sum() / a.sum() - 1), 0.01)

    def test_leakage_changing_holdout_changes_nothing(self):
        t, q = synthetic(48)
        q2 = q.copy()
        q2[36:] = q2[36:] * np.linspace(0.1, 5.0, 12)  # rewrite every holdout month
        cfg = dfit.FitConfig(d_min_per_year=DMIN)
        r1 = dfit.fit_well(t, q, cfg, cutoff_months=36.0)
        r2 = dfit.fit_well(t, q2, cfg, cutoff_months=36.0)
        for k in ("qi_m3_per_day", "di_per_year", "b", "log_rmse", "n_points"):
            self.assertEqual(getattr(r1, k), getattr(r2, k))


class TestEURRevision(unittest.TestCase):
    T_FS, TAU_T, TAU_F, H = 2.0, 40.0, 51.0, 30.0  # fit start, end of truncated / full history (months)

    def model(self, a, z):
        return arps.forecast_volume_m3((a - self.T_FS) / 12, (min(z, 360) - self.T_FS) / 12, QI, DI, B, DMIN, 1.0)

    def test_well_following_the_model_gives_zero_revision(self):
        o_t = 50_000.0 + self.model(self.T_FS, self.TAU_T)
        a_h = self.model(self.TAU_T, self.TAU_F)
        f_f = self.model(self.TAU_F, 360)
        r = hc.eur_revision(QI, DI, B, DMIN, self.T_FS, self.TAU_T, self.TAU_F, o_t, a_h,
                            o_t + a_h + f_f, f_f, self.H, 1.0)
        self.assertAlmostEqual(r["revision_log"], 0.0, places=12)
        self.assertAlmostEqual(r["tail_revision_log"], 0.0, places=12)
        self.assertAlmostEqual(r["holdout_term_m3"], 0.0, places=6)

    def test_sign_and_decomposition_add_up(self):
        o_t = 40_000.0
        f_f = 1.2 * self.model(self.TAU_F, 360)  # full fit forecasts a heavier tail
        a_h = 0.9 * self.model(self.TAU_T, self.TAU_F)  # but the holdout came in 10% low
        eur_full = o_t + a_h + f_f
        r = hc.eur_revision(QI, DI, B, DMIN, self.T_FS, self.TAU_T, self.TAU_F, o_t, a_h, eur_full, f_f, self.H, 1.0)
        self.assertGreater(r["tail_revision_log"], 0)
        self.assertAlmostEqual(r["tail_revision_log"], np.log(1.2), places=12)
        self.assertLess(r["holdout_term_m3"], 0)
        self.assertAlmostEqual(r["reconcile_residual_m3"], 0.0, places=6)
        self.assertAlmostEqual(r["d_hold"] + r["d_tail"], eur_full / r["eur_trunc_m3"] - 1, places=12)
        self.assertEqual(np.sign(r["revision_log"]), np.sign(eur_full - r["eur_trunc_m3"]))


class TestPadBootstrap(unittest.TestCase):
    def test_weighted_quantile_equals_expanded_sample(self):
        r = np.random.default_rng(3)
        v = np.sort(r.normal(size=7))
        w = r.integers(0, 4, size=(50, 7))
        got = hc.weighted_linear_quantile(v, w, 0.5)
        for k in range(50):
            sample = np.repeat(v, w[k])
            exp = np.quantile(sample, 0.5, method="linear") if len(sample) else np.nan
            self.assertTrue((np.isnan(got[k]) and np.isnan(exp)) or abs(got[k] - exp) < 1e-12)

    def test_pads_move_together_and_reproducible(self):
        lr = np.array([0.1, 0.1, -0.2, np.nan])
        f = np.array([110.0, 110.0, 80.0, 50.0])
        a = np.array([100.0, 100.0, 100.0, 0.0])
        pads = np.array([1, 1, 2, 3])
        m1, g1 = hc.pad_bootstrap(lr, f, a, pads, 200, np.random.default_rng(5))
        m2, g2 = hc.pad_bootstrap(lr, f, a, pads, 200, np.random.default_rng(5))
        np.testing.assert_array_equal(m1, m2)
        np.testing.assert_array_equal(g1, g2)
        # Pad 1's two wells are always drawn together, so a median can only be one of these values.
        allowed = {0.1, -0.2, (0.1 - 0.2) / 2}
        self.assertTrue(all(np.isnan(x) or any(abs(x - y) < 1e-12 for y in allowed) for x in m1))


class TestPads(unittest.TestCase):
    def test_chain_and_order_independence(self):
        # Three wells 60 m apart in a line (one pad through chaining) and one far away.
        lat = np.array([-38.0, -38.0, -38.0, -38.5])
        dlon = 60.0 / (111_320.0 * np.cos(np.radians(38.0)))
        lon = np.array([-68.0, -68.0 + dlon, -68.0 + 2 * dlon, -68.0])
        ids = np.array([30, 10, 20, 40])
        pads = hc.pad_clusters(ids, lon, lat, 100.0)
        np.testing.assert_array_equal(pads, [10, 10, 10, 40])
        order = np.array([3, 2, 1, 0])
        np.testing.assert_array_equal(hc.pad_clusters(ids[order], lon[order], lat[order], 100.0), pads[order])


if __name__ == "__main__":
    unittest.main()
