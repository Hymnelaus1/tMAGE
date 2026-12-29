"""v5.8 WP8 (GF180 05v0 record, netlist `.lib` corner cards) and WP10 (loop_* in every report). No HSPICE."""
import contextlib
import io
import json
import tempfile
from pathlib import Path
from unittest import TestCase

from common import ROOT  # noqa: F401  (sets sys.path)
import extras as EX
import report as RP
import tech as T

NL = "xm1 d g s b nfet_05v0 w=1u l=1u\nxm2 d g s b pfet_05v0 w=1u l=1u\nxc1 a b cap_mim_2f0fF c_width=1e-6 c_length=1e-6\nxr1 a b 0 ppolyf_u_1k r_width=1e-6 r_length=3e-6\n"
LIB = ".lib tt\n.model nch nmos level=1 vto=0.4\n.model pch pmos level=1 vto=-0.4\n.endl tt\n.lib ff\n.model nch nmos level=1 vto=0.3\n.model pch pmos level=1 vto=-0.3\n.endl ff\n"
DUT = "m1 d g s b nch w=1u l=1u\n"


class Gf180_05v0(TestCase):
    def test_roles_vdd_and_cards(self):
        r = T.require("gf180_05v0")
        self.assertEqual([T.role_of_model(r, m) for m in ("nfet_05v0", "pfet_05v0", "nfet_06v0")], ["nmos", "pmos", "nmos_hvt"])
        self.assertEqual(T.default_vdd(r, NL, None)[0], 5.0)
        if not Path(r["pdk"]).is_dir():
            self.skipTest("local GF180 05v0 model copy not present")
        h = T.deck_header(r, "TT", NL)
        for s in ("design.spice'", "sm141064.spice' typical", "' cap_mim", "' mimcap_typical", "' res_typical"):
            self.assertIn(s, h)
        self.assertNotIn(".ngspice", h)

    def test_gf180_3v3_unchanged(self):
        r = T.require("gf180")
        self.assertIsNone(T.role_of_model(r, "nfet_05v0"))
        self.assertNotIn("fd_pr_84d7b62", T.deck_header(r, "TT", "xm1 d g s b nfet_03v3 w=1u l=1u\n"))


class LibCards(TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name).resolve()
        (self.d / "my.lib").write_text(LIB)
        self.addCleanup(self.td.cleanup)
        self.rec = {"id": "card_x", "lib_lines": {"TT": [".temp 25"]}}

    def add(self, dut, corner="TT", dirs=None):
        return T.apply_user_cards(self.rec, [], dut, [self.d] if dirs is None else dirs, corner)

    def test_tt_default_and_corner(self):
        lines, msgs, files = self.add(".lib 'my.lib' ff\n" + DUT)   # the run corner wins over the line
        self.assertEqual(lines, [".lib '%s' tt" % (self.d / "my.lib")])
        self.assertIn("run corner TT", msgs[0])
        self.assertEqual(files, [str(self.d / "my.lib")])
        self.assertEqual(self.add(".lib my.lib tt\n" + DUT, "FF")[0], [".lib '%s' ff" % (self.d / "my.lib")])
        with self.assertRaises(T.TechError):
            self.add(".lib my.lib tt\n" + DUT, "SS")

    def test_library_outside_the_netlist_folders_is_left_to_the_record(self):
        self.assertEqual(self.add(".lib '%s' tt\n" % (self.d / "my.lib") + DUT, dirs=[self.d / "other"]), ([], [], []))
        self.assertEqual(self.add(".lib '/opt/synopsys/edk/x/SAED90nm.lib' TT_12\n" + DUT), ([], [], []))

    def test_make_card_tech_reads_a_corner_library(self):
        import importlib.util
        import sys
        spec = importlib.util.spec_from_file_location("mct", ROOT / "scripts/make_card_tech.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        argv = sys.argv
        (self.d / "engine").symlink_to(ROOT / "engine")
        m.TECH = self.d / "config" / "tech"
        m.TECH.mkdir(parents=True)
        sys.argv = ["x", "card_t", str(self.d / "my.lib"), "--vdd", "1.2"]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                m.main()
        finally:
            sys.argv = argv
        rec = json.loads((m.TECH / "card_t.json").read_text())
        self.assertEqual(rec["lib_lines"], {"TT": [".lib '{pdk}/my.lib' tt"], "FF": [".lib '{pdk}/my.lib' ff"]})
        self.assertEqual(rec["card_params"]["nch"]["vth0"], None)


class WrongRecord(TestCase):
    NL = ".subckt a d g s b\nxm1 d g s b nfet_05v0 w=1u l=1u\nxm2 d g s b pfet_05v0 w=1u l=1u\nxc1 d g cap_x c_width=1u\n.ends\nx1 d g s b a\n"

    def test_fires_and_names_the_record(self):
        with self.assertRaises(T.TechError) as c:
            T.check_record_devices(T.require("gf180"), self.NL)
        for s in ("Problem:", "Cause:", "(a) use technology gf180_05v0,", "nfet_05v0, pfet_05v0"):
            self.assertIn(s, str(c.exception))

    def test_silent_with_own_model_cards(self):
        T.check_record_devices(T.require("gf180"), ".model nfet_05v0 nmos level=1\n" + self.NL)

    def test_silent_when_the_record_knows_the_models(self):
        T.check_record_devices(T.require("gf180_05v0"), self.NL)

    def test_silent_when_no_record_matches(self):
        T.check_record_devices(T.require("gf180"), "m1 d g s b mystery_n w=1u l=1u\n")


class LoopRows(TestCase):
    CODES = ["loop_t0_db", "loop_ugf", "loop_pm"]

    def test_missing_values_say_why(self):
        for ex, stopped, why in ((None, {"kind": "x"}, "stopped"), (None, None, "switched off"), ({"stb_loop": {"status": "not_measured", "reason": "R1"}}, None, "R1")):
            rows = RP.loop_missing(ex, RP.extra_rows(ex), stopped)
            self.assertEqual([r["code"] for r in rows], self.CODES)
            self.assertTrue(all(r["status"] == "not measured" and why in r["method"] for r in rows))

    def test_loop_only_run_adds_no_noise_or_swing_rows(self):
        ex = {"stb_loop": {"status": "measured", "measures": {"loop_t0_db": 60.0, "loop_ugf": 1e6, "loop_pm": 70.0}}}
        rows = RP.extra_rows(ex)
        self.assertEqual([r["code"] for r in rows], self.CODES)
        self.assertEqual(RP.loop_missing(ex, rows, None), [])
        self.assertEqual([r["test"] for r in RP.extra_summary(ex, False)], ["stb_loop"])

    def test_run_loop_without_a_card(self):
        class PL:
            card = None
            class lg:
                info = staticmethod(lambda *a, **k: None)
        self.assertEqual(EX.run_loop(PL(), 0, None, {})["stb_loop"]["status"], "not_measured")
