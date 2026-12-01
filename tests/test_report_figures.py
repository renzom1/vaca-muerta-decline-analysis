"""Tests for src/report_figures.py: row selection from the saved stage 5 CSV (no database, no plotting)."""

import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import report_figures as rf  # noqa: E402


def pct_frame(groups, skip=None, dup=None) -> pd.DataFrame:
    rows = []
    for sens, pop in (("base", "base"), ("Dmin 0.05", "base"), ("base", "all_fitted")):
        for g in list(groups) + [rf.ALL]:
            for m in rf.METRICS:
                if (sens, pop, g, m) == skip:
                    continue
                p50 = 1000.0 * (len(rows) + 1)
                rows.append({"sensitivity": sens, "population": pop, "group": g, "metric": m, "wells": 30,
                             "excluded_lateral_unverified": None, "median_lateral_m": 2500.0,
                             "P50": p50, "P50_lo": p50 * 0.9, "P50_hi": p50 * 1.1})
    if dup is not None:
        rows.append(next(r for r in rows if (r["sensitivity"], r["population"], r["group"], r["metric"]) == dup))
    return pd.DataFrame(rows)


class TestSelectRows(unittest.TestCase):
    def test_picks_only_base_rows_one_per_group_and_metric(self):
        sel = rf.select_rows(pct_frame(["a", "b", "Other"]), ["a", "b", "Other"])
        self.assertEqual(len(sel), 4 * 2)
        self.assertTrue(sel.sensitivity.eq("base").all() and sel.population.eq("base").all())

    def test_missing_group_row_raises(self):
        pct = pct_frame(["a", "b"], skip=("base", "base", "b", "eur_m3"))
        with self.assertRaises(ValueError):
            rf.select_rows(pct, ["a", "b"])

    def test_duplicated_row_raises(self):
        pct = pct_frame(["a"], dup=("base", "base", "a", "eur_per_1000m_m3"))
        with self.assertRaises(ValueError):
            rf.select_rows(pct, ["a"])

    def test_unknown_group_raises(self):
        with self.assertRaises(ValueError):
            rf.select_rows(pct_frame(["a", "z"]), ["a"])

    def test_order_all_areas_first_other_last_then_by_p50(self):
        pct = pct_frame(["a", "b", "Other"])
        sel = rf.select_rows(pct, ["a", "b", "Other"])
        order = rf.plot_order(sel)
        self.assertEqual(order[0], rf.ALL)
        self.assertEqual(order[-1], "Other")
        per_m = sel.loc[sel.metric.eq(rf.METRICS[0])].set_index("group").P50
        self.assertGreaterEqual(per_m[order[1]], per_m[order[2]])


if __name__ == "__main__":
    unittest.main()
