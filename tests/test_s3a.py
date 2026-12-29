"""S3a tests (layer 1): engine/timescale.py, methods.build(ts=...), Agent.evaluate pass 2 (HSPICE mocked), SAED90 identity without ts (against tag tech-S2)."""
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import ROOT, optable, captab, TestCase

import methods as M
import timescale as TS

BASE = ROOT / "validation/tech/baseline"


def card(name):
    return json.loads((BASE / f"{name}.card.json").read_text())


TS1 = {"sr": 1e6, "ugf": 1e6, "c_out": 1e-12, "i_tail": 1e-6, "gm_in": 1e-4, "sr_src": "x", "ugf_src": "y"}



_RAIL_COPY = re.compile(r"(?:(?:vdd|vss|vcm|vp|vn|lfb|cfb|cl)_t |ib_\S+_t |xt )")


def _optional_meas(line):
    import methods as M
    t = line.split()
    return t[:1] == [".meas"] and len(t) > 2 and t[2] in M.OPTIONAL_MEAS

class _Variant(TestCase):
    def setUp(self):
        self._v = TS.VARIANT

    def tearDown(self):
        TS.VARIANT = self._v

    def set(self, v):
        TS.VARIANT = v


class Derived(_Variant):
    def test_formulas(self):
        d = TS.derived(TS1, 1.0)
        self.assertAlmostEqual(d["t_slew"], 1.0 / (0.9 * 1e6), delta=1e-15)
        tau = 1 / (2 * math.pi * 1e6)
        self.assertAlmostEqual(d["pw"], d["t_slew"] + math.log(1000) * tau, delta=1e-15)
        self.assertAlmostEqual(d["td"], 0.1 * d["t_slew"], delta=1e-18)
        self.assertAlmostEqual(d["te"], d["t_slew"] / 100, delta=1e-18)
        self.assertAlmostEqual(d["step"], d["t_slew"] / 1000, delta=1e-18)

    def test_none_zero_missing_dv(self):
        for ts in (None, {}, {"sr": 0, "ugf": 1e6}, {"sr": None, "ugf": 1e6}, {"sr": 1e6, "ugf": 0}, {"sr": 1e6, "ugf": None}, {"sr": 1e6}, {"ugf": 1e6}):
            with self.subTest(ts=ts):
                self.assertIsNone(TS.derived(ts, 1.0))
        for dv in (0, -1.0):
            with self.subTest(dv=dv):
                self.assertIsNone(TS.derived(TS1, dv))

    def test_negative_sr_or_ugf_rejected(self):
        # derived() only tests truthiness: a negative SR_pred / UGF_pred gives a negative t_slew / pw / edge time instead of None.
        # Unreachable through timescale.predict (abs() everywhere) but derived() is a public function; the old constants must win.
        for ts in ({"sr": -1e6, "ugf": 1e6}, {"sr": 1e6, "ugf": -1e6}):
            with self.subTest(ts=ts):
                self.assertIsNone(TS.derived(ts, 1.0))

    def test_negative_sr_gives_negative_edge_in_deck(self):
        td, te, pw, tstop, step, d = TS.slew_times({"sr": -1e6, "ugf": 1e6}, 1.0, 20e-9, {"td": 5e-9, "te": 10e-12, "pw": 20e-9, "step": 1e-12})
        self.assertGreater(te, 0, "negative SR_pred produces a negative pulse edge time %g" % te)

    def test_nan_inf_are_not_guarded_documented(self):
        # nan is truthy and nan>0 is False... derived(nan-ts) must not crash; result is nan-valued
        d = TS.derived({"sr": float("nan"), "ugf": 1e6}, 1.0)
        self.assertTrue(d is None or math.isnan(d["pw"]))


