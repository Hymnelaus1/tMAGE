"""M-19: PDK passive subckt instances (MIM cap, poly resistor ...) are read as C/R elements; their value comes from an HSPICE probe (layer 1,
no HSPICE: the probe runner is faked)."""
import tempfile
import unittest
from pathlib import Path

import common  # noqa: F401
import cardgen
import passprobe
import tech
import topo

OTA = """.subckt amp vinp vinn vout vdd vss ib
M5 tail ib vss vss nfet w=10u l=1u
M1 n1 vinn tail vss nfet w=10u l=1u
M2 n2 vinp tail vss nfet w=10u l=1u
M3 n1 n1 vdd vdd pfet w=10u l=1u
M4 n2 n1 vdd vdd pfet w=10u l=1u
M6 vout n2 vdd vdd pfet w=20u l=1u
M7 vout ib vss vss nfet w=20u l=1u
%s
.ends
"""
GF = "XCC n2 nz mim_2p0fF c_width=16.8u c_length=16.8u m=1\nXRZ vout nz vss ppolyf_u_1k r_width=2u r_length=22u m=1\n"
SKY = ("XCC n2 nz sky130_fd_pr__cap_mim_m3_1 w=10 l=10\n"
       "XRZ vout nz vss sky130_fd_pr__res_high_po_1p41 w=1.41 l=10\n")
ROLES = {"vinp": "input_pos", "vinn": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg"}


def flat(tid, body):
    rec = tech.require(tid)
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "a.sp"
        f.write_text(OTA % body)
        nl = cardgen.parse_netlist(str(f))
    warn = []
    mos, pas, srcs, insts = cardgen.flatten(nl, "amp", warnings=warn, rec=rec)
    return mos, pas, warn


class Recognised(unittest.TestCase):
    def check(self, tid, body, cap, res, rpins):
        mos, pas, warn = flat(tid, body)
        by = {p["name"].lower(): p for p in pas}
        self.assertEqual(by["xcc"]["kind"], "c")
        self.assertEqual(by["xcc"]["nodes"], ["n2", "nz"])
        self.assertEqual(by["xcc"]["pdk_model"], cap)
        self.assertEqual(by["xrz"]["kind"], "r")
        self.assertEqual(by["xrz"]["nodes"], ["vout", "nz"])          # the body pin (vss) is not a terminal
        self.assertEqual(by["xrz"]["pdk_pins"], rpins)
        self.assertEqual(by["xrz"]["pdk_model"], res)
        self.assertFalse([w for w in warn if "unknown sub-circuit" in w], warn)

    def test_gf180(self):
        self.check("gf180", GF, "mim_2p0ff", "ppolyf_u_1k", 3)

    def test_sky130(self):
        self.check("sky130", SKY, "sky130_fd_pr__cap_mim_m3_1", "sky130_fd_pr__res_high_po_1p41", 3)

    def test_every_rule_has_kind_and_terminals(self):
        for tid in ("gf180", "sky130", "saed90", "ptm130"):
            for r in tech.require(tid).get("passive_models") or []:
                self.assertIn(r["kind"], ("C", "R", "L"), r["id"])
                self.assertEqual(r["terminals"], [0, 1], r["id"])

    def test_params_evaluated(self):
        _, pas, _ = flat("gf180", GF)
        p = [x for x in pas if x["name"].lower() == "xcc"][0]
        self.assertAlmostEqual(float(p["pdk_params"]["c_width"]), 16.8e-6)


class Chain(unittest.TestCase):
    def cc_of(self, tid, body, cc, rz):
        mos, pas, _ = flat(tid, body)
        devs = [dict(name=m.name.lower(), type="n" if m.model == "nfet" else "p", d=m.d, g=m.g, s=m.s, b=m.b) for m in mos]
        ps = [dict(name=p["name"], nodes=p["nodes"], value=repr(cc if p["kind"] == "c" else rz), kind=p["kind"]) for p in pas]
        return topo.classify({"roles": ROLES, "auto": {"devices": devs, "passives": ps}})

    def test_series_chain_gf180(self):
        t = self.cc_of("gf180", GF, 577.7e-15, 11250.0)
        self.assertEqual(t["type"], "tso")
        self.assertAlmostEqual(t["cc"], 577.7e-15)

    def test_series_chain_sky130(self):
        t = self.cc_of("sky130", SKY, 206.6e-15, 2560.0)
        self.assertEqual(t["type"], "tso")
        self.assertAlmostEqual(t["cc"], 206.6e-15)


class Unknown(unittest.TestCase):
    def test_non_passive_subckt_still_ignored_with_warning(self):
        _, pas, warn = flat("gf180", "XU1 n2 vout foo_block\n")
        self.assertFalse(pas)
        self.assertTrue([w for w in warn if "unknown sub-circuit instance" in w and "foo_block" in w], warn)

    def test_no_record_keeps_old_behaviour(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "a.sp"
            f.write_text(OTA % GF)
            nl = cardgen.parse_netlist(str(f))
        warn = []
        _, pas, _, _ = cardgen.flatten(nl, "amp", warnings=warn)
        self.assertFalse(pas)
        self.assertEqual(len([w for w in warn if "unknown sub-circuit" in w]), 2)


class ProbeFailure(unittest.TestCase):
    def test_failed_probe_gives_problem_message(self):
        _, pas, _ = flat("gf180", GF)
        p = pas[0]
        rec = tech.require("gf180")
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(passprobe.PassiveProbeError) as c:
                passprobe.measure(rec, "TT", None, 27.0, p, td, {}, lambda w, t, d, check_mos=True: "")
        m = str(c.exception)
        self.assertTrue(m.startswith("Problem:"))
        self.assertIn("Cause:", m)
        self.assertIn("Options: (1)", m)

    def test_runner_error_gives_problem_message(self):
        _, pas, _ = flat("gf180", GF)

        def boom(w, t, d, check_mos=True):
            raise cardgen.SimError("HSPICE license not available (VPN?)")
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(passprobe.PassiveProbeError) as c:
                passprobe.measure(tech.require("gf180"), "TT", None, 27.0, pas[0], td, {}, boom)
        self.assertIn("licen", str(c.exception))

    def test_probe_deck_instantiates_real_subckt_and_cache(self):
        _, pas, _ = flat("gf180", GF)
        deck, f = passprobe.probe_deck(tech.require("gf180"), "TT", None, 27.0, [p for p in pas if p["kind"] == "r"][0])
        self.assertIn("ppolyf_u_1k", deck)
        self.assertIn("Xp a 0 0 ppolyf_u_1k", deck)      # terminals a / 0, body pin on node 0
        self.assertIn(".temp 27", deck)
        self.assertIn("res_typical", deck)                # the PDK passive lines of the corner


if __name__ == "__main__":
    unittest.main()
