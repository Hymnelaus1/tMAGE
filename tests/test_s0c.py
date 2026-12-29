"""S0c tests (layer 1): methods.cout_probe_deck, methods.parse_cout, topo.slew_numerators, topo.slew_limit_ctot,
methods.slew_limit_problems and the Agent.measure_cout fallback to C_L."""
import json
import logging
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import ROOT, fixture, captab, TestCase

import methods as M
import topo as T

BASE = ROOT / "validation/tech/baseline"


def card(name):
    return json.loads((BASE / f"{name}.card.json").read_text())


class ParseCout(TestCase):
    def test_real_listing_tso(self):
        self.assertAlmostEqual(M.parse_cout(fixture("captab_tso.lis.txt")), 2.1421e-12, delta=1e-16)

    def test_table_absent(self):
        self.assertIsNone(M.parse_cout("**** voltage sources\n 0:out = 1.0p\n"))   # an out= outside the captab table is not a capacitance
        self.assertIsNone(M.parse_cout(""))

    def test_table_header_single_space_variant(self):
        txt = "    nodal capacitance table \n +0:out = 3.0p\n"
        self.assertAlmostEqual(M.parse_cout(txt), 3e-12, delta=1e-18)

    def test_unit_suffixes(self):
        cases = {"1.5f": 1.5e-15, "2.5p": 2.5e-12, "3n": 3e-9, "4u": 4e-6, "5m": 5e-3, "2.0meg": 2e6, "7.5": 7.5, "1e-12": 1e-12,
                 "1.0E-12": 1e-12, "8a": 8e-18, "9k": 9e3, "1.5MEG": 1.5e6, "250.0000f": 250e-15}
        for tok, want in cases.items():
            with self.subTest(tok=tok):
                self.assertAlmostEqual(M.parse_cout(captab([(0, "out", tok)])) / want, 1.0, places=9)

    def test_node_out_missing(self):
        self.assertIsNone(M.parse_cout(captab([(0, "vdd", "1.0p"), (0, "vin", "2.0p")])))

    def test_similar_names_not_matched(self):
        # out2, outx, xout, 1:out (inside a sub-circuit, not top-level), and a name that merely ends in out
        t = captab([(0, "out2", "9.0p"), (0, "outx", "8.0p"), (0, "xout", "7.0p"), (1, "out", "6.0p"), (0, "vdd", "1.0p")])
        self.assertIsNone(M.parse_cout(t))
        t2 = captab([(0, "out2", "9.0p"), (1, "out", "6.0p"), (0, "out", "2.0p")])
        self.assertAlmostEqual(M.parse_cout(t2), 2e-12, delta=1e-18)   # the right one is found even after look-alikes

    def test_colon_prefixed_name(self):
        # `x:out` style (a sub-circuit instance name in front): must not be read as the top-level out
        t = " nodal  capacitance table \n +0:x:out = 9.0p 0:out = 3.0p\n"
        self.assertAlmostEqual(M.parse_cout(t), 3e-12, delta=1e-18)
        self.assertIsNone(M.parse_cout(" nodal  capacitance table \n +0:x:out = 9.0p\n"))

    def test_custom_node(self):
        self.assertAlmostEqual(M.parse_cout(captab([(0, "vdd", "4.0p")]), node="vdd"), 4e-12, delta=1e-18)

    def test_zero_and_negative_values_are_returned_as_read(self):
        # parse_cout is a reader: the plausibility decision (cout < C_L -> fallback) belongs to Agent.measure_cout
        self.assertEqual(M.parse_cout(captab([(0, "out", "0.")])), 0.0)
        self.assertAlmostEqual(M.parse_cout(captab([(0, "out", "-1.5p")])), -1.5e-12, delta=1e-18)
        self.assertAlmostEqual(M.parse_cout(captab([(0, "out", "+2.5p")])), 2.5e-12, delta=1e-18)

    def test_second_table_ignored_first_wins(self):
        t = captab([(0, "out", "2.0p")]) + captab([(0, "out", "5.0p")])
        self.assertAlmostEqual(M.parse_cout(t), 2e-12, delta=1e-18)

    def test_max_nodal_line_not_a_source(self):
        # the "maximum nodal capacitance= 2.142E-12 on node 0:out" line is before the table and must not be used when the table lacks out
        t = captab([(0, "vdd", "1.0p")])
        self.assertIn("maximum nodal capacitance", t)
        self.assertIsNone(M.parse_cout(t))


