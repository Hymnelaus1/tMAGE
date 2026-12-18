"""S2 tests (layer 1): engine/mospath.py on hand-made .op tables, cardgen.map_model/classify_model/detect_tech/flatten/split_shorted with a tech record,
cardgen.no_mosfet and run_hspice (simulator mocked), guards.margins with mos_paths."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import ROOT, optable, stats, TestCase

import cardgen
import guards
import mospath
import tech

GF = tech.require("gf180")
SAED = tech.require("saed90")
IHP = tech.require("ihp")


def R(inst, element, vds=1.0, vdsat=0.2, vth=0.5, gm=1e-4, id=1e-5, region="Saturation"):
    return dict(inst=inst, element=element, vds=vds, vdsat=vdsat, vth=vth, gm=gm, id=id, region=region)


class Rows(TestCase):
    def test_duplicates_kept_unlike_parse_op(self):
        from score_golden import parse_op
        lis = optable([R("xdut.xbg.x", "msky130_", vds=0.1), R("xdut.xbg.x", "msky130_", vds=0.2), R("xdut.xbg.x", "msky130_", vds=0.3)])
        self.assertEqual(len(mospath.rows(lis)), 3)
        self.assertEqual(len(parse_op(lis)), 1)

    def test_no_table(self):
        self.assertEqual(mospath.rows(""), [])
        self.assertEqual(mospath.rows(None), [])
        self.assertEqual(mospath.table("no mosfets here"), [])

    def test_two_blocks_and_values(self):
        rr = [R("xdut", f"m{k}", vds=0.1 * (k + 1)) for k in range(8)]
        got = mospath.rows(optable(rr, per_block=6))
        self.assertEqual([g["element"] for g in got], [f"m{k}" for k in range(8)])
        self.assertAlmostEqual(got[7]["params"]["vds"], 0.8)
        self.assertEqual(got[0]["params"]["region"], "Saturation")

    def test_table_filters_by_instance(self):
        lis = optable([R("xdut", "m1"), R("xdut.xm2", "m0"), R("xother", "m9"), R("xdutty", "m5")])
        t = mospath.table(lis)
        self.assertEqual([(e["path"], e["rel"]) for e in t], [("xdut.m1", "m1"), ("xdut.xm2.m0", "xm2.m0")])   # xdutty is not under xdut
        self.assertEqual([e["path"] for e in mospath.table(lis, "xother")], ["xother.m9"])
        self.assertEqual([e["path"] for e in mospath.table(lis, "XDUT")], ["xdut.m1", "xdut.xm2.m0"])


class PathResolution(TestCase):
    def test_bare_m_element(self):
        tab = mospath.table(optable([R("xdut", "m1"), R("xdut", "m2")]))
        self.assertEqual(mospath.mos_path("m2", tab), "xdut.m2")
        self.assertEqual(mospath.mos_path("M2", tab), "xdut.m2")      # case
        with self.assertRaises(mospath.MosPathError):
            mospath.mos_path("m3", tab)

    def test_x_wrapper_inner_m0(self):
        tab = mospath.table(optable([R("xdut.xm2", "m0"), R("xdut.xm1", "m0")]))
        self.assertEqual(mospath.mos_path("xm2", tab, GF), "xdut.xm2.m0")
        self.assertEqual(mospath.mos_path("XM1", tab), "xdut.xm1.m0")     # record not needed when there is one MOSFET in the wrapper

    def test_wrapper_with_several_mosfets_uses_inner_element(self):
        tab = mospath.table(optable([R("xdut.xm2", "m1"), R("xdut.xm2", "m0"), R("xdut.xm2", "mpar")]))
        self.assertEqual(mospath.mos_path("xm2", tab, GF), "xdut.xm2.m0")
        for rec in (None, {"inner_element": None}, {"inner_element": "^zz$"}, {"inner_element": "^m"}):
            with self.subTest(rec=rec):
                with self.assertRaises(mospath.MosPathError) as c:
                    mospath.mos_path("xm2", tab, rec)
                self.assertIn("3 MOSFETs", str(c.exception))

    def test_wrapper_with_two_matching_inner_elements_still_ambiguous(self):
        tab = mospath.table(optable([R("xdut.xm2", "m0"), R("xdut.xm2", "m0")]))
        with self.assertRaises(mospath.MosPathError):
            mospath.mos_path("xm2", tab, GF)

    def test_device_absent(self):
        tab = mospath.table(optable([R("xdut.xm2", "m0")]))
        with self.assertRaises(mospath.MosPathError) as c:
            mospath.mos_path("xm9", tab, GF)
        self.assertIn("not found in the .op table", str(c.exception))

    def test_wrapper_name_is_prefix_of_other_wrapper_not_confused(self):
        tab = mospath.table(optable([R("xdut.xm1", "m0"), R("xdut.xm10", "m0")]))
        self.assertEqual(mospath.mos_path("xm1", tab, GF), "xdut.xm1.m0")
        self.assertEqual(mospath.mos_path("xm10", tab, GF), "xdut.xm10.m0")

    def test_bare_name_equal_to_wrapper_inner_not_confused(self):
        # a bare device `m0` and a wrapper `xm2` containing `m0`: m0 resolves to the bare one only
        tab = mospath.table(optable([R("xdut", "m0"), R("xdut.xm2", "m0")]))
        self.assertEqual(mospath.mos_path("m0", tab), "xdut.m0")

    def test_element_cut_by_table_bare(self):
        # the table cuts element names at 8 characters: the netlist name is the longer one
        tab = mospath.table(optable([R("xdut", "mlongnam")]))
        self.assertEqual(mospath.mos_path("mlongname1", tab), "xdut.mlongname1")

    def test_two_cut_candidates_for_one_name_is_an_error_not_a_guess(self):
        tab = mospath.table(optable([R("xdut", "mlongnam"), R("xdut", "mlongnam")]))
        with self.assertRaises(mospath.MosPathError):
            mospath.mos_path("mlongname1", tab)

    def test_hspice_truncated_inner_name_completed_from_model_file(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "m.lib").write_text("* lib\n.subckt sg13_lv_nmos d g s b\nmsg13_lv_nmos d g s b nmod w=1u\n.ends sg13_lv_nmos\n"
                                           ".subckt sg13_lv_pmos d g s b\nmsg13_lv_pmos d g s b pmod w=1u\n.ends\n")
            rec = {"id": "t", "pdk": td, "lib_lines": {"TT": [".lib '{pdk}/m.lib' tt"]}, "inner_element": "^msg13_lv_[np]mos$"}
            tab = mospath.table(optable([R("xdut.xm1", "msg13_lv")]))      # element cut at 8 characters
            self.assertEqual(mospath.mos_path("xm1", tab, rec, model="sg13_lv_nmos"), "xdut.xm1.msg13_lv_nmos")
            self.assertEqual(mospath.wrapper_elements(rec, "sg13_lv_pmos"), ["msg13_lv_pmos"])
            self.assertEqual(mospath.wrapper_elements(rec, "nonexistent"), [])
            self.assertEqual(mospath.wrapper_elements(rec, None), [])
            # without the model name the cut name cannot be completed: it stays cut (documented, the .print would then fail)
            self.assertEqual(mospath.mos_path("xm1", tab, rec), "xdut.xm1.msg13_lv")

    def test_truncated_name_ambiguous_prefix_not_completed(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "m.lib").write_text(".subckt w d g s b\nmabcdefgh_1 d g s b m\nmabcdefgh_2 d g s b m\n.ends\n")
            rec = {"id": "t", "pdk": td, "lib_lines": {"TT": [".lib '{pdk}/m.lib' tt"]}, "inner_element": None}
            tab = mospath.table(optable([R("xdut.xa", "mabcdefg")]))
            self.assertEqual(mospath.mos_path("xa", tab, rec, model="w"), "xdut.xa.mabcdefg")   # two candidates: left as cut, no guess

    def test_wrapper_elements_follows_includes_and_ignores_comments(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "top.lib").write_text(".include 'sub/inner.inc'\n")
            (Path(td) / "sub").mkdir()
            (Path(td) / "sub/inner.inc").write_text(".subckt w d g s b\n* m_comment d g s b\nm_real d g s b m\n.ends\n")
            rec = {"id": "t", "pdk": td, "lib_lines": {"TT": [".lib '{pdk}/top.lib' tt"]}}
            self.assertEqual(mospath.wrapper_elements(rec, "w"), ["m_real"])

    def test_include_loop_terminates(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "a.lib").write_text(".include 'b.lib'\n")
            (Path(td) / "b.lib").write_text(".include 'a.lib'\n.subckt w d g s b\nm1 d g s b m\n.ends\n")
            rec = {"id": "t", "pdk": td, "lib_lines": {"TT": [".lib '{pdk}/a.lib' tt"]}}
            self.assertEqual(mospath.wrapper_elements(rec, "w"), ["m1"])


class TableOrder(TestCase):
    def test_table_order_differs_from_netlist_order(self):
        # netlist order xm1, xm2, xm3; the table lists xm3, xm1, xm2 with distinct values: every device must get its own row
        lis = optable([R("xdut.xm3", "m0", vds=3.0, id=3e-6), R("xdut.xm1", "m0", vds=1.0, id=1e-6), R("xdut.xm2", "m0", vds=2.0, id=2e-6)])
        got = mospath.read_devices(lis, ["xm1", "xm2", "xm3"], GF)
        self.assertEqual({d: v["vds"] for d, v in got.items()}, {"xm1": 1.0, "xm2": 2.0, "xm3": 3.0})
        self.assertEqual({d: v["id"] for d, v in got.items()}, {"xm1": 1e-6, "xm2": 2e-6, "xm3": 3e-6})
        self.assertEqual(got["xm2"]["path"], "xdut.xm2.m0")
        self.assertTrue(all(v["in_table"] for v in got.values()))

    def test_resolve_independent_of_requested_order(self):
        lis = optable([R("xdut.xa", "m0"), R("xdut", "m7"), R("xdut.xb", "m0")])
        a, ea = mospath.resolve(["xa", "m7", "xb"], mospath.table(lis), GF)
        b, eb = mospath.resolve(["xb", "xa", "m7"], mospath.table(lis), GF)
        self.assertEqual(a, b)
        self.assertEqual(a, {"xa": "xa.m0", "m7": "m7", "xb": "xb.m0"})
        self.assertEqual(ea + eb, [])

    def test_mixed_bare_and_wrapped(self):
        lis = optable([R("xdut", "m1", vds=-0.4, vdsat=-0.2), R("xdut.xm2", "m0")])
        got = mospath.read_devices(lis, ["m1", "xm2"], GF)
        self.assertEqual(got["m1"]["path"], "xdut.m1")
        self.assertEqual(got["xm2"]["path"], "xdut.xm2.m0")

    def test_unresolved_device_left_out_with_reason(self):
        lis = optable([R("xdut.xa", "m0")])
        paths, errs = mospath.resolve(["xa", "ghost"], mospath.table(lis), GF)
        self.assertEqual(paths, {"xa": "xa.m0"})
        self.assertEqual(len(errs), 1)   # NOTE: the text is the table-versus-netlist row-count message, it does not name `ghost` (see REPORT, minor)
        self.assertEqual(list(mospath.read_devices(lis, ["xa", "ghost"], GF)), ["xa"])

    def test_no_table_at_all(self):
        paths, errs = mospath.resolve(["m1"], [], SAED)
        self.assertEqual(paths, {})
        self.assertEqual(len(errs), 1)


class Hierarchy(TestCase):
    """kburp-like: two hierarchy levels, HSPICE cuts the instance at 10 and the element at 8 characters, rows are indistinguishable."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        (Path(self.td) / "m.lib").write_text(".subckt sky130_fd_pr__nfet_01v8 d g s b\nmsky130_fd_pr__nfet_01v8 d g s b nshort w=1\n.ends\n")
        self.rec = {"id": "t", "pdk": self.td, "lib_lines": {"TT": [".lib '{pdk}/m.lib' tt"]}, "inner_element": "^msky130_fd_pr__[np]fet"}
        self.models = {"xbg.x0": "sky130_fd_pr__nfet_01v8", "xbg.x1": "sky130_fd_pr__nfet_01v8", "xamp.x0": "sky130_fd_pr__nfet_01v8"}
        self.devs = list(self.models)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def rows3(self):
        return [R("xdut.xbg.x", "msky130_", vds=0.1), R("xdut.xbg.x", "msky130_", vds=0.2), R("xdut.xamp.", "msky130_", vds=0.3)]

    def test_mos_path_raises_never_guesses(self):
        tab = mospath.table(optable(self.rows3()))
        for d in self.devs:
            with self.subTest(dev=d):
                with self.assertRaises(mospath.MosPathError):
                    mospath.mos_path(d, tab, self.rec, self.models[d])

    def test_keyed_raises_on_duplicate_rows(self):
        with self.assertRaises(mospath.MosPathError) as c:
            mospath.keyed(optable(self.rows3()), {"xbg.x0": "xbg.x0.msky130_fd_pr__nfet_01v8"})
        self.assertIn("appears twice", str(c.exception))

    def test_resolve_builds_path_from_netlist_when_multiset_matches_and_marks_row_unknown(self):
        lis = optable(self.rows3())
        paths, errs = mospath.resolve(self.devs, mospath.table(lis), self.rec, self.models)
        self.assertEqual(errs, [])
        self.assertEqual(paths["xbg.x0"], "xbg.x0.msky130_fd_pr__nfet_01v8")
        got = mospath.read_devices(lis, self.devs, self.rec, self.models)
        self.assertEqual(len(got), 3)
        for v in got.values():
            self.assertFalse(v["in_table"])
            self.assertIsNone(v["vds"])        # no value is attributed to an indistinguishable row: None, never a neighbour's number

    def test_multiset_mismatch_gives_errors_and_no_paths(self):
        lis = optable(self.rows3()[:2])         # one device missing from the table
        paths, errs = mospath.resolve(self.devs, mospath.table(lis), self.rec, self.models)
        self.assertEqual(paths, {})
        self.assertTrue(errs and "MOSFET rows" in errs[0])
        self.assertEqual(mospath.read_devices(lis, self.devs, self.rec, self.models), {})

    def test_extra_row_in_table_gives_errors(self):
        lis = optable(self.rows3() + [R("xdut.xamp.", "msky130_")])
        paths, errs = mospath.resolve(self.devs, mospath.table(lis), self.rec, self.models)
        self.assertEqual(paths, {})
        self.assertTrue(errs)

    def test_no_model_name_no_static_path(self):
        paths, errs = mospath.resolve(self.devs, mospath.table(optable(self.rows3())), self.rec, {})
        self.assertEqual(paths, {})
        self.assertTrue(errs)      # one summary error (row count / cut names); no per-device message

    def test_inner_name_not_unique_in_model_file(self):
        (Path(self.td) / "m.lib").write_text(".subckt w d g s b\nma d g s b m\nmb d g s b m\n.ends\n")
        rec = dict(self.rec, inner_element=None)
        paths, errs = mospath.resolve(["xbg.x0"], mospath.table(optable([R("xdut.xbg.x", "ma")])), rec, {"xbg.x0": "w"})
        self.assertEqual(paths, {})
        self.assertIn("not unique", errs[0])

    def test_guard_on_hierarchical_table_raises_instead_of_wrong_numbers(self):
        with self.assertRaises(mospath.MosPathError):
            guards.margins(optable(self.rows3()), {"xbg.x0": "xbg.x0.msky130_fd_pr__nfet_01v8"})


