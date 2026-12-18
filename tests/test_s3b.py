"""S3b tests (layer 1, no HSPICE): step window (ICMR ^ output range), per-edge limit and ratio, rail-step safety net, TSO / FCO carrier bounds, out_range
parsing, the removed absolute slewrate band. Sources of the rules: validation/tech/S3b/REPORT.md. Numbers of the LPCAS-like fixture are the published
G3 values (SR 0.2153 / 0.02414 V/us, C_out,tot 50.07 pF, bias-fixed sink 1.1996 uA, output range 0.42..3.21 V)."""
import copy
import json
import unittest
from unittest import mock

from common import ROOT, TestCase

import methods as M
import topo as T

BASE = ROOT / "validation/tech/baseline"


def card(name):
    return json.loads((BASE / f"{name}.card.json").read_text())


def lpcas_like():
    """FCO card at VDD 3.3 V with LPCAS-like ICMR and output range (published window 0.42..3.21 V)."""
    c = card("FCO90")
    c["bias"] = dict(c["bias"], vdd=3.3, vss=0.0, vcm=1.65)
    c["icmr"] = [0.67, 3.3]
    c["out_range"] = [0.42, 3.21]
    return c


class StepWindow(TestCase):
    def test_window_is_icmr_and_output_range_and_rails(self):
        sb = M.slew_bounds(lpcas_like())
        self.assertEqual(sb["mode"], "window")
        self.assertEqual((sb["vl_s"], sb["vh_s"]), (0.67, 3.21))       # ICMR low edge, output-range high edge
        self.assertEqual((sb["vl_min"], sb["vh_max"]), (0.67, 3.21))

    def test_output_range_clips_a_wider_icmr_on_both_sides(self):
        c = lpcas_like()
        c["icmr"] = [0.1, 3.3]
        sb = M.slew_bounds(c)
        self.assertEqual((sb["vl_s"], sb["vh_s"]), (0.42, 3.21))

    def test_step_outside_output_range_is_rejected_inside_accepted(self):
        c = lpcas_like()
        self.assertEqual(M.check_params("tran_slew", {"vl": 1.15, "vh": 2.15}, c), [])   # published 1 V step
        e = M.check_params("tran_slew", {"vl": 0.67, "vh": 3.3}, c)                      # old step: vh above the output range
        self.assertTrue(e and "outside the allowed" in e[0] and "output range" in e[0], e)
        self.assertTrue(M.check_params("tran_slew", {"vl": 0.3, "vh": 2.0}, c))          # vl below ICMR and output range
        self.assertTrue(M.check_params("tran_slew", {"vl": 3.1, "vh": 3.25}, c))         # vh just outside
        self.assertEqual(M.check_params("tran_slew", {"vl": 0.67, "vh": 3.21}, c), [])   # both edges of the window are inside

    def test_minimum_step_enforced_inside_window(self):
        c = lpcas_like()
        ms = M.min_step(c)
        self.assertAlmostEqual(ms, 3.3 / 6, places=6)                                    # VDD/6 (no source), was 0.2 V at 1.2 V
        self.assertTrue(M.check_params("tran_slew", {"vl": 1.5, "vh": 1.5 + 0.9 * ms}, c))
        self.assertEqual(M.check_params("tran_slew", {"vl": 1.5, "vh": 1.5 + 1.1 * ms}, c), [])

    def test_min_step_accepts_card_or_vdd(self):
        self.assertAlmostEqual(M.min_step(1.2), 0.2, places=6)
        self.assertAlmostEqual(M.min_step(card("FCO90")), 0.2, places=6)

    def test_saed90_without_output_range_keeps_the_old_volts(self):
        # no out_range on the card (gate path): fallbacks are fractions of VDD equal to the old volts at 1.2 V
        for n in ("FCO90", "fcpm_90", "fcpml_90"):
            c = card(n)
            sb = M.slew_bounds(c)
            lo, hi = c["icmr"]
            self.assertEqual(sb["mode"], "reach", n)
            self.assertAlmostEqual(sb["vl_s"], round(max(0.0, lo - 0.2), 3), places=3, msg=n)
            self.assertAlmostEqual(sb["vh_s"], round(min(1.2, hi + 0.2), 3), places=3, msg=n)

    def test_saed90_tso_half_step_unchanged_without_output_range(self):
        for n in ("TSO90", "tso1_90", "tso2_90"):
            c = card(n)
            sb = M.slew_bounds(c)
            h = M.SLEW_K * max(float(c["auto"]["vov_in"]), M.VOV_FLOOR)
            self.assertAlmostEqual(sb["h"], h, places=9, msg=n)

    def test_tso_step_is_clipped_to_the_window(self):
        c = card("TSO90")
        c["out_range"] = [0.45, 0.75]
        sb = M.slew_bounds(c)
        self.assertGreaterEqual(sb["vl_s"], 0.45)
        self.assertLessEqual(sb["vh_s"], 0.75)

    def test_dac_cards_have_no_window(self):
        self.assertIsNone(M.slew_bounds(card("da5_nmos_ref")))


