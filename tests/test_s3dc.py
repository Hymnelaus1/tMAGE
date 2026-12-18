"""S3d-c tests (layer 1, no HSPICE): the 50 mV signal-device margin is a WARN when the card says no VCM reaches it."""
import unittest

from common import TestCase  # noqa: F401

import cardgen
import guards

NONE_REC = dict(how="none", best_worst_margin_mV=31.1, best_vcm=2.53, active_margin_mV=50)


class Relax(TestCase):
    def test_relaxed_when_none_reachable(self):
        rel = guards.relax_record({"margin_vcm": NONE_REC})
        self.assertIsNotNone(rel)
        marg = {"xm3": 0.031, "xm4": 0.030, "xm1": 0.2}
        self.assertEqual(guards.margin_problems(marg, rel), [])
        w = guards.margin_relaxed_warnings(marg, rel)
        self.assertEqual(len(w), 2)
        self.assertIn("signal device xm4 margin 30 mV < 50 mV; no VCM reaches 50 mV for this circuit (best 31.1 mV at VCM 2.53 V, card search); "
                      "measured, check this device", w[0])

    def test_not_relaxed_when_reachable(self):
        for how in ("kept", "moved"):
            rel = guards.relax_record({"margin_vcm": dict(NONE_REC, how=how)})
            self.assertIsNone(rel)
            self.assertEqual(len(guards.margin_problems({"xm3": 0.031}, rel)), 1)
            self.assertEqual(guards.margin_relaxed_warnings({"xm3": 0.031}, rel), [])

    def test_negative_margin_still_fails(self):
        rel = guards.relax_record({"margin_vcm": NONE_REC})
        marg = {"xm3": 0.031, "xm5": -0.004}
        p = guards.margin_problems(marg, rel)
        self.assertEqual(len(p), 1)
        self.assertIn("xm5", p[0])
        self.assertEqual(len(guards.margin_relaxed_warnings(marg, rel)), 1)

    def test_no_record_unchanged(self):
        for auto in (None, {}, {"margin_vcm": None}):
            rel = guards.relax_record(auto)
            self.assertIsNone(rel)
            self.assertEqual(len(guards.margin_problems({"xm3": 0.031}, rel)), 1)
        self.assertEqual(len(guards.margin_problems({"xm3": 0.031})), 1)

    def test_record_from_card_search(self):
        res = [dict(v=round(v / 100, 2), fails=[], fails_m=["a"], worst=0.03 + 0.0001 * v, wdev=None, info={}, other_fails=[]) for v in range(20, 81)]
        vcm, how, best = cardgen.margin_vcm(res, 0.5)
        rel = guards.relax_record({"margin_vcm": cardgen._mv_record(how, best, vcm, "DC servo")})
        self.assertIsNotNone(rel)
        self.assertEqual(guards.margin_problems({"a": 0.035}, rel), [])


if __name__ == "__main__":
    unittest.main()