class Keys(TestCase):
    MP = {"xm2": "xm2.m0", "xm3": "xm3.m0"}

    def test_dev_key_wrapper(self):
        self.assertEqual(mospath.dev_key("xdut.xm2", "m0", self.MP), "xm2")
        self.assertEqual(mospath.dev_key("XDUT.XM2", "M0", self.MP), "xm2")

    def test_dev_key_no_mos_paths_is_element_name(self):
        self.assertEqual(mospath.dev_key("xdut", "m3"), "m3")
        self.assertEqual(mospath.dev_key("xdut.xm2", "m0"), "m0")
        self.assertEqual(mospath.dev_key("xdut", "M3", {}), "m3")

    def test_dev_key_bare_device_with_wrapper_card(self):
        self.assertEqual(mospath.dev_key("xdut", "m9", self.MP), "m9")

    def test_dev_key_matches_by_full_path(self):
        self.assertEqual(mospath.dev_key("xdut.xm3", "m0", {"a": "xm3.m0"}), "a")

    def test_rel_full(self):
        self.assertEqual(mospath.rel(self.MP, "xm2"), "xm2.m0")
        self.assertEqual(mospath.rel(self.MP, "XM2"), "xm2.m0")
        self.assertEqual(mospath.rel(self.MP, "m7"), "m7")
        self.assertEqual(mospath.rel(None, "m7"), "m7")
        self.assertEqual(mospath.full(self.MP, "xm3"), "xdut.xm3.m0")
        self.assertEqual(mospath.full(None, "m1", inst="xdut2"), "xdut2.m1")


