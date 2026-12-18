"""S3d-a tests (layer 1, no HSPICE): device classes (signal / bias / dummy), margin rule on the signal path only, servo VCM sweep deck and
ICMR/VCM choice on a systematic-offset fixture, user VCM, any number of bias pins."""
import unittest
from types import SimpleNamespace

from common import ROOT, TestCase  # noqa: F401

import autocard
import cardgen
import mospath
from unittest import mock
import devclass
import guards

D = lambda n, t, d, g, s: dict(name=n, type=t, d=d, g=g, s=s, b=(s if t == "n" else "vdd"))
ROLES = {"vdd": "supply_pos", "vss": "supply_neg", "vip": "input_pos", "vin": "input_neg", "out": "output", "ib": "bias_current", "vb": "bias_voltage"}
# 5T with a bias chain: pair m1/m2 (NMOS), mirror m3 (diode) / m4, tail m5, reference diode mref (bias current pin ib), cascode-bias diode mb
# (gate/drain on bias pin vb, not channel connected to the signal nodes), dummies: mdn (all rails), mds (d = s), moff (gate on the off rail)
DEVS = [D("m1", "n", "n1", "vip", "tail"), D("m2", "n", "out", "vin", "tail"), D("m3", "p", "n1", "n1", "vdd"), D("m4", "p", "out", "n1", "vdd"),
        D("m5", "n", "tail", "ib", "vss"), D("mref", "n", "ib", "ib", "vss"), D("mb", "n", "vb", "vb", "x1"), D("mb2", "n", "x1", "x1", "vss"),
        D("mdn", "n", "vss", "vss", "vss"), D("mds", "p", "vdd", "n1", "vdd"), D("moff", "n", "n1", "vss", "vdd")]


class Classes(TestCase):
    def setUp(self):
        self.c = devclass.classify(DEVS, ROLES, ["m1", "m2"])

    def test_signal(self):
        for n in ("m1", "m2", "m3", "m4", "m5"):
            self.assertEqual(self.c[n]["class"], "signal", n)

    def test_bias_chain(self):
        for n in ("mref", "mb", "mb2"):
            self.assertEqual(self.c[n]["class"], "bias", n)

    def test_dummies(self):
        for n in ("mdn", "mds", "moff"):
            self.assertEqual(self.c[n]["class"], "dummy", n)

    def test_all_kept(self):
        self.assertEqual(set(self.c), {d["name"] for d in DEVS})

    def test_equal_d_g_s(self):
        c = devclass.classify([D("m1", "n", "a", "vip", "t"), D("m2", "n", "out", "vin", "t"), D("z", "n", "q", "q", "q")], ROLES, None)
        self.assertEqual(c["z"]["class"], "dummy")

    def test_no_anchor_keeps_signal(self):
        c = devclass.classify([D("a", "n", "x", "y", "vss")], {"vss": "supply_neg"})
        self.assertEqual(c["a"]["class"], "signal")


class MarginRule(TestCase):
    MARG = {"m1": 0.30, "m2": 0.02, "mref": -0.2, "mdn": -0.5}
    CL = {"m1": "signal", "m2": "signal", "mref": "bias", "mdn": "dummy"}

    def test_old_rule_counts_everything(self):
        self.assertEqual(len(guards.margin_problems(self.MARG)), 3)

    def test_signal_only(self):
        sig, other = guards.split_by_class(self.MARG, self.CL)
        self.assertEqual(set(sig), {"m1", "m2"})
        self.assertEqual(len(guards.margin_problems(sig)), 1)      # m2 at 20 mV < 50 mV
        self.assertEqual(set(other), {"mref", "mdn"})

    def test_other_is_information_with_both_margins(self):
        _, other = guards.split_by_class(self.MARG, self.CL)
        rep = guards.other_report(other, self.CL)
        self.assertEqual(rep["bias"]["below_50mV"], ["mref"])
        self.assertEqual(rep["dummy"]["below_100mV"], ["mdn"])

    def test_gray_100_next_to_50(self):
        sig, _ = guards.split_by_class({"a": 0.07, "b": 0.2}, {})
        self.assertEqual(guards.margin_problems(sig), [])
        self.assertEqual(guards.gray_below(sig), ["a"])

    def test_unknown_device_counts_as_signal(self):
        sig, _ = guards.split_by_class({"q": -1.0}, {"m1": "bias"})
        self.assertIn("q", sig)


