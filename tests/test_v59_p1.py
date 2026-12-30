"""v5.9 P1 (no HSPICE): M-140 passive values written as parameters and positive one-stage recognition."""
import tempfile
from pathlib import Path

from common import ROOT, TestCase

import autocard as AC
import cardgen as G
import v59_fake as V
import methods as M
import tech
import topo as T

TT = ROOT / "knowledge/topo_tests"
TSO = """* two-stage, Miller capacitor given as a parameter
%s
.subckt a ibias vdd vinn vinp vout vss
mbias ibias ibias vss vss n12 w=4u l=0.3u
mtail tail ibias vss vss n12 w=8u l=0.3u
m1 d1 vinn tail vss n12 w=4u l=0.3u
m2 d2 vinp tail vss n12 w=4u l=0.3u
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u
mp2 d2 d1 vdd vdd p12 w=8u l=0.3u
mp3 vout d2 vdd vdd p12 w=32u l=0.3u
mn3 vout ibias vss vss n12 w=16u l=0.3u
cc d2 vout %s
.ends a
"""


def card_of(text=None, path=None, **kw):
    d = Path(tempfile.mkdtemp())
    if text is not None:
        path = d / "c.sp"
        path.write_text(text)
    return G.generate_card(str(path), simulate=False, tech_rec=tech.require("saed90"), work=str(d), out_dir=str(d), **kw)


class ParamPassive(TestCase):
    def test_param_capacitor_is_two_stage(self):
        for head, val in ((".param ccv=1p", "'ccv'"), (".param cc=1p", "cc"), (".param a=0.5p cc='2*a'", "c='cc'")):
            c = card_of(TSO % (head, val))
            t = T.classify(c)
            self.assertEqual(t["type"], "tso", val)
            self.assertAlmostEqual(t["cc"], 1e-12, delta=1e-18)

    def test_unevaluated_value_gives_no_slew_verdict(self):
        c = card_of(TSO % ("", "'nowhere'"))
        t = T.classify(c)
        self.assertEqual(t["type"], "unknown")
        self.assertIn("cannot be evaluated", t["why"])
        obs = {}
        vals = dict(slewrate=9e6, sr_rise=9e6, sr_fall=9e6, itail=1e-6, itail_max_r=1e-6, itail_max_f=1e-6, cout_tot=1e-12, pair_steer=0.0)
        self.assertEqual(M.slew_limit_problems(vals, {"cl": 1e-12}, t, obs), [])
        self.assertIn("no slew current-limit verdict", obs["slew_note"])
        self.assertIsNone(T.slew_edges(t, vals, 1e-12))
        self.assertIsNone(T.slew_limit_expr(t, 1e-12))
        self.assertEqual(T.slew_numerators(t), {})


class PositiveRecognition(TestCase):
    def test_one_stage_fixtures_stay_recognised(self):
        for f in ("t01_nmos_5t_mirror", "t02_pmos_5t_mirror", "t03_nmos_resistor_load", "t04_nmos_diode_load", "t05_nmos_cascode_mirror", "t17_nmos_isource_load"):
            self.assertEqual(T.classify(card_of(path=TT / (f + ".sp")))["type"], "ota5t", f)
        self.assertEqual(T.classify(card_of(path=TT / "t16_nmos_cascode_tail.sp"))["type"], "ota5t")
        self.assertIsNone(T.classify(card_of(path=TT / "t15_nmos_resistor_tail.sp")))   # resistor tail: not recognised before either

    def test_output_behind_another_stage_is_not_ota5t(self):
        net = TSO.replace("cc d2 vout %s\n", "") % ""
        t = T.classify(card_of(net))
        self.assertEqual(t["type"], "unknown")
        self.assertIn("not a drain of the input pair", t["why"])


ROLES5 = {"vbias": "bias_voltage", "vdd": "supply_pos", "vinn": "input_neg", "vinp": "input_pos", "vout": "output", "vss": "supply_neg"}
ROLES_TSO = {"ibias": "bias_current", "vdd": "supply_pos", "vinn": "input_neg", "vinp": "input_pos", "vout": "output", "vss": "supply_neg"}
TSO_1P = TSO % ("", "1p")


