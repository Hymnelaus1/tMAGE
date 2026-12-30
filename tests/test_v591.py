"""v5.9.1: IHP passives from the technology record (A), bias pin behind an enable switch with a constant inverter gate (B), missing model named first (D). No HSPICE."""
from pathlib import Path

from common import ROOT, TestCase

import cardgen as G
import tech as T

R = T.require("ihp")
NET = (".subckt a p n o vdd vss\nXR1 p n vss rppd w=1e-6 l=11.5e-6 m=1 b=0\nXR2 p n vss rhigh w=0.5e-6 l=35e-6\nXC1 n o cap_cmim w=21.4e-6 l=21.4e-6\n"
       "XC2 n o cap_cmomf w=80e-6 l=23.4e-6 mmin=1 mmax=4\n.ends\n")


class IhpPassives(TestCase):
    def test_rules(self):
        self.assertEqual([(T.passive_rule(R, m) or {}).get("kind") for m in ("rsil", "rhigh", "rppd", "cap_cmim", "cap_cmomf", "cap_cmomi", "sg13_lv_nmos")],
                         ["R", "R", "R", "C", "C", None, None])

    def test_lines_only_when_used(self):
        self.assertEqual(T.passive_lines(R, "TT", ".subckt a d g s b\nxm1 d g s b sg13_lv_nmos w=1u l=0.13u\n.ends\n"), [])
        if not Path(R["pdk"], "resistors_hspice.lib").is_file():
            self.skipTest("local IHP model copy not present (validation/r6_pdk/ihp/make_ihp_passives.py)")
        for c, res, cap in (("TT", "res_typ", "cap_typ"), ("SS", "res_wcs", "cap_wcs"), ("FF", "res_bcs", "cap_bcs")):
            self.assertEqual(T.passive_lines(R, c, NET), [".lib '%s/resistors_hspice.lib' %s" % (R["pdk"], res), ".lib '%s/capacitors_hspice.lib' %s" % (R["pdk"], cap)])

    def test_uncovered_capacitor_is_named(self):
        with self.assertRaises(T.TechError) as e:
            T.passive_lines(R, "TT", ".subckt a p n\nXC1 p n cap_cmomi w=25e-6 l=25e-6\n.ends\n")
        self.assertIn("cap_cmomi", str(e.exception))


def _pins(text, pin="ib"):
    import tempfile
    f = Path(tempfile.mkdtemp()) / "c.sp"
    f.write_text(text)
    nl = G.parse_netlist(str(f))
    mos, pas = G.flatten(nl, G.pick_top(nl, None), warnings=[])[:2]
    return sorted(m.name for m in G.current_pin_diodes(mos, pas, pin))


# bias pin -> pass NMOS (gate = output of two inverters from `en`) -> gate node of the diode
SW = (".subckt a ib en vdd vss out\nm0 out g vss vss n12 w=1u l=1u\nm1 ib g vss vss n12 w=1u l=1u\nms ib e g vss n12 w=1u l=1u\n"
      "mn1 eb %s vss vss n12 w=1u l=1u\nmp1 eb %s vdd vdd p12 w=1u l=1u\nmn2 e eb vss vss n12 w=1u l=1u\nmp2 e eb vdd vdd p12 w=1u l=1u\n.ends\n")


class BiasSwitch(TestCase):
    def test_switch_held_on(self):
        self.assertEqual(_pins(SW % ("vdd", "vdd")), ["m1"])

    def test_switch_held_off(self):
        self.assertEqual(_pins(SW % ("vss", "vss")), [])

    def test_enable_from_a_port_is_not_a_constant(self):
        self.assertEqual(_pins(SW % ("en", "en")), [])

    def test_loaded_inverter_output_is_not_a_level(self):
        self.assertEqual(_pins((SW % ("vdd", "vdd")).replace(".ends", "r1 e vss 1k\n.ends")), [])

    def test_direct_diode_unchanged(self):
        self.assertEqual(_pins((SW % ("vdd", "vdd")).replace(".ends", "m9 ib ib vss vss n12 w=1u l=1u\n.ends")), ["m9"])


class MissingModel(TestCase):
    def test_note(self):
        import tempfile
        import autocard as A
        d = Path(tempfile.mkdtemp())
        (d / "a.lis").write_text('  **error** (x.inc:3) Definition of model/subckt "pfet" is not found for the element "m1".\n')
        self.assertIn("'pfet'", A.missing_models_note(d))
        self.assertTrue(A.missing_models_note(d).startswith("Problem:"))
        (d / "a.lis").write_text("ok\n")
        self.assertEqual(A.missing_models_note(d), "")