class SlewTimes(_Variant):
    OLD = {"td": 5e-9, "te": 10e-12, "pw": 100e-9, "step": 1e-12}

    def test_no_ts_returns_old_exactly(self):
        for ts in (None, {}, {"sr": 0, "ugf": 1}):
            r = TS.slew_times(ts, 1.0, 100e-9, self.OLD)
            self.assertEqual(r, (5e-9, 10e-12, 100e-9, 2 * 5e-9 + 2 * 100e-9, 1e-12, None))

    def test_old_tstop_given(self):
        r = TS.slew_times(None, 1.0, 20e-9, {"td": 5e-9, "te": 50e-12, "pw": 200e-9, "tstop": 400e-9, "step": 20e-12})
        self.assertEqual(r[3], 400e-9)

    def test_variant_B_max_min(self):
        self.set("B")
        # fast circuit: derived values are smaller than the old constants -> old kept (max for durations, min for the edge)
        fast = {"sr": 1e9, "ugf": 1e9}
        td, te, pw, tstop, step, d = TS.slew_times(fast, 0.5, 100e-9, self.OLD)
        self.assertEqual((td, pw), (5e-9, 100e-9))
        self.assertEqual(te, min(10e-12, d["te"]))
        self.assertLess(te, 10e-12)                                    # edge: min -> the faster one
        self.assertEqual(tstop, 2 * 5e-9 + 2 * 100e-9)
        self.assertEqual(step, 1e-12)
        # slow circuit: durations grow, the edge stays at the old 10 ps (min)
        slow = {"sr": 1e6, "ugf": 1e6}
        td, te, pw, tstop, step, d = TS.slew_times(slow, 0.5, 100e-9, self.OLD)
        self.assertEqual(pw, d["pw"])
        self.assertEqual(td, d["td"])
        self.assertEqual(te, 10e-12)
        self.assertAlmostEqual(tstop, 2 * td + 2 * pw, delta=1e-15)

    def test_variant_B_never_below_old(self):
        self.set("B")
        for sr in (1e4, 1e6, 1e8, 1e10):
            for ugf in (1e4, 1e6, 1e8, 1e10):
                for dv in (0.1, 0.5, 2.0):
                    td, te, pw, tstop, step, d = TS.slew_times({"sr": sr, "ugf": ugf}, dv, 100e-9, self.OLD)
                    with self.subTest(sr=sr, ugf=ugf, dv=dv):
                        self.assertGreaterEqual(td, 5e-9)
                        self.assertGreaterEqual(pw, 100e-9)
                        self.assertLessEqual(te, 10e-12)
                        self.assertGreaterEqual(tstop, 2 * td + 2 * pw - 1e-18)
                        self.assertTrue(td > 0 and te > 0 and step > 0)

    def test_pure_variant_equals_derived(self):
        self.set("pure")
        ts = {"sr": 1e8, "ugf": 1e9}
        td, te, pw, tstop, step, d = TS.slew_times(ts, 0.5, 100e-9, self.OLD)
        self.assertEqual((td, te, pw, step), (d["td"], d["te"], d["pw"], d["step"]))
        self.assertAlmostEqual(tstop, 2 * td + 2 * pw, delta=1e-18)
        self.assertLess(pw, 100e-9)              # pure may SHORTEN the pulse (B never does)

    def test_pure_has_no_point_cap_documented(self):
        self.set("pure")
        ts = {"sr": 1e9, "ugf": 1e3}             # tau huge compared with t_slew: very many points with step = t_slew/1000
        td, te, pw, tstop, step, d = TS.slew_times(ts, 1.0, 100e-9, self.OLD)
        self.assertGreater(tstop / step, TS.NPTS_MAX)

    def test_lpcas_like_slow_circuit_pw_in_microseconds(self):
        self.set("B")
        ts = {"sr": 0.15e6, "ugf": 390e3}        # 0.15 V/us, 50 pF class, UGF ~390 kHz
        td, te, pw, tstop, step, d = TS.slew_times(ts, 1.0, 100e-9, self.OLD)
        self.assertGreater(pw, 5e-6)
        self.assertLess(pw, 50e-6)
        self.assertAlmostEqual(d["t_slew"], 1.0 / (0.9 * 0.15e6), delta=1e-9)
        self.assertGreater(tstop, 2 * pw)

    def test_npts_cap(self):
        self.set("B")
        # old 1 ps step kept while tstop/1ps <= 1e6 (tstop <= 1 us)
        td, te, pw, tstop, step, d = TS.slew_times({"sr": 1e8, "ugf": 1e8}, 0.5, 100e-9, self.OLD)
        self.assertLessEqual(tstop, 1e-6)
        self.assertEqual(step, 1e-12)
        # a long run: step grows so that the point count is <= NPTS_MAX
        for sr, ugf in ((0.15e6, 390e3), (1e3, 1e3), (1e2, 1e6)):
            td, te, pw, tstop, step, d = TS.slew_times({"sr": sr, "ugf": ugf}, 1.0, 100e-9, self.OLD)
            with self.subTest(sr=sr, ugf=ugf):
                self.assertLessEqual(tstop / step, TS.NPTS_MAX * (1 + 1e-9))
                self.assertGreaterEqual(step, d["step"] * (1 - 1e-12))

    def test_npts_cap_boundary_exact(self):
        self.set("B")
        # tstop exactly NPTS_MAX*old step -> old step kept; just above -> larger step
        old = {"td": 5e-9, "te": 10e-12, "pw": 100e-9, "step": 1e-12, "tstop": 1e-6}
        self.assertEqual(TS.slew_times(None, 1, 100e-9, old)[4], 1e-12)
        old["tstop"] = 1.0001e-6
        r = TS.slew_times(None, 1, 100e-9, old)
        self.assertEqual(r[4], 1e-12)           # no ts: the old values are returned untouched even when they exceed the cap (documented)

    def test_old_literal_text_kept_when_nothing_changes(self):
        r = TS.slew_times(None, 0.5, 20e-9, {"td": 5e-9, "te": 10e-12, "pw": 20e-9, "step": 1e-12})
        self.assertEqual(r[:3], (5e-9, 10e-12, 20e-9))