class CoutProbeDeck(TestCase):
    DECK = "\n".join(["* t", ".lib 'x' TT", "vdd vdd 0 1.2", "vin vin 0 pulse 0.2 0.9 5n 10p 10p 100n 200n", "xdut vin out out vdd vss amp",
                      "vinx vinx 0 pulse 1 2 3 4 5 6 7", "vin2 vin 0 1.0", "cl out 0 1p", ".option method=gear", ".tran 1p 200n",
                      ".meas tran t20 when v(out)=0.3 rise=1", ".measure tran x max v(out)", ".dc vin 0 1 0.1", ".end"])

    def test_vin_frozen_at_midpoint_only_on_vin_source(self):
        d = M.cout_probe_deck(self.DECK, {"vl": 0.2, "vh": 0.9}).splitlines()
        self.assertIn("vin vin 0 0.55", d)
        self.assertIn("vinx vinx 0 pulse 1 2 3 4 5 6 7", d)    # similar source name untouched
        self.assertIn("vin2 vin 0 1.0", d)                        # not the vin source (different name) untouched
        self.assertIn("xdut vin out out vdd vss amp", d)

    def test_analysis_lines_removed_and_op_added(self):
        d = M.cout_probe_deck(self.DECK, {"vl": 0.0, "vh": 1.0}).splitlines()
        for l in d:
            self.assertFalse(l.lower().startswith((".tran", ".meas", ".measure", ".dc", ".end")) and l not in (".end",), l)
        self.assertEqual(d[-3:], [".option captab", ".op", ".end"])
        self.assertEqual(sum(1 for l in d if l.lower().startswith(".end")), 1)
        self.assertNotIn(".option method=gear", [l for l in d if "captab" in l])   # gear option kept, captab added once
        self.assertEqual(sum(1 for l in d if "captab" in l), 1)

    def test_existing_captab_option_not_duplicated(self):
        d = M.cout_probe_deck(self.DECK.replace(".tran 1p 200n", ".option captab\n.tran 1p 200n"), {"vl": 0, "vh": 1}).splitlines()
        self.assertEqual(sum(1 for l in d if "captab" in l), 1)

    def test_case_and_spacing_of_vin_line(self):
        d = M.cout_probe_deck("VIN   vin  0   PULSE 0 1 1n 1p 1p 5n 10n\n.end", {"vl": 0.0, "vh": 1.2}).splitlines()
        self.assertEqual(d[0].split()[:4], ["VIN", "vin", "0", "0.6"])

    def test_midpoint_with_negative_and_swapped_levels(self):
        d = M.cout_probe_deck("vin vin 0 pulse 0 1 1 1 1 1 1\n.end", {"vl": 0.9, "vh": 0.1}).splitlines()
        self.assertEqual(d[0], "vin vin 0 0.5")
        d = M.cout_probe_deck("vin vin 0 pulse 0 1 1 1 1 1 1\n.end", {"vl": -0.4, "vh": 0.2}).splitlines()
        self.assertEqual(d[0], "vin vin 0 -0.1")

    def test_missing_levels_raise(self):
        with self.assertRaises(KeyError):
            M.cout_probe_deck(self.DECK, {"vl": 0.1})

    def test_built_deck_roundtrip_all_baseline_circuits(self):
        for f in sorted(BASE.glob("*.card.json")):
            c = json.loads(f.read_text())
            with self.subTest(card=f.stem):
                (body, meas), p = M.build("tran_slew", c, c["subckt"], {})
                d = M.cout_probe_deck(body + "\n" + meas, p)
                self.assertNotIn(".tran", d)
                self.assertNotIn(".meas", d)
                self.assertRegex(d, r"(?m)^vin vin 0 [-0-9.e]+$")


