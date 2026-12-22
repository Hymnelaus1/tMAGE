"""S3-fix tests (layer 1): N1 (.op first block only, IHP/PSP), F24 (DA-lab card time scales + report visibility), N2 (source-side ibias),
N6 (detect_tech evidence, tech id given by the user, pin_map subckt, HSPICE error first), F25 (collector keys). All fixtures are hand-made."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import ROOT, optable, TestCase

for _p in (ROOT / "app",):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import cardgen
import guards
import handoff
import methods as M
import mospath
import tech as techmod
import timescale as TS
from score_golden import parse_op

W = lambda items: " ".join(f"{str(x):<12}" for x in items)


def psp_listing(groups):
    """A PSP-style `.op` listing: per column group the SPICE-like block 1, then 'PSP official released Operation Point Output Information'
    with its own vds (PMOS positive), vth, vdss rows (made-up numbers).
    groups: list of lists of (inst, element, kind 'n'/'p', vds_block1, vdsat_block1, region)."""
    out = ["", " **** mosfets", ""]
    for g in groups:
        sg = lambda k: 1.0 if k == "n" else -1.0
        out += ["", " subckt   " + W([x[0] for x in g]), " element  " + W(["1:" + x[1] for x in g]), " model    " + W(["0:m.1"] * len(g)),
                " region   " + W([x[5] for x in g]),
                "  id        " + W([repr(sg(x[2]) * 1e-5) for x in g]),
                "  vds       " + W([repr(x[3]) for x in g]),
                "  vth       " + W([repr(sg(x[2]) * 0.3) for x in g]),
                "  vdsat     " + W([repr(x[4]) for x in g]),
                "  gm        " + W(["1e-4"] * len(g)),
                "PSP official released Operation Point Output Information ",
                "  vds       " + W([repr(abs(x[3])) for x in g]),       # block 2: every vds positive
                "  vth       " + W([repr(0.3) for x in g]),
                "  vdss      " + W([repr(abs(x[4])) for x in g]),
                "  gm        " + W(["2e-4"] * len(g)),
                ""]
    out += ["", "", "          ***** job concluded", ""]
    return "\n".join(out)


NP = [("xd.xm1", "msg13_lv", "n", 0.5, 0.2, "Saturation"), ("xd.xm3", "msg13_lv", "p", -0.7, -0.3, "Saturation")]


class PspBlocks(TestCase):
    """N1: only the first block of each column group is read."""

    def test_pmos_vds_keeps_its_sign_from_block_1(self):
        d = parse_op(psp_listing([NP]))
        self.assertEqual(d[("xd.xm3", "msg13_lv")]["vds"], -0.7)
        self.assertEqual(d[("xd.xm3", "msg13_lv")]["vdsat"], -0.3)
        self.assertEqual(d[("xd.xm3", "msg13_lv")]["gm"], 1e-4)          # not the 2e-4 of block 2
        self.assertEqual(d[("xd.xm3", "msg13_lv")]["region"], "Saturation")

    def test_pmos_margin_is_positive(self):
        m = guards.margins(psp_listing([NP]), {"xm1": "xm1.msg13_lv", "xm3": "xm3.msg13_lv"})
        self.assertAlmostEqual(m["xm3"], 0.4)          # |vds| - |vdsat| = 0.7 - 0.3 (was -1.0 with vds of block 2)
        self.assertAlmostEqual(m["xm1"], 0.3)

    def test_margin_without_mos_paths_same(self):
        m = guards.margins(psp_listing([NP]))
        self.assertAlmostEqual(m["msg13_lv"] if "msg13_lv" in m else min(m.values()), min(m.values()))
        self.assertTrue(all(v > 0 for v in m.values()))

    def test_several_column_groups_each_followed_by_a_psp_block(self):
        g1 = [("xd.xm%d" % k, "msg13_lv", "p", -0.7, -0.3, "Saturation") for k in range(1, 4)]
        g2 = [("xc.xm%d" % k, "msg13_lv", "p", -0.6, -0.2, "Saturation") for k in range(1, 3)]
        lis = psp_listing([g1, g2])
        self.assertEqual(len(parse_op(lis)), 5)
        self.assertEqual(len(mospath.rows(lis)), 5)
        self.assertEqual({round(v["vds"], 3) for v in parse_op(lis).values()}, {-0.7, -0.6})
        self.assertEqual({round(r["params"]["vds"], 3) for r in mospath.rows(lis)}, {-0.7, -0.6})

    def test_mospath_rows_same_as_parse_op(self):
        lis = psp_listing([NP])
        self.assertEqual([r["params"]["vds"] for r in mospath.rows(lis)], [0.5, -0.7])

    def test_plain_listing_unchanged(self):
        lis = optable([dict(inst="xdut", element="m1", vds=0.5, vdsat=0.2, vth=0.3, gm=1e-4, id=1e-5)])
        self.assertEqual(parse_op(lis)[("xdut", "m1")]["vds"], 0.5)

    def test_block_2_alone_does_not_add_devices(self):
        d = parse_op(psp_listing([NP]))
        self.assertEqual(len(d), 2)


DA_CARD = json.loads((ROOT / "knowledge/golden90/circuits/DA90.json").read_text())


def da_card():
    c = json.loads(json.dumps(DA_CARD))
    c["dut_file"] = str(ROOT / c["dut_file"])
    return c


def da_op():
    rows = [dict(inst="xdut", element=e, id=i, gm=g, vds=0.3, vdsat=0.13, vth=0.4)
            for e, i, g in (("m2", 38e-6, 475e-6), ("m6", 19e-6, 231e-6), ("m0", 19e-6, 233e-6), ("m4", -19e-6, 124e-6), ("m5", -19e-6, 130e-6))]
    return optable(rows)


class DaLabCard(TestCase):
    """F24: the hand-written DA-lab card has the tail in its textbook but no device list; the pair comes from its own netlist."""

    def test_card_has_no_device_list(self):
        self.assertFalse((DA_CARD.get("auto") or {}).get("devices"))

    def test_pair_and_tail_found(self):
        self.assertEqual(M.slew_devices(da_card()), {"pair": ["m6", "m0"], "tail": "m2"})

    def test_predict_returns_numbers(self):
        r = TS.predict(da_card(), da_op(), 1e-12)
        self.assertNotIn("why", r)
        self.assertAlmostEqual(r["i_tail"], 38e-6)
        self.assertAlmostEqual(r["gm_in"], 232e-6)
        self.assertGreater(r["sr"], 0)

    def test_dut_file_missing_keeps_old_behaviour(self):
        c = da_card()
        c["dut_file"] = "/nonexistent/x.inc"
        self.assertEqual(M.slew_devices(c), {"pair": [], "tail": "m2"})
        self.assertIn("tail/pair rows missing", TS.predict(c, da_op(), 1e-12)["why"])

    def test_textbook_tail_not_the_classified_tail(self):
        c = da_card()
        c["textbook"] = dict(c["textbook"], tail="m5")
        self.assertEqual(M.slew_devices(c)["pair"], [])

    def test_pair_steer_measure_in_deck(self):
        (body, meas), p = M.build("tran_slew", da_card(), "diffamp_basic", {})
        self.assertIn("pair_steer", meas)

    def test_fallback_reason_reaches_the_result(self):
        import agent

        class Log:
            warns = []
            warn = lambda s, m, **k: s.warns.append(m)
            info = error = sim_output = llm_call = lambda *a, **k: None
        pl = mock.Mock()
        pl.card, pl.circ, pl.lg = da_card(), {"subckt": "diffamp_basic"}, Log()
        pl.assemble = lambda tid, body, meas: "* d\n" + body + "\n" + meas
        a = agent.Agent(pl)
        with tempfile.TemporaryDirectory() as td, mock.patch.object(agent.sim, "run_hspice", side_effect=OSError("disk")):
            self.assertIsNone(a.scales(Path(td), 0.9))
        self.assertIn("time scales not derived", a._ts_why[0.9])
        self.assertIn("disk", a._ts_why[0.9])


class SourceSideIbias(TestCase):
    """N2: a bias_current pin without a diode on it gives a readable error, not IndexError."""
    NET = (".subckt ota5 vdd vss vinp vinn vout ibias\nm2 net34 ibias vss vss n12 w=4u l=0.6u nf=1 m=1\n"
           "m6 vout vinn net34 vss n12 w=2u l=0.6u nf=1 m=1\nm0 net37 vinp net34 vss n12 w=2u l=0.6u nf=1 m=1\n"
           "m4 vout net37 vdd vdd p12 w=4u l=0.6u nf=1 m=1\nm5 net37 net37 vdd vdd p12 w=4u l=0.6u nf=1 m=1\n.ends\n")
    ROLES = {"vdd": "supply_pos", "vss": "supply_neg", "vinp": "input_pos", "vinn": "input_neg", "vout": "output", "ibias": "bias_current"}

    def gen(self, net):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.sp"
            f.write_text(net)
            return cardgen.generate_card(str(f), subckt="ota5", user_roles=self.ROLES, simulate=False, work=td, out_dir=td)

    def test_no_index_error_and_text(self):
        with self.assertRaises(ValueError) as cm:
            self.gen(self.NET)
        t = str(cm.exception)
        for k in ("Problem:", "Cause:", "What to do:", "'ibias'", "m2", "inside the circuit", "bias_voltage"):
            self.assertIn(k, t)

    def test_autocard_turns_it_into_card_error(self):
        import autocard
        self.assertTrue(issubclass(autocard.CardError, RuntimeError))
        src = (ROOT / "engine/autocard.py").read_text()
        self.assertIn("except ValueError as e:\n        raise CardError(str(e))", src)

    def test_diode_pin_still_works(self):
        net = self.NET.replace("m2 net34 ibias vss vss n12", "m2 net34 ibias vss vss n12").replace(
            ".ends", "m9 ibias ibias vss vss n12 w=4u l=0.6u nf=1 m=1\n.ends")
        try:
            self.gen(net)
        except ValueError as e:
            self.assertNotIn("no MOSFET inside the circuit has its gate and drain", str(e))


class TechEvidence(TestCase):
    """N6a: evidence from model cards / .lib lines only; the technology is the user's."""

    @classmethod
    def setUpClass(cls):
        import server
        cls.s = server

    SCH = 'v {xschem version=3.4.5}\nC {devices/nmos.sym} 10 10 0 0 {name=p12 model=x}\nC {x.sym} 0 0 0 0 {name=n12}\n'

    def test_sch_name_is_no_evidence(self):
        self.assertIsNone(self.s.detect_tech(self.SCH))

    def test_comment_is_no_evidence(self):
        self.assertIsNone(self.s.detect_tech("* uses n12 and p12 of saed90\n.subckt a b\n.ends\n"))

    def test_element_model_is_evidence(self):
        self.assertEqual(self.s.detect_tech("m1 d g s b p12 w=1u l=1u\n"), "saed90")
        self.assertEqual(self.s.detect_tech("xm1 d g s b sky130_fd_pr__nfet_01v8 w=1 l=1\n"), "sky130")

    def test_lib_line_is_evidence(self):
        self.assertEqual(self.s.detect_tech(".lib '/p/saed90nm_1p9m.lib' TT\n"), "saed90")

    def test_continuation_line_joined(self):
        self.assertEqual(self.s.detect_tech("m1 d g s b\n+ p12 w=1u\n"), "saed90")

    def test_no_id_stops_with_clear_text(self):
        for v in (None, "", "  "):
            r = self.s.tech_check("m1 d g s b p12 w=1u l=1u\n", v)
            self.assertFalse(r["ok"])
            self.assertIn("No technology (PDK) was given", r["error"])
            self.assertIn("What to do", r["error"])

    def test_mismatch_warns(self):
        r = self.s.tech_check("m1 d g s b p12 w=1u l=1u\n", "ihp")
        self.assertTrue(r["ok"])
        self.assertIn("saed90", r["warning"])
        self.assertIn("ihp", r["warning"])

    def test_match_no_warning(self):
        r = self.s.tech_check("m1 d g s b p12 w=1u l=1u\n", "saed90")
        self.assertTrue(r["ok"] and r["warning"] is None and r["error"] is None)

    def test_no_evidence_no_warning(self):
        r = self.s.tech_check(self.SCH, "ihp")
        self.assertTrue(r["ok"] and r["warning"] is None)

    def test_tech_require_none_is_clear(self):
        with self.assertRaises(techmod.TechError) as cm:
            techmod.require(None)
        self.assertIn("No technology (PDK) was given", str(cm.exception))

    def test_build_context_without_tech_id_stops(self):
        cat = json.loads((ROOT / "config/catalog.json").read_text())
        with self.assertRaises(techmod.TechError):
            handoff.build_context({"name": "x", "technology": {}, "circuit": {}}, cat)