class OutRange(TestCase):
    HEAD = "x\n       volt    voltage\n       vin     v(out)\n"

    def lis(self, rows):
        return self.HEAD + "".join(f"  {v:g}  {o:g}\n" for v, o in rows) + "\n y\n"

    def test_card_out_range_reader(self):
        self.assertIsNone(M.out_range({}))
        self.assertIsNone(M.out_range({"out_range": [1.0]}))
        self.assertIsNone(M.out_range({"out_range": [1.0, 2.0, 3.0]}))
        self.assertEqual(M.out_range({"out_range": [0.42, 3.21]}), [0.42, 3.21])

    def test_tracking_run_around_vcm(self):
        # vout = vin + 5 mV offset between 0.4 and 3.2, clipped outside
        rows = [(0.1 * k, min(max(0.1 * k + 0.005, 0.405), 3.205)) for k in range(0, 34)]
        lo, hi = M.parse_follower_range(self.lis(rows), 1.65, 0.0165)
        self.assertAlmostEqual(lo, 0.4, places=6)
        self.assertAlmostEqual(hi, 3.2, places=6)

    def test_offset_at_vcm_is_the_reference(self):
        rows = [(0.1 * k, 0.1 * k - 0.03) for k in range(0, 34)]    # constant 30 mV offset: all points track
        lo, hi = M.parse_follower_range(self.lis(rows), 1.65, 0.001)
        self.assertAlmostEqual(lo, 0.0, places=6)
        self.assertAlmostEqual(hi, 3.3, places=6)

    def test_tolerance_changes_the_edges(self):
        rows = [(0.1 * k, 0.1 * k + (0.0 if 5 <= k <= 28 else 0.012 * (5 - k if k < 5 else k - 28))) for k in range(0, 34)]
        wide = M.parse_follower_range(self.lis(rows), 1.65, 0.030)
        narrow = M.parse_follower_range(self.lis(rows), 1.65, 0.010)
        self.assertLess(wide[0], narrow[0])
        self.assertGreater(wide[1], narrow[1])

    def test_longest_contiguous_run_containing_vcm_only(self):
        rows = [(0.1 * k, 0.1 * k) for k in range(0, 34)]
        rows[10] = (1.0, 1.5)                                        # a glitch below vcm splits the run
        lo, hi = M.parse_follower_range(self.lis(rows), 2.5, 0.01)
        self.assertAlmostEqual(lo, 1.1, places=6)                    # starts after the glitch
        self.assertAlmostEqual(hi, 3.3, places=6)

    def test_si_suffixes(self):
        txt = self.HEAD + "".join(f"  {k * 100}m  {k * 100 + 5}m\n" for k in range(0, 12)) + "\n"
        lo, hi = M.parse_follower_range(txt, 0.5, 0.01)
        self.assertAlmostEqual(lo, 0.0, places=6)
        self.assertAlmostEqual(hi, 1.1, places=6)

    def test_missing_table_or_too_few_rows(self):
        self.assertIsNone(M.parse_follower_range("no table here", 0.5, 0.01))
        self.assertIsNone(M.parse_follower_range(self.lis([(0, 0), (1, 1)]), 0.5, 0.01))
        self.assertIsNone(M.parse_follower_range(self.HEAD, 0.5, 0.01))

    def test_follower_range_deck(self):
        deck = "* t\nvin vin 0 pulse 0 1 1n 1p 1p 5n 10n\nvinx vinx 0 1\n.tran 1p 10n\n.meas tran a max v(out)\n.op\n.option captab\n.end\n"
        d = M.follower_range_deck(deck, 0.0, 3.3).splitlines()
        self.assertIn("vin vin 0 0", d)
        self.assertIn("vinx vinx 0 1", d)                              # only the `vin vin 0` line is replaced
        self.assertTrue(any(l.startswith(".dc vin 0 3.3 0.0165") for l in d), d)
        self.assertIn(".print dc v(out)", d)
        for bad in (".tran", ".meas", ".op", ".option"):
            self.assertFalse(any(l.startswith(bad) for l in d), bad)
        self.assertEqual(sum(l.strip() == ".end" for l in d), 1)

    def test_fallback_constants_are_vdd_fractions(self):
        self.assertAlmostEqual(M.OUT_TOL_FRAC * 1.2, 0.006, places=9)
        self.assertEqual(M.OUT_SWEEP_N, 200)


