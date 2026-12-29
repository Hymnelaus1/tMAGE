"""v5.8 WP3 (M-92, M-94): open-loop decks measure at a valid output DC level: sign-check ladder, plain/servo switch, unchanged cases. No HSPICE."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
import cardgen as CG
import methods as M

CARD = {"pins": ["vdd", "inp", "inn", "out", "vss"], "roles": {"vdd": "supply_pos", "inp": "input_pos", "inn": "input_neg", "out": "output", "vss": "supply_neg"},
        "bias": {"vdd": 1.8, "vss": 0.0, "vcm": 0.8, "cl": 1e-12}, "topology": "auto:single_stage_OTA"}


def card(**kw):
    c = dict(CARD, bias=dict(CARD["bias"]))
    c.update(kw)
    return c


class S:
    vdd, vss, pos_pin, neg_pin, out_pin, out_neg, work = 1.8, 0.0, "inp", "inn", "out", None, "/nonexistent"


def chk(verdict, ga=-2.0, gb=-150.0):
    return dict(A=(ga, 0.0), B=(gb, -90.0), verdict=verdict)


class Ladder(unittest.TestCase):
    def run_ladder(self, by_tag, sat, nat=0.3):
        calls = []

        def check(s, vcm, tag, target=None):
            calls.append((tag, target))
            return dict(by_tag[tag])

        def point(s, vcm, tag, mbn, devs, inv=None, target=None):
            return target, sat.get(tag, {})

        with mock.patch.object(CG, "ac_sign_check", check), mock.patch.object(CG, "natural_vout", lambda *a: nat), mock.patch.object(CG, "dc_point", point):
            out = CG.sign_ladder(S(), 0.8, chk("inconclusive"), {}, [], [])
        return out, calls

    def test_targets_mid_then_natural(self):
        (c, t), calls = self.run_ladder({"acsign_mid": chk("inconclusive"), "acsign_nat": chk("confirmed", 76.0)}, {})
        self.assertEqual([x[1] for x in calls], [0.9, 0.3])
        self.assertEqual((c["verdict"], t), ("confirmed", 0.3))

    def test_saturation_beats_gain(self):
        (c, t), _ = self.run_ladder({"acsign_mid": chk("confirmed", 80.0), "acsign_nat": chk("confirmed", 76.0)}, {"acsign_midpt": {"m4": -20.0}})
        self.assertEqual(t, 0.3)

    def test_nothing_works(self):
        (c, t), _ = self.run_ladder({"acsign_mid": chk("inconclusive"), "acsign_nat": chk("inconclusive")}, {})
        self.assertIsNone(t)
        self.assertEqual(c["verdict"], "inconclusive")
        self.assertEqual(len(c["ladder"]), 3)

    def test_offset_source_only_with_target(self):
        self.assertEqual(CG.servo_lines(S(), "out", "inn", 0.8), ["lcg_fb out inn 1g", "ccg_fb inn 0 1g"])
        self.assertEqual(CG.servo_lines(S(), "out", "inn", 0.8, 0.375), ["vcg_ofs cg_ofs out 0.425", "lcg_fb cg_ofs inn 1g", "ccg_fb inn 0 1g"])


class Switch(unittest.TestCase):
    POINT = {"vcm": 0.8, "why": "the plain DC output 0.472 V leaves xm9 (34 mV) below 50 mV saturation margin"}

    def test_unchanged_cases(self):
        self.assertFalse(M.default_servo({"ad_plain": 36.5, "dc_out_plain": 0.67}, card()))   # DA90 kind: plain
        self.assertTrue(M.default_servo({"ad_plain": 84.8, "dc_out_plain": 0.66}, card()))    # TSO90 kind: servo
        self.assertIsNone(M.point_needs_servo(card()))
        self.assertIsNone(M.point_needs_servo(None))

    def test_plain_point_switches(self):
        c = card(auto={"plain_point": self.POINT})
        obs = {"ad_plain": 54.0, "dc_out_plain": 0.47}
        self.assertTrue(M.default_servo(obs, c))
        self.assertEqual(M.servo_gain_problems({"servo": True}, obs, c), [])
        self.assertTrue(M.servo_gain_problems({"servo": False}, obs, c))
        c["bias"]["vcm"] = 1.0   # another common mode: the record does not apply
        self.assertFalse(M.default_servo(obs, c))

    def test_deck_offset_only_with_target(self):
        def deck(c, servo):
            d = M._Deck(c, "x", {"vcm": 0.8, "vdd": 1.8, "cl": 1e-12, "servo": servo})
            M._ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
            return d.lines
        plain_card, t = card(), card()
        t["bias"]["out_target"] = 0.375
        self.assertEqual(deck(plain_card, False), deck(t, False))
        self.assertNotIn("vofs_d", "\n".join(deck(plain_card, True)))
        self.assertIn("vofs_d ofs_d out_d dc 0.425", deck(t, True))
        self.assertIn("lfb_d ofs_d nx_d 1g", deck(t, True))
        self.assertTrue(M.default_servo({"ad_plain": 30.0, "dc_out_plain": 0.9}, t))


class Report(unittest.TestCase):
    def test_both_benches_only_above_3_db(self):
        tests = {"cmrr": {"measures": {"cmrr": 92.0}, "obs": {"bench": {"bench": "plain", "why": "w", "vout_dc_V": 2.031,
                                                                        "other": {"bench": "servo", "vout_dc_V": 1.65, "cmrr": 82.2, "psrr": 54.0}}}},
                 "psrr": {"measures": {"psrr": 54.5}, "obs": {}}}
        rows, notes = M.bench_lines(tests)
        self.assertEqual(rows[0][:3], ["CMRR", "plain open loop", "2.031 V"])
        self.assertEqual(len(notes), 1)
        self.assertIn("82.20 dB", notes[0])


if __name__ == "__main__":
    unittest.main()