class PinMapSubckt(TestCase):
    def ctx(self, pin_map):
        cat = json.loads((ROOT / "config/catalog.json").read_text())
        job = {"name": "x", "topology": "DA", "technology": {"id": "saed90", "vdd": "1.2", "corners": ["TT"]},
               "circuit": {"name": "c.sp", "parsed": {"subckts": [{"name": "bias", "ports": ["a", "b"]}, {"name": "amp", "ports": ["p", "q", "r"]}], "params": []}},
               "netlist_text": ""}
        if pin_map is not None:
            job["pin_map"] = pin_map
        return handoff.build_context(job, cat)["circuit"]

    def test_several_subckts_without_pin_map_is_error(self):   # laneb: no guess of the first sub-circuit
        with self.assertRaises(ValueError) as cm:
            self.ctx(None)
        self.assertIn("no DUT was selected", str(cm.exception))

    def test_pin_map_subckt_wins(self):
        c = self.ctx({"subckt": "amp"})
        self.assertEqual((c["subckt"], c["ports"]), ("amp", ["p", "q", "r"]))

    def test_case_insensitive(self):
        self.assertEqual(self.ctx({"subckt": "AMP"})["subckt"], "amp")

    def test_unknown_subckt_is_error_with_list(self):
        with self.assertRaises(ValueError) as cm:
            self.ctx({"subckt": "nope"})
        self.assertIn("bias, amp", str(cm.exception))