class Margins(TestCase):
    def test_saed_bare_nmos_pmos_signs(self):
        lis = optable([R("xdut", "m1", vds=0.5, vdsat=0.2), R("xdut", "m2", vds=-0.5, vdsat=-0.2), R("xdut", "m3", vds=0.1, vdsat=0.2),
                       R("xdut", "m4", vds=-0.1, vdsat=-0.2), R("xdut", "m5", vds=-0.5, vdsat=0.2)])
        m = guards.margins(lis)
        self.assertAlmostEqual(m["m1"], 0.3)
        self.assertAlmostEqual(m["m2"], 0.3)
        self.assertAlmostEqual(m["m3"], -0.1)
        self.assertAlmostEqual(m["m4"], -0.1)
        self.assertAlmostEqual(m["m5"], -0.7)          # reversed Vds: negative margin

    def test_wrapper_keys_are_dut_level(self):
        lis = optable([R("xdut.xm2", "m0", vds=1.0, vdsat=0.2), R("xdut.xm3", "m0", vds=0.1, vdsat=0.3)])
        m = guards.margins(lis, {"xm2": "xm2.m0", "xm3": "xm3.m0"})
        self.assertEqual(set(m), {"xm2", "xm3"})
        self.assertAlmostEqual(m["xm2"], 0.8)
        self.assertAlmostEqual(m["xm3"], -0.2)

    def test_without_mos_paths_wrapper_rows_collapse_to_element_name(self):
        # without mos_paths two wrapper devices both read 'm0': one entry (the worst); documented reason why the card must carry mos_paths
        lis = optable([R("xdut.xm2", "m0", vds=1.0, vdsat=0.2), R("xdut.xm3", "m0", vds=0.1, vdsat=0.3)])
        m = guards.margins(lis)
        self.assertEqual(list(m), ["m0"])
        self.assertAlmostEqual(m["m0"], -0.2)

    def test_two_copies_take_worst(self):
        lis = optable([R("xd", "m1", vds=1.0, vdsat=0.2), R("xc", "m1", vds=0.1, vdsat=0.2)])
        self.assertAlmostEqual(guards.margins(lis)["m1"], -0.1)

    def test_empty_none_and_missing_columns(self):
        self.assertEqual(guards.margins(""), {})
        self.assertEqual(guards.margins(None), {})
        self.assertEqual(guards.margins("", {"xm1": "xm1.m0"}), {})

    def test_zero_vdsat_counts_positive(self):
        lis = optable([R("xdut", "m1", vds=0.3, vdsat=0.0)])
        self.assertAlmostEqual(guards.margins(lis)["m1"], 0.3)

    def test_problems_and_worst(self):
        marg = {f"m{k}": 0.01 * k - 0.1 for k in range(8)}
        probs = guards.margin_problems(marg)
        self.assertEqual(len(probs), 5)                       # 4 listed + the count line
        self.assertIn("m0 margin -100 mV", probs[0])
        self.assertTrue(probs[-1].startswith("2 more devices") or probs[-1].startswith("1 more devices") or "more devices" in probs[-1])
        self.assertEqual(guards.worst(marg), ("m0", -0.1))
        self.assertEqual(guards.worst({}), (None, None))
        self.assertEqual(guards.margin_problems({"a": 0.05}), [])      # exactly 50 mV passes (m < MARGIN_MIN is false)


