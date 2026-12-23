"""engA (M-22 servo rail rule, series-resistor current pins, fine bias pass, bias info line, M-20 report cleanup). Layer 1, no HSPICE, no LLM."""
import math
import unittest
from unittest import mock

import common  # noqa: F401
import cardgen as CG
import diagnose as D
import methods as M

CARD = {"bias": {"vdd": 1.2, "vss": 0.0, "vcm": 0.6}, "roles": {"ibn": "bias_current", "ibp": "bias_current"}}


class Servo(unittest.TestCase):
    def test_rail_means_servo(self):
        o = {"ad_plain": 20.0, "dc_out_plain": 1.19}   # saturated loop reads a low "gain"
        self.assertTrue(M.plain_at_rail(o, CARD))
        self.assertTrue(M.default_servo(o, CARD))
        self.assertEqual(M.servo_gain_problems({"servo": True}, o, CARD), [])
        self.assertTrue(M.servo_gain_problems({"servo": False}, o, CARD))

    def test_inside_rail_old_rule(self):
        for ad, want in ((70.0, False), (40.0, False)):   # R61: inside the linear range the plain method holds whatever the gain (no 60 dB switch)
            o = {"ad_plain": ad, "dc_out_plain": 0.6}
            self.assertEqual(M.default_servo(o, CARD), want)
            self.assertEqual(bool(M.servo_gain_problems({"servo": not want}, o, CARD)), True)
            self.assertEqual(M.servo_gain_problems({"servo": want}, o, CARD), [])
        self.assertFalse(M.default_servo({}, CARD))

    def test_cmrr_rule(self):
        v = {"ad_db": 60.0, "acm_db": -20.0, "cmrr": 80.0}
        o = {"ad_plain": 20.0, "dc_out_plain": 0.05}
        self.assertEqual([b for b in M.validate("cmrr", v, {"servo": True}, CARD, o) if "plain" in b], [])
        self.assertTrue([b for b in M.validate("cmrr", v, {"servo": False}, CARD, o) if "rail" in b])

    def test_same_rail_constant(self):
        self.assertEqual((D.RAIL_LO, D.RAIL_HI), (M.RAIL_LO, M.RAIL_HI))


class N:
    def __init__(self, n, g, d, t="n"):
        self.name, self.g, self.d, self.typ = n, g, d, t


class SeriesR(unittest.TestCase):
    def test_diode_behind_resistor(self):
        mos = [N("m1", "x", "x"), N("m2", "o", "o"), N("m3", "ibp", "ibp", "p")]
        pas = [{"kind": "r", "nodes": ["ibn", "x"]}, {"kind": "r", "nodes": ["x", "vdd"]}]
        self.assertEqual([m.name for m in CG.current_pin_diodes(mos, pas, "ibn")], ["m1"])
        self.assertEqual([m.name for m in CG.current_pin_diodes(mos, pas, "ibp")], ["m3"])
        self.assertEqual(CG.current_pin_diodes(mos, [], "ibn"), [])   # no resistor: still rejected
        self.assertEqual(CG.current_pin_diodes([N("m9", "vdd", "vdd")], [{"kind": "r", "nodes": ["ibn", "vdd"]}], "ibn"), [])  # never through a rail
        # R67: a supply pin with another name (vdda) is a rail through the card roles, not through a literal name list
        mos2 = [N("m9", "vdda", "vdda")]
        pas2 = [{"kind": "r", "nodes": ["ibn", "vdda"]}]
        self.assertEqual([m.name for m in CG.current_pin_diodes(mos2, pas2, "ibn")], ["m9"])   # no rail info: walked through (old behaviour)
        self.assertEqual(CG.current_pin_diodes(mos2, pas2, "ibn", CG.role_rails({"vdda": "supply_pos", "vss": "supply_neg"})), [])

    def test_per_pin_current(self):
        c = {"bias": {"ibias": {"ibn": 1e-5, "ibp": 2e-5}}, "bias_current_dirs": {"ibn": "source", "ibp": "sink"}}
        self.assertEqual((M.ibias_of(c, "ibn"), M.ibias_dir(c, "ibn"), M.ibias_dir(c, "ibp")), (1e-5, "source", "sink"))
        self.assertEqual(M.ibias_of({"bias": {"ibias": 3e-5}}, "x"), 3e-5)


class FineBias(unittest.TestCase):
    def run_pass(self, scores):
        class S: vss, vdd, vbias = 0.0, 1.2, {"ibn": 0.9}
        calls = []
        def fake(tag):
            calls.append(tag)
            return scores(S.vbias["ibn"], tag)
        with mock.patch.object(CG, "run_vcm_sweep", side_effect=lambda S_, tag, *a, **k: tag), mock.patch.object(CG, "_best_margin", side_effect=lambda tag: fake(tag)):
            CG._fine_bias_pass(S, ["ibn"], [], {}, [])
        return S.vbias["ibn"], calls

    def test_not_run_when_margin_ok(self):
        v, calls = self.run_pass(lambda v, t: 0.08)
        self.assertEqual((v, len(calls)), (0.9, 1))   # one check sweep, value untouched

    def test_moves_to_best(self):
        v, calls = self.run_pass(lambda v, t: 0.01 if abs(v - 0.9) < 1e-9 else (0.07 if abs(v - 0.82) < 1e-6 else 0.0))
        self.assertAlmostEqual(v, 0.82, 3)


    def test_kept_coarse_when_still_triode(self):
        v, calls = self.run_pass(lambda v, t: -0.3 if abs(v - 0.9) < 1e-9 else -0.1)
        self.assertEqual(v, 0.9)   # improved but still negative: coarse pick restored