class CutSweep(TestCase):
    """M-141: a VCM sweep that stops before VDD is not a complete one; the DC servo sweep is chosen by structure."""

    def test_servo_is_run_for_an_output_behind_the_pair_whatever_the_label(self):
        calls = []
        net = TSO_1P.replace("cc d2 vout 1p\n", "")   # no Miller capacitor: still the output is not on a pair drain
        saved = G.classify_topology
        G.classify_topology = lambda A, mos, pas: ("OTA_NMOS_input", "OTA")
        try:
            V.card(None, ROLES_TSO, text=net, calls=calls)
        finally:
            G.classify_topology = saved
        self.assertIn("icmr_servo", calls)
        calls = []
        V.card(TT / "t01_nmos_5t_mirror.sp", ROLES5, calls=calls, vbias_user={"*": 0.6})
        self.assertNotIn("icmr_servo", calls)

    def test_cut_fixed_sweep_is_replaced_by_the_servo_sweep(self):
        c = V.card(None, ROLES_TSO, text=TSO_1P, results={"icmr_fine": dict(last=0.14, good=(0.14, 0.14)), "icmr_servo": dict(good=(0.6, 1.0))})
        self.assertTrue(abs(c["icmr"][0] - 0.6) < 0.015 and abs(c["icmr"][1] - 1.0) < 0.015, c["icmr"])
        self.assertNotIn("sweep_incomplete", c["auto"])
        self.assertTrue(any("stopped at 0.14 V" in n for n in c["notes"]))

    def test_cut_single_stage_sweep_is_retried_with_the_servo(self):
        calls = []
        c = V.card(TT / "t01_nmos_5t_mirror.sp", ROLES5, results={"icmr_fine": dict(last=0.5, good=(0.45, 0.5)), "icmr_servo": dict(good=(0.6, 1.0))},
                   calls=calls, vbias_user={"*": 0.6})
        self.assertIn("icmr_servo", calls)
        self.assertTrue(abs(c["icmr"][0] - 0.6) < 0.015 and abs(c["icmr"][1] - 1.0) < 0.015, c["icmr"])

    def test_no_complete_sweep_is_flagged(self):
        c = V.card(None, ROLES_TSO, text=TSO_1P, results={"*": dict(last=0.5, good=(0.4, 0.5))})
        inc = c["auto"]["sweep_incomplete"]
        self.assertEqual((inc["converged_to_V"], inc["range_ends_at_cut"]), (0.5, True))
        self.assertTrue(any("incomplete" in n for n in c["notes"]))


ROLES_FD = {"vb": "bias_voltage", "vdd": "supply_pos", "vss": "supply_neg", "vinp": "input_pos", "vinn": "input_neg", "outp": "output", "outn": "output_neg"}
LATCH = """* source-coupled pair with a load; %s
.subckt l vb vdd vinn vinp outn outp vss
mt tail vb vss vss n12 w=8u l=0.3u
m1 outn vinp tail vss n12 w=4u l=0.3u
m2 outp vinn tail vss n12 w=4u l=0.3u
mp1 outn outp vdd vdd p12 w=%s l=0.3u
mp2 outp outn vdd vdd p12 w=%s l=0.3u
%s
.ends l
"""
DIODES = "md1 outn outn vdd vdd p12 w=4u l=0.3u\nmd2 outp outp vdd vdd p12 w=4u l=0.3u"


class Unsaturated(TestCase):
    """M-142: a regenerative stage is refused on every path; an unsaturated signal device at the user's VCM is never silent."""

    def card(self, text, roles=ROLES_FD, **kw):
        return V.card(None, roles, text=text, vcm_user=0.6, vbias_user={"*": 0.6}, **kw)

    def test_strongarm_comparator_with_user_vcm_is_refused(self):
        roles = {"clk": "bias_voltage", "vdd": "supply_pos", "vss": "supply_neg", "vinn": "input_neg", "vinp": "input_pos", "outp": "output", "outn": "output_neg"}
        c = V.card(TT / "t11_latch_comparator.sp", roles, vcm_user=0.5, vbias_user={"*": 0.6})
        self.assertTrue(any("regenerative" in w for w in AC.reject_reasons(c, True)))

    def test_unclocked_latch_is_refused(self):
        why = AC.reject_reasons(self.card(LATCH % ("latch", "2u", "2u", "")))
        self.assertTrue(any("regenerative" in w for w in why), why)

    def test_cross_coupled_load_weaker_than_its_diodes_is_not_refused(self):
        c = self.card(LATCH % ("gain boosting load", "2u", "2u", DIODES))
        self.assertEqual([x["regenerative"] for x in T.cross_coupled(c)], [False])
        self.assertFalse(any("regenerative" in w for w in AC.reject_reasons(c)))
        c = self.card(LATCH % ("cross side as strong as the diodes", "4u", "4u", DIODES))
        self.assertEqual([x["regenerative"] for x in T.cross_coupled(c)], [True])

    def test_recognised_circuit_keeps_running_with_a_warning(self):
        c = V.card(TT / "t01_nmos_5t_mirror.sp", ROLES5, results={"*": dict(good=(0.5, 1.0), bad=["m2"])}, vcm_user=0.3, vbias_user={"*": 0.6})
        self.assertEqual(AC.reject_reasons(c), [])
        self.assertIn("m2", c["vcm_unsaturated_warning"])


class RailStep(TestCase):
    """M-140: the rail-step fallback must judge a two-stage amplifier by its own limit, not by the one-stage I_tail/C_out."""

    def test_two_stage_limit_is_carried_to_the_rail_step(self):
        t = dict(type="tso", cc=1e-12, out_src="m7", out_src_edge="fall", carrier_rise=None, carrier_fall=None)
        rail = dict(slewrate=0.6e6, sr_rise=0.8e6, sr_fall=0.6e6, itail=8e-6, cout_tot=20e-12)
        inrange = dict(sr_lim_tail=8e6, sr_i=13e-6, car_i_fall=13e-6)
        got = M.carry_limit(dict(rail), inrange, t)
        self.assertEqual((got["sr_lim_tail"], got["sr_i"]), (8e6, 13e-6))
        obs = {}
        bad = M.slew_limit_problems(got, {"cl": 2e-11}, t, obs, at_max=True)
        self.assertFalse(any("physically possible" in x for x in bad), bad)
        self.assertNotIn("sr_lim_tail", M.carry_limit(dict(rail), inrange, dict(type="ota5t")))
