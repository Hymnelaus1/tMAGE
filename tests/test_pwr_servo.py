"""power_area follows the same gain/servo verdict as ac_loop in the LLM path (methods.servo_gain_problems); vout_dc is shown in the observation. Hand-made values, no HSPICE."""
import sys

from common import ROOT, TestCase

for _p in (ROOT / "app",):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import agent
import methods as M

CARD = {"bias": {"vdd": 1.2, "vss": 0.0}}
VALS = {"power": 1e-4, "vout_dc": 0.6}


class PowerServo(TestCase):
    def test_high_gain_with_servo_false_is_rejected(self):
        bad = M.validate("power_area", VALS, {"servo": False}, CARD, {"ad_plain": 75.0, "dc_out_plain": 1.19})
        self.assertTrue(any("use servo=true" in b for b in bad), bad)

    def test_high_gain_with_servo_true_is_ok(self):
        self.assertEqual(M.validate("power_area", VALS, {"servo": True}, CARD, {"ad_plain": 75.0, "dc_out_plain": 1.19}), [])

    def test_low_gain_keeps_servo_false(self):
        self.assertEqual(M.validate("power_area", VALS, {"servo": False}, CARD, {"ad_plain": 40.0, "dc_out_plain": 0.6}), [])

    def test_low_gain_with_servo_true_is_rejected(self):
        bad = M.validate("power_area", VALS, {"servo": True}, CARD, {"ad_plain": 40.0, "dc_out_plain": 0.6})
        self.assertTrue(any("servo=false" in b for b in bad), bad)

    def test_no_gain_threshold(self):
        """R61: the 60 dB number is gone; the verdict follows the plain DC output (linear range vs rail)."""
        self.assertFalse(hasattr(M, "HIGH_GAIN_DB"))
        inside = {"ad_plain": 90.0, "dc_out_plain": 0.6}
        rail = {"ad_plain": 20.0, "dc_out_plain": 1.19}
        self.assertEqual(M.servo_gain_problems({"servo": False}, inside, CARD), [])
        self.assertTrue(M.servo_gain_problems({"servo": True}, inside, CARD))
        self.assertTrue(M.servo_gain_problems({"servo": False}, rail, CARD))
        self.assertFalse(M.default_servo(inside, CARD))
        self.assertTrue(M.default_servo(rail, CARD))

    def test_no_probe_no_verdict(self):
        self.assertEqual(M.servo_gain_problems({"servo": False}, {}), [])

    def test_ac_loop_uses_same_verdict(self):
        vals = {"gain": 70.0, "bw": 1e4, "ugf": 1e7, "phase_margin": 60.0}
        bad = M.validate("ac_loop", vals, {"servo": False}, CARD, {"ad_plain": 75.0, "dc_out_plain": 1.19})
        self.assertTrue(any("use servo=true" in b for b in bad), bad)

    def test_observation_shows_vout_dc(self):
        res = {"p": {"servo": False, "vdd": 1.2}, "vals": dict(VALS), "problems": [], "obs": {}}
        self.assertEqual(agent.observation("power_area", {}, res)["vout_dc"], 0.6)
