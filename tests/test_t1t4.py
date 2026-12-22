"""fix-t1t4 tests (layer 1, no HSPICE): M-23 telescopic follower step search and status N (slew not measurable), M-24 current-pin fine pass.
Known circuits (da/tso/fco cards) must not take the new paths."""
import json
import unittest
from unittest import mock

from common import ROOT, TestCase

import agent as A
import cardgen as CG
import diagnose as D
import guards as G
import methods as M
import provenance as PV

BASE = ROOT / "validation/tech/baseline"


class Cfg:
    def __init__(self, card):
        self.card, self.circ = card, {"subckt": "x"}
        self.lg = mock.Mock()
        self.lg.info = self.lg.warn = lambda *a, **k: None


def tel_card():
    return {"id": "T1x", "bias": {"vdd": 1.0, "vss": 0.0, "vcm": 0.82}, "icmr": [0.7, 0.94], "out_range": [0.25, 1.0],
            "auto": {}, "_type": "tel"}


def agent_for(card, ty="tel"):
    ag = A.Agent.__new__(A.Agent)
    ag.pl, ag.card, ag.subckt = Cfg(card), card, "x"
    ag.pl.lg = mock.Mock()
    return ag


def result(vl, vh, steer, worst_mV, bad=True):
    probs = ["the input pair is not fully switched during the rise edge (off-side device keeps %d%% of I_tail): not slew-limited, make the step larger" % round(100 * steer)] if bad else []
    return {"p": {"vl": vl, "vh": vh}, "vals": {"pair_steer": steer, "slewrate": 3e7}, "problems": probs,
            "obs": {"margin": {"worst_mV": worst_mV, "worst_device": "m5", "devices": 9}}}


class Window(unittest.TestCase):
    def test_tel_bounds_ignore_icmr_known_do_not(self):
        c = tel_card()
        with mock.patch.object(M, "_topo_type", return_value="tel"):
            sb = M.slew_bounds(c)
        self.assertEqual((sb["vl_s"], sb["vh_s"]), (0.7, 0.94))      # suggested step: the old ICMR window
        self.assertEqual((sb["vl_min"], sb["vh_max"]), (0.25, 1.0))  # legal bounds: output range ^ rails
        with mock.patch.object(M, "_topo_type", return_value="fco"):
            sb = M.slew_bounds(c)
        self.assertEqual((sb["vl_min"], sb["vh_max"]), (0.7, 0.94))  # fco unchanged

    def test_known_cards_are_not_tel(self):
        import topo as T
        for n in ("DA90_golden", "TSO90", "FCO90"):
            self.assertNotEqual(T.classify(json.loads((BASE / f"{n}.card.json").read_text()))["type"], "tel", n)


class Search(unittest.TestCase):
    def run_search(self, evals, first):
        ag = agent_for(tel_card())
        it = iter(evals) if isinstance(evals, list) else None
        # a list of results is handed out in order; a function builds the result from the step it is asked for
        ag.evaluate = (lambda wd, tid, params: next(it)) if isinstance(evals, list) else (lambda wd, tid, params: evals(params["vl"], params["vh"]))
        with mock.patch.object(M, "_topo_type", return_value="tel"):
            return ag.slew_tel(None, first), ag

    def test_step_found_larger_than_icmr(self):
        first = result(0.7, 0.94, 0.41, 120)
        r, _ = self.run_search([result(0.67, 0.97, 0.3, 110), result(0.62, 1.0, 0.1, 90, bad=False)], first)
        self.assertEqual(r["problems"], [])
        self.assertNotIn("slew_unmeasurable", r["obs"])
        self.assertIn("tel_step_search", r["obs"])

    def test_n_when_window_ends(self):
        first = result(0.7, 0.94, 0.41, 120)
        r, _ = self.run_search(lambda vl, vh: result(vl, vh, 0.35, 100), first)   # every legal step keeps 35 % in the off-side device
        un = r["obs"]["slew_unmeasurable"]
        self.assertEqual((un["vl"], un["vh"]), (0.25, 1.0))   # the search ended at the legal bounds (output range ^ rails)
        self.assertEqual(un["offside_pct"], 35.0)
        self.assertIn("slew cannot be measured: the input window (0.75 V) does not switch the pair fully (the off side keeps 35 % of I_tail)", un["reason"])

    def test_n_when_next_step_leaves_saturation(self):
        first = result(0.7, 0.94, 0.41, 120)
        r, _ = self.run_search([result(0.67, 0.97, 0.38, 20)], first)   # 20 mV < 50 mV: illegal, search stops, last legal = first
        self.assertEqual(r["obs"]["slew_unmeasurable"]["window_V"], 0.24)

    def test_other_problem_stays_failure(self):
        first = result(0.7, 0.94, 0.05, 120, bad=False)
        first["problems"] = ["fall slew rate 3e+07 V/s is only 0.87x I_tail/C_out,tot: the step is not current-limited (make the step larger)"]
        self.assertFalse(A.Agent.pair_not_switched(first))

    def test_illegal_default_with_steer_is_n(self):
        first = result(0.7, 0.94, 0.42, -75)
        r, _ = self.run_search([], first)
        self.assertIn("slew_unmeasurable", r["obs"])


