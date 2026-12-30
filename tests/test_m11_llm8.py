"""M-11 (Cc through a series Rz, either order) and LLM-8 (user VCM wins in both paths). Layer 1, no HSPICE."""
import unittest
from unittest import mock

import common  # noqa: F401
import methods as M
import topo


def mos(n, d, g, s, t):
    return dict(name=n, type=t, d=d, g=g, s=s, b=s)


DEVS = [mos("m5", "tail", "ib", "vss", "n"), mos("m1", "n1", "vinn", "tail", "n"), mos("m2", "n2", "vinp", "tail", "n"),
        mos("m3", "n1", "n1", "vdd", "p"), mos("m4", "n2", "n1", "vdd", "p"), mos("m6", "vout", "n2", "vdd", "p"),
        mos("m7", "vout", "ib", "vss", "n")]
ROLES = {"vinp": "input_pos", "vinn": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg"}


def card_with(passives):
    return {"roles": ROLES, "auto": {"devices": DEVS, "passives": passives}}


def P(n, a, b, v):
    return dict(name=n, nodes=[a, b], value=v)


class MillerTests(unittest.TestCase):
    def cc(self, passives):
        t = topo.classify(card_with(passives))
        return t

    def test_plain_cc(self):
        t = self.cc([P("cc", "n2", "vout", "1p")])
        self.assertEqual(t["type"], "tso")
        self.assertAlmostEqual(t["cc"], 1e-12)

    def test_c_then_r(self):   # n2 -- Cc -- nz -- Rz -- vout
        t = self.cc([P("cc", "n2", "nz", "1p"), P("rz", "nz", "vout", "1k")])
        self.assertEqual(t["type"], "tso")
        self.assertAlmostEqual(t["cc"], 1e-12)

    def test_r_then_c(self):   # n2 -- Rz -- nz -- Cc -- vout
        t = self.cc([P("rz", "n2", "nz", "1k"), P("cc", "nz", "vout", "1p")])
        self.assertEqual(t["type"], "tso")
        self.assertAlmostEqual(t["cc"], 1e-12)

    def test_no_cc_is_not_recognised(self):   # v5.9 M-140: a second stage without Cc is no longer read as a 5T
        self.assertEqual(self.cc([P("rz", "n2", "nz", "1k")])["type"], "unknown")


def vcard(user, icmr=(0.5, 3.0)):
    return {"icmr": list(icmr), "bias": {"vdd": 3.6, "vcm": 3.0 if user else 1.8, "cl": 1e-11},
            "auto": {"vcm_source": "user" if user else "sweep"}, "roles": {}}


class VcmTests(unittest.TestCase):
    def test_user_kept_outside_range(self):   # script range 0.75..2.75 for icmr 0.5..3.0
        c = vcard(True)
        self.assertEqual(M.ranges(c)["vcm"], (3.0, 3.0))
        self.assertEqual(M.resolve("ac_loop", {}, c)["vcm"], 3.0)            # no-LLM path
        self.assertEqual(M.resolve("ac_loop", {"vcm": 1.441}, c)["vcm"], 3.0)  # LLM path asked for the edge
        self.assertEqual(M.check_params("ac_loop", {"vcm": 1.441}, c), [])
        w = M.vcm_user_warning(c)
        self.assertIsNotNone(w)
        self.assertIn("outside the safe range", w[0])

    def test_llm_choice_used_without_user(self):
        c = vcard(False)
        self.assertEqual(M.resolve("ac_loop", {"vcm": 1.2}, c)["vcm"], 1.2)
        self.assertEqual(len(M.check_params("ac_loop", {"vcm": 3.4}, c)), 1)   # outside range still an error
        self.assertIsNone(M.vcm_user_warning(c))

    def test_no_warning_inside_range(self):
        c = vcard(True)
        c["bias"]["vcm"] = 1.8
        self.assertIsNone(M.vcm_user_warning(c))

    def test_agent_overrides_and_logs(self):
        import agent
        c = vcard(True)
        ag = agent.Agent.__new__(agent.Agent)
        ag.card = c
        ag.pl = mock.Mock()
        ag.subckt = "x"
        ag._ts, ag._ts_why, ag.pred = {}, {}, True
        seen = {}

        def boom(tid, card, subckt, params, ts=None):
            seen.update(params)
            raise StopIteration
        with mock.patch.object(M, "build", boom), mock.patch.object(ag, "scales", return_value=None):
            with self.assertRaises(StopIteration):
                ag.evaluate(mock.Mock(), "ac_loop", {"vcm": 1.441})
        self.assertEqual(seen["vcm"], 3.0)
        ag.pl.lg.warn.assert_called()
        self.assertEqual(ag._vcm_override[0]["proposed"], 1.441)

    def test_diagnose_observation_text_kept_with_llm(self):
        import diagnose
        c = vcard(True)
        obs = [{"id": "obs_vcm_user_range", "device": None, "value": 3.0, "unit": "V", "threshold": "0.75..2.75", "source": "x", "severity": 3,
                "text_tr": M.vcm_user_warning(c)[0]}]
        rep = {"order": ["obs_vcm_user_range"], "notes_tr": {"obs_vcm_user_range": "Birinci gozlem."}}
        with mock.patch.object(diagnose, "observations", return_value=obs), mock.patch.object(diagnose, "build_menus", return_value=[]), \
                mock.patch.object(diagnose, "llm_observations", return_value=(rep, {"source": "llm_choice", "attempts": 1, "reasons": []})):
            res = diagnose.analyze({"measured": True, "card": c}, llm=("u", "m"))
        self.assertIn("outside the safe range", res["observations"][0]["text_tr"])


if __name__ == "__main__":
    unittest.main()