class PerEdgeLimit(TestCase):
    COUT = 50.07e-12

    def lpcas_vals(self):
        # published G3 numbers: SR 0.2153 / 0.02414 V/us, fold balance 10.3 uA per rise, 10 uA per fall, bias-fixed sink 1.1996 uA
        return {"sr_rise": 0.2153e6, "sr_fall": 0.02414e6, "sr_avg": 0.1966e6, "sr_avg_f": 0.02393e6, "slewrate": 0.02414e6,
                "sr_i_r": 10.3e-6, "sr_i_f": 10.0e-6, "car_i_fall": 1.1996e-6}

    def t_fco(self):
        return {"type": "fco", "carrier_rise": "xm1", "carrier_fall": "xm2", "src_fall": "xm4", "src_fixed_fall": True}

    def test_asymmetric_edges_each_with_its_own_limit(self):
        e = T.slew_edges(self.t_fco(), self.lpcas_vals(), self.COUT)
        self.assertAlmostEqual(e["rise"]["limit"], 10.3e-6 / self.COUT, delta=1.0)
        self.assertAlmostEqual(e["fall"]["limit"], 1.1996e-6 / self.COUT, delta=1.0)
        self.assertIn("bias-fixed", e["fall"]["binds"])
        self.assertIn("fold balance", e["rise"]["binds"])
        self.assertAlmostEqual(e["rise"]["ratio"], 1.047, places=2)
        self.assertAlmostEqual(e["fall"]["ratio"], 1.008, places=2)
        self.assertEqual(e["fall"]["carrier"], "xm2")
        self.assertEqual(e["fall"]["sr_avg"], 0.02393e6)               # the fall edge reports sr_avg_f
        self.assertEqual(e["rise"]["sr_avg"], 0.1966e6)

    def test_slow_edge_is_not_judged_against_the_fast_limit(self):
        # against the rise limit the fall would be ratio 0.12 ("not current-limited"); per edge it is in band
        v = self.lpcas_vals()
        p = {"vl": 1.15, "vh": 2.15, "cl": 50e-12}
        vv = dict(v, cout_tot=self.COUT)
        bad = M.slew_limit_problems(vv, p, self.t_fco(), {})
        self.assertEqual([b for b in bad if "slew rate" in b], [])
        self.assertAlmostEqual(vv["sr_ratio_rise"], 1.047, places=2)
        self.assertAlmostEqual(vv["sr_ratio_fall"], 1.008, places=2)
        self.assertAlmostEqual(vv["sr_limit_fall"], 1.1996e-6 / self.COUT, delta=1.0)
        self.assertAlmostEqual(vv["sr_limit"], v["slewrate"] / min(vv["sr_ratio_rise"], vv["sr_ratio_fall"]), delta=1.0)

    def test_slewrate_stays_the_minimum_and_is_labelled(self):
        v = dict(self.lpcas_vals(), cout_tot=self.COUT)
        obs = {}
        M.slew_limit_problems(v, {"vl": 1.0, "vh": 2.0, "cl": 50e-12}, self.t_fco(), obs)
        self.assertIn("min(sr_rise, sr_fall)", obs["slewrate_label"])
        self.assertEqual(set(obs["slew_edges"]), {"rise", "fall"})

    def test_edge_too_fast_or_too_slow_is_reported_per_edge(self):
        v = dict(self.lpcas_vals(), cout_tot=self.COUT, sr_fall=0.05e6)          # fall twice its bias-fixed limit
        bad = M.slew_limit_problems(v, {"vl": 1.0, "vh": 2.0, "cl": 50e-12}, self.t_fco(), {})
        self.assertTrue(any(b.startswith("fall slew rate") and "faster than physically possible" in b for b in bad), bad)
        self.assertFalse(any(b.startswith("rise slew rate") for b in bad), bad)
        v = dict(self.lpcas_vals(), cout_tot=self.COUT, sr_rise=0.05e6)          # rise far below its limit
        bad = M.slew_limit_problems(v, {"vl": 1.0, "vh": 2.0, "cl": 50e-12}, self.t_fco(), {})
        self.assertTrue(any(b.startswith("rise slew rate") and "not current-limited" in b for b in bad), bad)

    def test_missing_inputs_give_none(self):
        v = self.lpcas_vals()
        self.assertIsNone(T.slew_edges(self.t_fco(), v, None))
        self.assertIsNone(T.slew_edges(self.t_fco(), dict(v, sr_fall=None), self.COUT))
        self.assertIsNone(T.slew_edges(self.t_fco(), {k: x for k, x in v.items() if k not in ("sr_i_r", "sr_i_f")}, self.COUT))
        self.assertIsNone(T.slew_edges({"type": "ota5t"}, {"sr_rise": 1, "sr_fall": 1}, self.COUT))   # no itail

    def test_5t_both_edges_i_tail_over_cout(self):
        v = {"sr_rise": 100e6, "sr_fall": 90e6, "itail": -20e-6}
        e = T.slew_edges({"type": "ota5t"}, v, 0.2e-12)
        self.assertAlmostEqual(e["rise"]["limit"], 100e6, delta=1)
        self.assertAlmostEqual(e["fall"]["limit"], 100e6, delta=1)
        self.assertAlmostEqual(e["fall"]["ratio"], 0.9, places=6)


