"""v5.7 WP05: second slew measures (sr_peak, sr_1090, t_half_step), their isolation from the slew verdict, the report table and the bench-definition row. No HSPICE."""
import re
import sys
import unittest

from common import ROOT, TestCase  # noqa: F401
import methods as M
import report as R

sys.path.insert(0, str(ROOT / "validation/unseen2"))
sys.path.insert(0, str(ROOT / "validation/diag"))
import bench_rows as BR  # noqa: E402
import diff_explain as D  # noqa: E402

CARD = {"pins": ["vdd", "vinn", "vinp", "vout", "vss"], "roles": {"vdd": "supply_pos", "vinn": "input_neg", "vinp": "input_pos", "vout": "output", "vss": "supply_neg"},
        "bias": {"vdd": 1.8, "vss": 0.0, "vcm": 0.9, "cl": 1e-12}, "icmr": [0.6, 1.2], "topology": "x", "auto": {}}


def lines(vl=0.6, vh=1.2):
    body, meas = M.build("tran_slew", CARD, "dut", {"vl": vl, "vh": vh})[0]
    return meas.splitlines()


def names(ls):
    return [x.split()[2] for x in ls if x.startswith(".meas tran ")]


class Deck(TestCase):
    def test_second_measures_are_added_and_headline_unchanged(self):
        ls = lines()
        self.assertIn(".meas tran slewrate param='min(sr_rise,sr_fall)'", ls)
        self.assertIn(".meas tran sr_peak param='min(sr_rise,sr_fall)'", ls)
        self.assertIn(".meas tran lv10 param='(lv20)-((lv80)-(lv20))/6'", ls)
        self.assertIn(".meas tran t50in_r when v(vin)=0.9 rise=1", ls)
        self.assertEqual(len(names(ls)), len(set(names(ls))))
        self.assertTrue(set(M.SR_SECOND + M.SR_HELPERS) <= set(names(ls)))

    def test_levels_10_50_90_from_20_80(self):
        lo, hi = 0.2, 1.4
        a, b = lo + 0.2 * (hi - lo), lo + 0.8 * (hi - lo)
        for got, want in ((a - (b - a) / 6, lo + 0.1 * (hi - lo)), (b + (b - a) / 6, lo + 0.9 * (hi - lo)), (0.5 * (a + b), 0.5 * (lo + hi))):
            self.assertAlmostEqual(got, want)

    def test_rail_deck_uses_the_rail_input_mid(self):
        meas = M.build_slew_rail(CARD, "dut", {"vdd": 1.8, "vl": 0.6, "vh": 1.2, "cl": 1e-12}, (0.0, 1.8))[1]
        self.assertIn(".meas tran t50in_r when v(vin)=0.9 rise=1", meas)

    def test_added_lines_are_all_declared_for_the_gate(self):
        new = lines()
        old = [x for x in new if not (x.startswith(".meas tran ") and x.split()[2] in M.OPTIONAL_MEAS)]
        decl = D.load_declared(ROOT / "validation/diag/declared_changes/v5.7.yaml")
        d8 = D.load_declared(ROOT / "validation/diag/declared_changes/v5.8.yaml")
        decl["decks"] = list(decl.get("decks") or []) + list(d8.get("decks") or [])
        ch = D.diff_deck("\n".join(old), "\n".join(new))
        self.assertTrue(ch)
        self.assertEqual([n for _, o, n in ch if not D.declared_line(decl, "x__tran_slew.sp", o, n)], [])


class Optional(TestCase):
    def test_failed_second_measure_does_not_fail_the_slew(self):
        vals = {"slewrate": 1e6, "sr_1090_rise": 0.0, "sr_1090": 0.0, "t90": 1.0, "f90": 1.0, "f10": 2.0, "sr_1090_fall": 3.0}
        got, failed = M.clean_optional(vals, ["t10", "sr_1090", "t80"])
        self.assertEqual(failed, ["t80"])
        self.assertEqual(sorted(got), ["f10", "f90", "slewrate", "sr_1090_fall", "t90"])

    def test_old_values_untouched(self):
        v = {"slewrate": 1.0, "t20": 2.0}
        self.assertEqual(M.clean_optional(v, ["t80"]), (v, ["t80"]))


class Report(TestCase):
    def data(self, ms):
        return R.build({"meta": {"name": "x", "time": "t", "version": "v", "run": "r", "llm": "off"}, "tests": {"tran_slew": {"measures": ms}}, "metrics": {}, "analyses": []})

    def test_second_table_only_when_measured_and_not_in_llm_input(self):
        d = self.data({"slewrate": 2e6, "sr_peak": 2e6, "sr_1090": 1.5e6, "t_half_step": 1e-7})
        self.assertEqual([r["code"] for r in d["second_measures"]], ["sr_peak", "sr_1090", "t_half_step"])
        self.assertFalse({"sr_1090", "sr_peak"} & {r["code"] for r in d["measurements"]})
        text = R.render(d)
        self.assertIn("Second definitions", text); self.assertIn("AN-1516", text); self.assertIn("1.5 V/µs", text)
        self.assertNotIn("sr_1090", str(R.compact(d)))
        self.assertNotIn("second_measures", self.data({"slewrate": 2e6}))


class Bench(TestCase):
    REF = {"conditions": {"vdd": 1.8}, "key": {"sr_v_per_us": 0.5}, "how": {"sr_v_per_us": "sr = 0.1 V / time from step edge to 0.4 V (half of the 0.3->0.5 V step) in us"}}

    def test_rate_from_half_step_time(self):
        rec = {"tests": {"tran_slew": {"measures": {"t_half_step": 2e-7, "vout_hi": 1.2, "vout_lo": 0.6}}}}
        r = BR.sr_bench(self.REF, rec)
        self.assertAlmostEqual(r["key_step_v"], 0.2); self.assertTrue(r["small_step"])
        self.assertAlmostEqual(r["bench_rate_v_per_us"], 0.5); self.assertEqual(r["status"], "IN")
        self.assertAlmostEqual(r["tmage_step_v"], 0.6)
        self.assertIn("post-hoc", BR.sr_bench_table({"c": r}, "test"))

    def test_no_measure_or_no_step(self):
        self.assertEqual(BR.sr_bench(self.REF, None)["status"], "NOT-MEASURED")
        self.assertIsNone(BR.sr_bench({"key": {"sr_v_per_us": 1.0}, "how": {"sr_v_per_us": "max slope"}}, None))


if __name__ == "__main__":
    unittest.main()