class SlewNumerators(TestCase):
    def test_none_and_5t(self):
        self.assertEqual(T.slew_numerators(None), {})
        self.assertEqual(T.slew_numerators({"type": "ota5t"}), {})

    def test_tso(self):
        n = T.slew_numerators({"type": "tso", "cc": 1e-12, "out_src": "m8"})
        self.assertEqual(n, {"sr_lim_tail": "abs(itail)/1e-12", "sr_i": "abs(i_m8)"})

    def test_tso_without_output_source(self):
        self.assertEqual(T.slew_numerators({"type": "tso", "cc": 2e-12, "out_src": None}), {"sr_lim_tail": "abs(itail)/2e-12"})

    def test_fco_single_and_per_edge(self):
        a = T.slew_numerators({"type": "fco", "fold": ["m5", "m6"]})
        self.assertEqual(list(a), ["sr_i"])
        self.assertIn("min(abs(itail)", a["sr_i"])
        b = T.slew_numerators({"type": "fco", "fold": ["m5", "m6"], "fold_A": "m5", "fold_B": "m6"})
        self.assertEqual(set(b), {"sr_i_r", "sr_i_f"})
        self.assertIn("i_m6_r-max(0,i_m5_r-itail_r)", b["sr_i_r"])
        self.assertIn("i_m5_f-max(0,i_m6_f-itail_f)", b["sr_i_f"])


class SlewLimitCtot(TestCase):
    def test_5t(self):
        self.assertAlmostEqual(T.slew_limit_ctot({"itail": 20e-6}, 1e-12), 20e6)
        self.assertAlmostEqual(T.slew_limit_ctot({"itail": -20e-6}, 2e-12), 10e6)   # sign of the current does not matter

    def test_5t_missing_or_zero_current(self):
        self.assertIsNone(T.slew_limit_ctot({}, 1e-12))
        self.assertIsNone(T.slew_limit_ctot({"itail": 0}, 1e-12))

    def test_tso_cc_not_counted_twice(self):
        # captab C_out,tot already contains C_L and Cc (2.1424 pF = 1 + 1 + 0.142): the output term is I/C_out,tot with nothing added
        v = {"sr_i": 80e-6, "sr_lim_tail": 40e6}
        self.assertAlmostEqual(T.slew_limit_ctot(v, 2.1424e-12), 80e-6 / 2.1424e-12, delta=1)
        self.assertAlmostEqual(T.slew_limit_ctot(v, 2.1424e-12), 37.34e6, delta=0.02e6)
        # a larger tail limit: the output term binds; a smaller tail term binds the other way
        self.assertAlmostEqual(T.slew_limit_ctot({"sr_i": 80e-6, "sr_lim_tail": 10e6}, 2.1424e-12), 10e6)
        # if Cc were added again (wrong), the limit would be lower: guard against it
        self.assertGreater(T.slew_limit_ctot(v, 2.1424e-12), 80e-6 / (2.1424e-12 + 1e-12))

    def test_tso_tail_only(self):
        self.assertEqual(T.slew_limit_ctot({"sr_lim_tail": 33e6}, 5e-12), 33e6)

    def test_fco_single(self):
        self.assertAlmostEqual(T.slew_limit_ctot({"sr_i": 30e-6}, 1.5e-12), 20e6)

    def test_fco_per_edge(self):
        v = {"sr_i_r": 40e-6, "sr_i_f": 50e-6, "sr_rise": 30e6, "sr_fall": 40e6, "slewrate": 30e6}
        # lr = 40e-6/1e-12 = 40e6, lf = 50e6; ratio = min(30/40, 40/50) = 0.75; limit = slewrate / ratio = 40e6
        self.assertAlmostEqual(T.slew_limit_ctot(v, 1e-12), 40e6, delta=1)

    def test_fco_per_edge_invalid(self):
        base = {"sr_i_r": 40e-6, "sr_i_f": 50e-6, "sr_rise": 30e6, "sr_fall": 40e6, "slewrate": 30e6}
        for k, bad in (("sr_i_r", 0.0), ("sr_i_f", -1e-6), ("sr_rise", None), ("sr_fall", 0), ("slewrate", None)):
            with self.subTest(k=k):
                self.assertIsNone(T.slew_limit_ctot(dict(base, **{k: bad}), 1e-12))

    def test_zero_cout_zero_division(self):
        # callers guard with `if cout`; direct call with 0 must not return a number silently
        with self.assertRaises(ZeroDivisionError):
            T.slew_limit_ctot({"itail": 1e-6}, 0)


