"""S3d-b tests (layer 1, no HSPICE): one margin for the card VCM search and the guards, the 100 mV warning level, per-edge steer rule."""
import unittest

from common import ROOT, TestCase  # noqa: F401

import cardgen
import devclass
import guards
import methods as M


def _pt(v, margins):
    """One sweep point as eval_sweep would build it from per-device margins (V)."""
    f0 = [d for d, m in margins.items() if m < 0]
    fm = [d for d, m in margins.items() if m < devclass.MARGIN_ACTIVE]
    return dict(v=v, fails=f0, fails_m=fm, worst=min(margins.values()), wdev=None, info={}, other_fails=[])


class OneMargin(TestCase):
    def test_constants_shared(self):
        self.assertEqual(guards.MARGIN_MIN, devclass.MARGIN_ACTIVE)
        self.assertEqual(guards.MARGIN_GRAY, devclass.MARGIN_WARN)
        self.assertAlmostEqual(devclass.MARGIN_ACTIVE, 0.050)
        self.assertAlmostEqual(devclass.MARGIN_WARN, 0.100)

    def test_kept_when_middle_already_has_margin(self):
        res = [_pt(v / 100, {"a": 0.2, "b": 0.08}) for v in range(0, 11)]
        vcm, how, best = cardgen.margin_vcm(res, 0.05)
        self.assertEqual((vcm, how), (0.05, "kept"))

    def test_moved_into_strict_run(self):
        # a is saturated everywhere (>= 0) but only >= 50 mV from 0.60 V: the old middle (0.5) has 30 mV
        res = [_pt(round(v / 100, 2), {"a": (0.03 if v < 60 else 0.15), "b": 0.3}) for v in range(20, 81)]
        old = cardgen.find_icmr(res)
        self.assertTrue(old["ok"])
        mid = round(0.5 * (old["lo"] + old["hi"]), 2)
        vcm, how, best = cardgen.margin_vcm(res, mid)
        self.assertEqual(how, "moved")
        self.assertGreaterEqual(vcm, 0.60)
        self.assertAlmostEqual(best[0], 0.15)

    def test_none_keeps_old_pick_and_reports_best(self):
        res = [_pt(round(v / 100, 2), {"a": 0.03 + 0.0001 * v}) for v in range(20, 81)]
        vcm, how, best = cardgen.margin_vcm(res, 0.5)
        self.assertEqual((vcm, how), (0.5, "none"))
        rec = cardgen._mv_record(how, best, vcm, "DC servo")
        self.assertIn("no VCM gives every signal device >= 50 mV; best is 38 mV at VCM 0.80 V", rec["question"])
        self.assertNotIn("no VCM saturates", rec["question"])   # autocard.reject_reasons must not refuse the card for this alone

    def test_find_icmr_default_unchanged(self):
        res = [_pt(v / 10, {"a": (0.2 if 2 <= v <= 8 else -0.1)}) for v in range(0, 11)]
        ic = cardgen.find_icmr(res)
        self.assertTrue(ic["ok"])
        self.assertEqual((ic["i"], ic["j"]), (2, 8))


class WarnLevel(TestCase):
    def test_between_50_and_100_warns_with_source(self):
        w = guards.margin_warnings({"m1": 0.075, "m2": 0.2, "m3": 0.03, "m4": 0.05})
        self.assertEqual(len(w), 2)
        self.assertTrue(all("Gray, Hurst, Lewis, Meyer 4e p.483" in x and x.startswith("WARN") for x in w))
        self.assertIn("m1", w[1] + w[0])

    def test_warn_never_a_problem(self):
        self.assertEqual(guards.margin_problems({"m1": 0.075, "m2": 0.099}), [])

    def test_below_50_is_a_problem_not_a_warning(self):
        self.assertEqual(guards.margin_warnings({"m3": 0.03}), [])
        self.assertEqual(len(guards.margin_problems({"m3": 0.03})), 1)


if __name__ == "__main__":
    unittest.main()


# LPCAS tran_slew numbers (S3d-a run, GF180): the fall edge is limited by the bias-fixed sink xm4 (1.2 uA) while I_tail = 12.2 uA
LP = dict(sr_rise=215400.0, sr_fall=24150.0, slewrate=24150.0, itail=1.216e-05, ioff_ra=1.201e-05, ioff_rb=8.719e-10, ioff_fa=5.12e-06, ioff_fb=6.768e-06,
          pair_steer=0.4209, sr_i_r=1.03e-05, sr_i_f=6.32e-06, car_i_fall=1.1996e-06, cout_tot=5.00664e-11)
TT = dict(type="fco", carrier_rise="xm5", carrier_fall="xm4")


class CarrierSteer(TestCase):
    def test_carrier_limited_edge_needs_no_full_switching(self):
        obs = {}
        bad = M.slew_limit_problems(dict(LP), {"cl": 5e-11}, TT, obs)
        self.assertEqual([b for b in bad if "not fully switched" in b], [])
        self.assertEqual(bad, [])
        self.assertIn("own carrier ratio", obs["steer_edges"]["fall"]["judged_by"])
        self.assertIn("pair steer check", obs["steer_edges"]["rise"]["judged_by"])

    def test_tail_limited_edge_keeps_the_steer_check(self):
        v = dict(LP, ioff_ra=1.0e-05, ioff_rb=9.0e-06)   # rise edge: off side keeps 74 % of I_tail, rise is I_tail-limited
        bad = M.slew_limit_problems(v, {"cl": 5e-11}, TT, {})
        self.assertTrue(any("during the rise edge" in b and "not fully switched" in b for b in bad), bad)

    def test_no_per_edge_data_keeps_old_rule(self):
        v = {k: x for k, x in LP.items() if not k.startswith("ioff")}
        bad = M.slew_limit_problems(v, {"cl": 5e-11}, TT, {})
        self.assertTrue(any("not fully switched during the transition" in b for b in bad), bad)

    def test_no_carrier_ratio_no_exemption(self):
        v = {k: x for k, x in LP.items() if k != "car_i_fall"}   # no bias-fixed carrier: the fall edge is a normal one
        bad = M.slew_limit_problems(v, {"cl": 5e-11}, TT, {})
        self.assertTrue(any("during the fall edge" in b for b in bad), bad)
