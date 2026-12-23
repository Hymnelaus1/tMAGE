"""v5.2 fixes (docs/70): phase wrap / per-metric rejection, dual supply, user temperature from the job's temps field. Layer 1, no HSPICE."""
import types
import unittest

from common import ROOT, TestCase  # noqa: F401
import methods as M
import pipeline as PL
import report as RP


class RuleAuditCleanup(TestCase):
    def test_dead_constants_gone_and_labels(self):
        import timescale as TS
        import provenance as PV
        self.assertFalse(hasattr(M, "FOLLOW_TOL"))
        self.assertFalse(hasattr(TS, "K_EDGE"))
        self.assertEqual(TS.DECK_TEMP_C, PV.TEMP_C)   # the one deck temperature, not 27 C
        src = open(ROOT / "engine" / "methods.py").read()
        self.assertIn("Weste & Harris", src)
        self.assertIn("Ch.1 p.19", src)


class PhaseWrap(TestCase):
    def test_wrap_pm(self):
        self.assertAlmostEqual(M.wrap_pm(351.692), -8.308, places=3)   # rohinthram: 180 + (+171.692) wrapped past -180
        self.assertEqual(M.wrap_pm(78.6), 78.6)
        self.assertEqual(M.wrap_pm(-30.0), -30.0)
        self.assertEqual(M.wrap_pm(-200.0), -200.0)   # R74: unwrapped phase, a PM below -180 is genuine

    def test_unwrap_in_ac_decks_and_note(self):
        """R74: the PM decks carry .option unwrap; a genuinely negative PM stays negative and carries the Razavi p.439 note."""
        import json
        c = json.loads((ROOT / "knowledge/golden90/circuits/DA90.json").read_text())
        c["dut_file"] = str(ROOT / c["dut_file"])
        (body, meas), _ = M.build("ac_loop", c, c["subckt"], {})
        self.assertIn(".option unwrap", body)
        self.assertLess(body.index(".option unwrap"), body.index(".ac "))
        self.assertIn("p.418", M.PM_SRC)
        self.assertIn("p.439", M.PM_NOTE)
        vals = {"phase_margin": -8.3}
        self.assertIsNone(M.normalise_phase(vals, {}))
        self.assertEqual(vals["phase_margin"], -8.3)
        bad = M.validate("ac_loop", {"gain": 61.0, "bw": 1e4, "ugf": 1e8, "phase_margin": -8.3}, {"servo": True}, None, {})
        self.assertTrue(any("p.439" in b and "p.418" in b for b in bad), bad)

    def test_normalise_keeps_raw_in_obs(self):
        vals, obs = {"phase_margin": 351.692}, {}
        self.assertEqual(M.normalise_phase(vals, obs), 351.692)
        self.assertAlmostEqual(vals["phase_margin"], -8.308, places=3)
        self.assertEqual(obs["phase_wrap"]["raw_pm_deg"], 351.692)
        self.assertIn("Razavi 2e Sec. 10.3", obs["phase_wrap"]["source"])
        v2 = {"phase_margin": 60.0}
        self.assertIsNone(M.normalise_phase(v2, {}))

    def test_validate_names_negative_pm(self):
        vals = {"gain": 61.0, "bw": 1e4, "ugf": 1e8, "phase_margin": -8.3}
        bad = M.validate("ac_loop", vals, {"servo": True}, None, {"phase_wrap": {"raw_pm_deg": 351.7}})
        self.assertTrue(any("not positive" in b and "351.7" in b for b in bad), bad)


