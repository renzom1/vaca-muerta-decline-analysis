"""Unit tests for src/arps.py (modified hyperbolic Arps). Run from the repository root:

    .venv\\Scripts\\python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

import numpy as np
from scipy.integrate import quad

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import arps  # noqa: E402

QI, DI, B, DMIN = 150.0, 2.0, 1.2, arps.nominal_from_effective(0.08)


class TestArps(unittest.TestCase):
    def test_rate_at_zero_is_qi(self):
        self.assertAlmostEqual(float(arps.rate_m3_per_day(0.0, QI, DI, B, DMIN)), QI)

    def test_switch_is_continuous_in_rate_and_decline(self):
        t_sw = arps.switch_time_years(DI, B, DMIN)
        eps = 1e-7
        q_lo = arps.rate_m3_per_day(t_sw - eps, QI, DI, B, DMIN)
        q_hi = arps.rate_m3_per_day(t_sw + eps, QI, DI, B, DMIN)
        self.assertAlmostEqual(float(q_lo), float(q_hi), places=5)
        # Instantaneous decline -dlnq/dt equals d_min on both sides of the switch.
        h = 1e-5
        for t in (t_sw - 10 * h, t_sw + 10 * h):
            d = -(np.log(arps.rate_m3_per_day(t + h, QI, DI, B, DMIN))
                  - np.log(arps.rate_m3_per_day(t - h, QI, DI, B, DMIN))) / (2 * h)
            self.assertAlmostEqual(float(d), DMIN, places=3)

    def test_decline_after_switch_is_d_min(self):
        t_sw = arps.switch_time_years(DI, B, DMIN)
        q1 = arps.rate_m3_per_day(t_sw + 1.0, QI, DI, B, DMIN)
        q2 = arps.rate_m3_per_day(t_sw + 2.0, QI, DI, B, DMIN)
        self.assertAlmostEqual(float(np.log(q1 / q2)), DMIN, places=9)

    def test_cumulative_matches_numeric_integral(self):
        for b in (0.0, 0.5, 1.0, 1.2, 2.0):
            for t in (0.5, 5.0, 30.0):
                expected = quad(lambda x: float(arps.rate_m3_per_day(x, QI, DI, b, DMIN)), 0, t, limit=200)[0]
                got = float(arps.cumulative_m3(t, QI, DI, b, DMIN)) / arps.DAYS_PER_YEAR
                self.assertAlmostEqual(got, expected, delta=1e-6 * max(expected, 1.0), msg=f"b={b}, t={t}")

    def test_eur_is_finite_for_b_above_one(self):
        # The exponential tail keeps the volume finite even with b = 2.
        v100 = float(arps.cumulative_m3(100.0, QI, DI, 2.0, DMIN))
        v1000 = float(arps.cumulative_m3(1000.0, QI, DI, 2.0, DMIN))
        self.assertLess(v1000 - v100, 0.01 * v100 + v100 * np.exp(-DMIN * 100))

    def test_initial_decline_below_d_min_is_exponential_at_di(self):
        di = 0.5 * DMIN
        q = arps.rate_m3_per_day(3.0, QI, di, B, DMIN)
        self.assertAlmostEqual(float(q), QI * np.exp(-di * 3.0), places=9)

    def test_b_zero_is_exponential(self):
        q = arps.rate_m3_per_day(1.5, QI, DI, 0.0, DMIN)
        self.assertAlmostEqual(float(q), QI * np.exp(-DI * 1.5), places=9)

    def test_time_to_rate_inverts_rate(self):
        for b in (0.0, 0.8, 1.5):
            for q_lim in (100.0, 5.0, 0.5):
                t = arps.time_to_rate_years(q_lim, QI, DI, b, DMIN)
                self.assertAlmostEqual(float(arps.rate_m3_per_day(t, QI, DI, b, DMIN)), q_lim, places=6)

    def test_forecast_stops_at_economic_limit(self):
        t_lim = arps.time_to_rate_years(1.0, QI, DI, B, DMIN)
        full = arps.forecast_volume_m3(0, 100, QI, DI, B, DMIN, q_limit_m3_per_day=1.0)
        to_limit = float(arps.cumulative_m3(t_lim, QI, DI, B, DMIN))
        self.assertAlmostEqual(full, to_limit, places=6)

    def test_effective_nominal_round_trip(self):
        self.assertAlmostEqual(arps.effective_from_nominal(arps.nominal_from_effective(0.08)), 0.08)


if __name__ == "__main__":
    unittest.main()
