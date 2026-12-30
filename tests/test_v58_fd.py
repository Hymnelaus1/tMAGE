"""v5.8 WP1 (M-90): fully differential circuits are measured differentially (role vout_n / output_neg). Layer 1, no HSPICE."""
from common import ROOT, TestCase

import autocard as AC
import extras as EX
import methods as M
import topo as T

ROLES = {"vp": "input_pos", "vm": "input_neg", "outp": "output", "outn": "output_neg", "vdd": "supply_pos", "vss": "supply_neg", "vb": "bias_voltage"}


def _d(name, d, g, s, t="n"):
    return dict(name=name, type=t, d=d, g=g, s=s, b="vss" if t == "n" else "vdd", w=1e-6, l=1e-7, nf=1, m=1)


PAIR = [_d("m1", "outn", "vp", "tn"), _d("m2", "outp", "vm", "tn"), _d("m5", "tn", "vb", "vss")]
FD = PAIR + [_d("m3", "outn", "vb", "vdd", "p"), _d("m4", "outp", "vb", "vdd", "p")]
SE = PAIR + [_d("m3", "outn", "outn", "vdd", "p"), _d("m4", "outp", "outn", "vdd", "p")]
# mirror-loaded first stage (x1 diode, x2) driving two output stages
TWO = [_d("m1", "x1", "vp", "tn"), _d("m2", "x2", "vm", "tn"), _d("m5", "tn", "vb", "vss"), _d("m3", "x1", "x1", "vdd", "p"), _d("m4", "x2", "x1", "vdd", "p"),
       _d("o1", "outn", "x1", "vdd", "p"), _d("o2", "outp", "x2", "vdd", "p"), _d("o3", "outn", "vb", "vss"), _d("o4", "outp", "vb", "vss")]


CAPS = ({"name": "c1", "nodes": ["outn", "vss"], "value": "1e-12", "kind": "c"},)


def _card(devs, fd=True, passives=CAPS):
    roles = {p: r for p, r in ROLES.items() if fd or r != "output_neg"}
    return {"id": "t", "pins": list(roles), "roles": roles, "subckt": "dut", "bias": {"vdd": 1.8, "vss": 0.0, "vcm": 0.9, "vbias": 0.7, "cl": 1e-12},
            "icmr": [0.6, 1.2], "auto": {"devices": devs, "passives": list(passives)}}


class Roles(TestCase):
    def test_vout_n_is_a_role(self):
        pm = {"pins": {"vinp": "a", "vinn": "b", "vout": "c", "vout_n": "d", "vdd": "e"}}
        self.assertEqual(AC.user_roles(pm, ["a", "b", "c", "d", "e"])["d"], "output_neg")

    def test_applicable(self):
        self.assertTrue(M.applicable(_card(FD))[0])


class Detector(TestCase):
    def test_fd_found(self):
        self.assertEqual(T.fd_second_output(_card(FD, False)), "outn")

    def test_two_output_stages_found(self):
        self.assertEqual(T.fd_second_output(_card(TWO, False)), "outn")

    def test_mirror_load_is_single_ended(self):
        self.assertIsNone(T.fd_second_output(_card(SE, False)))

    def test_open_twin_drain_is_single_ended(self):
        c = _card(FD, False, ())
        self.assertIsNone(T.fd_second_output(c))                  # nothing on the other drain: single-ended
        c["pins"] = c["pins"] + ["outn"]
        self.assertEqual(T.fd_second_output(c), "outn")           # it is a port: an output

    def test_refusal(self):
        why = AC.reject_reasons(dict(_card(FD, False), topology="auto:single_stage_OTA_NMOS_input"))
        self.assertEqual(len(why), 1)
        for word in ("Problem:", "Cause:", "Options: (a) give vout_n"):
            self.assertIn(word, why[0])


class Decks(TestCase):
    def test_ac_loop_differential(self):
        (body, meas), _ = M.build("ac_loop", _card(FD), "dut", {"servo": True})
        self.assertIn("vdb(out_d,outn_d)", meas)
        self.assertIn("vp(out_d,outn_d)", meas)
        self.assertIn("cl_d out_d 0 1e-12", body)
        self.assertIn("cl_dn outn_d 0 1e-12", body)
        self.assertIn("efb_d fbs_d 0 vol='v(cm_d)+v(out_d)-v(outn_d)'", body)

    def test_rejection_definition(self):
        (body, meas), _ = M.build("cmrr", _card(FD), "dut", {})
        self.assertIn("ecm_c ocm_c 0 vol='0.5*(v(out_c)+v(outn_c))'", body)
        self.assertIn("acm_db find vdb(ocm_c)", meas)
        self.assertIn("ad_db find vdb(out_d,outn_d)", meas)
        self.assertIn("avdd_db find vdb(out_s,outn_s)", meas)

    def test_psrr_residue(self):
        (body, meas), _ = M.build("psrr", _card(FD), "dut", {})
        self.assertIn("ecm_s ocm_s 0 vol='0.5*(v(out_s)+v(outn_s))'", body)
        self.assertIn("avdd_cm_db find vdb(ocm_s)", meas)
        self.assertTrue(M.fd_residue({"avdd_db": -80.0, "avdd_cm_db": 30.0}, "vdd"))
        self.assertFalse(M.fd_residue({"avdd_db": -10.0, "avdd_cm_db": 30.0}, "vdd"))
        self.assertEqual(M.validate("psrr", {"ad_db": 60.0, "avdd_db": -250.0, "avdd_cm_db": 30.0}, {}, _card(FD)), [])

    def test_single_ended_unchanged(self):
        for tid in ("ac_loop", "cmrr", "tran_slew", "offset", "power_area"):
            (body, meas), _ = M.build(tid, _card(SE, False), "dut", {"servo": True})
            self.assertNotIn("outn_", body + meas)
            self.assertNotIn("fbs_", body + meas)

    def test_noise_differential(self):
        body, _ = EX.build_noise(_card(FD), "dut", M.resolve("ac_loop", {}, _card(FD)), 1e3, 1e6, (1, 1e5))
        self.assertIn(".noise v(out_dut,outn_dut) vp_dut 0", body)


class NotApplied(TestCase):
    def test_follower_tests(self):
        for tid in ("offset",):   # v5.9 P4: tran_slew has its own FD bench (test_v59_fd)
            self.assertIn("not applied (FD)", M.not_applied(_card(FD), tid))
            self.assertIsNone(M.not_applied(_card(SE, False), tid))
            with self.assertRaises(ValueError):
                M.build(tid, _card(FD), "dut", {})

    def test_agent_gives_reason_and_no_number(self):
        import agent

        class P:
            card, circ = _card(FD), {"subckt": "dut"}
        out = agent.Agent(P()).run_defaults(ROOT, ["offset"])
        for tid in ("offset",):
            self.assertEqual(out[tid]["final"]["vals"], {})
            self.assertIn("not applied (FD)", out[tid]["final"]["obs"]["not_applied"])

    def test_definition_and_cmfb_warning(self):
        notes = M.fd_notes(_card(FD))
        self.assertIn("CMRR = Ad/Acm", notes[0])
        self.assertIn("no common-mode feedback", notes[1])
        self.assertEqual(M.fd_notes(_card(SE, False)), [])
