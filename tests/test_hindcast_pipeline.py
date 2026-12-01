"""Stage 6 leakage test through the real pipeline path (decisions 5.9, 5.20).

Two synthetic databases are built by the real sql/ files (tests/sql_harness.py). They are
identical up to T - 12 and differ in every holdout month (2025-09 .. 2026-08): oil, gas and
tef are rewritten, months are shut in, and one well that was shut in at T - 12 restarts in
the holdout in one database only (which also gives it a long shut-in on full history).

The truncated inputs are read exactly as stage 6 reads them (hindcast_evidence.truncated_inputs:
well_history_asof(..., T - 12) in sql/13, then fit.read_points / fit.read_wells) and fitted with
fit.fit_one and the approved rules. Everything must be identical: rewriting the holdout changes
nothing that the hindcast fits see. (fit_well's cutoff_months, tested in test_hindcast.py, is not
the path the pipeline uses.)
"""

import sys
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sql_harness as h  # noqa: E402
import fit  # noqa: E402  (src on sys.path via sql_harness)
import fit_rules  # noqa: E402
import hindcast_evidence as ev  # noqa: E402

CUT = date(2025, 8, 1)          # T - 12
HOLDOUT_FIRST = date(2025, 9, 1)
# The universe flag in_hindcast is built on full history (a stated leak of eligibility, 5.9 and
# findings): it is the only column allowed to differ.
FULL_HISTORY_COLUMNS = ["in_hindcast"]


def wells_series(rewrite_holdout: bool):
    prod, frac = [], []
    for k, idpozo in enumerate(range(2001, 2006)):
        s = h.decline_series(date(2020, 1, 1), h.T_MONTH, q0=110.0 + 15.0 * k, d_per_month=0.03 + 0.005 * k)
        if rewrite_holdout:
            out = []
            for j, (m, o, g, t) in enumerate(s):
                if m >= HOLDOUT_FIRST:
                    if j % 4 == 0:
                        o, g, t = 0.0, 0.0, 0.0                       # shut in
                    else:
                        o, g, t = round(o * 3.0, 3), round(g * 7.0, 3), round(t * 0.6, 3)
                out.append((m, o, g, t))
            s = out
        prod += h.production_rows(idpozo, s, x=-68.0 - 0.01 * k)
        frac.append(h.fracture_row(idpozo, idpozo, date(2019, 11, 15)))
    # 2006: produces to 2023-06, shut in through T - 12; restarts in the holdout only when rewritten.
    s = h.decline_series(date(2020, 1, 1), date(2023, 6, 1), q0=140.0)
    for m in h.months(date(2023, 7, 1), h.T_MONTH):
        restart = rewrite_holdout and m >= date(2025, 10, 1)
        s.append((m, round(60.0 * h.days_in(m), 3) if restart else 0.0, 0.0, float(h.days_in(m)) if restart else 0.0))
    prod += h.production_rows(2006, s, x=-68.2)
    frac.append(h.fracture_row(2006, 2006, date(2019, 11, 15)))
    return prod, frac


class TestLeakageThroughPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = {}
        for tag in (False, True):
            con = h.build_db(*wells_series(tag))
            rules = fit_rules.load_rules(con)
            pts, wells = ev.truncated_inputs(con, CUT)
            full_wells = fit.read_wells(con, "well_history")
            history = con.execute("SELECT * FROM well_history ORDER BY idpozo").df()
            fits = {}
            for w in wells.itertuples(index=False):
                g = pts.loc[pts.idpozo == w.idpozo]
                fits[w.idpozo] = fit.fit_one((w.idpozo, g.t_months.to_numpy(), g.oil_rate_m3_per_day.to_numpy(),
                                              int(w.n_fit_usable_months), rules))
            cls.out[tag] = dict(pts=pts.reset_index(drop=True), wells=wells.reset_index(drop=True), fits=fits,
                                full_wells=full_wells, history=history)

    def test_the_rewrite_changes_full_history(self):
        """Sanity: the holdout rewrite is real (full-history inputs differ), so the test below can fail."""
        a, b = self.out[False]["full_wells"], self.out[True]["full_wells"]
        self.assertFalse(a.cum_oil_usable_m3.equals(b.cum_oil_usable_m3))
        ha = self.out[False]["history"].set_index("idpozo")
        hb = self.out[True]["history"].set_index("idpozo")
        self.assertFalse(bool(ha.loc[2006, "has_long_shutin"]))
        self.assertTrue(bool(hb.loc[2006, "has_long_shutin"]))   # restart after 27 months, in the holdout

    def test_truncated_points_identical(self):
        a, b = self.out[False]["pts"], self.out[True]["pts"]
        self.assertTrue((pd.to_datetime(a.period_month) <= pd.Timestamp(CUT)).all())
        pd.testing.assert_frame_equal(a, b, check_exact=True)

    def test_truncated_well_context_identical(self):
        a = self.out[False]["wells"].drop(columns=FULL_HISTORY_COLUMNS)
        b = self.out[True]["wells"].drop(columns=FULL_HISTORY_COLUMNS)
        self.assertEqual(sorted(a.idpozo), list(range(2001, 2007)))
        pd.testing.assert_frame_equal(a, b, check_exact=True)

    def test_truncated_fits_identical(self):
        fa, fb = self.out[False]["fits"], self.out[True]["fits"]
        self.assertEqual(fa.keys(), fb.keys())
        for w in fa:
            for k, v in fa[w].items():
                u = fb[w][k]
                if isinstance(v, float) and np.isnan(v):
                    self.assertTrue(np.isnan(u), f"{w} {k}")
                else:
                    self.assertEqual(v, u, f"{w} {k}")
        self.assertTrue(all(f["converged"] for f in fa.values()))


if __name__ == "__main__":
    unittest.main()