class PerMetric(TestCase):
    def _pl(self):
        warns = []
        return types.SimpleNamespace(lg=types.SimpleNamespace(warn=lambda m, **k: warns.append(m)), warns=warns)

    def test_pm_dropped_others_stay(self):
        s = self._pl()
        m = {"gain": 61.1, "ugf": 1.05e8, "phase_margin": -8.3, "slewrate": 1.69e8, "power": 5.7e-4, "cmrr": 41.6}
        rej = PL.Pipeline.prune_implausible(s, m)
        self.assertEqual(set(rej), {"phase_margin"})
        self.assertNotIn("phase_margin", m)
        self.assertEqual(set(m), {"gain", "ugf", "slewrate", "power", "cmrr"})
        self.assertIn("unstable", rej["phase_margin"])

    def test_gain_or_ugf_out_of_range_is_not_salvaged(self):
        s = self._pl()
        m = {"gain": 250.0, "phase_margin": 60.0, "slewrate": 1e7}
        self.assertEqual(PL.Pipeline.prune_implausible(s, m), {})
        self.assertIn("gain", m)
        self.assertTrue(PL.Pipeline.rules_check(types.SimpleNamespace(phys=[]), m))   # whole run still rejected

    def test_report_row_says_not_measured(self):
        inp = {"meta": {"name": "x", "time": "t", "version": "v", "run": "r", "llm": RP.SYSTEM_LABEL, "systematic_label": "s"}, "metrics": {"gain": 61.1},
               "rejected": {"phase_margin": "phase margin -8.3 deg is not positive"}, "rules": {"gain": [0, 140]}, "tests": {}, "analyses": []}
        d = RP.build(inp)
        row = next(r for r in d["measurements"] if r["code"] == "phase_margin")
        self.assertEqual(row["text"], "not measured")
        self.assertIn("not measured", RP.render(d))

    def test_unknown_topology_label(self):
        s = types.SimpleNamespace(ctx={"topology": {"label": None, "id": None}}, card=None)
        self.assertNotEqual(PL.Pipeline.topology_label(s), None)
        self.assertIn("not recognised", PL.Pipeline.topology_label(s))


NET = ".subckt amp inp inn out vdd vss\nm1 out inp vss vss nch\n.ends\n"


class Temperature(TestCase):
    def _t(self, job):
        warns = []
        s = types.SimpleNamespace(job=job, lg=types.SimpleNamespace(warn=lambda m, **k: warns.append(m)))
        return PL.Pipeline.job_temp(s), warns

    def test_single_temps_value_is_honoured(self):
        self.assertEqual(self._t({"technology": {"temps": "27"}})[0], "27")
        self.assertEqual(self._t({"technology": {"temps": ["85"]}})[0], "85")

    def test_temp_c_wins_over_temps(self):
        self.assertEqual(self._t({"temp_c": 40, "technology": {"temps": "27"}})[0], 40)

    def test_list_or_empty_keeps_nominal_and_warns(self):
        t, w = self._t({"technology": {"temps": "-40, 27, 125"}})
        self.assertIsNone(t)
        self.assertTrue(w and "nominal" in w[0])
        self.assertEqual(self._t({"technology": {"temps": ""}}), (None, []))

    def test_value_reaches_deck_header_via_user_temp(self):
        import autocard
        import tech as techmod
        self.assertEqual(autocard.user_temp({}, PL.Pipeline.job_temp(types.SimpleNamespace(job={"technology": {"temps": "27"}}, lg=None))), 27.0)
        self.assertIn(".temp 27\n", techmod.deck_header(techmod.require("sky130"), "TT", "", None, temp=27.0))


class DualSupply(TestCase):
    def test_user_vss_reaches_context(self):
        import handoff
        import json
        cat = json.loads((ROOT / "config/catalog.json").read_text())
        j = {"name": "x", "topology": "x", "netlist_text": NET, "circuit": {"name": "a.sp", "parsed": {"subckts": [{"name": "amp", "ports": ["inp", "inn", "out", "vdd", "vss"]}], "params": []}},
             "technology": {"id": "sky130", "vdd": "1.8", "vss": "-1.8", "corners": ["TT"]}}
        self.assertEqual(handoff.build_context(j, cat)["technology"]["vss"], "-1.8")
        j["technology"].pop("vss")
        self.assertIn(handoff.build_context(j, cat)["technology"]["vss"], (0, 0.0, None))   # record default when the user gave none

    def test_unsaturated_stops_by_default_and_continues_when_accepted(self):
        import autocard
        card = {"topology": "auto:two_stage_OTA", "icmr": [0.5, 1.0], "roles": {}, "auto": {"confidence": {"overall": 0.9}, "devices": [],
                "open_questions": ["no VCM saturates all signal-path MOSFETs (output held at 0.90 V); VCM 0.77 V has the fewest non-saturated devices (1: xm5 at -40 mV margin)"]}}
        from unittest import mock
        with mock.patch.object(autocard.M, "applicable", return_value=(True, "")):
            why = autocard.reject_reasons(dict(card))
            self.assertTrue(any("no VCM saturates" in w and "xm5" in w for w in why), why)
            c2 = dict(card)
            why2 = autocard.reject_reasons(c2, accept_unsaturated=True)
        self.assertFalse(any("no VCM saturates" in w for w in why2), why2)
        self.assertIn("xm5", c2["unsaturated_warning"])


if __name__ == "__main__":
    unittest.main()
