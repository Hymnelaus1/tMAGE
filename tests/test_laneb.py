"""Lane B tests (layer 1): technology list from config/tech, schematic-only stop, flat-netlist wrapper, job stop texts, bias slots in the schema,
DUT / corner / vcm_v pass-through. Hand-made netlists only; no HSPICE, no LLM."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from common import ROOT, TestCase

for _p in (ROOT / "app",):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flatwrap
import handoff
import server

FLAT = """* flat ota
.lib 'x.lib' TT
.param wn=1u
M1 outp inp tail 0 n12 w=wn l=0.1u
M2 outn inn tail 0 n12 w=wn l=0.1u
M3 outp outp vdd vdd p12 w=2u l=0.1u
M4 outn outp vdd vdd p12 w=2u l=0.1u
M5 tail vb 0 0 n12 w=2u l=0.2u
R1 outn load 1k
Cl load 0 1p
Vdd vdd 0 1.2
Vb vb 0 0.6
Vint a b 0.1
Rx a b 1k
.ac dec 10 1 1e9
.end
"""
CAT = json.loads((ROOT / "config/catalog.json").read_text())


def job(**kw):
    j = {"name": "x", "topology": "DA", "technology": {"id": "saed90", "vdd": "1.2", "corners": ["TT"]},
         "circuit": {"name": "c.sp", "parsed": {"subckts": [{"name": "amp", "ports": ["p", "q"]}], "params": []}}, "netlist_text": ""}
    j.update(kw)
    return j


class TechList(TestCase):
    def test_every_record_listed(self):
        ids = sorted(x["id"] for x in server.tech_list())
        files = sorted(f.stem for f in (ROOT / "config/tech").glob("*.json"))
        self.assertEqual(ids, files)
        self.assertTrue({"saed90", "gf180", "sky130", "ihp", "ptm130"} <= set(ids))

    def test_fields(self):
        for t in server.tech_list():
            self.assertTrue(t["label"] and t["vdd"] and t["corners"] and t["simulators"], t["id"])
        g = next(t for t in server.tech_list() if t["id"] == "gf180")
        self.assertEqual(g["vdd"], 3.3)
        self.assertIn("nfet_03v3", g["model_note"])

    def test_no_default_in_ui(self):
        html = (ROOT / "app/static/index.html").read_text()
        self.assertNotIn("tech:'saed90'", html)
        self.assertNotIn("|| C.technologies[0]", html)


class Schematic(TestCase):
    def test_sch_by_name(self):
        self.assertEqual(flatwrap.check_spice("v {xschem version=3.4.5 file_version=1.2}\nG {}\n", "a.sch"), flatwrap.SCHEM_MSG)

    def test_sch_by_content(self):
        self.assertIn("a netlist is required", flatwrap.check_spice("v {xschem version=3.4.5}\nC {devices/ipin.sym} 0 0 0 0 {name=p1}\n", "x.txt"))

    def test_not_spice_text(self):
        self.assertIsNotNone(flatwrap.check_spice("hello world, nothing\n", "x.txt"))

    def test_spice_ok(self):
        self.assertIsNone(flatwrap.check_spice(FLAT, "f.sp"))
        self.assertIsNone(flatwrap.check_spice("* c\n.subckt a b c\nM1 a b c c n12\n.ends\n", "f.sp"))

    def test_message_text(self):
        self.assertEqual(flatwrap.SCHEM_MSG, "a netlist is required; export a SPICE netlist from the schematic (xschem: Netlist)")


class Flat(TestCase):
    def test_detect(self):
        self.assertTrue(flatwrap.is_flat(FLAT))
        self.assertFalse(flatwrap.is_flat("* c\n.subckt a b\nR1 a b 1\n.ends\n"))
        p = server.parse_netlist(FLAT)
        self.assertTrue(p["flat"] and "inp" in p["nets"] and "0" not in p["nets"])

    def test_nets(self):
        self.assertEqual(set(flatwrap.top_nets(FLAT)), {"outp", "inp", "tail", "outn", "inn", "vdd", "vb", "load", "a", "b"})

    def test_wrap(self):
        w = flatwrap.wrap_flat(FLAT, "dut", ["inp", "inn", "outn", "vdd", "vb"])
        self.assertTrue(w["ok"], w)
        t = w["text"].splitlines()
        self.assertIn(".subckt dut inp inn outn vdd vb", t)
        self.assertIn(".ends dut", t)
        self.assertLess(t.index(".lib 'x.lib' TT"), t.index(".subckt dut inp inn outn vdd vb"))   # .lib/.param stay outside
        self.assertTrue(any(x.startswith("M1 ") for x in t[t.index(".subckt dut inp inn outn vdd vb"):]))
        self.assertFalse(any(x.startswith(".ac") or x.startswith(".end") and x != ".ends dut" for x in t))
        self.assertFalse(any(x.startswith(("Vdd", "Vb ")) for x in t))     # sources on port nets dropped (testbench drives them)
        self.assertTrue(any(x.startswith("Vint") for x in t))              # internal source kept
        self.assertTrue(any(x.startswith("Vdd") for x in w["dropped"]))
        p = server.parse_netlist(w["text"])
        self.assertEqual(p["subckts"], [{"name": "dut", "ports": ["inp", "inn", "outn", "vdd", "vb"]}])

    def test_wrap_errors_turkish(self):
        for name, ports in (("", ["inp"]), ("dut", []), ("dut", ["nonet"]), ("dut", ["inp", "INP"]), ("dut", ["0"])):
            w = flatwrap.wrap_flat(FLAT, name, ports)
            self.assertFalse(w["ok"])
            self.assertIn("Problem:", w["error"])
        self.assertFalse(flatwrap.wrap_flat("* c\n.subckt a b\nR1 a b 1\n.ends\n", "d", ["a"])["ok"])

    def test_original_untouched_and_job_saved(self):
        orig = FLAT
        w = flatwrap.wrap_flat(orig, "dut", ["inp", "inn", "outn", "vdd", "vb"])
        self.assertEqual(orig, FLAT)
        self.assertNotEqual(w["text"], FLAT)
        d = Path(tempfile.mkdtemp())
        f = d / "flat.sp"
        f.write_text(FLAT)
        flatwrap.wrap_flat(f.read_text(), "dut", ["inp"])
        self.assertEqual(f.read_text(), FLAT)

    def test_handoff_flat_stops_with_wrap_hint(self):
        j = job(circuit={"name": "f.sp", "parsed": server.parse_netlist(FLAT)}, netlist_text=FLAT)
        with self.assertRaises(ValueError) as cm:
            handoff.build_context(j, CAT)
        self.assertIn("Wrap as subckt", str(cm.exception))

    def test_handoff_wrapped_ok(self):
        w = flatwrap.wrap_flat(FLAT, "dut", ["inp", "inn", "outn", "vdd", "vb"])
        j = job(circuit={"name": "f.sp", "parsed": server.parse_netlist(w["text"])}, netlist_text=w["text"], pin_map={"subckt": "dut", "pins": {}})
        c = handoff.build_context(j, CAT)["circuit"]
        self.assertEqual((c["subckt"], c["ports"]), ("dut", ["inp", "inn", "outn", "vdd", "vb"]))


class Stops(TestCase):
    def test_no_tech(self):
        m = server.job_missing(job(technology={}))
        self.assertIn("no technology (PDK) was selected", m)

    def test_no_dut_in_pin_map(self):
        self.assertIn("no DUT subckt was selected", server.job_missing(job(pin_map={"pins": {"vinp": "p"}})))

    def test_complete(self):
        self.assertIsNone(server.job_missing(job(pin_map={"subckt": "amp", "pins": {}})))
        self.assertIsNone(server.job_missing(job()))

    def test_wrap_incomplete(self):
        self.assertIn("wrapper", server.job_missing(job(wrap={"name": "d"})))

    def test_no_corner(self):
        j = job()
        j["technology"]["corners"] = []
        with self.assertRaises(ValueError) as cm:
            handoff.build_context(j, CAT)
        self.assertIn("no corner", str(cm.exception))

    def test_ui_has_no_silent_fallbacks(self):
        html = (ROOT / "app/static/index.html").read_text()
        self.assertIn("tech_warning", html)
        self.assertIn("/api/parse", html)
        self.assertIn("vcm_v", html)
        self.assertIn("pinDut", html)


class BiasSchema(TestCase):
    """The UI writes vbiasN / ibiasN pin keys with vbiasN_v / ibiasN_ua values; the engine side is in REPORT (autocard unchanged)."""

    def test_pin_map_carries_four_bias_pins_through_handoff(self):
        pm = {"topology": "DA", "subckt": "amp", "pins": {"vinp": "p", "vinn": "q", "vbias": "b1", "vbias2": "b2", "vbias3": "b3", "vbias4": "b4"},
              "bias": {"vbias_v": 0.5, "vbias4_v": 0.9}, "vcm_v": 0.6}
        j = job(circuit={"name": "c", "parsed": {"subckts": [{"name": "amp", "ports": ["p", "q", "b1", "b2", "b3", "b4"]}], "params": []}}, pin_map=pm)
        self.assertEqual(handoff.build_context(j, CAT)["circuit"]["ports"], ["p", "q", "b1", "b2", "b3", "b4"])
        self.assertEqual(json.loads(json.dumps(j["pin_map"]))["vcm_v"], 0.6)

    def test_autocard_limit_is_known(self):
        import autocard
        self.assertNotIn("vbias4", autocard.PIN_ROLES)   # documented in validation/tech/laneB/REPORT.md; flips when the planner applies the diff