class AcStop(_Variant):
    def test_none_zero(self):
        for ts in (None, {}, {"ugf": 0}, {"ugf": None}):
            self.assertEqual(TS.ac_stop(ts, 1e9), 1e9)

    def test_negative_ugf_crashes(self):
        # math.log10 of a negative number raises ValueError instead of returning the old limit (unreachable via predict(): abs())
        self.assertEqual(TS.ac_stop({"ugf": -1e6}, 1e9), 1e9)

    def test_decade_rounding_pure(self):
        self.set("pure")
        for ugf, want in ((1e6, 1e7), (1.0001e6, 1e8), (9.9e5, 1e7), (3.8e5, 1e7), (1e5, 1e6), (2.5e9, 1e11), (1e3, 1e4), (1e9, 1e10), (5e10, 1e12)):
            with self.subTest(ugf=ugf):
                self.assertEqual(TS.ac_stop({"ugf": ugf}, 1e9), want)

    def test_decade_rounding_exact_powers_of_ten(self):
        self.set("pure")
        for k in range(1, 13):
            with self.subTest(k=k):
                self.assertEqual(TS.ac_stop({"ugf": 10.0 ** k}, 1.0), 10.0 ** (k + 1))

    def test_variant_B_is_max_with_old(self):
        self.set("B")
        self.assertEqual(TS.ac_stop({"ugf": 400e3}, 1e9), 1e9)          # derived 1e7 < old
        self.assertEqual(TS.ac_stop({"ugf": 2.5e9}, 1e9), 1e11)         # derived above the old limit
        self.assertEqual(TS.ac_stop({"ugf": 2.5e9}, 10e9), 1e11)
        self.assertEqual(TS.ac_stop({"ugf": 4e8}, 1e9), 1e10)

    def test_pure_can_shrink_below_old(self):
        self.set("pure")
        self.assertEqual(TS.ac_stop({"ugf": 400e3}, 1e9), 1e7)


class Passes(_Variant):
    def test_pulse_pw_reads_the_vin_line(self):
        self.assertEqual(TS.pulse_pw("vdd vdd 0 1\nvin vin 0 pulse 0.2 0.9 5e-09 1e-12 1e-12 2e-08 5e-08\n"), 20e-9)
        self.assertIsNone(TS.pulse_pw("vin vin 0 pulse 0.2 0.9 5n 1p 1p 20n 50n"))   # SPICE suffixes are not read (the builders write plain numbers)
        self.assertEqual(TS.pulse_pw("VIN  vin  0  PULSE 0 1 1e-9 1e-11 1e-11 2.5e-06 5e-06"), 2.5e-6)
        self.assertIsNone(TS.pulse_pw("vin vin 0 0.5"))
        self.assertIsNone(TS.pulse_pw(""))
        self.assertIsNone(TS.pulse_pw("vinx vinx 0 pulse 0 1 1 1 1 7 9"))
        self.assertIsNone(TS.pulse_pw("vin vin 0 pulse 0 1 1n 1p 1p {pw} 9n"))      # parameter, not a number

    def test_too_short(self):
        ts = {"sr": 1e6, "ugf": 1e6}
        settle = TS.N_SETTLE / (2 * math.pi * 1e6)
        self.assertTrue(TS.too_short(ts, {"slewrate": 1e6}, 1.0, 1e-6 + settle - 1e-9))
        self.assertFalse(TS.too_short(ts, {"slewrate": 1e6}, 1.0, 1e-6 + settle + 1e-9))

    def test_too_short_nothing_to_compare(self):
        ts = {"sr": 1e6, "ugf": 1e6}
        for args in ((None, {"slewrate": 1e6}, 1.0, 1e-9), (ts, {}, 1.0, 1e-9), (ts, {"slewrate": 0}, 1.0, 1e-9), (ts, {"slewrate": -5}, 1.0, 1e-9),
                     (ts, {"slewrate": 1e6}, 1.0, None), (ts, {"slewrate": 1e6}, 1.0, 0), (ts, {"slewrate": 1e6}, 0, 1e-9), (ts, {"slewrate": 1e6}, -1, 1e-9),
                     ({"sr": 1e6}, {"slewrate": 1e6}, 1.0, 1e-9), ({"sr": 1e6, "ugf": 0}, {"slewrate": 1e6}, 1.0, 1e-9)):
            with self.subTest(args=args):
                self.assertFalse(TS.too_short(*args))

    def test_with_measured_sr_never_raises_it(self):
        ts = {"sr": 1e6, "ugf": 1e6, "sr_src": "pred"}
        self.assertEqual(TS.with_measured_sr(ts, {"slewrate": 2e5})["sr"], 2e5)
        self.assertEqual(TS.with_measured_sr(ts, {"slewrate": 5e6})["sr"], 1e6)
        n = TS.with_measured_sr(ts, {"slewrate": 2e5})
        self.assertIn("measured", n["sr_src"])
        self.assertEqual(ts["sr"], 1e6)                    # input not modified
        self.assertEqual(n["ugf"], 1e6)

    def test_with_measured_sr_without_slewrate(self):
        with self.assertRaises(KeyError):
            TS.with_measured_sr({"sr": 1e6}, {})


