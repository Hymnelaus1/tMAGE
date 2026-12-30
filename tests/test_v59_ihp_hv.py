"""v5.9 P3 (M-137): IHP SG13G2 high-voltage MOS in the technology record; per-device limits; LV decks unchanged. No HSPICE."""
from pathlib import Path

from common import ROOT, TestCase

import tech as T
import techbrief as TB

R = T.require("ihp")
LV = ".subckt a d g s b\nxm1 d g s b sg13_lv_nmos w=1u l=0.13u ng=1\nxm2 d g s b sg13_lv_pmos w=1u l=0.13u ng=1\n.ends\n"
HV = ".subckt a d g s b\nxm1 d g s b sg13_hv_nmos w=28u l=1u ng=4\nxm2 d g s b sg13_hv_pmos w=14u l=1u ng=2\n.ends\n"
MIX = ".subckt a d g s b\nxm1 d g s b sg13_lv_nmos w=1u l=0.13u\nxm2 d g s b sg13_hv_nmos w=10u l=1u\n.ends\n"


class Lookup(TestCase):
    def test_roles(self):
        self.assertEqual([T.role_of_model(R, m) for m in ("sg13_lv_nmos", "sg13_lv_pmos", "sg13_hv_nmos", "sg13_hv_pmos")], ["nmos", "pmos", "nmos_hv", "pmos_hv"])

    def test_no_other_device(self):
        for m in ("sg13_hv_svaricap", "sg13_hv_nmosx", "sg13_moscap_p", "rhigh", "dantenna"):
            self.assertIsNone(T.role_of_model(R, m), m)

    def test_libs_only_when_used(self):
        for c in ("TT", "SS", "FF", "SF", "FS"):
            self.assertNotIn("cornerMOShv", T.deck_header(R, c, LV))
            self.assertIn("cornerMOShv.lib' mos_%s" % c.lower(), T.deck_header(R, c, HV))

    def test_lv_header_unchanged(self):
        self.assertEqual(T.deck_header(R, "TT", LV), ".lib '%s/cornerMOSlv.lib' mos_tt\n.temp 27\n" % R["pdk"])

    def test_converted_files(self):
        if not Path(R["pdk"]).is_dir():
            self.skipTest("local IHP model copy not present")
        self.assertIn("Msg13_hv_nmos", (Path(R["pdk"]) / "sg13g2_moshv_mod.lib").read_text())


class Limits(TestCase):
    def test_vdd_per_family(self):
        self.assertEqual(T.default_vdd(R, LV)[0], 1.5)
        self.assertEqual(T.default_vdd(R, HV)[0], 3.3)
        with self.assertRaises(T.TechError):
            T.default_vdd(R, MIX)

    def test_hv_at_3v3_clean(self):
        self.assertEqual(T.default_vdd(R, HV, 3.3), (3.3, "user"))
        self.assertEqual(T.default_vdd(R, LV, 1.5), (1.5, "user"))
        self.assertEqual(T.default_vdd(R, LV, 1.65), (1.65, "user"))

    def test_mixed_flags_only_lv(self):
        w = T.limit_warnings(R, MIX, 3.3)
        self.assertEqual(len(w), 1)
        self.assertTrue(w[0].startswith("sg13_lv_nmos: supply 3.3 V"))
        self.assertIn("LIMIT WARNING", T.default_vdd(R, MIX, 3.3)[1])
        self.assertEqual(T.limit_warnings(R, MIX, 1.5), [])

    def test_hv_supply_and_temperature(self):
        self.assertEqual(len(T.limit_warnings(R, HV, 3.6)), 2)
        self.assertEqual(len(T.limit_warnings(R, HV, 3.3, temp=150)), 2)
        self.assertIn("LIMIT WARNING", T.deck_header(R, "TT", HV, temp=150))

    def test_geometry(self):
        def w(model, **kv):
            return T.limit_warnings(R, "xm1 d g s b %s %s\n" % (model, " ".join("%s=%s" % x for x in kv.items())), 3.3)
        self.assertIn("outside 0.45..10 um", w("sg13_hv_nmos", w="1u", l="0.4u")[0])
        self.assertIn("LG >= 0.6 um", w("sg13_hv_nmos", w="1u", l="0.5u")[0])
        self.assertEqual(w("sg13_hv_pmos", w="1u", l="500n"), [])
        self.assertIn("W per finger", w("sg13_hv_nmos", w="30u", l="1u", ng="2")[0])
        self.assertIn("not checked", w("sg13_hv_nmos", w="'wx'", l="1u")[0])

    def test_other_technologies_untouched(self):
        for i in T.ids():
            if i != "ihp":
                self.assertEqual(T.limit_warnings(T.require(i), LV + HV, 9.0), [], i)

    def test_techbrief_c4(self):
        def c4(dut, v):
            f = TB.netlist_facts("Vdd vdd 0 %g\n" % v + dut)
            return next(c for c in TB._checks(R, {}, f, dut) if c["id"] == "c4")
        self.assertEqual(c4(HV, 3.3)["status"], "ok")
        self.assertEqual(c4(LV, 1.5)["status"], "ok")
        self.assertIn("sg13_lv_nmos", c4(MIX, 3.3)["detail"])