def fixture_cols(devs, pts, f):
    cols = {}
    for d in devs:
        for fn in ("lx3", "lv10", "lx2", "lv9", "lx4"):
            cols[(fn, mospath.full({}, d))] = [0.0] * len(pts)
    for k, v in enumerate(pts):
        for d in devs:
            vds, vdsat = f(d, v)
            K = lambda fn: (fn, mospath.full({}, d))
            cols[K("lx3")][k] = vds; cols[K("lv10")][k] = vdsat
            cols[K("lx2")][k] = 0.7; cols[K("lv9")][k] = 0.4; cols[K("lx4")][k] = 1e-5
    return cols


class ServoSweep(TestCase):
    def S(self, check=None):
        return SimpleNamespace(vss=0.0, vdd=3.3, pos_pin="vip", neg_pin="vin", out_pin="out", mos_paths={}, check=check)

    def test_servo_body_is_dc_short_from_output_to_inverting_input(self):
        b = cardgen.sweep_body(self.S(), 1.65, servo=True)
        self.assertTrue(any(l.startswith("lcg_sv out vin") for l in b))
        self.assertFalse(any(l.startswith("ecg_fb") for l in b))

    def test_fixed_output_body_unchanged(self):
        b = cardgen.sweep_body(self.S(), 1.65)
        self.assertTrue(any(l.startswith("ecg_fb vin 0 out cg_ref 1e4") for l in b))

    def test_bias_device_in_triode_does_not_hide_the_vcm_range(self):
        pts = [round(0.05 * i, 2) for i in range(0, 67)]
        def f(d, v):
            if d == "mbias":
                return 0.01, 0.2            # triode at every VCM (self-biased stack)
            return (0.5, 0.1) if 0.84 <= v <= 1.46 else (0.02, 0.1)   # signal device saturated only in the servo range (systematic offset fixture)
        devs = ["m1", "mbias"]
        cols = fixture_cols(devs, pts, f)
        old = cardgen.find_icmr(cardgen.eval_sweep(self.S(), {}, devs, pts, cols))
        new = cardgen.find_icmr(cardgen.eval_sweep(self.S({"m1"}), {}, devs, pts, cols))
        self.assertFalse(old["ok"])
        self.assertTrue(new["ok"])
        self.assertAlmostEqual(0.5 * (new["lo"] + new["hi"]), 1.15, delta=0.03)

    def test_other_fails_listed(self):
        cols = fixture_cols(["m1", "mb"], [0.5], lambda d, v: (0.01, 0.2) if d == "mb" else (0.5, 0.1))
        r = cardgen.eval_sweep(self.S({"m1"}), {}, ["m1", "mb"], [0.5], cols)[0]
        self.assertEqual(r["fails"], [])
        self.assertEqual(r["other_fails"], ["mb"])


class UserVcmAndBiasPins(TestCase):
    def test_user_vcm_pin_map_first(self):
        self.assertEqual(autocard.user_vcm({"vcm_v": "1.65"}, 0.9), 1.65)

    def test_user_vcm_job_fallback_and_none(self):
        self.assertEqual(autocard.user_vcm({}, 0.9), 0.9)
        self.assertIsNone(autocard.user_vcm({}, None))
        self.assertIsNone(autocard.user_vcm({"vcm_v": ""}, None))

    def test_user_vcm_garbage_is_an_error(self):
        with self.assertRaises(autocard.CardError):
            autocard.user_vcm({"vcm_v": "abc"})

    def test_four_bias_voltage_pins(self):
        ports = ["vp", "vn", "v1", "v2", "vout", "b1", "b2", "b3", "b4"]
        pm = {"pins": {"vdd": "vp", "vss": "vn", "vinp": "v1", "vinn": "v2", "vout": "vout", "vbias": "b1", "vbias2": "b2", "vbias3": "b3", "vbias4": "b4"},
              "bias": {"vbias_v": 0.7, "vbias2_v": 0.8, "vbias3_v": 0.9, "vbias4_v": 1.0}}
        roles = autocard.user_roles(pm, ports)
        self.assertEqual([roles[p] for p in ("b1", "b2", "b3", "b4")], ["bias_voltage"] * 4)
        self.assertEqual(autocard._vbias_user(pm), {"b1": 0.7, "b2": 0.8, "b3": 0.9, "b4": 1.0})

    def test_reject_reasons_no_cap_from_bias_saturation(self):
        card = {"topology": "auto:folded_cascode_OTA", "icmr": [0.5, 1.5], "auto": {"confidence": {"overall": 0.95}, "open_questions": []}, "roles": {}}
        with mock.patch.object(autocard.M, "applicable", return_value=(True, "")):
            why = autocard.reject_reasons(card)
        self.assertFalse([w for w in why if "confidence" in w or "saturates" in w])


if __name__ == "__main__":
    unittest.main()
