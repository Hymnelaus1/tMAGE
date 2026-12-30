"""v5.9 M-145: a two-stage amplifier whose output current source is not identified gets no slew current-limit verdict. Layer 1, no HSPICE."""
from common import TestCase

import methods as M
import topo as T
import v59_fake as V
from test_v59_p2 import ROLES, SIMPLE, VB, net


class CascodedOutputSink(TestCase):
    def test_no_slew_verdict_without_the_output_source(self):
        body = SIMPLE.replace("mn7 vout vb1 vss vss n12 w=16u l=0.3u", "mn7 vout vb2 q vss n12 w=16u l=0.3u\nmn8 q vb1 vss vss n12 w=16u l=0.3u").replace("g2", "d2") % ""
        t = T.classify(V.card(None, ROLES, text=net(body), vbias_user=VB))
        self.assertEqual((t["type"], t["out_src"]), ("tso", None))
        obs, vals = {}, dict(slewrate=1e6, sr_rise=8e6, sr_fall=1e6, itail=1e-5, cout_tot=2e-12, sr_lim_tail=1e7)
        self.assertEqual(M.slew_limit_problems(vals, {"cl": 1e-12}, t, obs), [])
        self.assertIn("output current source is not identified", obs["slew_note"])


class RailStepCurrent(TestCase):
    """the rail-step fallback judges the edge with the current it measured itself (A&H 2e Eq. 5.2-36), carrying only what it lacks."""
    INR = {"car_i_rise": 81.8e-6, "sr_lim_tail": 4e7, "sr_i": 80.8e-6}

    def test_rail_current_wins_on_the_rising_edge(self):
        t = {"type": "tso", "out_src": "m7", "out_src_edge": "rise", "cc": 1e-12}
        v = M.carry_limit({"sr_rise": 33.98e6, "sr_fall": 39.3e6, "slewrate": 33.98e6, "sr_i": 78.77e-6, "cout_tot": 2.1626e-12}, self.INR, t)
        self.assertEqual((v["sr_i"], v["sr_lim_tail"], v.get("car_i_rise")), (78.77e-6, 4e7, None))
        self.assertAlmostEqual(T.slew_edges(t, v, v["cout_tot"])["rise"]["ratio"], 0.933, places=3)

    def test_falling_edge_source_keeps_the_dc_carrier(self):
        t = {"type": "tso", "out_src": "m7", "out_src_edge": "fall", "cc": 1e-12}
        v = M.carry_limit({"sr_i": 1e-6}, {"car_i_fall": 9e-6, "sr_lim_tail": 4e7}, t)
        self.assertEqual(v["car_i_fall"], 9e-6)

    def test_missing_rail_current_is_carried(self):
        t = {"type": "tso", "out_src": "m7", "out_src_edge": "rise", "cc": 1e-12}
        v = M.carry_limit({}, self.INR, t)
        self.assertEqual((v["sr_i"], v["car_i_rise"]), (80.8e-6, 81.8e-6))