class IbiasGrid(unittest.TestCase):
    """R65: the 5..320 uA octave grid grows by one octave while the pick sits on its edge (absolute limits IBIAS_MIN..IBIAS_MAX)."""
    def run_search(self, width):
        class A:
            mos, pas, roles = [N("m1", "ibn", "ibn")], [], {"ibn": "bias_current"}
        class S:
            ibias = {"ibn": ("sink", 20e-6)}
        scanned = []
        def fake_icmr(res):
            i = S.ibias["ibn"][1]
            scanned.append(i)
            return dict(ok=True, nfail=0, width=width(i), lo=0.2, hi=0.2 + width(i))
        sweep = lambda *a, **k: [{"v": 0.5, "fails": [], "info": {"m1": {"vgs": 0.52, "vth": 0.4}}}]
        with mock.patch.object(CG, "run_vcm_sweep", side_effect=sweep), mock.patch.object(CG, "find_icmr", side_effect=fake_icmr), \
                mock.patch.object(CG, "_fine_ibias_pass"):
            CG.search_ibias(S, A, [], {}, [])
        return S.ibias["ibn"][1], scanned

    def test_inner_peak_is_unchanged(self):
        i, scanned = self.run_search(lambda i: 1.0 - abs(math.log2(i / 20e-6)) * 0.1)
        self.assertEqual((i, len(scanned)), (20e-6, 7))   # old grid, no extension

    def test_low_edge_extends_down_to_the_limit(self):
        i, scanned = self.run_search(lambda i: 1.0 - abs(math.log2(i / 0.3125e-6)) * 0.1)
        self.assertAlmostEqual(i, 0.3125e-6, delta=1e-12)
        self.assertGreaterEqual(min(scanned), CG.IBIAS_MIN)

    def test_high_edge_stops_at_the_upper_limit(self):
        i, scanned = self.run_search(lambda i: math.log2(i / 1e-9) * 0.2)
        self.assertEqual(i, 640e-6)
        self.assertLessEqual(max(scanned), CG.IBIAS_MAX)

    def test_low_limit(self):
        i, scanned = self.run_search(lambda i: -math.log2(i / 1e-9) * 0.2)
        self.assertAlmostEqual(i, 5e-6 / 32, delta=1e-12)
        self.assertGreaterEqual(min(scanned), CG.IBIAS_MIN)


class InfoAndReport(unittest.TestCase):
    def test_info(self):
        c = {"bias_source": {"ibn": "search", "vb": "user"}, "roles": {"ibn": "bias_current", "vb": "bias_voltage"}, "bias": {"ibias": 1e-5, "vbias": {"vb": 0.5}}}
        t = D.bias_search_info(c)
        self.assertEqual(len(t), 1)
        self.assertIn("ibn = 10 uA", t[0])
        self.assertNotIn("vb =", t[0])
        self.assertEqual(D.bias_search_info({"bias_source": {"a": "user"}}), [])

    def mk(self):
        vc = D._cause("vcm_outside_safe_range", "T", [], [], {}, ["r"], "src", "vcm text")
        oth = D._other("x")
        other_run = dict(group="hspice", kind="fail", problem_tr="run", tests=["run"], trigger=["e"], menu=[oth], ranking=["other"], chosen="other",
                         provenance={"source": "script_ranking", "attempts": 0, "reasons": []}, explanation_tr="o")
        t = dict(group="sat", kind="fail", problem_tr="test", tests=["ac_loop"], trigger=["e"], menu=[vc, oth], ranking=["vcm_outside_safe_range", "other"],
                 chosen="vcm_outside_safe_range", provenance={"source": "script_ranking", "attempts": 0, "reasons": []}, explanation_tr="vcm text")
        return {"diagnoses": [other_run, t], "observations": [], "obs_provenance": {"source": "script_ranking"}, "measured": True, "info": ["The bias was found by the tMAGE card search: x"]}

    def test_vcm_once_and_other_last(self):
        res = self.mk()
        res["diagnoses"].sort(key=lambda d: d["tests"] == ["run"] and d["chosen"] == "other")
        self.assertEqual(res["diagnoses"][-1]["tests"], ["run"])
        D_, _ = D.render(res)
        txt = "\n".join(D_)
        self.assertEqual(txt.count("`vcm_outside_safe_range`"), 1)
        self.assertIn("## Info", txt)
        self.assertLess(txt.index("outside the safe range"), txt.index("### test"))


if __name__ == "__main__":
    unittest.main()
