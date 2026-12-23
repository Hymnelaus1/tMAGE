"""v5.3 item 3: noise / swing arithmetic, spec pass/fail, report rows, spec failures as recommendation items. Layer 1, no HSPICE."""
import json
import math
import unittest

from common import ROOT, TestCase  # noqa: F401
import extras as EX
import specs as SP
import recommend as REC
import report as RP
from test_report import INP

NOISE = {"status": "measured", "measures": {"noise_f1_hz": 1e3, "noise_f2_hz": 1e6, "noise_f1": 4.0e-7, "noise_f2": 1.4e-8, "noise_band_lo_hz": 1.0, "noise_band_hi_hz": 1e5, "noise_int": 4.4e-5,
                                          "noise_floor": 6.7e-9, "noise_floor_f_hz": 1e8, "noise_corner_hz": 3.6e6, "noise_thermal_est": 6.6e-9, "noise_thermal_ratio": 1.01},
         "checks": [{"name": "thermal floor vs book estimate", "value": 1.01, "ok": True, "text": "ratio 1.01", "source": EX.SRC_NOISE}]}
SWING = {"status": "measured", "measures": {"swing": 0.45, "out_lo": 0.5, "out_hi": 0.95, "gain_mid": -0.96, "vdd": 1.2, "vss": 0.0, "tol": 0.1, "est_hi": 0.949, "est_hi_devs": ["m4"], "est_hi_diff": -0.001,
                                           "est_lo": 0.457, "est_lo_devs": ["m6"], "est_lo_diff": 0.038}, "checks": []}


class Specs(TestCase):
    def test_pass_fail_not_measured_margin(self):
        sc = SP.evaluate({"gain_db_min": 60, "pm_deg_min": 45, "noise_1k_nv_max": 200, "swing_v_min": 0.6, "power_uw_max": 100},
                         {"gain": 36.5, "phase_margin": 86.6}, {}, {"noise": NOISE, "swing": {"status": "not_measured", "reason": "x"}})
        by = {r["key"]: r for r in sc["rows"]}
        self.assertEqual(by["gain_db_min"]["status"], "fail")
        self.assertAlmostEqual(by["gain_db_min"]["margin"], -23.5)
        self.assertEqual(by["pm_deg_min"]["status"], "pass")
        self.assertEqual(by["noise_1k_nv_max"]["status"], "fail")   # 400 nV > 200 nV
        self.assertAlmostEqual(by["noise_1k_nv_max"]["margin"], 200e-9 - 400e-9)
        self.assertEqual(by["swing_v_min"]["status"], "not measured")
        self.assertEqual(by["swing_v_min"]["reason"], "x")
        self.assertEqual(by["power_uw_max"]["status"], "not measured")
        self.assertEqual((sc["pass"], sc["fail"], sc["not_measured"]), (1, 2, 2))

    def test_invalid_and_unknown_keys_listed(self):
        sc = SP.evaluate({"gain_db_min": "abc", "nonsense": 1}, {}, {}, None)
        self.assertEqual(sc["rows"], [])
        self.assertEqual({x["key"] for x in sc["invalid"]}, {"gain_db_min", "nonsense"})

    def test_boundary_is_pass_and_vos_uses_magnitude(self):
        sc = SP.evaluate({"gain_db_min": 60, "vos_mv_max": 5}, {"gain": 60.0, "vos": -3e-3}, {}, None)
        self.assertEqual([r["status"] for r in sc["rows"]], ["pass", "pass"])

    def test_load_order_ctx_job_env(self):
        self.assertEqual(SP.load({"specs": {"a": 1}}, {"specs": {"b": 2}}), {"a": 1})
        self.assertEqual(SP.load({}, {"specs": {"b": 2}}), {"b": 2})
        self.assertEqual(SP.load({}, {}), {} if not __import__("os").environ.get("TMAGE_SPECS") else SP.load({}, {}))