class Predict(_Variant):
    """timescale.predict on a hand-made follower .op listing: the card comes from the baseline (5T DA90_golden)."""

    def setUp(self):
        super().setUp()
        self.card = card("DA90_golden")
        import topo
        self.sd = M.slew_devices(self.card)

    def lis(self, itail=20e-6, gm=2e-4, cout="1.02p", pair_gm=None):
        rows = [dict(inst="xdut", element=self.sd["tail"], id=itail, gm=1e-4, vds=0.3, vdsat=0.1, vth=0.4)]
        for k, p in enumerate(self.sd["pair"]):
            rows.append(dict(inst="xdut", element=p, id=itail / 2, gm=(pair_gm or [gm, gm])[k], vds=0.3, vdsat=0.1, vth=0.4))
        return optable(rows) + captab([(0, "out", cout)])

    def test_5t_numbers(self):
        r = TS.predict(self.card, self.lis(), 1e-12)
        self.assertNotIn("why", r)
        self.assertAlmostEqual(r["sr"], 20e-6 / 1.02e-12, delta=1)
        self.assertAlmostEqual(r["ugf"], 2e-4 / (2 * math.pi * 1.02e-12), delta=1e3)
        self.assertEqual(r["type"], "ota5t")
        self.assertIn("C_out,tot", r["c_src"])

    def test_pair_gm_averaged(self):
        r = TS.predict(self.card, self.lis(pair_gm=[1e-4, 3e-4]), 1e-12)
        self.assertAlmostEqual(r["gm_in"], 2e-4)

    def test_implausible_gm_over_id_falls_back_with_reason(self):
        # q/kT at 25 C = 38.9 /V (x1.1 tolerance); gm/(Itail/2) = 2e-4/1e-8 = 2e4 /V: not a biased pair
        r = TS.predict(self.card, self.lis(itail=2e-8, gm=2e-4), 1e-12)
        self.assertIn("implausible probe", r["why"])
        self.assertNotIn("sr", r)

    def test_plausibility_boundary(self):
        qkt = 1.602176634e-19 / (1.380649e-23 * (25.0 + 273.15))
        itail = 20e-6
        ok = 1.09 * qkt * itail / 2
        bad = 1.11 * qkt * itail / 2
        self.assertNotIn("why", TS.predict(self.card, self.lis(itail=itail, gm=ok), 1e-12))
        self.assertIn("implausible", TS.predict(self.card, self.lis(itail=itail, gm=bad), 1e-12)["why"])

    def test_zero_tail_current_is_not_a_crash(self):
        r = TS.predict(self.card, self.lis(itail=0.0), 1e-12)
        self.assertIn("why", r)

    def test_missing_rows_and_empty_listing(self):
        self.assertIn("why", TS.predict(self.card, "", 1e-12))
        self.assertIn("rows missing", TS.predict(self.card, optable([dict(inst="xdut", element="zz", id=1e-6, gm=1e-4)]), 1e-12)["why"])

    def test_no_captab_uses_cl_and_says_so(self):
        r = TS.predict(self.card, self.lis().split(" maximum nodal")[0], 1e-12)
        self.assertEqual(r["c_out"], 1e-12)
        self.assertIn("C_L only", r["c_src"])

    def test_captab_below_cl_uses_cl(self):
        r = TS.predict(self.card, self.lis(cout="0.4p"), 1e-12)
        self.assertEqual(r["c_out"], 1e-12)
        self.assertIn("C_L only", r["c_src"])

    def test_zero_cout_uses_cl(self):
        r = TS.predict(self.card, self.lis(cout="0."), 1e-12)
        self.assertEqual(r["c_out"], 1e-12)

    def test_negative_cout_uses_cl(self):
        r = TS.predict(self.card, self.lis(cout="-2p"), 1e-12)
        self.assertEqual(r["c_out"], 1e-12)

    def test_card_without_pair_or_tail(self):
        r = TS.predict({"pins": [], "roles": {}, "auto": {"devices": []}}, "", 1e-12)
        self.assertIn("why", r)

    def test_exception_is_reported_not_raised(self):
        r = TS.predict(None, "", 1e-12)
        self.assertIn("why", r)

    def test_tso_min_of_tail_and_output_terms(self):
        c = card("TSO90")
        sd = M.slew_devices(c)
        self.assertEqual(sd["type"], "tso")
        rows = [dict(inst="xdut", element=sd["tail"], id=20e-6, gm=1e-4), dict(inst="xdut", element=sd["out_src"], id=30e-6, gm=1e-4)]
        for p in sd["pair"]:
            rows.append(dict(inst="xdut", element=p, id=10e-6, gm=2e-4))
        lis = optable(rows) + captab([(0, "out", "2.1424p")])
        r = TS.predict(c, lis, 1e-12)
        tail_lim = 20e-6 / sd["cc"]
        out_lim = 30e-6 / 2.1424e-12
        self.assertAlmostEqual(r["sr"], min(tail_lim, out_lim), delta=1)
        self.assertAlmostEqual(r["ugf"], 2e-4 / (2 * math.pi * sd["cc"]), delta=10)       # C_dom = Cc for the two-stage
        # Cc is in captab already: the output term must not add it again
        self.assertNotAlmostEqual(r["sr"], min(tail_lim, 30e-6 / (2.1424e-12 + sd["cc"])), delta=1)

    def test_fco_min_current_over_ctot(self):
        c = card("FCO90")
        sd = M.slew_devices(c)
        self.assertEqual(sd["type"], "fco")
        rows = [dict(inst="xdut", element=sd["tail"], id=40e-6, gm=1e-4)]
        rows += [dict(inst="xdut", element=p, id=20e-6, gm=2e-4) for p in sd["pair"]]
        rows += [dict(inst="xdut", element=f, id=(15e-6 if k == 0 else 25e-6), gm=1e-4) for k, f in enumerate(sd["fold"])]
        r = TS.predict(c, optable(rows) + captab([(0, "out", "1.03p")]), 1e-12)
        self.assertAlmostEqual(r["sr"], 15e-6 / 1.03e-12, delta=1)
        self.assertAlmostEqual(r["ugf"], 2e-4 / (2 * math.pi * 1.03e-12), delta=1e3)


