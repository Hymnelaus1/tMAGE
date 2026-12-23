"""v5.2 fixes (docs/70): phase wrap / per-metric rejection, dual supply, user temperature from the job's temps field. Layer 1, no HSPICE."""
import types
import unittest

from common import ROOT, TestCase  # noqa: F401
import methods as M
import pipeline as PL
import report as RP


class PhaseWrap(TestCase):
    def test_wrap_pm(self):
        self.assertAlmostEqual(M.wrap_pm(351.692), -8.308, places=3)   # rohinthram: 180 + (+171.692) wrapped past -180
        self.assertEqual(M.wrap_pm(78.6), 78.6)
        self.assertEqual(M.wrap_pm(-30.0), -30.0)
        self.assertAlmostEqual(M.wrap_pm(-200.0), 160.0)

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
        m = {"gain": 150.0, "phase_margin": 60.0, "slewrate": 1e7}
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


if __name__ == "__main__":
    unittest.main()