class SlewLimitProblems(TestCase):
    P = {"cl": 1e-12, "vl": 0.2, "vh": 0.9}

    def test_uses_ctot_when_measured(self):
        v = {"slewrate": 20e6, "itail": 20e-6, "sr_lim": 20e6, "cout_tot": 1.02e-12}
        self.assertEqual(M.slew_limit_problems(v, self.P), [])
        self.assertAlmostEqual(v["sr_limit"], 20e-6 / 1.02e-12, delta=1)
        self.assertAlmostEqual(v["sr_limit_cl"], 20e6)

    def test_fallback_label_without_cout(self):
        v = {"slewrate": 10e6, "itail": 20e-6, "sr_lim": 20e6}
        bad = M.slew_limit_problems(v, self.P)
        self.assertEqual(len(bad), 1)
        self.assertIn("C_L only, parasitics not measured", bad[0])
        self.assertIn("not current-limited", bad[0])

    def test_with_cout_label_names_ctot(self):
        v = {"slewrate": 10e6, "itail": 20e-6, "sr_lim": 20e6, "cout_tot": 1.0e-12}
        self.assertIn("I_tail/C_out,tot", M.slew_limit_problems(v, self.P)[0])

    def test_too_fast_flagged(self):
        v = {"slewrate": 40e6, "itail": 20e-6, "cout_tot": 1e-12}
        self.assertIn("faster than physically possible", M.slew_limit_problems(v, self.P)[0])

    def test_band_edges(self):
        for q, n in ((0.9001, 0), (0.8999, 1), (1.1999, 0), (1.2001, 1)):
            with self.subTest(q=q):
                v = {"slewrate": q * 20e6, "itail": 20e-6, "cout_tot": 1e-12}
                self.assertEqual(len(M.slew_limit_problems(v, self.P)), n)

    def test_no_current_no_check(self):
        self.assertEqual(M.slew_limit_problems({"slewrate": 5e6}, self.P), [])
        self.assertEqual(M.slew_limit_problems({"slewrate": 5e6, "itail": 1e-6}, {"cl": 0}), [])   # no C_L and no sr_lim

    def test_cout_of_zero_is_treated_as_not_measured(self):
        v = {"slewrate": 20e6, "itail": 20e-6, "sr_lim": 20e6, "cout_tot": 0.0}
        self.assertEqual(M.slew_limit_problems(v, self.P), [])
        self.assertAlmostEqual(v["sr_limit"], 20e6)   # the C_L-only limit

    def test_negative_cout_is_flagged_not_silent(self):
        # a negative C_out,tot (never passed by Agent.measure_cout) gives a negative limit; the result is still a problem string, not a pass
        v = {"slewrate": 20e6, "itail": 20e-6, "sr_lim": 20e6, "cout_tot": -1e-12}
        self.assertEqual(len(M.slew_limit_problems(v, self.P)), 1)

    def test_pair_steer(self):
        v = {"slewrate": 20e6, "itail": 20e-6, "cout_tot": 1e-12, "pair_steer": 0.5}
        self.assertIn("not fully switched", M.slew_limit_problems(v, self.P)[0])
        v["pair_steer"] = 0.2
        self.assertEqual(M.slew_limit_problems(v, self.P), [])


