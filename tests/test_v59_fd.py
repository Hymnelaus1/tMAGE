"""v5.9 P4 (slew of fully differential circuits). Layer 1, no HSPICE."""
from common import ROOT, TestCase

import methods as M
from test_v58_fd import FD, _card

P = {"vcm": 0.9, "vl": -0.3, "vh": 0.3, "cl": 1e-12, "vdd": 1.8, "servo": False}


class FdSlewDeck(TestCase):
    def test_slew_is_applied_and_offset_is_not(self):
        self.assertIsNone(M.not_applied(_card(FD), "tran_slew"))
        self.assertIn("not applied (FD)", M.not_applied(_card(FD), "offset"))

    def test_differential_closed_loop_with_ideal_sources(self):
        body, meas = M.build_fd_slew(_card(FD), "dut", P)
        for line in ("einp inp 0 vol='0.9+0.5*(v(vin)-v(outp)+v(outn))'", "einn inn 0 vol='0.9-0.5*(v(vin)-v(outp)+v(outn))'", "eout out 0 vol='v(outp)-v(outn)'"):
            self.assertIn(line, body)
        self.assertIn("vin vin 0 pulse -0.3 0.3", body)
        self.assertEqual(sum(l.startswith("cl_dut") for l in body.splitlines()), 2)   # C_L on each output, nothing else
        self.assertFalse([l for l in body.splitlines() if l[:1].lower() in "rl"])
        self.assertIn("sr_outn_fall", meas)
        self.assertNotIn("sr_lim", meas)   # the single-ended limit expressions are not used
        self.assertEqual(M.ripple_ends(meas).keys(), {"h", "l"})

    def test_step_rule(self):
        c = _card(FD)
        c["auto"]["vov_in"] = 0.1
        vcm, a, _ = M.fd_slew_step(c)
        self.assertEqual(vcm, 0.9)
        self.assertAlmostEqual(a, 0.354)
        self.assertAlmostEqual(M.fd_amplitude_cap(c, 1.6), 0.2)

    def test_common_mode_rail_and_oscillation(self):
        c = _card(FD)
        self.assertIsNone(M.fd_cm_at_rail(c, {"cm0": 0.9, "cm_min": 0.6, "cm_max": 1.2}))
        self.assertIn("at a rail", M.fd_cm_at_rail(c, {"cm0": 0.9, "cm_max": 1.75}))
        vals = {"cmosc_pp_h": 0.2, "cmosc_avg_h": 0.9, "cmosc_x3_h": 1e-6}
        osc, _ = M.fd_cm_ripple(vals, P, {"h": 2e-6, "l": 4e-6})
        self.assertIn("common mode", osc)
        self.assertEqual(vals, {})

    def test_third_crossing_of_the_common_mode_may_fail(self):
        # no oscillation -> HSPICE finds no third crossing: that failed .meas must not make the slew result fail
        self.assertEqual(M.clean_optional({"slewrate": 1.0}, ["cmosc_x3_l", "cmosc_x3_h", "osc_x3_h"])[1], [])

    def test_current_limit(self):
        t = {"type": "fco", "fold": ["a", "b"]}
        v = {"slewrate": 1e7, "itail": 1e-5, "i_a": 2e-5, "i_b": 2e-5, "cout_tot": 1e-12}
        self.assertEqual(M.fd_slew_limit({}, v, t, {}), [])
        self.assertAlmostEqual(v["sr_limit"], 1e7)
        v = dict(v, i_a=5e-6, slewrate=5e6)
        self.assertEqual(M.fd_slew_limit({}, v, t, {}), [])
        self.assertAlmostEqual(v["sr_limit"], 5e6)   # the fold source is smaller than the tail
        v = {"slewrate": 2e7, "itail": 1e-5, "cout_tot": 1e-12}
        self.assertIn("faster than physically possible", M.fd_slew_limit({}, v, {"type": "tel"}, {})[0])

    def test_two_stage_low_ratio_has_no_verdict(self):
        t = {"type": "tso", "cc": 1e-12, "no_limit": True, "why": "x"}
        obs = {}
        self.assertEqual(M.fd_slew_limit({}, {"slewrate": 5e6, "itail": 1e-5}, t, obs), [])
        self.assertIn("not identified", obs["slew_note"])
        self.assertTrue(M.fd_slew_limit({}, {"slewrate": 5e7, "itail": 1e-5}, t, {}))

    def test_no_cmfb_declines(self):
        import agent

        class Pl:
            card, circ = _card(FD), {"subckt": "dut"}
        r = agent.Agent(Pl()).run_defaults(ROOT, ["tran_slew"])["tran_slew"]["final"]
        self.assertEqual(r["vals"], {})
        self.assertIn("no common-mode feedback", r["obs"]["not_applied"])

    def test_low_ratio_with_a_switched_pair_is_a_note_not_a_failure(self):
        v = {"slewrate": 5e6, "itail": 1e-5, "cout_tot": 1e-12, "pair_steer": 0.003, "cm0": 1.1, "cm_min": 0.95, "cm_max": 1.1}
        obs = {}
        self.assertEqual(M.fd_slew_limit({}, dict(v), {"type": "tel"}, obs), [])
        self.assertIn("0.95..1.1 V", obs["slew_note"])
        self.assertTrue(any("not fully switched" in x for x in M.fd_slew_limit({}, dict(v, pair_steer=0.5), {"type": "tel"}, {})))
        self.assertTrue(M.fd_slew_limit({}, {k: x for k, x in v.items() if k != "pair_steer"}, {"type": "tel"}, {}))   # switching unknown: still a failure