class Status(unittest.TestCase):
    def test_status_and_letter(self):
        rows = PV.analysis_summary.__code__.co_consts   # the status expression is in the module source
        src = open(ROOT / "engine/provenance.py").read()
        self.assertIn("'unmeasurable' if test.get('unmeasurable')", src)
        for f in ("validation/e2e_v1/collect.py", "validation/night_1221/make_report.py"):
            self.assertIn('"unmeasurable": "N"', open(ROOT / f).read())

    def test_diagnosis_cause(self):
        t = {"measures": {}, "errors": [], "unmeasurable": {"reason": "slew cannot be measured: the input window (0.24 V) does not switch the pair fully (the off side keeps 41 % of I_tail)",
                                                           "window_V": 0.24, "offside_pct": 41.0, "why": "x"}}
        self.assertIn(("slew", "unmeasurable"), D._groups_of({}, "tran_slew", t))
        C = D._menu_slew({"card": {}}, "tran_slew", t)
        c = next(x for x in C if x["id"] == "slew_window_too_narrow")
        self.assertTrue(c["eligible"])
        self.assertIn("Razavi", c["source"])
        self.assertIn("0.24", c["text_tr"])
        ids = [x["id"] for x in D._menu_slew({"card": {}}, "tran_slew", {"measures": {}, "errors": ["fall slew rate 1 V/s is only 0.5x x: y"]})]
        self.assertNotIn("slew_window_too_narrow", ids)   # a plain failure keeps its old menu


class FineI(unittest.TestCase):
    def run_pass(self, pins, score):
        class S:
            ibias = {p: ("sink", 20e-6) for p in pins}
        calls = []
        def fake(tag):
            calls.append(tag)
            return score({p: S.ibias[p][1] for p in pins})
        with mock.patch.object(CG, "run_vcm_sweep", side_effect=lambda S_, tag, *a, **k: tag), mock.patch.object(CG, "_best_margin", side_effect=lambda tag: fake(tag)):
            CG._fine_ibias_pass(S, pins, [], {}, [])
        return {p: S.ibias[p][1] for p in pins}, calls

    def test_not_run_when_margin_ok(self):
        v, calls = self.run_pass(["ibn", "ibp"], lambda i: 0.08)
        self.assertEqual((v, len(calls)), ({"ibn": 20e-6, "ibp": 20e-6}, 1))

    def test_joint_search_moves_both(self):
        good = lambda i: 0.06 if abs(i["ibn"] - 10e-6) < 1e-7 and abs(i["ibp"] - 10e-6) < 1e-7 else (0.034 if i["ibn"] == 20e-6 and i["ibp"] == 20e-6 else -0.1)
        v, calls = self.run_pass(["ibn", "ibp"], good)
        self.assertAlmostEqual(v["ibn"], 10e-6, delta=1e-8)
        self.assertAlmostEqual(v["ibp"], 10e-6, delta=1e-8)
        self.assertEqual(len(calls), 1 + 81 - 1)

    def test_restored_when_still_triode(self):
        v, _ = self.run_pass(["ibn", "ibp"], lambda i: -0.01 if i["ibn"] == 20e-6 and i["ibp"] == 20e-6 else -0.3)
        self.assertEqual(v, {"ibn": 20e-6, "ibp": 20e-6})

    def test_single_pin_grid_is_half_to_double(self):
        seen = []
        v, calls = self.run_pass(["ibn"], lambda i: seen.append(i["ibn"]) or 0.01)
        self.assertEqual(len(calls), 9)
        self.assertAlmostEqual(min(seen) / 20e-6, 0.5, 3)
        self.assertAlmostEqual(max(seen) / 20e-6, 2.0, 3)
        self.assertEqual(v, {"ibn": 20e-6})   # nothing better: coarse pick


if __name__ == "__main__":
    unittest.main()
