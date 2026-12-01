"""Tests for the stage 5 orchestration in src/type_curves.py: groups (5.16), populations
(5.15, 5.19) and the own-population / common-set ratios of the sensitivities (5.15 rule 5)."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import eur  # noqa: E402
import type_curves as tc  # noqa: E402


def frame(n_by_area: dict, accepted_share: float = 1.0, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows, w = [], 1
    for area, n in n_by_area.items():
        for k in range(n):
            rows.append({"idpozo": w, "areapermisoconcesion_norm": area, "accepted": k < round(n * accepted_share),
                         "flag_b0_no_terminal_decline": False, "eur_per_1000m_m3": float(rng.uniform(2e4, 1e5)),
                         "longitud_rama_horizontal_m": 2500.0})
            w += 1
    return pd.DataFrame(rows)


class TestGroupMap(unittest.TestCase):
    def test_minimum_counts_accepted_wells_only_and_loma_campana_first(self):
        df = frame({"loma campana": 30, "area big": 40, "area exact": 25, "area small": 24})
        df.loc[df.areapermisoconcesion_norm.eq("area big") & (df.idpozo % 2 == 0), "accepted"] = False  # 20 accepted
        mapping, groups = tc.group_map(df, 25)
        self.assertEqual(groups, ["loma campana", "area exact", tc.OTHER])  # 25 qualifies, 24 and 20 accepted do not
        self.assertEqual(mapping, {"loma campana": "loma campana", "area exact": "area exact"})

    def test_membership_is_fixed_from_the_base(self):
        base = frame({"a": 30, "b": 10})
        mapping, _ = tc.group_map(base, 25)
        # A variant with more wells in "b" (e.g. GOR 900 entrants) keeps "b" in Other: groups are not recomputed.
        variant = frame({"a": 30, "b": 40})
        flags = pd.Series(False, index=variant.idpozo)
        g = tc.with_group(variant, mapping, flags)
        self.assertTrue((g.loc[g.areapermisoconcesion_norm.eq("b"), "group"] == tc.OTHER).all())
        self.assertTrue((g.loc[g.areapermisoconcesion_norm.eq("a"), "group"] == "a").all())

    def test_missing_lateral_flag_fails_loudly(self):
        df = frame({"a": 3})
        with self.assertRaises(tc.fit.CheckFailed):
            tc.with_group(df, {"a": "a"}, pd.Series(False, index=[1, 2]))


class TestPopulationMasks(unittest.TestCase):
    def test_populations(self):
        df = pd.DataFrame({"idpozo": [1, 2, 3, 4, 5], "accepted": [True, True, True, False, False],
                           "flag_b0_no_terminal_decline": [False, True, False, True, False],
                           tc.FLAG: [False, False, True, False, True]})
        m = tc.population_masks(df)
        self.assertEqual(list(m), list(tc.POPULATIONS))
        self.assertEqual(list(df.idpozo[m["base"]]), [1, 2, 3])
        self.assertEqual(list(df.idpozo[m["all_fitted"]]), [1, 2, 3, 4, 5])
        self.assertEqual(list(df.idpozo[m["base_without_b0"]]), [1, 3])
        self.assertEqual(list(df.idpozo[m["base_without_lateral_flag"]]), [1, 2])


class TestSensitivityRatios(unittest.TestCase):
    def setUp(self):
        base = frame({"a": 30, "b": 30}, seed=1)
        base["group"] = base.areapermisoconcesion_norm
        base[tc.FLAG] = False
        base.loc[base.idpozo.eq(7), tc.FLAG] = True       # lateral unverified: out of both sides
        base.loc[base.idpozo.eq(7), "eur_per_1000m_m3"] = 9e9
        var = base.copy()
        var["eur_per_1000m_m3"] = base.eur_per_1000m_m3 * 1.1
        var.loc[var.idpozo.eq(3), "accepted"] = False       # accepted in base, rejected in variant: leaves
        base.loc[base.idpozo.eq(40), "accepted"] = False     # rejected in base, accepted in variant: enters
        self.base, self.var = base, var
        self.groups = ["a", "b", tc.OTHER]

    def rows(self, grp, lab="P50"):
        r = tc.sensitivity_ratios(self.base, self.var, self.groups, "test")
        return r.loc[r.population.eq("base") & r.group.eq(grp) & r.percentile.eq(lab)].iloc[0]

    def test_common_set_isolates_the_model_change(self):
        for grp in ("a", tc.ALL):
            for lab in eur.PERCENTILE_LABELS:
                self.assertAlmostEqual(self.rows(grp, lab).ratio_common, 1.1, places=12)

    def test_counts_entering_leaving_common(self):
        r = self.rows(tc.ALL)
        n_base = int((self.base.accepted & ~self.base[tc.FLAG]).sum())
        self.assertEqual(r.wells_base, n_base)
        self.assertEqual(r.wells_leaving, 1)    # idpozo 3
        self.assertEqual(r.wells_entering, 1)   # idpozo 40
        self.assertEqual(r.wells_common, n_base - 1)
        self.assertEqual(r.wells_variant, n_base)

    def test_own_population_reflects_population_change(self):
        r = self.rows("a")
        b = self.base.loc[self.base.group.eq("a") & self.base.accepted & ~self.base[tc.FLAG], "eur_per_1000m_m3"]
        v = self.var.loc[self.var.group.eq("a") & self.var.accepted & ~self.var[tc.FLAG], "eur_per_1000m_m3"]
        self.assertAlmostEqual(r.ratio_own, np.quantile(v, 0.5) / np.quantile(b, 0.5), places=12)
        self.assertEqual(r.excluded_lateral_unverified, "7")

    def test_lateral_unverified_never_enters_a_ratio(self):
        r = self.rows("a", "P10")
        self.assertLess(r.base_own, 1e6)  # the 9e9 value of idpozo 7 is not in the percentile


if __name__ == "__main__":
    unittest.main()