class BuildWithTs(_Variant):
    def build(self, name, tid, ts, params=None):
        c = card(name)
        (body, meas), p = M.build(tid, c, c["subckt"], params or {}, ts=ts)
        return body, meas, p

    def test_slew_slow_circuit_pulse_and_consistency(self):
        ts = {"sr": 0.15e6, "ugf": 390e3, "c_out": 50e-12, "i_tail": 1e-5, "gm_in": 1e-4}
        body, meas, p = self.build("DA90_golden", "tran_slew", ts)
        pw = TS.pulse_pw(body)
        dv = p["vh"] - p["vl"]
        d = TS.derived(ts, dv)
        self.assertAlmostEqual(pw, float("%.6g" % d["pw"]) , delta=d["pw"] * 1e-5)
        self.assertGreater(pw, 1e-6)
        import re
        td = float(re.search(r"(?m)^vin vin 0 pulse \S+ \S+ (\S+)", body).group(1))
        m_hi = float(re.search(r"vout_hi find v\(out\) at=(\S+)", meas).group(1))
        tstop = float(re.search(r"\.tran \S+ (\S+)", body).group(1))
        self.assertAlmostEqual(m_hi, td + pw - 1e-9, delta=1e-6 * pw)       # vout_hi sampled just before the falling edge
        self.assertGreaterEqual(tstop, td + 2 * pw)
        step = re.search(r"\.tran (\S+) ", body).group(1)
        self.assertNotEqual(step, "1p")                                       # point cap: the old 1 ps step dropped

    def test_slew_sample_time_before_edge_shorter_than_old(self):
        ts = {"sr": 1e9, "ugf": 1e9}
        body, meas, p = self.build("DA90_golden", "tran_slew", ts)
        self.assertIn("isupply find par('abs(i(vdd))') at=", meas)

    def test_slew_fast_circuit_keeps_old_pulse_in_B(self):
        self.set("B")
        body, meas, p = self.build("DA90_golden", "tran_slew", {"sr": 1e10, "ugf": 1e10})
        body0, _, _ = self.build("DA90_golden", "tran_slew", None)
        self.assertEqual(TS.pulse_pw(body), TS.pulse_pw(body0))
        self.assertEqual(TS.pulse_pw(body0), 20e-9)

    def test_ts_with_zero_values_equals_no_ts(self):
        for name in ("DA90_golden", "TSO90", "FCO90"):
            for tid in ("tran_slew", "ac_loop", "cmrr", "psrr"):
                with self.subTest(card=name, test=tid):
                    self.assertEqual(self.build(name, tid, {"sr": 0, "ugf": 0})[:2], self.build(name, tid, None)[:2])

    def test_ac_upper_limit(self):
        for ugf, want in ((4e5, "10g"), (3e9, "1e+11")):
            with self.subTest(ugf=ugf):
                body, meas, p = self.build("DA90_golden", "ac_loop", {"sr": 1e7, "ugf": ugf})
                self.assertTrue(body.splitlines()[-1].endswith(want), body.splitlines()[-1])
        body, _, _ = self.build("DA90_golden", "cmrr", {"sr": 1e7, "ugf": 3e9})
        self.assertTrue(body.splitlines()[-1].endswith("1e+11"))
        body, _, _ = self.build("DA90_golden", "cmrr", {"sr": 1e7, "ugf": 3e5})
        self.assertTrue(body.splitlines()[-1].endswith(" 1g"))

    def test_ac_pure_variant_shrinks_limit(self):
        self.set("pure")
        body, _, _ = self.build("DA90_golden", "ac_loop", {"sr": 1e7, "ugf": 3e5})
        self.assertTrue(body.splitlines()[-1].endswith(" 1e+07"), body.splitlines()[-1])

    def test_offset_and_power_ignore_ts(self):
        c = card("DA90_golden")
        for tid in ("offset", "power_area"):
            a, _ = M.build(tid, c, c["subckt"], {}, ts={"sr": 1e3, "ugf": 1e3})
            b, _ = M.build(tid, c, c["subckt"], {})
            self.assertEqual(a, b)

    def test_rail_step_derived_and_unchanged(self):
        c = card("DA90_golden")
        p = M.resolve("tran_slew", {}, c)
        old = M.build_slew_rail(c, c["subckt"], p)
        self.assertIn("pulse 0 1.2 20n 50p 50p 200n 400n", old[0])
        self.assertIn(".tran 20p 400n", old[0])
        self.assertEqual(M.build_slew_rail(c, c["subckt"], p, ts={"sr": 2e8, "ugf": 1e9}), old)          # derived values all inside the old ones (edge 67 ps >= 50 ps): B keeps the old constants byte for byte
        slow = M.build_slew_rail(c, c["subckt"], p, ts={"sr": 1e6, "ugf": 1e6})
        self.assertNotEqual(slow, old)
        self.assertNotIn("20n 50p 50p 200n 400n", slow[0])
        self.assertIn("vout_hi max v(out) from=", slow[1])
        # second deck (levels) on the derived scale uses the same sample time before the edge
        s2 = M.build_slew_rail(c, c["subckt"], p, levels=(0.1, 1.0), ts={"sr": 1e6, "ugf": 1e6})
        self.assertIn(".meas tran t20 when", s2[1])
        self.assertNotIn(".meas tran itail find", s2[1])
        self.assertIn(".meas tran itail_max_r max", s2[1])   # M-109

    def test_probe_ac_limit(self):
        c = card("DA90_golden")
        p = M.resolve("cmrr", {}, c)
        self.assertTrue(M.build_probe(c, c["subckt"], p)[0].endswith("1g"))
        self.assertTrue(M.build_probe(c, c["subckt"], p, ts={"sr": 1, "ugf": 5e9})[0].endswith("1e+11"))