class TsoEdges(TestCase):
    COUT = 2e-12
    TAIL = 20e6          # I_tail/Cc in V/s (deck value sr_lim_tail)

    def t(self, edge="rise"):
        return {"type": "tso", "out_src": "m7", "out_src_edge": edge, "carrier_rise": "m7", "carrier_fall": "m6"}

    def vals(self, i_out, edge="rise"):
        return {"sr_rise": 18e6, "sr_fall": 19e6, "sr_lim_tail": self.TAIL, "car_i_" + edge: i_out}

    def test_edge_not_driven_by_the_output_source_is_limited_by_i_tail_over_cc(self):
        e = T.slew_edges(self.t("rise"), self.vals(10e-6), self.COUT)       # I_out/C = 5e6 < 20e6
        self.assertEqual(e["fall"]["limit"], self.TAIL)
        self.assertEqual(e["fall"]["binds"], "I_tail/Cc")

    def test_output_source_edge_is_min_of_tail_and_out_over_cout(self):
        e = T.slew_edges(self.t("rise"), self.vals(60e-6), self.COUT)       # 30e6 > tail: tail binds
        self.assertEqual(e["rise"]["limit"], self.TAIL)
        self.assertEqual(e["rise"]["binds"], "I_tail/Cc")
        e = T.slew_edges(self.t("rise"), self.vals(30e-6), self.COUT)       # 15e6 < tail: output source binds
        self.assertAlmostEqual(e["rise"]["limit"], 15e6, delta=1)
        self.assertEqual(e["rise"]["binds"], "I_out_src/C_out,tot")
        self.assertEqual(e["rise"]["carrier"], "m7")
        self.assertEqual(e["fall"]["limit"], self.TAIL)

    def test_output_source_on_the_fall_edge(self):
        e = T.slew_edges(self.t("fall"), self.vals(30e-6, "fall"), self.COUT)
        self.assertAlmostEqual(e["fall"]["limit"], 15e6, delta=1)
        self.assertEqual(e["rise"]["limit"], self.TAIL)

    def test_deck_current_used_when_the_op_current_is_missing(self):
        v = {"sr_rise": 14e6, "sr_fall": 19e6, "sr_lim_tail": self.TAIL, "sr_i": 30e-6}
        e = T.slew_edges(self.t("rise"), v, self.COUT)
        self.assertAlmostEqual(e["rise"]["limit"], 15e6, delta=1)

    def test_no_tail_limit_gives_none(self):
        self.assertIsNone(T.slew_edges(self.t(), {"sr_rise": 1.0, "sr_fall": 1.0}, self.COUT))

    def test_saed90_tso_carrier_edge_is_rise_with_the_pmos_source(self):
        for n in ("TSO90", "tso1_90", "tso2_90"):
            t = T.classify(card(n))
            self.assertEqual(t["type"], "tso", n)
            self.assertEqual(t["out_src_edge"], "rise", n)
            self.assertEqual(t["out_src"], "m7", n)

    def test_carrier_currents_tso_reads_only_the_output_source_edge(self):
        t = T.classify(card("TSO90"))
        with mock.patch.object(M.TS, "op_devices", return_value={"m7": {"id": -31e-6}, "m6": {"id": 99e-6}}):
            self.assertEqual(M.carrier_currents(card("TSO90"), t, "lis"), {"rise": 31e-6, "fall": None})


