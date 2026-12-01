"""Tests of the SQL rules (decisions 1, 5.1-5.3, 5.7, 5.19) on a small synthetic database
built by the real sql/ files (tests/sql_harness.py).

Each well is constructed to sit exactly on one rule's edge: a gap of 23 vs 24 months,
tef at exactly half the days, a tied peak rate, three fracture jobs, the GOR window and
GOR undetermined, the lateral-unverified flag, and the first-failing reason of the funnel.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sql_harness as h  # noqa: E402

T = h.T_MONTH
FAR = 0.01  # degrees of longitude between unrelated wells (~870 m): never on the same pad


def q0_for(i: int) -> float:
    """Distinct initial rates, so the robust SD of the lateral flag (5.19) is never 0."""
    return 120.0 + 7.0 * (i % 9)


def build():
    prod, frac = [], []
    job = [0]

    def add(idpozo, series, lateral=2500.0, starts=(date(2015, 11, 10),), x=None, y=-38.5, **kw):
        prod.extend(h.production_rows(idpozo, series, x=-68.0 - FAR * (idpozo - 1000) if x is None else x, y=y, **kw))
        for s in starts:
            job[0] += 1
            frac.append(h.fracture_row(job[0], idpozo, s, lateral))

    def gap_well(idpozo, gap_months, keep_zero_rows):
        before = h.decline_series(date(2016, 1, 1), date(2018, 12, 1), q0=q0_for(idpozo))
        restart = h.month_add(date(2018, 12, 1), gap_months + 1)
        gap = [(m, 0.0, 0.0, 0.0) for m in h.months(date(2019, 1, 1), h.month_add(restart, -1))] if keep_zero_rows else []
        after = [(m, round(40.0 * h.days_in(m), 3), round(6.0 * h.days_in(m), 3), h.days_in(m))
                 for m in h.months(restart, T)]
        add(idpozo, before + gap + after)

    # 5.3 rule 6: a gap of 23 months does not cut; 24 does. 1001 reports the gap as zero rows,
    # 1002 has no rows at all in its gap (a missing month is part of a gap too).
    gap_well(1001, 23, keep_zero_rows=True)
    gap_well(1002, 24, keep_zero_rows=False)

    # 5.3 rule 4: tef at exactly half the days is usable; just below is not.
    s = h.decline_series(date(2020, 1, 1), T, q0=q0_for(3))
    s = [(m, o, g, 15.0 if m == date(2021, 4, 1) else 14.9 if m == date(2021, 6, 1) else t) for m, o, g, t in s]
    add(1003, s)

    # 5.3 rule 5: two months tie on the peak rate; the earlier one starts the fit.
    s = h.decline_series(date(2020, 1, 1), T, q0=q0_for(4))
    tied = {date(2020, 3, 1): 300.0, date(2020, 4, 1): 250.0, date(2020, 5, 1): 300.0}
    s = [(m, round(tied[m] * t, 3), g, t) if m in tied else (m, o, g, t) for m, o, g, t in s]
    add(1004, s)

    # 5.1 rule 4: three jobs; the second is the first more than 180 days after the first job.
    add(1005, h.decline_series(date(2019, 3, 1), T, q0=q0_for(5)),
        starts=(date(2019, 1, 10), date(2019, 9, 1), date(2022, 3, 1)))
    # Two jobs 111 days apart: not a re-frac.
    add(1006, h.decline_series(date(2019, 3, 1), T, q0=q0_for(6)), starts=(date(2019, 1, 10), date(2019, 5, 1)))

    # 5.2: GOR over the first 6 PRODUCING months of usable history.
    def gor_well(idpozo, gor, first=date(2020, 1, 1), inject_gap=False):
        # First 6 producing months: 1,000 m3 oil and `gor` thousand m3 gas each, so the window GOR is
        # exactly `gor` m3/m3. Later months decline from a higher rate (the peak comes after the window).
        s, n_prod = [], 0
        for k, m in enumerate(h.months(first, T)):
            dim = h.days_in(m)
            if inject_gap and k == 3:  # shut-in month inside the window, with a lot of gas: not in the window
                s.append((m, 0.0, 99_999.0, 0.0))
            elif n_prod < 6:
                s.append((m, 1000.0, gor, dim))
                n_prod += 1
            else:
                oil = round(q0_for(idpozo) * 0.97 ** n_prod * dim, 3)
                s.append((m, oil, round(oil * 5.0, 3), dim))  # GOR 5,000 after the window: must not count
                n_prod += 1
        add(idpozo, s)

    gor_well(1010, 588.0)                                          # exactly at the threshold: oil window
    gor_well(1011, 600.0)                                          # above: gas window
    gor_well(1012, 150.0, first=date(2026, 4, 1))                  # 5 producing months: undetermined
    gor_well(1013, 150.0, inject_gap=True)                         # gas of a shut-in month is not in the window

    # Funnel: first failing step and its reason.
    base = h.decline_series(date(2020, 1, 1), T, q0=130.0, gor_m3_per_m3=5000.0)  # gas window too
    add(1020, base, starts=())                                     # no Adjunto IV record -> step 4
    add(1021, base, lateral=0.0)                                   # lateral 0 -> step 4
    add(1022, base, lateral=400.0)                                 # below 500 m -> step 4
    add(1023, base, sub_tipo="TIGHT")                              # -> step 2, not SHALE
    add(1024, base, sub_tipo=None)                                 # -> step 2, all rows NULL (5.7)
    add(1025, base, formacion="los molles")                        # -> step 1
    add(1026, h.decline_series(date(2012, 6, 1), T, q0=130.0))     # -> step 3, starts before 2013

    # 5.19: a pad of six normal wells (lateral 2,600 m) within ~50 m of each other.
    x0, y0 = -69.5, -38.0
    for k in range(6):
        add(1030 + k, h.decline_series(date(2020, 1, 1), T, q0=q0_for(k)), lateral=2600.0, x=x0 + 0.0001 * k, y=y0)
    # extreme oil, lateral far below the pad median: flagged
    add(1036, h.decline_series(date(2020, 1, 1), T, q0=1500.0), lateral=1100.0, x=x0 + 0.0003, y=y0 + 0.0001)
    # extreme oil, lateral like the pad: not flagged (strong well, lateral not contradicted)
    add(1037, h.decline_series(date(2020, 1, 1), T, q0=1500.0), lateral=2600.0, x=x0 + 0.0004, y=y0 + 0.0001)
    # short lateral, oil proportional to it: not flagged (lateral short, oil per 1,000 m normal)
    add(1038, h.decline_series(date(2020, 1, 1), T, q0=63.0), lateral=1100.0, x=x0 + 0.0002, y=y0 + 0.0002)
    return h.build_db(prod, frac)


class TestSQLRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = build()

    def one(self, sql, *args):
        return self.con.execute(sql, list(args)).fetchone()

    # ---- 5.3 rule 6: long shut-in
    def test_gap_of_23_months_does_not_cut(self):
        n = self.one("SELECT shutin_months FROM well_shutin_episode WHERE idpozo = 1001")[0]
        self.assertEqual(n, 23)
        has, end, reason = self.one("SELECT has_long_shutin, usable_history_end_month, usable_history_end_reason "
                                    "FROM well_history WHERE idpozo = 1001")
        self.assertFalse(has)
        self.assertEqual(end, T)
        self.assertEqual(reason, "T (5.5)")

    def test_gap_of_24_months_cuts_before_the_gap(self):
        n = self.one("SELECT shutin_months FROM well_shutin_episode WHERE idpozo = 1002")[0]
        self.assertEqual(n, 24)
        has, end, reason = self.one("SELECT has_long_shutin, usable_history_end_month, usable_history_end_reason "
                                    "FROM well_history WHERE idpozo = 1002")
        self.assertTrue(has)
        self.assertEqual(end, date(2018, 12, 1))
        self.assertEqual(reason, "long shut-in (5.3)")
        step, why = self.one("SELECT exclusion_step, exclusion_reason FROM well_universe WHERE idpozo = 1002")
        self.assertEqual((step, why), (7, "long shut-in in usable history (5.3)"))

    # ---- 5.3 rule 4: tef fraction
    def test_tef_exactly_half_is_usable_and_below_is_not(self):
        rows = dict((m, (u, r)) for m, u, r in self.con.execute(
            "SELECT period_month, is_fit_usable, fit_exclusion_reason FROM well_month_fit WHERE idpozo = 1003 "
            "AND period_month IN (DATE '2021-04-01', DATE '2021-06-01')").fetchall())
        self.assertEqual(rows[date(2021, 4, 1)], (True, None))
        self.assertEqual(rows[date(2021, 6, 1)], (False, "tef below minimum fraction"))

    # ---- 5.3 rule 5: tied peak
    def test_tied_peak_starts_at_the_earlier_month(self):
        start, k, rate = self.one("SELECT fit_start_month, fit_start_producing_month_number, peak_oil_rate_m3_per_day "
                                  "FROM well_history WHERE idpozo = 1004")
        self.assertEqual(start, date(2020, 3, 1))
        self.assertEqual(k, 3)
        self.assertAlmostEqual(rate, 300.0)

    # ---- 5.1 rule 4: re-frac
    def test_refrac_cut_at_first_job_more_than_gap_after_first(self):
        cut, end, reason = self.one("SELECT refrac_cut, usable_history_end_month, usable_history_end_reason "
                                    "FROM well_history WHERE idpozo = 1005")
        self.assertTrue(cut)
        self.assertEqual(end, date(2019, 8, 1))  # month before the 2019-09-01 job, not before the 2022 one
        self.assertEqual(reason, "re-frac (5.1)")
        later = self.one("SELECT later_job_start FROM fracture_per_well WHERE idpozo = 1005")[0]
        self.assertEqual(later, date(2019, 9, 1))

    def test_jobs_within_gap_are_not_a_refrac(self):
        cut, end = self.one("SELECT refrac_cut, usable_history_end_month FROM well_history WHERE idpozo = 1006")
        self.assertFalse(cut)
        self.assertEqual(end, T)
        self.assertIsNone(self.one("SELECT later_job_start FROM fracture_per_well WHERE idpozo = 1006")[0])

    def test_rule_c_keeps_the_earliest_job(self):
        n, start = self.one("SELECT n_fracture_rows, fecha_inicio_fractura FROM fracture_per_well WHERE idpozo = 1005")
        self.assertEqual((n, start), (3, date(2019, 1, 10)))

    # ---- 5.2: GOR
    def test_gor_at_threshold_is_oil_window(self):
        gor, ok = self.one("SELECT gor_window_m3_per_m3, pass_oil_window FROM well_universe WHERE idpozo = 1010")
        self.assertEqual(gor, 588.0)
        self.assertTrue(ok)

    def test_gor_above_threshold_is_gas_window(self):
        step, why = self.one("SELECT exclusion_step, exclusion_reason FROM well_universe WHERE idpozo = 1011")
        self.assertEqual((step, why), (5, "gas window (GOR above threshold)"))

    def test_fewer_than_six_producing_months_is_undetermined(self):
        gor, step, why = self.one("SELECT gor_window_m3_per_m3, exclusion_step, exclusion_reason "
                                  "FROM well_universe WHERE idpozo = 1012")
        self.assertIsNone(gor)
        self.assertEqual(step, 5)
        self.assertTrue(why.startswith("GOR undetermined"))

    def test_gor_window_counts_producing_months_only(self):
        gor, ok = self.one("SELECT gor_window_m3_per_m3, pass_oil_window FROM well_universe WHERE idpozo = 1013")
        self.assertAlmostEqual(gor, 150.0)
        self.assertTrue(ok)

    # ---- funnel: first failing step
    def test_first_failing_reason(self):
        got = dict((w, (s, r)) for w, s, r in self.con.execute(
            "SELECT idpozo, exclusion_step, exclusion_reason FROM well_universe "
            "WHERE idpozo BETWEEN 1020 AND 1026").fetchall())
        self.assertEqual(got[1020], (4, "no Adjunto IV record"))
        self.assertEqual(got[1021], (4, "lateral = 0"))
        self.assertEqual(got[1022], (4, "lateral below minimum"))
        self.assertEqual(got[1023], (2, "not SHALE"))
        self.assertEqual(got[1024], (2, "sub_tipo_recurso NULL"))
        self.assertEqual(got[1025], (1, "not Vaca Muerta"))
        self.assertEqual(got[1026], (3, "first producing month before 2013"))

    def test_funnel_reconciles(self):
        rows = self.con.execute("SELECT wells_in, wells_excluded, wells_out FROM universe_funnel "
                                "ORDER BY step_number").fetchall()
        for prev, cur in zip(rows, rows[1:]):
            self.assertEqual(cur[0], prev[2])
            self.assertEqual(cur[2], cur[0] - cur[1])

    # ---- 5.19: lateral unverified
    def test_lateral_flag(self):
        flags = dict(self.con.execute("SELECT idpozo, flag_lateral_unverified FROM well_lateral_flag "
                                      "WHERE idpozo BETWEEN 1030 AND 1038").fetchall())
        self.assertTrue(flags[1036])
        self.assertFalse(flags[1037])
        self.assertFalse(flags[1038])
        self.assertFalse(any(flags[w] for w in range(1030, 1036)))
        z37, ratio37 = self.one("SELECT robust_z_log_oil_per_1000m, lateral_over_pad_median FROM well_lateral_flag "
                                "WHERE idpozo = 1037")
        self.assertGreater(z37, 3)       # condition 1 holds ...
        self.assertGreaterEqual(ratio37, 0.6)  # ... but the lateral is consistent with its pad
        z38, ratio38 = self.one("SELECT robust_z_log_oil_per_1000m, lateral_over_pad_median FROM well_lateral_flag "
                                "WHERE idpozo = 1038")
        self.assertLess(ratio38, 0.6)    # condition 2 holds ...
        self.assertLess(z38, 3)          # ... but its oil per 1,000 m is ordinary
        self.assertEqual(self.con.execute("SELECT count(*) FROM well_lateral_flag WHERE flag_lateral_unverified")
                         .fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