def _flo_norm(l):
    """v5.6 (R53, documented): the AC sweep start and the gain read point are now 1 mHz (A&H 2e Sec. 6.1 p.247) instead of 1 Hz / 10 Hz; the frequency tokens are masked on both sides."""
    l = re.sub(r"^(\s*\.ac dec \d+ )\S+", r"\1F0", l)
    return re.sub(r"^(\s*\.meas ac \w+ find vdb\(\w+\) at=)\S+", r"\1F0", l)


class Saed90WithoutTsReproducesOldDecks(TestCase):
    """build(..., ts=None) of the S3a engine gives the same deck text as the engine at tag tech-S2 (before S3a), for all 15 SAED90 cards and every builder."""

    DRIVER = r'''
import json, sys
root = sys.argv[1]
sys.path[:0] = [root + "/engine", root + "/scripts"]
import methods as M, guards as G
out = {}
for f in sorted(__import__("pathlib").Path(sys.argv[2]).glob("*.card.json")):
    c = json.loads(f.read_text()); d = {}
    for tid in M.METHODS:
        (b, m), p = M.build(tid, c, c["subckt"], {})
        d[tid] = [b, m, json.dumps(p, sort_keys=True)]
        if tid in ("ac_loop", "cmrr", "psrr"):
            d[tid + "_probe"] = list(M.build_probe(c, c["subckt"], p))
        if tid == "tran_slew":
            d["rail1"] = list(M.build_slew_rail(c, c["subckt"], p))
            d["rail2"] = list(M.build_slew_rail(c, c["subckt"], p, levels=(0.1, 1.0)))
    out[f.name] = d
print(json.dumps(out))
'''

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        r = subprocess.run("git archive tech-S2 engine scripts config | tar -x -C " + cls.tmp, shell=True, cwd=ROOT, capture_output=True, text=True)
        cls.ok = r.returncode == 0 and (Path(cls.tmp) / "engine/methods.py").exists()
        if not cls.ok:
            return
        def run(root):
            p = subprocess.run([sys.executable, "-I", "-c", cls.DRIVER, str(root), str(BASE)], capture_output=True, text=True, cwd=root)
            if p.returncode:
                raise RuntimeError(p.stderr[-800:])
            return json.loads(p.stdout)
        cls.old, cls.new = run(cls.tmp), run(ROOT)

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        if not self.ok:
            self.skipTest("git tag tech-S2 not available")

    @staticmethod
    def _documented(v):
        """S3c: the only differences between tag tech-S2 and the current engine for ts=None are those S3b documents (validation/tech/S3b/REPORT.md, Gates G1):
        comment lines (average-slope text, 'slewrate = min' label, fco limit text) and the added `.meas tran sr_avg_f` line. They are removed from both sides; any other
        difference still fails. Returns the normalised copy of a [body, meas, params] entry."""
        out = []
        for e in v:
            if isinstance(e, str):
                e = re.sub(r'"flo": [0-9.e-]+', '"flo": F0', e)
                out.append("\n".join(_flo_norm(l) for l in e.splitlines() if not l.lstrip().startswith("*") and not re.match(r"\s*\.meas\s+tran\s+sr_avg_f\b", l)
                                     and not re.match(r"\s*\.meas\s+ac\s+gain_x10\b", l) and l.strip() != ".option unwrap"
                                     and not _optional_meas(l)     # v5.7 WP05/WP06: added diagnostic measures (methods.OPTIONAL_MEAS)
                                     and not re.match(r"\s*\.meas\s+tran\s+itail_max_[rf]\b", l)   # M-109: added window-maximum tail current (DA)
                                     and not _RAIL_COPY.match(l)))   # v5.7 WP06: the added negative-rail copy T of ac_rejection   # R74: .option unwrap is a documented change of the ac_loop deck
            else:
                out.append(e)
        return out

    def test_all_cards_all_builders_identical(self):
        self.assertEqual(sorted(self.old), sorted(self.new))
        self.assertEqual(len(self.old), 15)
        n = 0
        for card_, d in self.old.items():
            for key, val in d.items():
                n += 1
                with self.subTest(card=card_, deck=key):
                    self.assertEqual(self._documented(self.new[card_][key]), self._documented(val))
        self.assertGreater(n, 15 * 8)

    def test_s3b_documented_changes_are_present_and_only_these(self):
        # the S3b additions exist in the slew decks (sr_avg_f) and nowhere else; the old engine has none
        for card_ in self.old:
            for key in self.old[card_]:
                new_t = "\n".join(map(str, self.new[card_][key]))
                old_t = "\n".join(map(str, self.old[card_][key]))
                with self.subTest(card=card_, deck=key):
                    self.assertNotIn("sr_avg_f", old_t)
                    self.assertEqual("sr_avg_f" in new_t, key in ("tran_slew", "rail2"))

    def test_pre_S3a_engine_really_differs_when_ts_given(self):
        # sanity of the comparison itself: the tag has no `ts` parameter
        self.assertFalse("ts=" in (Path(self.tmp) / "engine/methods.py").read_text().split("def build(")[1].split(")")[0])