class HspiceErrorFirst(TestCase):
    """N6c: discover_paths shows the simulator's error before the table message."""

    def test_error_text_first(self):
        lis = ('**error** Definition of model/subckt "nfet_03v3" is not found for the element "xdut.xm9"\n' + optable([]))
        m = cardgen.Mos()
        m.name, m.model, m.wrapper = "xm1", "nfet_03v3", True
        S = mock.Mock(pins=[], vdd=3.3, vss=0.0, work="/nonexistent")
        A = mock.Mock(roles={})
        with mock.patch.object(cardgen, "run_hspice", return_value=lis), mock.patch.object(cardgen, "build_deck", return_value="* x\n.end\n"):
            with self.assertRaises(ValueError) as cm:
                cardgen.discover_paths(S, A, [m], {"id": "gf180", "inner_element": "^m0$"}, "TT", None, [])
        t = str(cm.exception)
        self.assertIn("nfet_03v3", t)
        self.assertIn("not unique", t)                       # the old message is still there ...
        self.assertLess(t.index("HSPICE error in the .op run"), t.index("not unique"))   # ... but after the simulator's error

    def test_no_hspice_error_no_prefix(self):
        m = cardgen.Mos()
        m.name, m.model, m.wrapper = "xm1", "nfet_03v3", True
        with mock.patch.object(cardgen, "run_hspice", return_value=optable([])), mock.patch.object(cardgen, "build_deck", return_value="* x\n"):
            with self.assertRaises(ValueError) as cm:
                cardgen.discover_paths(mock.Mock(pins=[], vdd=3.3, vss=0.0, work="/x"), mock.Mock(roles={}), [m], {"id": "gf180"}, "TT", None, [])
        self.assertNotIn("HSPICE error in the .op run", str(cm.exception))


class CollectorKeys(TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("collect_f25", ROOT / "validation/full_1217/collect.py")
        cls.c = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.c)

    def test_per_edge_keys(self):
        lim, rat = self.c.slew_limit_ratio({"slewrate": 1.0, "sr_limit_rise": 2.0, "sr_limit_fall": 1.5, "sr_ratio_rise": 0.98, "sr_ratio_fall": 0.915,
                                            "sr_lim": 9.9, "sr_ratio": 0.5})
        self.assertEqual((lim, rat), (1.5, 0.915))          # new keys win over the legacy ones

    def test_legacy_keys_for_old_runs(self):
        self.assertEqual(self.c.slew_limit_ratio({"slewrate": 1.0, "sr_lim": 2.0, "sr_ratio": 0.5}), (2.0, 0.5))
        self.assertEqual(self.c.slew_limit_ratio({"slewrate": 1.0, "sr_limit": 2.0}), (2.0, 0.5))

    def test_nothing(self):
        self.assertEqual(self.c.slew_limit_ratio({}), (None, None))


if __name__ == "__main__":
    unittest.main()
