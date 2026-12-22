"""M-20: user VCM outside the safe range. Warning in report.md whatever the outcome, diagnosis cause ranked first, second measurement at the script VCM
(the same in the LLM and the no-LLM path), nothing changes inside the range. Layer 1, no HSPICE, no LLM."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import common  # noqa: F401
import diagnose as D
import methods as M
import pipeline as P


def card(user=True, vcm=1.75, search=1.15, icmr=(0.91 - 0.047, 1.38 + 0.047)):
    """icmr 0.863..1.427 -> safe range (10 % per side) 0.919..1.371 (round to 3)."""
    a = {"vcm_source": "user" if user else "search", "triode_devices_at_vcm": ["m1"] if user else []}
    if user:
        a["vcm_check"] = {"vcm": vcm, "vcm_from_search": search}
    return {"agent": True, "roles": {}, "pins": [], "icmr": list(icmr), "bias": {"vdd": 1.8, "vcm": vcm, "cl": 1e-12}, "auto": a}


def failed_tests():
    return {"ac_loop": {"measures": {}, "errors": ["failed .meas: ugf, ph, phase_margin"], "warnings": []},
            "tran_slew": {"measures": {}, "errors": ["slew rate could not be measured"], "warnings": []}}


def ok_tests():
    return {"ac_loop": {"measures": {"gain": 60.0, "phase_margin": 65.0}, "errors": [], "warnings": []},
            "tran_slew": {"measures": {"slewrate": 1.2e7}, "errors": [], "warnings": []}}


class Lg:
    def __getattr__(self, n):
        return lambda *a, **k: None


def pipe(tmp, c, llm=False, tests=None):
    p = object.__new__(P.Pipeline)
    p.run, p.card, p.lg = Path(tmp), c, Lg()
    p.job = {"name": "t"}
    p.tech = {"label": "SKY130", "simulator": "hspice", "vdd": 1.8}
    p.corner, p.circ, p.ctx = "TT", {"file": "x.sp", "subckt": "t3"}, {"llm": {"url": "http://u"} if llm else {}, "rag": {"detdecks": "agent"}, "topology": {"label": "TSO", "id": "TSO90"}}
    p.analyses = {t: {} for t in M.VCM_DEPENDENT}
    return p


def cand(tests, passed):
    return {"candidate": 0, "metrics": {}, "issues": [] if passed else ["x"], "tests": tests, "rules_passed": passed, "filled": {},
            "stimulus": {"testbenches": []}, "measure": {"measurements": []}}


class SafeVcm(unittest.TestCase):
    def test_outside_gives_search_value_clamped(self):
        self.assertEqual(M.safe_vcm(card())[0], 1.15)
        self.assertEqual(M.safe_vcm(card(search=2.5))[0], M._vcm_script_range(card())[1])   # clamped into the safe range
        self.assertEqual(M.safe_card(card())["bias"]["vcm"], 1.15)
        self.assertEqual(M.user_vcm(M.safe_card(card())), None)

    def test_inside_or_no_user_gives_none(self):
        self.assertIsNone(M.safe_vcm(card(vcm=1.1)))
        self.assertIsNone(M.safe_vcm(card(user=False)))
        self.assertIsNone(M.safe_card(card(user=False)))

    def test_all_six_tests_listed(self):
        self.assertEqual(set(M.VCM_DEPENDENT), {"ac_loop", "cmrr", "psrr", "offset", "power_area", "tran_slew"})


class Diagnosis(unittest.TestCase):
    def test_ranked_first_when_failed(self):
        ctx = {"tests": failed_tests(), "card": card(), "run_errors": [], "measured": False}
        bl = D.build_menus(ctx)
        self.assertTrue(bl)
        for b in bl:
            self.assertEqual(b["ranking"][0], "vcm_outside_safe_range")
        top = next(c for c in bl[0]["menu"] if c["id"] == "vcm_outside_safe_range")
        self.assertIn("5.2 p.186", top["source"])
        self.assertIn("p.186", top["text_tr"])

    def test_own_block_when_no_group_claims(self):
        ctx = {"tests": {"cmrr": {"measures": {}, "errors": ["cmrr 3 outside 20..140 dB"], "warnings": []}}, "card": card(), "run_errors": [], "measured": True}
        bl = D.build_menus(ctx)
        self.assertEqual(bl[0]["group"], "vcm")
        self.assertEqual(bl[0]["ranking"][0], "vcm_outside_safe_range")

    def test_not_eligible_when_nothing_failed(self):
        c = card(); c["auto"]["triode_devices_at_vcm"] = []
        ctx = {"tests": ok_tests(), "card": c, "run_errors": [], "measured": True}
        self.assertEqual(D.build_menus(ctx), [])

    def test_inside_range_no_such_cause(self):
        ctx = {"tests": failed_tests(), "card": card(vcm=1.1), "run_errors": [], "measured": False}
        for b in D.build_menus(ctx):
            self.assertNotIn("vcm_outside_safe_range", [c["id"] for c in b["menu"]])

    def test_llm_not_asked_when_cause_first(self):
        ask = mock.Mock()
        res = D.analyze({"tests": failed_tests(), "card": card(), "run_errors": [], "measured": False}, llm=("u", "m"), ask=ask)
        ask.assert_not_called()
        self.assertEqual(res["diagnoses"][0]["chosen"], "vcm_outside_safe_range")

    def test_observation_even_when_not_measured(self):
        res = D.analyze({"tests": {}, "card": card(), "run_errors": [], "measured": False})
        self.assertEqual([o["id"] for o in res["observations"]], ["obs_vcm_user_range"])
        self.assertIn("5.2 p.186", res["observations"][0]["source"])
        self.assertIn("outside the safe range", "\n".join(D.render(res)[1]))


class Report(unittest.TestCase):
    def report(self, c, cands, winner, safe=None, llm=False):
        with tempfile.TemporaryDirectory() as t:
            p = pipe(t, c, llm)
            p.safe_run = safe
            p.diagnose = lambda win, extra_errors=(), write=True: D.render(D.analyze({"tests": (win or {}).get("tests") or getattr(p, "_vcm_fail_tests", None) or {}, "card": c,
                                                                                      "run_errors": list(extra_errors), "measured": bool(win), "vcm_safe": safe}))
            ver = {"winner": winner, "flags": [], "spec": []}
            with mock.patch("provenance.analysis_summary", return_value={"candidates": [{"candidate": 0, "sources": dict(model_written=0, copied_suggestion=0, agent_plan=0, recovered=6, unknown=0)}], "analyses": []}):
                p.stage_report(ver, cands)
            return (Path(t) / "report.md").read_text()

    def test_warning_on_success(self):
        md = self.report(card(), [cand(ok_tests(), True)], 0)
        self.assertIn("**Warning (VCM):**", md)
        self.assertLess(md.index("Warning (VCM)"), md.index("## Analysis sources"))
        self.assertIn("outside the safe range", md.split("## Design observations")[1])

    def test_warning_on_partial_fail(self):
        t = ok_tests(); t["tran_slew"] = failed_tests()["tran_slew"]
        md = self.report(card(), [cand(t, True)], 0)
        self.assertIn("**Warning (VCM):**", md)

    def test_warning_and_diagnosis_on_total_fail(self):
        md = self.report(card(), [cand(failed_tests(), False)], None)
        self.assertIn("**Warning (VCM):**", md)
        self.assertIn("`vcm_outside_safe_range`", md.split("## Diagnosis")[1].split("**Ranking:**")[0] + md.split("**Ranking:**")[1][:40])
        self.assertIn("outside the safe range", md.split("## Design observations")[1])

    def test_inside_range_report_has_no_vcm_text(self):
        md = self.report(card(vcm=1.1), [cand(ok_tests(), True)], 0)
        self.assertNotIn("Warning (VCM)", md)
        self.assertNotIn("Safe VCM", md)

    def test_safe_section_both_result_sets(self):
        safe = {"vcm": 1.15, "how": "x", "source": "s", "user_vcm": 1.75, "safe_range": [0.919, 1.371], "tests_planned": ["ac_loop", "tran_slew"], "metrics": {}, "issues": [], "tests": ok_tests()}
        t = failed_tests(); t["ac_loop"] = ok_tests()["ac_loop"]
        md = self.report(card(), [cand(t, True)], 0, safe)
        self.assertIn("## Measurement at the safe VCM (1.15 V, chosen by tMAGE)", md)
        self.assertIn("Slew was not measurable at the user VCM (1.75 V); at the safe VCM (1.15 V) it measured 12 V/µs and passed the checks.", md)
        self.assertIn("AC gain / phase margin: gain 60 dB, PM 65° at the user VCM (1.75 V), gain 60 dB, PM 65° at the safe VCM (1.15 V); both passed the checks.", md)


class SecondRun(unittest.TestCase):
    def run_safe(self, c, llm):
        import agent
        with tempfile.TemporaryDirectory() as t:
            p = pipe(t, c, llm)
            p.copy_includes = lambda wd: None
            seen = {}

            def fake(self_, wd, ids):
                seen["vcm"] = self_.card["bias"]["vcm"]; seen["src"] = self_.card["auto"]["vcm_source"]; seen["ids"] = list(ids)
                return {i: {"final": {"vals": {"gain": 1.0}, "problems": [], "obs": {}}, "source": "agent_default", "plan": None, "rounds": 0, "history": []} for i in ids}
            with mock.patch.object(agent.Agent, "run_defaults", fake):
                p.vcm_safe_run()
            return p.safe_run, seen, c

    def test_runs_only_outside_and_same_in_both_paths(self):
        a, sa, ca = self.run_safe(card(), llm=False)
        b, sb, _ = self.run_safe(card(), llm=True)
        self.assertEqual((a["vcm"], sa["vcm"]), (1.15, 1.15))
        self.assertEqual((a["vcm"], sa), (b["vcm"], sb))
        self.assertEqual(set(sa["ids"]), set(M.VCM_DEPENDENT))
        self.assertEqual(ca["bias"]["vcm"], 1.75)   # the user's card is untouched
        self.assertEqual(a["user_vcm"], 1.75)

    def test_no_second_run_inside_or_without_user(self):
        for c in (card(vcm=1.1), card(user=False)):
            r, seen, _ = self.run_safe(c, llm=False)
            self.assertIsNone(r)
            self.assertEqual(seen, {})


if __name__ == "__main__":
    unittest.main()
