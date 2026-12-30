"""v5.9 P2 (no HSPICE): two-stage with a cascode first stage, parallel pair devices, tiny series resistors, the path for an unidentified label."""
from common import TestCase

import autocard as AC
import methods as M
import topo as T

import v59_fake as V

ROLES = {"vb1": "bias_voltage", "vb2": "bias_voltage", "vb3": "bias_voltage", "vdd": "supply_pos", "vss": "supply_neg",
         "vinp": "input_pos", "vinn": "input_neg", "vout": "output"}
VB = {"*": 0.6}


def net(body):
    return "* v5.9 P2\n.subckt a vb1 vb2 vb3 vdd vinn vinp vout vss\n%s\n.ends a\n" % body


# telescopic first stage (cascode tail, cascoded PMOS load) + PMOS common-source second stage with a cascoded current sink; Razavi 2e Sec. 9.3 Fig. 9.24
TAIL = "mt t vb1 ta vss n12 w=8u l=0.3u\nmtb ta vb1 vss vss n12 w=8u l=0.3u"
CASC = """m1 x1 %s t vss n12 w=4u l=0.3u
m2 x2 %s t vss n12 w=4u l=0.3u
mc1 y1 vb2 x1 vss n12 w=4u l=0.3u
mc2 y2 vb2 x2 vss n12 w=4u l=0.3u
mp3 y1 vb3 z1 vdd p12 w=8u l=0.3u
mp4 y2 vb3 z2 vdd p12 w=8u l=0.3u
mp1 z1 y1 vdd vdd p12 w=8u l=0.3u
mp2 z2 y1 vdd vdd p12 w=8u l=0.3u""" % ("vinp", "vinn")
STAGE2 = "mp6 vout y2 vdd vdd p12 w=32u l=0.3u\nmn7 vout vb2 q vss n12 w=16u l=0.3u\nmn8 q vb1 vss vss n12 w=16u l=0.3u\ncc n1 vout 'ccv'\nrz n1 y2 1.2k\n.param ccv=1p"
CASCODE2 = net("\n".join((TAIL, CASC, STAGE2)))
SIMPLE = """mt t vb1 vss vss n12 w=8u l=0.3u
m1 d1 vinn t vss n12 w=4u l=0.3u
m2 d2 vinp t vss n12 w=4u l=0.3u
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u
mp2 d2 d1 vdd vdd p12 w=8u l=0.3u
mp6 vout g2 vdd vdd p12 w=32u l=0.3u
mn7 vout vb1 vss vss n12 w=16u l=0.3u
cc d2 vout 1p
%s"""


class CascodeFirstStage(TestCase):
    def test_two_stage_with_cascode_first_stage(self):
        c = V.card(None, ROLES, text=CASCODE2, vbias_user=VB)
        self.assertEqual(c["topology"], "auto:two_stage_OTA_miller")
        t = T.classify(c)
        self.assertEqual((t["type"], t["stage2"], t["out_src"], t["out_src_edge"]), ("tso", "mp6", "mn8", "fall"))
        self.assertAlmostEqual(t["cc"], 1e-12, delta=1e-18)

    def test_telescopic_with_a_simple_mirror_load_stays_one_stage(self):
        body = "\n".join((TAIL, """m1 x1 vinp t vss n12 w=4u l=0.3u
m2 x2 vinn t vss n12 w=4u l=0.3u
mc1 y1 vb2 x1 vss n12 w=4u l=0.3u
mc2 vout vb2 x2 vss n12 w=4u l=0.3u
mp1 y1 y1 vdd vdd p12 w=8u l=0.3u
mp2 vout y1 vdd vdd p12 w=8u l=0.3u"""))
        c = V.card(None, ROLES, text=net(body), vbias_user=VB)
        self.assertEqual(T.classify(c)["type"], "tel")

    def test_tiny_series_resistor_is_a_short(self):
        c = V.card(None, ROLES, text=net(SIMPLE % "rs1 d2 g2 1m\nvb2x vb2 vb3 1"), vbias_user=VB)
        self.assertEqual((c["topology"], T.classify(c)["type"]), ("auto:two_stage_OTA_miller", "tso"))
        c = V.card(None, ROLES, text=net(SIMPLE % "rs1 d2 g2 1k"), vbias_user=VB)
        self.assertNotEqual(T.classify(c)["type"], "tso")

    def test_parallel_pair_devices(self):
        par = SIMPLE.replace("g2", "d2") % "m1b d1 vinn t vss n12 w=4u l=0.3u\nm2b d2 vinp t vss n12 w=4u l=0.3u"
        c = V.card(None, ROLES, text=net(par), vbias_user=VB)
        t = T.classify(c)
        self.assertEqual(t["type"], "tso")
        self.assertEqual(sorted(t["parallel"][t["pair"][0]] + t["parallel"][t["pair"][1]]), ["m1", "m1b", "m2", "m2b"])
        line = [x for x in M._slew_meas(c, dict(vl=0.2, vh=0.8, cl=1e-12, vdd=1.2), "0.3", "0.7", 1e-9) if x.startswith(".meas tran ioff_ra ")][0]
        self.assertEqual(line.count("abs(i1("), 2, line)