class _Log:
    def __init__(self):
        self.warns = []

    def warn(self, msg, **k):
        self.warns.append(msg)

    info = error = sim_output = llm_call = lambda *a, **k: None


class MeasureCoutFallback(TestCase):
    """Agent.measure_cout with the HSPICE run mocked: the listing decides."""

    def _agent(self):
        import agent
        a = agent.Agent.__new__(agent.Agent)
        a.pl = mock.Mock()
        a.pl.lg = _Log()
        a.card = card("da5_nmos_ref")   # S3b: measure_cout also reads the carrier currents of the card (new contract, S3b REPORT "carriers in measure_cout")
        return a

    def _run(self, lis_text, cl=1e-12, raise_sim=None):
        import agent
        a = self._agent()
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            (wd / "tran_slew_agent.sp").write_text("vin vin 0 pulse 0 1 1n 1p 1p 5n 10n\n.tran 1p 10n\n.end\n")
            def fake_run(workdir, nm, **k):
                if raise_sim:
                    raise raise_sim
                (Path(workdir) / "tran_slew_op_mid.lis").write_text(lis_text)
                return {"stdout": "", "rc": 0}
            res = {"vals": {}, "obs": {}}
            with mock.patch.object(agent.sim, "run_hspice", fake_run):
                a.measure_cout(wd, "tran_slew_agent", {"vl": 0.0, "vh": 1.0, "cl": cl}, res)
        return res, a

    def test_measured(self):
        res, a = self._run(captab([(0, "out", "1.2p")]))
        self.assertAlmostEqual(res["vals"]["cout_tot"], 1.2e-12, delta=1e-18)
        self.assertAlmostEqual(res["obs"]["cout"]["C_par_F"], 0.2e-12, delta=1e-18)
        self.assertEqual(a.pl.lg.warns, [])

    def _assert_fallback(self, res, a, why_part):
        self.assertNotIn("cout_tot", res["vals"])
        self.assertEqual(res["obs"]["cout"]["status"], "C_L only (parasitics not measured)")
        self.assertIn(why_part, res["obs"]["cout"]["reason"])
        self.assertEqual(len(a.pl.lg.warns), 1)
        self.assertIn("C_L only", a.pl.lg.warns[0])

    def test_no_table(self):
        res, a = self._run("nothing here")
        self._assert_fallback(res, a, "no captab entry")

    def test_out_missing(self):
        res, a = self._run(captab([(0, "vdd", "1p")]))
        self._assert_fallback(res, a, "no captab entry")

    def test_out_below_cl(self):
        res, a = self._run(captab([(0, "out", "0.5p")]))
        self._assert_fallback(res, a, "below C_L")

    def test_zero_and_negative_below_cl(self):
        for tok in ("0.", "-3p"):
            with self.subTest(tok=tok):
                res, a = self._run(captab([(0, "out", tok)]))
                self._assert_fallback(res, a, "below C_L")

    def test_cout_just_below_cl_within_tolerance_is_accepted(self):
        res, a = self._run(captab([(0, "out", "0.9995p")]))   # 0.05 % below C_L: inside the 0.1 % tolerance
        self.assertIn("cout_tot", res["vals"])

    def test_simulator_failure(self):
        res, a = self._run("", raise_sim=OSError("boom"))
        self._assert_fallback(res, a, "probe failed")

    def test_cl_zero_accepts_any_positive_value(self):
        res, a = self._run(captab([(0, "out", "1f")]), cl=0.0)
        self.assertIn("cout_tot", res["vals"])

    def test_zero_cout_with_cl_zero_is_fallback_not_crash(self):
        # cl == 0 skips the "below C_L" test; cout 0.0 is falsy, so the else branch (fallback) must run
        res, a = self._run(captab([(0, "out", "0.")]), cl=0.0)
        self.assertNotIn("cout_tot", res["vals"])
        self.assertEqual(res["obs"]["cout"]["status"], "C_L only (parasitics not measured)")


if __name__ == "__main__":
    unittest.main()