class Arithmetic(TestCase):
    def test_swing_window(self):
        rows = []
        for i in range(601):   # inverting gain -1 around vcm 0.9, saturating at 0.4 and 1.0
            vin = 0.9 - 1.2 + i * 0.004
            rows.append((vin, min(1.0, max(0.4, 1.8 - vin))))
        r = EX.swing_from_rows(rows, 0.0, 1.2)
        self.assertAlmostEqual(r["out_hi"], 1.0, delta=0.02)
        self.assertAlmostEqual(r["out_lo"], 0.4, delta=0.02)
        self.assertAlmostEqual(r["swing"], 0.6, delta=0.04)
        self.assertFalse(r["clipped"])

    def test_swing_loop_not_working(self):
        rows = [(i * 0.004, 0.0) for i in range(601)]
        self.assertIn("not near -1", EX.swing_from_rows(rows, 0.0, 1.2)["why"])

    def test_noise_table(self):
        rows = []
        for k in range(0, 90):
            f = 10 ** (k / 10.0)
            e2 = (6e-9) ** 2 * (1 + 1e6 / f)   # corner 1 MHz
            rows.append((f, math.sqrt(e2), 0.0))
        t = EX.analyse_noise_table(rows, 1e3, 1e8)
        self.assertAlmostEqual(t["floor"], 6e-9, delta=0.1e-9)
        self.assertAlmostEqual(t["corner"], 1e6, delta=2e5)
        self.assertAlmostEqual(t["slope"], -1.0, delta=0.02)

    def test_frequencies_follow_ugf(self):
        self.assertEqual(EX.noise_frequencies(None)[:2], (1e3, 1e6))
        self.assertEqual(EX.noise_frequencies(1e7)[1], 1e6)
        self.assertEqual(EX.noise_frequencies(3e5)[1], 1e4 if 3e5 / 3 < 1e5 else 1e5)
        self.assertEqual(EX.noise_frequencies(5e4)[2][1], 5e4)


def data(ex=None, specs=None):
    inp = json.loads(json.dumps(INP))
    inp["extras"], inp["user_specs"] = ex, specs
    return RP.build(inp)


class Report(TestCase):
    def test_no_extras_no_change_of_old_sections(self):
        d = data()
        md = RP.render(d)
        self.assertNotIn("Spec compliance", md)
        self.assertNotIn("Extra op-amp tests", md)

    def test_rows_summary_and_spec_table(self):
        d = data({"noise": NOISE, "swing": SWING}, {"gain_db_min": 60, "noise_1k_nv_max": 200, "swing_v_min": 0.3})
        md = RP.render(d)
        self.assertIn("Input noise density at 1 kHz", md)
        self.assertIn("## 4b. Spec compliance (script)", md)
        self.assertIn("| fail |", md)
        self.assertIn("| pass |", md)
        self.assertIn("Extra op-amp tests (noise, swing): 2 of 2 measured", md)
        self.assertNotRegex(md, r"\d[eE][+-]\d")
        self.assertEqual(md, RP.render(data({"noise": NOISE, "swing": SWING}, {"gain_db_min": 60, "noise_1k_nv_max": 200, "swing_v_min": 0.3})))   # deterministic

    def test_not_measured_says_why_and_never_stops(self):
        d = data({"noise": {"status": "not_measured", "reason": "no circuit card"}, "swing": SWING}, {"noise_1k_nv_max": 200})
        md = RP.render(d)
        self.assertIn("no circuit card", md)
        self.assertIn("not measured", md)
        self.assertEqual(d["spec_compliance"]["not_measured"], 1)

    def test_failed_spec_is_open_item_with_book_source(self):
        d = data({"noise": NOISE, "swing": SWING}, {"gain_db_min": 60, "noise_1k_nv_max": 200, "swing_v_min": 0.3})
        items = {i["item_id"]: i for i in d["recommendations"]["menu"]["items"]}
        spec_items = [i for i in items.values() if i["kind"] == "spec"]
        self.assertTrue(spec_items)
        for i in spec_items:
            self.assertTrue(i["cause_id"].startswith("spec_"))
            for f in i["fixes"]:
                self.assertTrue(f["source"])
        self.assertEqual(REC.check_shown(d["recommendations"]), [])
        # the passing spec (swing 0.45 >= 0.3) is not an item
        self.assertFalse([i for i in spec_items if "swing" in i["cause_id"]])

    def test_every_spec_cause_has_fix_rows_with_source(self):
        from specs import CAUSE
        for c in set(CAUSE.values()):
            self.assertIn(c, REC.FIX_TABLE)
            self.assertGreaterEqual(len(REC.FIX_TABLE[c]), 2)
            for f in REC.FIX_TABLE[c]:
                self.assertTrue(f["source"])


if __name__ == "__main__":
    unittest.main()


class SrBoundOneSource(TestCase):
    """R24: methods, timescale, textbook and report share one slew-ratio band; the numbers are unchanged."""
    def test_same_band_everywhere(self):
        import methods, timescale, textbook
        self.assertEqual(methods.SR_BOUND, (0.90, 1.2))
        self.assertIs(timescale.SR_BOUND, methods.SR_BOUND)
        self.assertIs(textbook.SLEW_BAND, methods.SR_BOUND)
        self.assertIs(RP.SR_BOUND, methods.SR_BOUND)
        self.assertEqual(timescale.SR_LOW, 0.90)