# cascoded first stage + second stage without a compensation capacitor: no class takes it
UNID = net("\n".join((TAIL, CASC, "mp6 vout y2 vdd vdd p12 w=32u l=0.3u\nmn7 vout vb1 vss vss n12 w=16u l=0.3u")))
GOOD = dict(good=(0.4, 0.9))


class GeneralPath(TestCase):
    """A label that is not identified is measured only when all six conditions of runs/v59_topo/ANALYSIS.md 3(b) hold."""

    def card(self, text=UNID, results=None, vcm=0.6, **kw):
        return V.card(None, ROLES, text=text, results=results or {"*": GOOD}, vcm_user=vcm, vbias_user=VB, **kw)

    def why(self, c, accept=False):
        return " | ".join(AC.reject_reasons(c, accept))

    def test_accepted_and_labelled(self):
        calls = []
        c = self.card(calls=calls)
        self.assertEqual(c["topology"], "auto:OTA_NMOS_input")
        self.assertIn("icmr_servo", calls)
        self.assertEqual(self.why(c), "")
        u = c["topology_unidentified"]
        self.assertTrue(u["reason"] and any("slew current-limit" in w for w in u["withheld"]))
        t = T.classify(c)
        self.assertEqual((t["type"], t["why"]), ("unknown", "topology not identified"))

    def test_unsaturated_at_the_user_vcm(self):
        c = self.card(results={"*": dict(good=(0.4, 0.9), bad=["mm2"])}, vcm=0.2)
        self.assertIn("not saturated", self.why(c))
        self.assertNotIn("topology_unidentified", c)
        self.assertEqual(self.why(c, accept=True), "")

    def test_swapped_or_unconfirmed_inputs(self):
        for v in ("flip", "inconclusive"):
            self.assertIn("AC sign check", self.why(self.card(verdict=v)), v)

    def test_dc_sweep_that_does_not_converge(self):
        for res in ({"*": dict(last=0.5, good=(0.4, 0.5))}, {"icmr_fine": GOOD, "icmr_servo": None, "icmr_track": GOOD},
                    {"icmr_fine": GOOD, "icmr_servo": dict(last=0.5, good=(0.2, 0.3))}):
            self.assertIn("DC servo sweep", self.why(self.card(results=res)), res)

    def test_dead_bias(self):
        self.assertIn("not saturated", self.why(self.card(results={"*": dict(good=None)})))

    def test_any_cross_coupled_pair(self):
        extra = "mx1 y1 y2 vdd vdd p12 w=1u l=0.3u\nmx2 y2 y1 vdd vdd p12 w=1u l=0.3u"
        c = self.card(text=UNID.replace(".ends", extra + "\n.ends"))
        self.assertIn("cross-coupled", self.why(c))

    def test_recognised_labels_are_not_affected(self):
        c = self.card(text=CASCODE2, results={"*": dict(good=(0.4, 0.9), bad=["mm2"])}, vcm=0.2)
        self.assertEqual(self.why(c), "")
        self.assertNotIn("topology_unidentified", c)


class GeneralReport(TestCase):
    def test_recommendations_are_withheld(self):
        import recommend as REC
        d = {"card_full": {"topology_unidentified": {"reason": [], "withheld": []}}}
        menu = REC.build_menu(d, d["card_full"])
        self.assertIn("Withheld", menu["withheld"])
        lines = REC.render_lines({"recommendations": REC.script_section(menu)})
        self.assertTrue(any("topology is not identified" in x for x in lines))


class MissingOutputSource(TestCase):
    def test_no_slew_verdict_when_the_output_source_of_a_merged_stage_is_not_identified(self):
        # parallel pair devices, output current sink behind a series switch next to a dummy: only I_tail/Cc would be known, which says nothing about the sink's edge
        par = SIMPLE.replace("g2", "d2").replace("mn7 vout vb1 vss vss n12 w=16u l=0.3u", "mn7 vout vdd q vss n12 w=16u l=0.3u\nmn8 q vb1 vss vss n12 w=16u l=0.3u\nmnd q q q vss n12 w=1u l=0.3u")
        par = par % "m1b d1 vinn t vss n12 w=4u l=0.3u\nm2b d2 vinp t vss n12 w=4u l=0.3u"
        c = V.card(None, ROLES, text=net(par), vbias_user=VB)
        t = T.classify(c)
        self.assertEqual((t["type"], t["out_src"]), ("tso", None))
        obs = {}
        vals = dict(slewrate=1e6, sr_rise=8e6, sr_fall=1e6, itail=1e-5, cout_tot=2e-12, sr_lim_tail=1e7)
        self.assertEqual(M.slew_limit_problems(vals, {"cl": 1e-12}, t, obs), [])
        self.assertIn("output current source", obs["slew_note"])
        self.assertIsNone(T.slew_limit_expr(t, 1e-12))