class FcoBiasFixed(TestCase):
    def devs(self, g_series="vb", s_series="0", extra=()):
        d = [{"name": "xm2", "d": "out", "g": "vb2", "s": "n1", "b": "0", "type": "n"},
             {"name": "xm4", "d": "n1", "g": g_series, "s": s_series, "b": "0", "type": "n"},
             {"name": "xm1", "d": "out", "g": "vb3", "s": "n9", "b": "vdd", "type": "p"}]
        return d + list(extra)

    def _ss(self, devs, pins):
        return T._series_sources(devs, {"carrier_rise": "xm1", "carrier_fall": "xm2"}, {"0", "vdd"}, pins)

    def test_gate_on_a_bias_pin_is_fixed(self):
        r = self._ss(self.devs(), {"vb"})
        self.assertEqual((r["src_fall"], r["src_fixed_fall"]), ("xm4", True))

    def test_gate_on_an_internal_node_is_not_fixed(self):
        r = self._ss(self.devs(g_series="x_int"), {"vb"})
        self.assertEqual((r["src_fall"], r["src_fixed_fall"]), ("xm4", False))

    def test_source_not_on_a_rail_or_two_candidates_gives_none(self):
        self.assertIsNone(self._ss(self.devs(s_series="n3"), {"vb"})["src_fall"])
        two = self.devs(extra=[{"name": "xm5", "d": "n1", "g": "vb", "s": "0", "b": "0", "type": "n"}])
        r = self._ss(two, {"vb"})
        self.assertIsNone(r["src_fall"])
        self.assertFalse(r["src_fixed_fall"])

    def test_rise_edge_has_no_series_source_here(self):
        r = self._ss(self.devs(), {"vb"})
        self.assertIsNone(r["src_rise"])
        self.assertFalse(r["src_fixed_rise"])

    def test_bound_binds_only_when_smaller_than_the_fold_balance(self):
        t = {"type": "fco", "carrier_rise": "a", "carrier_fall": "b"}
        base = {"sr_rise": 1e6, "sr_fall": 1e6, "sr_i_r": 10e-6, "sr_i_f": 10e-6}
        cout = 10e-12
        e = T.slew_edges(t, dict(base, car_i_fall=2e-6), cout)
        self.assertAlmostEqual(e["fall"]["limit"], 2e-6 / cout, delta=1)
        self.assertIn("bias-fixed", e["fall"]["binds"])
        self.assertAlmostEqual(e["rise"]["limit"], 10e-6 / cout, delta=1)
        e = T.slew_edges(t, dict(base, car_i_fall=50e-6), cout)               # larger than the balance: not a bound
        self.assertAlmostEqual(e["fall"]["limit"], 10e-6 / cout, delta=1)
        self.assertIn("fold balance", e["fall"]["binds"])

    def test_saed90_fcos_have_no_bias_fixed_source(self):
        for n in ("FCO90", "fcpm_90", "fcpml_90"):
            t = T.classify(card(n))
            self.assertEqual(t["type"], "fco", n)
            self.assertFalse(t.get("src_fixed_rise") or t.get("src_fixed_fall"), n)

    def test_carrier_currents_fco_only_for_fixed_edges(self):
        t = {"type": "fco", "src_rise": "m9", "src_fixed_rise": False, "src_fall": "xm4", "src_fixed_fall": True}
        with mock.patch.object(M.TS, "op_devices", return_value={"xm4": {"id": -1.2e-6}, "m9": {"id": 5e-6}}):
            self.assertEqual(M.carrier_currents({}, t, "lis"), {"rise": None, "fall": 1.2e-6})
        self.assertEqual(M.carrier_currents({}, None, "lis"), {"rise": None, "fall": None})