class ModelMapping(TestCase):
    def test_identity_for_user_technology(self):
        for rec, names in ((GF, ["nmos_3p3", "pmos_3p3", "nfet_03v3", "foo", "n12", "p12", "sky130_fd_pr__nfet_01v8", "nmos"]),
                           (IHP, ["sg13_lv_nmos", "n12", "nch"])):
            for n in names:
                with self.subTest(tech=rec["id"], model=n):
                    self.assertEqual(cardgen.map_model(n, rec), n)

    def test_n12_p12_only_on_saed90_adapt_path(self):
        for rec in (None, SAED):
            with self.subTest(rec=rec and rec["id"]):
                self.assertEqual(cardgen.map_model("nmos", rec), "n12")
                self.assertEqual(cardgen.map_model("pch", rec), "p12")
                self.assertEqual(cardgen.map_model("nfet", rec), "n12")
                self.assertEqual(cardgen.map_model("sky130_fd_pr__pfet_01v8", rec), "p12")
                self.assertEqual(cardgen.map_model("n12", rec), "n12")        # already SAED90
                self.assertEqual(cardgen.map_model("p12_lvt", rec), "p12_lvt")
                self.assertEqual(cardgen.map_model("n25", rec), "n25")
                self.assertEqual(cardgen.map_model("totally_unknown", rec), "totally_unknown")   # no polarity: unchanged

    def test_classify_user_technology_by_record_regex_no_name_guessing(self):
        self.assertEqual(cardgen.classify_model("nmos_3p3", GF), ("gf180", "n"))
        self.assertEqual(cardgen.classify_model("pfet_03v3", GF), ("gf180", "p"))
        self.assertEqual(cardgen.classify_model("nmos_6p0", GF), ("gf180", "n"))      # hvt role starts with nmos
        # names that the SAED90 heuristic would call n/p are unknown for another technology
        for n in ("nmos", "nch", "n12", "sky130_fd_pr__nfet_01v8", "nfet"):
            with self.subTest(model=n):
                self.assertEqual(cardgen.classify_model(n, GF), (None, None))

    def test_classify_saed_heuristics_unchanged(self):
        self.assertEqual(cardgen.classify_model("n12"), ("saed90", "n"))
        self.assertEqual(cardgen.classify_model("P12_LVT"), ("saed90", "p"))
        self.assertEqual(cardgen.classify_model("nfet"), ("gtu130", "n"))
        self.assertEqual(cardgen.classify_model("sky130_fd_pr__pfet_01v8"), ("sky130", "p"))
        self.assertEqual(cardgen.classify_model("nmos_1p2"), ("generic", "n"))
        self.assertEqual(cardgen.classify_model("PCH_lvt"), ("generic", "p"))
        self.assertEqual(cardgen.classify_model("resistor"), (None, None))
        self.assertEqual(cardgen.classify_model("sky130_fd_pr__res"), (None, None))

    def test_classify_saed_record_equals_no_record(self):
        for n in ("n12", "nmos", "foo", "sky130_fd_pr__nfet_01v8", "p25_hvt"):
            self.assertEqual(cardgen.classify_model(n, SAED), cardgen.classify_model(n))

    def test_classify_empty_name(self):
        self.assertEqual(cardgen.classify_model("", GF), (None, None))
        self.assertEqual(cardgen.classify_model(None, GF), (None, None))
        self.assertEqual(cardgen.classify_model("", None), (None, None))