# ------------------------------------------------------------------ Agent.evaluate pass 2 with HSPICE mocked
class _Log:
    def __init__(self):
        self.warns = []

    def warn(self, msg, **k):
        self.warns.append(msg)

    info = error = sim_output = llm_call = lambda *a, **k: None


class AgentPass2(_Variant):
    def setUp(self):
        super().setUp()
        import agent
        self.agent = agent
        self.card = card("DA90_golden")
        pl = mock.Mock()
        pl.card, pl.circ, pl.lg = self.card, {"subckt": self.card["subckt"]}, _Log()
        pl.assemble = lambda tid, body, meas: f"* {tid}\n{body}\n{meas}\n.end\n"
        self.a = agent.Agent(pl)
        self.a.measure_cout = lambda *x, **k: None
        self.a.guard_margin_follower = lambda *x, **k: []
        self.a.textbook = lambda *x, **k: {}
        self.ts = {"sr": 1e7, "ugf": 1e6, "c_out": 1e-12, "i_tail": 1e-5, "gm_in": 1e-4}
        self.a.scales = lambda wd, vm: self.ts

    def run_eval(self, slewrates, ts=None, failed=None):
        agent = self.agent
        seq = list(slewrates)
        calls = {"sim": 0, "read": 0}
        pws = []

        def fake_run(wd, name, **k):
            calls["sim"] += 1
            pws.append(TS.pulse_pw((Path(wd) / name).read_text()))
            return {"stdout": "", "rc": 0}

        def fake_read(wd, base, with_failed=False):
            v = seq[min(calls["read"], len(seq) - 1)]
            calls["read"] += 1
            vals = {"slewrate": v, "vout_hi": 1.1, "vout_lo": 0.6, "itail": 2e-5, "sr_lim": 2e7}
            return (vals, list(failed or [])) if with_failed else vals

        if ts is not None:
            self.a.scales = lambda wd, vm: ts
        with tempfile.TemporaryDirectory() as td, mock.patch.object(agent.sim, "run_hspice", fake_run), \
                mock.patch.object(agent.sim, "read_measures", fake_read), \
                mock.patch.object(agent.sim, "lis_problems", lambda *a, **k: {"errors": [], "warnings": [], "license": ""}), \
                mock.patch.object(agent.TB, "has_textbook", lambda c: False):
            res = self.a.evaluate(Path(td), "tran_slew", {})
        return res, calls, pws

    def test_no_second_pass_when_measured_sr_ok(self):
        res, calls, pws = self.run_eval([1e7])
        self.assertEqual(calls["sim"], 1)
        self.assertNotIn("timescale_passes", res["obs"])
        self.assertFalse([p for p in res["problems"] if "still shorter" in p])

    def test_measured_faster_than_predicted_no_pass(self):
        res, calls, _ = self.run_eval([5e7])
        self.assertEqual(calls["sim"], 1)

    def test_pass2_triggers_when_measured_sr_below_predicted(self):
        res, calls, pws = self.run_eval([1e6, 1e6])
        self.assertEqual(calls["sim"], 2)
        self.assertEqual(len(res["obs"]["timescale_passes"]), 1)
        self.assertEqual(res["obs"]["timescale_passes"][0]["sr_V_per_s"], 1e6)
        self.assertGreater(pws[1], pws[0])                          # longer pulse in the rebuilt deck
        self.assertFalse([p for p in res["problems"] if "still shorter" in p])   # the second measurement is consistent

    def test_stops_after_two_passes_and_reports_problem_string(self):
        res, calls, pws = self.run_eval([1e6, 1e5, 1e4])
        self.assertEqual(calls["sim"], 3)                           # 1 + at most 2 rebuilds, never a fourth
        self.assertEqual(len(res["obs"]["timescale_passes"]), 2)
        self.assertGreater(pws[2], pws[1])
        self.assertGreater(pws[1], pws[0])
        msg = [p for p in res["problems"] if "still shorter than the measured slew time plus settling" in p]
        self.assertEqual(len(msg), 1)
        self.assertIn("the edge may not be complete", msg[0])

    def test_never_runs_more_than_three_simulations_even_if_always_short(self):
        res, calls, _ = self.run_eval([1e6, 1e4, 1e2, 1e0, 1e-2])
        self.assertEqual(calls["sim"], 3)

    def test_no_pass_without_ts(self):
        self.a.scales = lambda wd, vm: None
        res, calls, _ = self.run_eval([1e3])
        self.assertEqual(calls["sim"], 1)
        self.assertNotIn("timescale", res["obs"])
        self.assertFalse([p for p in res["problems"] if "still shorter" in p])

    def test_no_pass_when_measure_failed(self):
        res, calls, _ = self.run_eval([1e3], failed=["t80"])
        self.assertEqual(calls["sim"], 1)
        self.assertTrue([p for p in res["problems"] if "failed .meas" in p])

    def test_measured_sr_zero_or_missing_does_not_loop(self):
        res, calls, _ = self.run_eval([0.0])
        self.assertEqual(calls["sim"], 1)

    def test_obs_timescale_recorded(self):
        res, calls, _ = self.run_eval([1e7])
        self.assertEqual(res["obs"]["timescale"]["sr"], 1e7)
        self.assertEqual(res["obs"]["timescale"]["variant"], TS.VARIANT)

    def test_scales_probe_failure_falls_back_with_warning(self):
        import agent
        pl = mock.Mock()
        pl.card, pl.circ, pl.lg = self.card, {"subckt": self.card["subckt"]}, _Log()
        pl.assemble = lambda tid, body, meas: "x"
        a = agent.Agent(pl)
        with tempfile.TemporaryDirectory() as td, mock.patch.object(agent.sim, "run_hspice", side_effect=OSError("disk")):
            self.assertIsNone(a.scales(Path(td), 0.9))
        self.assertTrue(any("old constants are used" in w for w in pl.lg.warns))

    def test_scales_licence_error_is_raised_not_swallowed(self):
        import agent
        pl = mock.Mock()
        pl.card, pl.circ, pl.lg = self.card, {"subckt": self.card["subckt"]}, _Log()
        pl.assemble = lambda tid, body, meas: "x"
        a = agent.Agent(pl)
        with tempfile.TemporaryDirectory() as td, mock.patch.object(agent.sim, "run_hspice", return_value={"stdout": "Unable to checkout license", "rc": 1}):
            with self.assertRaises(RuntimeError):
                a.scales(Path(td), 0.9)

    def test_scales_cached_per_level(self):
        import agent
        pl = mock.Mock()
        pl.card, pl.circ, pl.lg = self.card, {"subckt": self.card["subckt"]}, _Log()
        pl.assemble = lambda tid, body, meas: "* d\n" + body + "\n" + meas
        a = agent.Agent(pl)
        n = {"k": 0}

        def fake_run(wd, name, **k):
            n["k"] += 1
            (Path(wd) / "timescale_op.lis").write_text("")
            return {"stdout": "", "rc": 0}
        with tempfile.TemporaryDirectory() as td, mock.patch.object(agent.sim, "run_hspice", fake_run):
            a.scales(Path(td), 0.9)
            a.scales(Path(td), 0.90001)     # same key after rounding to 4 decimals
            a.scales(Path(td), 0.8)
        self.assertEqual(n["k"], 2)


if __name__ == "__main__":
    unittest.main()