class _Log:
    def __init__(self):
        self.infos, self.warns = [], []

    def info(self, m, **k):
        self.infos.append(m)

    def warn(self, m, **k):
        self.warns.append(m)


class RailSafetyNet(TestCase):
    def agent(self, res, rail):
        import agent
        a = agent.Agent.__new__(agent.Agent)
        a.pl = mock.Mock()
        a.pl.lg = _Log()
        a.card = card("FCO90")
        a.evaluate = mock.Mock(return_value=res)
        a.rail_slew = mock.Mock(return_value=rail)
        return a

    @staticmethod
    def res(problems, sr=1e8, hi=1.0, lo=0.4):
        return {"p": {"vl": 0.5, "vh": 1.0, "cl": 1e-12}, "vals": {"slewrate": sr, "vout_hi": hi, "vout_lo": lo}, "obs": {}, "problems": list(problems)}

    def test_trigger_texts(self):
        for t in ("fall slew rate 1 V/s is 2.00x the tail-current limit", "rise slew rate is only 0.50x x: the step is not current-limited",
                  "the input pair is not fully switched during the transition", "failed .meas: t80", "the output swing 0.1..0.2 V is below",
                  "vl=0.1 outside the allowed 0.2..0.3 V", "measurement missing: slewrate", "slewrate -1 outside the plausible range (> 0 V/s)",
                  "the follower output only reached 0.9 V"):
            self.assertTrue(M.rail_trigger_problems([t]), t)
        for t in ("HSPICE error: x", "guard: Vds-Vdsat margin 10 mV", "the follower is not saturated at DUT"):
            self.assertFalse(M.rail_trigger_problems([t]), t)
        self.assertEqual(M.rail_trigger_problems(None), [])

    def test_clean_in_range_result_never_runs_the_net(self):
        a = self.agent(self.res([]), {"problems": [], "vals": {}, "obs": {}})
        r, src = a.slew_default(None, {})
        self.assertEqual(src, "agent_default")
        a.rail_slew.assert_not_called()
        self.assertNotIn("rail_fallback", r["obs"])

    def test_non_trigger_problem_does_not_run_the_net(self):
        a = self.agent(self.res(["guard: margin 10 mV"]), {"problems": [], "vals": {}, "obs": {}})
        r, src = a.slew_default(None, {})
        self.assertEqual(src, "agent_default")
        a.rail_slew.assert_not_called()

    def test_failing_in_range_step_runs_net_and_better_result_replaces(self):
        bad = ["fall slew rate 3e+06 V/s is 2.00x the tail-current limit x = 1e+06 V/s: faster", "the input pair is not fully switched during the transition"]
        rail = self.res([])
        a = self.agent(self.res(bad), rail)
        r, src = a.slew_default(None, {})
        self.assertEqual(src, "agent_default_rail")
        self.assertIs(r, rail)
        a.rail_slew.assert_called_once()
        rf = r["obs"]["rail_fallback"]
        self.assertTrue(rf["tried"] and "rail-step fallback used" in rf["text"] and "in-range step 0.5..1 V failed" in rf["text"], rf["text"])
        self.assertEqual(len(rf["reason"]), 2)

    def test_equal_or_worse_rail_result_keeps_in_range(self):
        bad = ["the input pair is not fully switched during the transition"]
        for rail_p in (bad, bad + ["more"]):
            a = self.agent(self.res(bad), self.res(rail_p))
            r, src = a.slew_default(None, {})
            self.assertEqual(src, "agent_default")
            self.assertEqual(r["problems"], bad)
            self.assertIn("not better", r["obs"]["rail_fallback"]["result"])

    def test_rail_without_value_keeps_in_range_and_says_so(self):
        a = self.agent(self.res(["failed .meas: t80"]), None)
        r, src = a.slew_default(None, {})
        self.assertEqual(src, "agent_default")
        self.assertEqual(r["obs"]["rail_fallback"]["result"], "no valid rail-step value")

    def test_no_slew_rate_runs_the_net_even_without_trigger_text(self):
        a = self.agent(self.res([], sr=None), self.res([]))
        r, src = a.slew_default(None, {})
        self.assertEqual(src, "agent_default_rail")
        a.rail_slew.assert_called_once()

    def test_rail_needed_helper(self):
        self.assertTrue(__import__("agent").Agent.rail_needed(self.res(["failed .meas: x"])))
        self.assertTrue(__import__("agent").Agent.rail_needed(self.res([], sr=None)))
        self.assertFalse(__import__("agent").Agent.rail_needed(self.res([])))

    def test_not_triggered_for_clean_saed90_style_result(self):
        # a 5T result inside both bands has no trigger text
        v = {"slewrate": 100e6, "sr_rise": 101e6, "sr_fall": 100e6, "itail": -2e-5, "vout_hi": 1.0, "vout_lo": 0.5, "pair_steer": 0.01, "cout_tot": 0.2e-12}
        c = card("da5_nmos_ref")
        p = {"vl": 0.5, "vh": 1.0, "cl": 1e-12}
        probs = M.validate("tran_slew", v, p, c, {})
        self.assertEqual(M.rail_trigger_problems(probs), [], probs)


