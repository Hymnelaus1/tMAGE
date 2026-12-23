"""M-12 temperature, M-13 vss = ground, M-14 PDK passive models (layer 1, no HSPICE). Hand-made netlists and fake PDK folders."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import ROOT, TestCase

for _p in (ROOT / "app",):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import autocard
import cardgen
import methods as M
import tech as techmod

NET5 = (".subckt ota5 vdd vss vinp vinn vout ibias\nm2 net34 ibias vss vss n12 w=4u l=0.6u nf=1 m=1\n"
        "m9 ibias ibias vss vss n12 w=4u l=0.6u nf=1 m=1\n"
        "m6 vout vinn net34 vss n12 w=2u l=0.6u nf=1 m=1\nm0 net37 vinp net34 vss n12 w=2u l=0.6u nf=1 m=1\n"
        "m4 vout net37 vdd vdd p12 w=4u l=0.6u nf=1 m=1\nm5 net37 net37 vdd vdd p12 w=4u l=0.6u nf=1 m=1\n.ends\n")
NET5_NOVSS = (".subckt ota5 vdd vinp vinn vout ibias\n" + "\n".join(NET5.splitlines()[1:]).replace(" vss vss ", " 0 0 ") + "\n")
PINS = {"vinp": "vinp", "vinn": "vinn", "vout": "vout", "vdd": "vdd", "ibias": "ibias"}


def gen(net, **kw):
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "t.sp"
        f.write_text(net)
        return cardgen.generate_card(str(f), subckt="ota5", simulate=False, work=td, out_dir=td, tech_rec=techmod.require("saed90"), **kw)


class Temperature(TestCase):
    ROLES = {"vdd": "supply_pos", "vss": "supply_neg", "vinp": "input_pos", "vinn": "input_neg", "vout": "output", "ibias": "bias_current"}

    def test_user_temp_reaches_card_and_deck_header(self):
        card = gen(NET5, user_roles=self.ROLES, temp=27)
        self.assertEqual(card["bias"]["temp"], 27.0)
        self.assertEqual(card["temp_source"], "user")
        self.assertIn(".temp 27\n", techmod.deck_header(techmod.require("saed90"), "TT", "", None, temp=27.0))

    def test_no_temp_keeps_temp_nom(self):
        card = gen(NET5, user_roles=self.ROLES)
        self.assertEqual(card["bias"]["temp"], 25)
        self.assertNotIn("temp_source", card)
        self.assertIn(".temp 25\n", techmod.deck_header(techmod.require("saed90"), "TT", "", None))

    def test_out_of_range_rejected(self):
        for bad in (-56, 151, 1000):
            with self.assertRaises(ValueError) as c:
                gen(NET5, user_roles=self.ROLES, temp=bad)
            for k in ("Problem:", "Cause:", "Options:", "-55..150"):
                self.assertIn(k, str(c.exception))
        for ok in (-55, 150):
            self.assertEqual(gen(NET5, user_roles=self.ROLES, temp=ok)["bias"]["temp"], float(ok))

    def test_range_equals_docconds_range(self):
        import docconds
        self.assertEqual(techmod.TEMP_RANGE, docconds.RANGES["temperature"])

    def test_autocard_input_sources(self):
        self.assertEqual(autocard.user_temp({"temp_c": 27}), 27.0)
        self.assertEqual(autocard.user_temp({}, 85), 85.0)
        self.assertIsNone(autocard.user_temp({}, ""))
        with self.assertRaises(autocard.CardError):
            autocard.user_temp({"temp_c": 200})
        with self.assertRaises(autocard.CardError):
            autocard.user_temp({}, "hot")

    def test_docconds_confirmed_temperature_becomes_job_field(self):
        import docconds
        job = docconds.apply_confirmed({"technology": {}, "analyses": []}, {"conditions": [{"field": "temperature", "si": 27.0, "value": 27.0, "unit": "C"}], "conflicts": []}, ["temperature"])
        self.assertEqual(job.get("temp_c"), 27.0)


class VssGround(TestCase):
    PORTS = ["vdd", "vinp", "vinn", "vout", "ibias"]

    def test_pin_map_without_vss_accepted(self):
        r = autocard.user_roles({"pins": dict(PINS)}, self.PORTS)
        self.assertNotIn("supply_neg", r.values())
        self.assertEqual(len(r), 5)

    def test_zero_and_gnd_accepted(self):
        for v in ("0", 0, "gnd", "GND", "gnd!"):
            r = autocard.user_roles({"pins": dict(PINS, vss=v)}, self.PORTS)
            self.assertNotIn("supply_neg", r.values())

    def test_real_vss_pin_unchanged(self):
        r = autocard.user_roles({"pins": dict(PINS, vss="vss")}, self.PORTS + ["vss"])
        self.assertEqual(r["vss"], "supply_neg")

    def test_other_required_pin_still_required(self):
        pins = dict(PINS)
        del pins["vout"]
        with self.assertRaises(autocard.CardError) as c:
            autocard.user_roles({"pins": pins}, self.PORTS)
        self.assertIn("no pin entered for vout", str(c.exception))

    def _card(self, net, pins, ports):
        roles = autocard.user_roles({"pins": pins}, ports)
        card = gen(net, user_roles=roles)
        card["vss_ground"] = autocard.vss_is_ground(card)
        card["bias"].update(vcm=0.6, ibias=10e-6)   # simulate=False leaves the measured values empty; hand-set here
        card["icmr"] = [0.3, 0.9]
        return card

    def test_no_vss_card_and_no_vss_source(self):
        card = self._card(NET5_NOVSS, PINS, self.PORTS)
        self.assertTrue(card["vss_ground"])
        self.assertEqual(card["bias"]["vss"], 0.0)
        self.assertNotIn("supply_neg", card["roles"].values())
        ok, why = M.applicable(card)
        self.assertTrue(ok, why)
        for build in (M.build_ac_rejection, M.build_probe):
            deck = build(card, "ota5", dict(M.suggestions(card), servo=False))[0]
            self.assertNotRegex(deck, r"(?im)^vss\b")
            self.assertNotRegex(deck, r"(?i)\bvss\b")

    def test_gnd_named_port_is_ground_too(self):
        net = NET5.replace("vss", "gnd")
        card = self._card(net, dict(PINS, vss="gnd"), ["vdd", "gnd", "vinp", "vinn", "vout", "ibias"])
        self.assertTrue(card["vss_ground"])
        deck = M.build_ac_rejection(card, "ota5", dict(M.suggestions(card), servo=False))[0]
        self.assertNotRegex(deck, r"(?im)^vss\b")

    def test_real_vss_keeps_its_source(self):
        card = self._card(NET5, dict(PINS, vss="vss"), self.PORTS + ["vss"])
        self.assertFalse(card["vss_ground"])
        deck = M.build_ac_rejection(card, "ota5", dict(M.suggestions(card), servo=False))[0]
        self.assertRegex(deck, r"(?im)^vss vss 0 0")

    def test_slew_levels_and_vcm_use_ground(self):
        card = self._card(NET5_NOVSS, PINS, self.PORTS)
        s = M.suggestions(card)
        self.assertGreaterEqual(s["vl"], 0.0)
        self.assertGreater(s["vh"], s["vl"])
        self.assertTrue(0.0 <= s["vcm"] <= card["bias"]["vdd"])

    def test_report_lines(self):
        import pipeline
        pl = mock.Mock()
        pl.card = {"bias": {"temp": 27.0, "vss": 0.0}, "temp_source": "user", "vss_ground": True, "roles": {}}
        txt = pipeline.Pipeline.condition_lines(pl)
        self.assertIn("Temperature: 27 C (entered by the user)", txt)
        self.assertIn("vss = 0 (ground)", txt)
        self.assertIn("PSRR- (negative supply): not applicable", txt)
        pl.card = {"bias": {"temp": 25, "vss": 0.0}, "roles": {"vss": "supply_neg"}}
        txt = pipeline.Pipeline.condition_lines(pl)
        self.assertIn("technology nominal temperature (temp_nom)", txt)
        self.assertNotIn("vss = 0 (ground)", txt)


class PdkPassives(TestCase):
    def pdk(self, td, files):
        for rel, body in files.items():
            f = Path(td) / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body)
        return str(td)

    def test_gf180_mim_cap_section_loaded(self):
        rec = techmod.require("gf180")
        with tempfile.TemporaryDirectory() as td:
            pdk = self.pdk(td, {"sm141064.ngspice": ".subckt mim_2p0fF 1 2 c_length=l c_width=w\n.ends\n.LIB mimcap_typical\n.ENDL\n"})
            net = ".subckt amp a b\nxcc a b mim_2p0fF c_width=16.8u c_length=16.8u m=1\n.ends\n"
            lines = techmod.extra_lines(rec, "TT", net, pdk)
            self.assertEqual(lines, [".lib '%s/sm141064.ngspice' mimcap_typical" % td])
            self.assertEqual(techmod.extra_lines(rec, "SS", net, pdk), [".lib '%s/sm141064.ngspice' mimcap_ss" % td])
            self.assertIn(".lib '%s/sm141064.ngspice' mimcap_typical" % td, techmod.deck_header(rec, "TT", net, pdk))

    def test_gf180_poly_resistor_and_nothing_when_unused(self):
        rec = techmod.require("gf180")
        with tempfile.TemporaryDirectory() as td:
            pdk = self.pdk(td, {"sm141064.ngspice": ".subckt ppolyf_u_1k 1 2 3 r_length=l r_width=w\n.ends\n"})
            net = ".subckt amp a b vss\nxrz a b vss ppolyf_u_1k r_width=2u r_length=22u m=1\n.ends\n"
            self.assertEqual(techmod.extra_lines(rec, "TT", net, pdk), [".lib '%s/sm141064.ngspice' res_typical" % td])
            self.assertEqual(techmod.extra_lines(rec, "TT", ".subckt amp a b\nr1 a b 1k\nc1 a b 1p\n.ends\n", pdk), [])

    def test_sky130_resistor_include_loaded(self):
        rec = techmod.require("sky130")
        with tempfile.TemporaryDirectory() as td:
            f = "res_high_po/sky130_fd_pr__res_high_po_1p41.model.spice"
            pdk = self.pdk(td, {f: ".subckt sky130_fd_pr__res_high_po_1p41 r0 r1 b w=1 l=1\n.ends\n"})
            net = ".subckt amp a b vss\nxr1 a b vss sky130_fd_pr__res_high_po_1p41 w=1 l=10\n.ends\n"
            lines = techmod.extra_lines(rec, "TT", net, pdk)
            self.assertEqual(lines[0], ".include '%s/passives/passive_params_tt.spice'" % td)    # M-16: PDK parameters first, then the model files
            self.assertIn(".include '%s/%s'" % (td, f), lines)

    REAL = "~/pdks/sky130/hspice_copy"

    def test_sky130_real_copy_has_every_passive_rule_target(self):
        """M-16: the local PDK copy defines every model the config rules name (skipped when the copy is not on this machine)."""
        import os
        if not os.path.isdir(self.REAL):
            self.skipTest("local SKY130 HSPICE copy not present")
        rec = techmod.require("sky130")
        names = ["sky130_fd_pr__res_%s_po_%s" % (k, s) for k in ("high", "xhigh") for s in ("0p35", "0p69", "1p41", "2p85", "5p73")] + \
                ["sky130_fd_pr__cap_mim_m3_1", "sky130_fd_pr__cap_mim_m3_2"]
        for n in names:
            lines = techmod.extra_lines(rec, "TT", ".subckt amp a b vss\nx1 a b vss %s w=2 l=2\n.ends\n" % n, self.REAL)
            self.assertTrue(lines and all(os.path.exists(l.split("'")[1]) for l in lines), n)

    def test_sky130_generic_poly_resistor_not_converted_gives_problem(self):
        rec = techmod.require("sky130")
        with self.assertRaises(techmod.TechError) as c:
            techmod.extra_lines(rec, "TT", ".subckt amp a b vss\nx1 a b vss sky130_fd_pr__res_high_po w=1 l=2\n.ends\n", "/nonexistent")
        self.assertIn("sky130_res_high_po_generic", str(c.exception))   # v5.7 L9: the generic resistor has a rule; a missing model file is the Problem

    def test_missing_model_gives_problem_cause_options(self):
        rec = techmod.require("sky130")
        with tempfile.TemporaryDirectory() as td:     # PDK folder without the resistor file
            net = ".subckt amp a b vss\nxr1 a b vss sky130_fd_pr__res_high_po_1p41 w=1 l=10\n.ends\n"
            with self.assertRaises(techmod.TechError) as c:
                techmod.extra_lines(rec, "TT", net, td)
            for k in ("Problem:", "Cause:", "Options:", "sky130_fd_pr__res_high_po_1p41", "ideal"):
                self.assertIn(k, str(c.exception))

    def test_name_without_rule_gives_error_not_ideal_value(self):
        rec = techmod.require("gf180")
        net = ".subckt amp a b\nxcc a b cap_mim_2f0_m4m5_noshield c_width=1u c_length=1u\n.ends\n"
        with self.assertRaises(techmod.TechError) as c:
            techmod.extra_lines(rec, "TT", net, "/nonexistent")
        self.assertIn("no passive_models rule", str(c.exception))
        self.assertIn("Options:", str(c.exception))

    def test_model_defined_in_dut_and_ideal_elements_untouched(self):
        rec = techmod.require("gf180")
        net = ".subckt amp a b\n.model mim_2p0fF c cap=1p\nc1 a b mim_2p0fF\nr1 a b 11229.7\nc2 a b 5.77688e-13\n.ends\n"
        self.assertEqual(techmod.extra_lines(rec, "TT", net, "/nonexistent"), [])

    def test_saed90_unchanged_for_transistor_only_dut(self):
        rec = techmod.require("saed90")
        self.assertEqual(techmod.extra_lines(rec, "TT", NET5, None), [])
        self.assertEqual(techmod.passive_lines(techmod.require("ptm130"), "TT", "xr a b whatever\n", None), [])

    def test_generate_card_carries_passive_lines_and_stops_on_missing(self):
        rec = dict(techmod.require("gf180"))
        net = NET5.replace("n12", "nmos_3p3").replace("p12", "pmos_3p3") + ".subckt wrap a b\nxcc a b mim_2p0fF c_width=1u c_length=1u\n.ends\n"
        with tempfile.TemporaryDirectory() as td:
            roles = {"vdd": "supply_pos", "vss": "supply_neg", "vinp": "input_pos", "vinn": "input_neg", "vout": "output", "ibias": "bias_current"}
            f = Path(td) / "t.sp"
            f.write_text(net)
            with self.assertRaises(ValueError) as c:   # no PDK folder with the model: stops before any HSPICE run
                cardgen.generate_card(str(f), subckt="ota5", user_roles=roles, simulate=False, work=td, out_dir=td, tech_rec=rec, pdk=td + "/none", vdd=3.3)
            self.assertIn("Problem:", str(c.exception))


if __name__ == "__main__":
    unittest.main()
