"""v5.7 WP06: PSRR on both rails (copy T in ac_rejection), report rows and the worse-rail diagnostic. No HSPICE."""
import sys
import unittest

from common import ROOT, TestCase  # noqa: F401
import methods as M
import report as R

sys.path.insert(0, str(ROOT / "validation/unseen2"))
sys.path.insert(0, str(ROOT / "validation/diag"))
import bench_rows as BR  # noqa: E402
import diff_explain as D  # noqa: E402

PINS = {"vdd": "supply_pos", "vinn": "input_neg", "vinp": "input_pos", "vout": "output", "vss": "supply_neg", "ib": "bias_current"}


def card(vss=0.0, pin=True):
    roles = {p: r for p, r in PINS.items() if pin or p != "vss"}
    c = {"pins": list(roles), "roles": roles, "bias": {"vdd": 0.6 if vss else 1.8, "vss": vss, "vcm": 0.0, "cl": 1e-12, "ibias": 1e-5}, "icmr": [0, 1], "auto": {}}
    if not pin: c["vss_ground"] = True
    return c


def build(c, servo=True):
    return M.build("psrr", c, "dut", {"servo": servo})[0]


class Deck(TestCase):
    def test_copy_t_drives_the_negative_rail(self):
        body, meas = build(card(-0.6))
        self.assertIn("vss_t vss_t 0 dc -0.6 ac 1", body.splitlines())
        xt = next(x for x in body.splitlines() if x.startswith("xt "))
        self.assertIn("vss_t", xt.split())
        self.assertIn("ib_ib_t ib_ib_t vss_t dc 1e-05", body.splitlines())
        self.assertIn(".meas ac psrr param='ad_db-avdd_db'", meas)          # the old definition is unchanged
        self.assertIn(".meas ac psrr_worst_db param='min(psrr_vdd_db,psrr_vss_db)'", meas)
        self.assertIn(".meas ac psrr_vss_db param='ad_db-avss_db'", meas)

    def test_rail_not_a_pin(self):
        body, meas = build(card(pin=False))
        self.assertNotIn("_t ", body)
        self.assertNotIn("psrr_vss_db", meas)
        self.assertIn("psrr_vdd_db", meas)
        self.assertFalse(M.vss_is_pin(card(pin=False)))

    def test_added_lines_are_all_declared(self):
        body, meas = build(card())
        new = (body + "\n" + meas).splitlines()
        old = [x for x in new if not (x.startswith(("vdd_t ", "vss_t ", "vcm_t ", "vp_t ", "vn_t ", "lfb_t ", "cfb_t ", "cl_t ", "ib_ib_t ", "xt "))
                                      or (x.startswith(".meas ac ") and x.split()[2] in M.RAIL_MEAS))]
        decl = D.load_declared(ROOT / "validation/diag/declared_changes/v5.7.yaml")
        ch = D.diff_deck("\n".join(old), "\n".join(new))
        self.assertTrue(ch)
        self.assertEqual([n for _, o, n in ch if not D.declared_line(decl, "x__psrr.asm.sp", o, n)], [])

    def test_failed_rail_measure_does_not_fail_the_test(self):
        got, failed = M.clean_optional({"psrr": 40.0, "psrr_worst_db": 0.0}, ["avss_db", "psrr_vss_db"])
        self.assertEqual((got, failed), ({"psrr": 40.0}, []))


class Report(TestCase):
    def data(self, psrr):
        return R.build({"meta": {"name": "x", "time": "t", "version": "v", "run": "r", "llm": "off"}, "tests": {"psrr": psrr}, "metrics": {"psrr": 80.0}, "analyses": []})

    def test_both_rails_and_worst(self):
        d = self.data({"measures": {"psrr": 80.0, "psrr_vdd_db": 80.0, "psrr_vss_db": 70.0, "psrr_worst_db": 70.0}})
        self.assertEqual([r["code"] for r in d["second_measures"]], ["psrr_vdd_db", "psrr_vss_db", "psrr_worst_db"])
        self.assertIn("70.00 dB", R.render(d))

    def test_null_with_reason(self):
        d = self.data({"measures": {"psrr": 80.0, "psrr_vdd_db": 80.0}, "psrr_vss": {"psrr_vss_db": None, "reason": M.VSS_NO_PIN}})
        r = next(x for x in d["second_measures"] if x["code"] == "psrr_vss_db")
        self.assertIsNone(r["raw"]); self.assertIn("rail not a pin", r["text"])


class Bench(TestCase):
    REF = {"key": {"psrr_db": 76.65}, "how": {"psrr_db": "min over supplies of -(dcpsrp, dcpsrn)"}}

    def test_worst_rail_row(self):
        rec = {"tests": {"psrr": {"measures": {"psrr_vdd_db": 84.45, "psrr_vss_db": 77.0, "psrr_worst_db": 77.0}}}}
        self.assertEqual(BR.psrr_worst(self.REF, rec)["status"], "IN")
        self.assertEqual(BR.psrr_worst(self.REF, None)["status"], "NOT-MEASURED")
        self.assertIsNone(BR.psrr_worst({"key": {"psrr_db": 1}, "how": {"psrr_db": "VDD ripple"}}, rec))


if __name__ == "__main__":
    unittest.main()