class SlewM109(TestCase):
    """M-109 / M-100: 5T limit on the maximum tail current in the slew window, unstable follower, resistor load, parasitic limited. No HSPICE."""
    P = {"cl": 1e-12, "vl": 0.6, "vh": 1.1}

    def vals(self, sr_r=30e6, sr_f=30e6, **kw):
        return dict({"slewrate": min(sr_r, sr_f), "sr_rise": sr_r, "sr_fall": sr_f, "itail": 20e-6, "itail_max_r": 30e-6, "itail_max_f": 30e-6, "cout_tot": 1e-12}, **kw)

    def test_limit_uses_window_maximum(self):
        v = self.vals()
        self.assertEqual(M.slew_limit_problems(v, self.P, {"type": "ota5t"}), [])
        self.assertAlmostEqual(v["sr_ratio_rise"], 1.0)
        self.assertEqual(v["slewrate"], 30e6)   # the measured value is not touched

    def test_each_edge_has_its_own_maximum(self):
        v = self.vals(30e6, 40e6, itail_max_f=40e-6)
        self.assertEqual(M.slew_limit_problems(v, self.P), [])
        self.assertAlmostEqual(v["sr_limit_fall"], 40e6)

    def test_low_ratio_message(self):
        bad = M.slew_limit_problems(self.vals(23.7e6, 30e6), self.P, {"type": "ota5t"})
        self.assertEqual(len(bad), 1)
        self.assertIn("not fully current limited", bad[0])
        self.assertNotIn("step larger", bad[0])
        self.assertEqual(M.rail_trigger_problems(bad), [])   # the rail step must not replace the measured value

    def test_parasitic_limited(self):
        bad = M.slew_limit_problems(self.vals(18e6, 18e6, cout_tot=1.37e-12), self.P, {"type": "ota5t"})
        self.assertTrue(bad and all("parasitic limited" in x and "step larger" not in x for x in bad), bad)
        self.assertEqual(M.rail_trigger_problems(bad), [])

    def test_resistor_load_has_no_limit_check(self):
        v, obs = self.vals(5e6, 5e6, pair_steer=0.5), {}
        self.assertEqual(M.slew_limit_problems(v, self.P, {"type": "ota5t", "load": "resistor"}, obs), [])
        self.assertIn("no current-limit check", obs["slew_note"])
        self.assertNotIn("sr_ratio_rise", v)

    def test_resistor_load_is_recognised_from_the_netlist(self):
        dev = lambda n, t, d, g, s: dict(name=n, type=t, d=d, g=g, s=s, b=s, w=1e-6, l=1e-7, nf=1, m=1)
        pair = [dev("m1", "n", "n1", "vinp", "n2"), dev("m2", "n", "vout", "vinn", "n2"), dev("m3", "n", "n2", "vb", "vss")]
        roles = {"vinp": "input_pos", "vinn": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg"}
        res = {"roles": roles, "auto": {"devices": pair, "passives": [{"name": "r1", "nodes": ["vdd", "n1"], "value": 2e4}, {"name": "r2", "nodes": ["vdd", "vout"], "value": 2e4}]}}
        mir = {"roles": roles, "auto": {"devices": pair + [dev("m4", "p", "n1", "n1", "vdd"), dev("m5", "p", "vout", "n1", "vdd")]}}
        self.assertEqual(T.classify(res).get("load"), "resistor")
        self.assertIsNone(T.classify(mir).get("load"))

    ENDS = {"h": 25e-9, "l": 50e-9}

    def test_oscillation_detected_and_helpers_removed(self):
        v = {"slewrate": 1e6, "osc_pp_h": 0.2, "osc_x3_h": 2.4e-8, "osc_avg_h": 0.5, "osc_pp_l": 0.001}
        osc, moving = M.slew_ripple(v, self.P, self.ENDS)
        self.assertIn("keeps oscillating", osc)
        self.assertIsNone(moving)
        self.assertEqual(v, {"slewrate": 1e6})

    def test_crossing_after_the_window_is_no_evidence(self):   # M-131: the next pulse edge supplied the third crossing
        osc, moving = M.slew_ripple({"osc_pp_h": 0.2, "osc_x3_h": 2.684e-8}, self.P, self.ENDS)
        self.assertIsNone(osc)
        self.assertIn("high level", moving)

    def test_unsettled_ramp(self):
        osc, moving = M.slew_ripple({"osc_pp_h": 0.001, "osc_pp_l": 0.2}, self.P, self.ENDS)
        self.assertIsNone(osc)
        self.assertIn("low level", moving)
        self.assertEqual(M.slew_ripple({"osc_pp_h": 0.001, "osc_pp_l": 0.001}, self.P, self.ENDS), (None, None))

    def test_window_ends_come_from_the_deck(self):
        meas = "\n".join(M._ripple_meas(25e-9, 25.02e-9, 5e-9, 50e-9))
        e = M.ripple_ends(meas)
        self.assertAlmostEqual(e["h"], 25e-9)
        self.assertAlmostEqual(e["l"], 50e-9)

    def test_window_ts_gives_the_asked_pulse(self):
        import timescale as TS
        self.assertAlmostEqual(TS.derived(TS.window_ts(2.2, 2.4e-7), 2.2)["pw"], 2.4e-7)

    def test_unstable_is_not_measurable(self):
        import agent
        res = agent.Agent.mark_unstable({"p": self.P, "vals": {"slewrate": 1e9}, "problems": [], "obs": {}}, "AC phase margin -18.3 deg is not positive")
        um = res["obs"]["slew_unmeasurable"]
        self.assertEqual(um["kind"], "unstable")
        self.assertIn("not measurable: unstable", um["reason"])
        self.assertEqual(M.rail_trigger_problems(res["problems"]), [])

    def _collect(self, pm, obs):
        import pipeline
        fin = lambda vals, obs, probs: {"final": {"vals": vals, "problems": probs, "obs": obs, "p": {"vl": 0.6, "vh": 1.1}}, "source": "agent_default", "plan": None,
                                        "rounds": 0, "history": []}
        slew = fin({"slewrate": 2.8e8}, obs, [])
        out = {"ac_loop": fin({"gain": 40.0, "bw": 1e3, "ugf": 1e6, "phase_margin": pm}, {}, []), "tran_slew": slew}
        metrics, tests = {}, {}
        pipeline.Pipeline.collect_agent_results(mock.Mock(), out, metrics, [], tests)
        return metrics, tests["tran_slew"]

    def test_oscillating_follower_has_no_slew_number(self):
        import agent
        res = agent.Agent.mark_unstable({"p": self.P, "vals": {"slewrate": 2.8e8}, "problems": [], "obs": {"osc_checked": True}}, "the output keeps oscillating")
        metrics, t = self._collect(-18.3, res["obs"])
        self.assertNotIn("slewrate", metrics)
        self.assertEqual(t["measures"], {})
        self.assertIn("not measurable: unstable", t["unmeasurable"]["reason"])

    def test_pm_not_positive_without_oscillation_keeps_value(self):
        metrics, t = self._collect(-18.3, {"osc_checked": True})
        self.assertEqual(metrics["slewrate"], 2.8e8)
        self.assertEqual(t["errors"], [])
        self.assertNotIn("unmeasurable", t)
        self.assertTrue(any("does not oscillate" in w for w in t["warnings"]), t["warnings"])

    def test_pm_not_positive_without_oscillation_measures(self):
        self.assertFalse(M.ripple_checked({"osc_pp_h": 0.1, "osc_avg_h": 0.5}))
        metrics, t = self._collect(-18.3, {"osc_checked": False})
        self.assertEqual(metrics["slewrate"], 2.8e8)
        self.assertEqual(t["errors"], [])
        self.assertTrue(any("could not be made" in w for w in t["warnings"]), t["warnings"])

    def test_positive_pm_gives_no_warning(self):
        self.assertEqual(self._collect(60.0, {"osc_checked": True})[1]["warnings"], [])
