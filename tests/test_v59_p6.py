"""v5.9 P6: the report says what is information (thin margin), what is a warning and what is a fault; gain sensitivity note; topology wording; M-146.
No HSPICE."""
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "scripts")]

import diagnose as D
import methods as M
import pipeline as PL
import recommend as REC
import report as RP
import tech as T

THIN = "WARN device xm10 margin 51 mV is between 50 and 100 mV: saturated, but under the 100 mV margin of Gray, Hurst, Lewis, Meyer 4e p.483 (warning only)"
NEG = "WARN device xm1 margin -1 mV < 50 mV at step level vl=0.18 V (not blocking)"


def ctx(warns):
    card = {"bias": {"vcm": 0.9, "vdd": 1.8}, "auto": {"margin_vcm": {"how": "kept", "best_vcm": 1.4, "best_worst_margin_mV": 300},
                                                       "bias_saturation": {"devices": {}}}}
    return {"card": card, "tests": {"ac_loop": {"measures": {}, "errors": [], "warnings": warns, "obs": {}}}, "run_errors": []}


def sat_block(warns):
    return next(b for b in D.build_menus(ctx(warns)) if b["group"] == "sat")


class ThinMargin(unittest.TestCase):
    def test_positive_thin_block_is_information(self):
        b = sat_block([THIN])
        self.assertTrue(b["info"])
        self.assertEqual(b["info_cause"]["id"], "sat_thin_margin")

    def test_negative_margin_keeps_its_level_and_thin_is_listed_apart(self):
        b = sat_block([THIN, NEG])
        self.assertFalse(b["info"])
        self.assertEqual(b["trigger"], [NEG])
        self.assertEqual(b["information"], [THIN])

    def test_report_and_action_list(self):
        inp = {"meta": {}, "tests": {"ac_loop": {"measures": {"gain": 50.0}, "errors": [], "warnings": [THIN]}},
               "analyses": [{"test_id": "ac_loop", "status": "measured"}],
               "diagnosis": [{"title": "Saturation margin (VDS-VDSAT) is thin", "tests": ["ac_loop"], "kind": "information", "problem": THIN, "cause": "c",
                              "options": ["o"], "source": "s", "evidence": "e", "cause_id": "sat_thin_margin", "cause_evidence": {"margin_mV": 51.0, "device": "xm10"}}]}
        d = RP.build(inp)
        self.assertEqual(d["warnings"][0]["level"], "information")
        self.assertEqual(d["summary"]["rows"][0]["note"], "1 information note(s) on thin margins")
        self.assertEqual([r["severity"] for r in d["recommendations"]["menu"]["items"]], ["information"])
        d["meta"] = {"name": "n", "time": "t", "version": "v", "run": "r", "llm": "LLM not used", "systematic_label": "x"}
        md = RP.render(d)
        self.assertIn("- W1 (information): ac_loop: device xm10 margin 51 mV", md)
        self.assertIn("**Information (not a fault):**", md)
        self.assertNotIn("**Problem:** WARN device xm10", md)


def card_1v8():
    return {"bias": {"vcm": 0.9, "vdd": 1.8, "vss": 0.0}, "roles": {}}


class GainSensitivity(unittest.TestCase):
    def test_gain_note_from_stored_plain_reading(self):
        tests = {"ac_loop": {"measures": {"gain": 56.39}, "obs": {"ad_plain": 66.52, "dc_out_plain": 0.89, "bench": {"bench": "servo", "why": "w", "vout_dc_V": 1.0}}}}
        notes = M.bench_lines(tests, card_1v8())[1]
        self.assertEqual(len(notes), 1)
        for s in ("Gain", "56.39 dB", "66.52 dB", "1.000 V", "0.890 V", "designer assumes"):
            self.assertIn(s, notes[0])

    def test_no_note_below_threshold_or_at_rail(self):
        for plain, level in ((58.0, 0.89), (66.52, 0.01)):
            tests = {"ac_loop": {"measures": {"gain": 56.39}, "obs": {"ad_plain": plain, "dc_out_plain": level, "bench": {"bench": "servo", "why": "w", "vout_dc_V": 1.0}}}}
            self.assertEqual(M.bench_lines(tests, card_1v8())[1], [])


class Topology(unittest.TestCase):
    def test_wording(self):
        s = types.SimpleNamespace(ctx={"topology": {"label": None, "id": None}}, card={"topology": "auto:single_stage_OTA_PMOS_input", "roles": {}})
        txt = PL.Pipeline.topology_label(s)
        self.assertNotIn("do not depend", txt)
        self.assertIn("single stage OTA PMOS input", txt)


class WithheldSlew(unittest.TestCase):
    NOTE = "no slew current-limit verdict: SR is 0.53x I_tail/C_out,tot with the input pair fully switched."

    def row(self, warns):
        d = RP.build({"meta": {}, "tests": {"tran_slew": {"measures": {"sr_ratio": 0.529}, "warnings": warns}}, "metrics": {"sr_ratio": 0.529},
                      "analyses": [{"test_id": "tran_slew", "status": "measured"}], "checks": {"slew": {"formula": "f", "lines": [("Band", "0.90 … 1.20")]}}})
        return next(r for r in d["measurements"] if r["code"] == "sr_ratio"), d["checks"]["slew"]["lines"]

    def test_withheld_has_no_band_and_no_verdict(self):
        r, lines = self.row([self.NOTE])
        self.assertEqual((r["raw"], r["status"], r["limit"]), (0.529, "information, no verdict, see W1", "—"))
        self.assertNotIn("0.90", r["method"])
        self.assertEqual(lines[0][1], "information, no verdict, see W1")

    def test_given_verdict_is_unchanged(self):
        r, lines = self.row([])
        self.assertEqual((r["status"], r["limit"]), ("out of band", "0.90 … 1.20"))
        self.assertEqual(lines[0][1], "0.90 … 1.20")


class NodeLimits(unittest.TestCase):
    REC = {"devices": {"nmos": "^nch$"}, "device_limits": {"nmos": {"vgs_max": 1.65, "vds_max": 1.65, "sources": {"vgs_max": "S", "vds_max": "S"}}}}

    def test_node_voltage_not_supply(self):
        net = "m1 d g s b nch w=1u l=1u\nm2 d g s b nch w=1u l=1u\n"
        pts = [("a_op", {"m1": {"vgs": 1.0, "vds": 1.2}, "m2": {"vgs": -2.0, "vds": 1.0}})]
        out = T.node_limit_warnings(self.REC, net, pts)
        self.assertEqual(len(out), 1)
        self.assertIn("m2 (nch): |VGS| = 2.000 V", out[0])


if __name__ == "__main__":
    unittest.main()