NET_GF = """* gf180 test
.subckt ota vdd vss vinp vinn vout vb
XM1 n1 vinp nt vss nmos_3p3 w=2u l=1u
XM2 vout vinn nt vss nmos_3p3 w=2u l=1u
XM3 n1 n1 vdd vdd pmos_3p3 w=3u l=1u
XM4 vout n1 vdd vdd pmos_3p3 w=3u l=1u
XM5 nt vb vss vss nmos_3p3 w=2u l=2u
XMD0 dd dd dd dd nmos_3p3 w=1u l=1u
XMD1 vss vss vss vss nmos_3p3 w=1u l=1u
XOTHER a b c d unknown_model
.ends
"""
NET_SAED = """* saed
.subckt amp vdd vss vinp vinn vout vb
M1 n1 vinp nt vss nmos w=2u l=1u
M2 vout vinn nt vss nmos w=2u l=1u
M3 n1 n1 vdd vdd pmos w=3u l=1u
M4 vout n1 vdd vdd pmos w=3u l=1u
M5 nt vb vss vss n12 w=2u l=2u
.ends
"""


class Netlists(TestCase):
    def _parse(self, text):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "n.sp"
            p.write_text(text)
            return cardgen.parse_netlist(str(p))

    def test_flatten_counts_x_wrappers_with_record(self):
        nl = self._parse(NET_GF)
        mos, pas, srcs, insts = cardgen.flatten(nl, "ota", rec=GF)
        names = sorted(m.name for m in mos)
        self.assertEqual(len(mos), 7)
        self.assertTrue(all(m.wrapper for m in mos))
        self.assertNotIn("xother", names)                 # not a record device, not a defined sub-circuit: ignored and listed
        self.assertTrue(any("xother" in i for i in insts))
        self.assertEqual({m.typ for m in mos}, {"n", "p"})

    def test_flatten_without_record_does_not_see_wrappers(self):
        mos, _, _, _ = cardgen.flatten(self._parse(NET_GF), "ota")
        self.assertEqual(len(mos), 0)
        mos, _, _, _ = cardgen.flatten(self._parse(NET_GF), "ota", rec=SAED)
        self.assertEqual(len(mos), 0)                     # a saed90 record does not match nmos_3p3

    def test_flatten_wrapper_needs_exactly_four_nodes(self):
        nl = self._parse(".subckt t a b c\nXM1 a b c nmos_3p3 w=1u\n.ends\n")
        self.assertEqual(len(cardgen.flatten(nl, "t", rec=GF)[0]), 0)

    def test_split_shorted_lists_dummies(self):
        mos, _, _, _ = cardgen.flatten(self._parse(NET_GF), "ota", rec=GF)
        act, short = cardgen.split_shorted(mos)
        self.assertEqual(sorted(m.name for m in short), ["xmd0", "xmd1"])
        self.assertEqual(len(act), 5)

    def test_split_shorted_needs_all_four_terminals(self):
        class M_:
            def __init__(s, d, g, so, b):
                s.d, s.g, s.s, s.b = d, g, so, b
        a, b_, c = M_("x", "x", "x", "x"), M_("x", "x", "x", "y"), M_("a", "b", "c", "d")
        act, short = cardgen.split_shorted([a, b_, c])
        self.assertEqual(short, [a])
        self.assertEqual(act, [b_, c])
        self.assertEqual(cardgen.split_shorted([]), ([], []))

    def test_detect_tech_with_record_and_without(self):
        nl = self._parse(NET_GF)
        self.assertEqual(cardgen.detect_tech(nl, GF), "gf180")
        self.assertEqual(cardgen.detect_tech(nl, IHP), "none")          # no IHP transistor in a GF180 netlist: not 'gf180' by name
        nm = self._parse(NET_SAED)
        self.assertEqual(cardgen.detect_tech(nm, None), "generic")      # nmos/pmos majority: adapt path
        self.assertEqual(cardgen.detect_tech(nm, SAED), "generic")
        self.assertEqual(cardgen.detect_tech(nm, GF), "unknown")        # M elements whose models do not match the record
        self.assertEqual(cardgen.detect_tech(self._parse(".subckt t a b\nR1 a b 1k\n.ends\n"), GF), "none")

    def test_emit_dut_identity_for_own_technology(self):
        nm = self._parse(NET_SAED)
        own = cardgen.emit_dut(nm, "generic", rec=GF)
        self.assertIn("m1 n1 vinp nt vss nmos ", own)                   # the model name is kept (no n12 conversion)
        self.assertNotIn("n12", own.replace("n12 w=2u", "KEEP"))        # (M5 is already n12 in the source)
        adapt = cardgen.emit_dut(nm, "generic", rec=SAED)
        self.assertIn("m1 n1 vinp nt vss n12 ", adapt)
        self.assertIn("m3 n1 n1 vdd vdd p12 ", adapt)
        self.assertEqual(cardgen.emit_dut(nm, "generic"), adapt)        # no record == SAED90 path
        self.assertIn("technology gf180, model names kept", own.splitlines()[0])

    def test_emit_dut_wrapper_lines_untouched_for_own_technology(self):
        out = cardgen.emit_dut(self._parse(NET_GF), "gf180", rec=GF)
        self.assertIn("xm1 n1 vinp nt vss nmos_3p3", out)