class MeasureCoutCardContract(TestCase):
    def test_missing_card_is_a_warning_not_a_crash(self):
        # S3b contract: measure_cout reads carrier currents from self.card; without it a warning says the per-edge bound is dropped, the C_out result is kept
        import agent, tempfile
        from pathlib import Path
        from common import captab
        a = agent.Agent.__new__(agent.Agent)
        a.pl = mock.Mock()
        a.pl.lg = _Log()
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            (wd / "tran_slew_agent.sp").write_text("vin vin 0 pulse 0 1 1n 1p 1p 5n 10n\n.tran 1p 10n\n.end\n")
            def fake(workdir, nm, **k):
                (Path(workdir) / "tran_slew_op_mid.lis").write_text(captab([(0, "out", "1.2p")]))
                return {"stdout": "", "rc": 0}
            res = {"vals": {}, "obs": {}}
            with mock.patch.object(agent.sim, "run_hspice", fake):
                a.measure_cout(wd, "tran_slew_agent", {"vl": 0.0, "vh": 1.0, "cl": 1e-12}, res)
        self.assertAlmostEqual(res["vals"]["cout_tot"], 1.2e-12, delta=1e-18)
        self.assertEqual(len(a.pl.lg.warns), 1)
        self.assertIn("carrier currents not read", a.pl.lg.warns[0])

    def test_card_present_no_warning_and_no_carrier_values_on_5t(self):
        import agent, tempfile
        from pathlib import Path
        from common import captab
        a = agent.Agent.__new__(agent.Agent)
        a.pl = mock.Mock()
        a.pl.lg = _Log()
        a.card = card("da5_nmos_ref")
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            (wd / "tran_slew_agent.sp").write_text("vin vin 0 pulse 0 1 1n 1p 1p 5n 10n\n.tran 1p 10n\n.end\n")
            def fake(workdir, nm, **k):
                (Path(workdir) / "tran_slew_op_mid.lis").write_text(captab([(0, "out", "1.2p")]))
                return {"stdout": "", "rc": 0}
            res = {"vals": {}, "obs": {}}
            with mock.patch.object(agent.sim, "run_hspice", fake):
                a.measure_cout(wd, "tran_slew_agent", {"vl": 0.0, "vh": 1.0, "cl": 1e-12}, res)
        self.assertEqual(a.pl.lg.warns, [])
        self.assertNotIn("car_i_rise", res["vals"])


class RemovedAbsoluteBand(TestCase):
    P = {"vl": 0.5, "vh": 1.0, "cl": 1e-12}

    def check(self, sr):
        v = {"slewrate": sr, "vout_hi": 1.0, "vout_lo": 0.5}
        return M.validate("tran_slew", v, self.P, card("da5_nmos_ref"), {})

    def test_slow_and_fast_values_are_not_rejected_by_an_absolute_band(self):
        for sr in (2.4e4, 1e3, 5e10, 1e12):                       # LPCAS fall 2.4e4 V/s was below the old 1e5; spikes are caught by the ratio instead
            with self.subTest(sr=sr):
                self.assertEqual([b for b in self.check(sr) if "plausible" in b], [])

    def test_non_positive_rate_is_rejected(self):
        for sr in (0.0, -1e6):
            with self.subTest(sr=sr):
                self.assertTrue(any("plausible range (> 0 V/s)" in b for b in self.check(sr)))

    def test_swing_below_minimum_step_is_rejected(self):
        v = {"slewrate": 1e6, "vout_hi": 0.6, "vout_lo": 0.5}
        bad = M.validate("tran_slew", v, self.P, card("da5_nmos_ref"), {})
        self.assertTrue(any("output swing" in b for b in bad))

    def test_missing_measurement(self):
        self.assertEqual(M.validate("tran_slew", {"slewrate": 1e6}, self.P, card("da5_nmos_ref"), {}), ["measurement missing: slewrate (20-80 % on both edges) / vout_hi / vout_lo"])


if __name__ == "__main__":
    unittest.main()