class NoMosfetCardgen(TestCase):
    def test_no_mosfet_function(self):
        deck = "R1 a b 1k\nM1 d g s b nch w=1u l=1u\n"
        self.assertIn("no MOSFET", cardgen.no_mosfet(stats(0), deck))
        self.assertEqual(cardgen.no_mosfet(stats(2), deck), "")
        self.assertEqual(cardgen.no_mosfet("", deck), "")
        self.assertEqual(cardgen.no_mosfet(stats(0), "R1 a b 1k\nC1 b 0 1p\n"), "")

    def test_reads_the_included_dut_file(self):
        with tempfile.TemporaryDirectory() as td:
            inc = Path(td) / "dut.inc"
            inc.write_text(".subckt d a b c e\nXM1 a b c e sg13_lv_nmos w=1u\n.ends\n")
            deck = f"* cardgen\n.inc '{inc}'\nVdd vdd 0 1\n"
            self.assertIn("no MOSFET", cardgen.no_mosfet(stats(0), deck))
            deck2 = "* cardgen\n.inc '/nonexistent/x.inc'\n"
            self.assertEqual(cardgen.no_mosfet(stats(0), deck2), "")      # missing include: cannot prove transistors, no error
            inc.write_text(".subckt d a b\nR1 a b 1k\n.ends\n")
            self.assertEqual(cardgen.no_mosfet(stats(0), deck), "")       # passive-only DUT

    def _run(self, lis_text):
        """cardgen.run_hspice with `bash -c hspice` replaced by a fake that writes the .lis."""
        with tempfile.TemporaryDirectory() as td:
            def fake(cmd, **kw):
                (Path(td) / "t.lis").write_text(lis_text)
                (Path(td) / "t.out").write_text("")
                return mock.Mock(returncode=0)
            with mock.patch.object(cardgen.subprocess, "run", fake):
                return cardgen.run_hspice(td, "t", "* d\nM1 d g s b nch w=1u l=1u\n.end\n")

    def test_run_hspice_raises_on_zero_mosfets(self):
        with self.assertRaises(cardgen.SimError) as c:
            self._run(stats(0))
        self.assertIn("no MOSFET", str(c.exception))

    def test_run_hspice_passes_with_mosfets(self):
        self.assertIn("mosfets", self._run(stats(1)))

    def test_run_hspice_no_listing(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(cardgen.subprocess, "run", lambda *a, **k: mock.Mock(returncode=0)):
                with self.assertRaises(cardgen.SimError):
                    cardgen.run_hspice(td, "t", "* d\n.end\n")

    def test_run_hspice_licence_message(self):
        with tempfile.TemporaryDirectory() as td:
            def fake(cmd, **kw):
                (Path(td) / "t.out").write_text("Error: license checkout fail")
                return mock.Mock(returncode=1)
            with mock.patch.object(cardgen.subprocess, "run", fake):
                with self.assertRaises(cardgen.SimError) as c:
                    cardgen.run_hspice(td, "t", "* d\n.end\n")
            self.assertIn("license", str(c.exception).lower())


if __name__ == "__main__":
    unittest.main()
