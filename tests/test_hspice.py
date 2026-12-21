"""Layer 2 (needs HSPICE and a licence; run with `tests/run_all.sh --hspice`): a few tiny real decks.
Every test skips cleanly when HSPICE or the licence is unavailable (a licence failure is retried once, then skipped)."""
import json
import math
import re
import tempfile
import unittest
from pathlib import Path

from common import ROOT, need_hspice, TestCase

import cardgen
import guards
import methods as M
import mospath
import sim
import tech
import timescale as TS
import passprobe

BASE = ROOT / "validation/tech/baseline"
IHP_SHIPPED = "~/pdks/ihp/repo/ihp-sg13g2/libs.tech/ngspice/models"
SKIP_LIC = "HSPICE licence not available after one retry (VPN?)"


def run(wd, name):
    """sim.run_hspice with the licence rule: on a licence failure retry once, then skip."""
    for _ in range(2):
        r = sim.run_hspice(Path(wd), name)
        lis = Path(wd) / (Path(name).stem + ".lis")
        if "Unable to checkout" in r["stdout"] or (not lis.exists() and "license" in r["stdout"].lower()):
            continue
        return r, (lis.read_text(errors="replace") if lis.exists() else "")
    raise unittest.SkipTest(SKIP_LIC)


def lic(fn, *a, **k):
    """Call fn (cardgen paths raise SimError on a licence problem): retry once, then skip."""
    for _ in range(2):
        try:
            return fn(*a, **k)
        except cardgen.SimError as e:
            if "license" not in str(e).lower():
                raise
    raise unittest.SkipTest(SKIP_LIC)


def header_deck(rec, dut_text, body, meas="", pdk=None, corner="TT"):
    return "* tMAGE layer-2 test deck\n" + tech.deck_header(rec, corner, dut_text, pdk=pdk) + dut_text + "\n" + body + "\n" + meas + "\n.end\n"


def mos_count(lis):
    return max(int(x) for x in re.findall(r"# mosfets\s*=\s*(\d+)", lis))


@need_hspice
class CoutProbe(TestCase):
    """1. a 5T OTA in SAED90 and the IHP converted copy: cout_probe_deck + parse_cout give a positive capacitance above C_L."""

    def _cout(self, rec, card, dut_text, wd, cl, pdk=None):
        (body, meas), p = M.build("tran_slew", card, card["subckt"], {})
        deck = header_deck(rec, dut_text, body, meas, pdk)
        probe = M.cout_probe_deck(deck, p)
        (Path(wd) / "probe.sp").write_text(probe)
        r, lis = run(wd, "probe.sp")
        self.assertGreater(mos_count(lis), 0)
        return M.parse_cout(lis), lis, p

    def test_saed90_5t(self):
        card = json.loads((BASE / "da5_nmos_ref.card.json").read_text())
        dut = (ROOT / "circuits/da5/da5_nmos_ref.inc").read_text()
        with tempfile.TemporaryDirectory() as td:
            c, lis, p = self._cout(tech.require("saed90"), card, dut, td, 1e-12)
        self.assertIsNotNone(c)
        self.assertGreater(c, p["cl"])
        self.assertLess(c, 5 * p["cl"])                   # C_L plus device capacitances of a small 5T: a few tens of percent, not orders of magnitude
        self.assertIn("nodal  capacitance table", lis)

    def test_ihp_converted_5t(self):
        rec = tech.require("ihp")
        dut_path = ROOT / "validation/tech/S2/dut/ihp_ota5t.sp"
        with tempfile.TemporaryDirectory() as td:
            card = lic(cardgen.generate_card, str(dut_path), subckt="ihp_ota5t", vdd=1.5, cl=100e-15, ibias=None, card_id="t_ihp", work=td, out_dir=td,
                       tech_rec=rec, vbias_user={"*": 0.5})
            (Path(td) / "w").mkdir()
            c, lis, p = self._cout(rec, card, dut_path.read_text(), Path(td) / "w", 100e-15)
        self.assertIsNotNone(c)
        self.assertGreater(c, p["cl"])
        self.assertLess(c, 20 * p["cl"])
        self.assertIn("mos_paths", card)                   # S2: wrapper paths recorded on the card


@need_hspice
class NoMosfetReal(TestCase):
    """2. IHP models as shipped (ngspice/OSDI) build no transistor in HSPICE: the engine stops with the no-MOSFET error; the converted copy does not."""

    DUT = "* tb\n.subckt cs in out vdd vss\nXn out in vss vss sg13_lv_nmos w=1u l=0.13u\nRl vdd out 10k\n.ends cs\n"
    TB = "Vdd vdd 0 1.5\nVin in 0 0.6\nX1 in out vdd 0 cs\n.op\n.dc Vdd 1.5 1.5 1\n"

    def setUp(self):
        if not Path(IHP_SHIPPED).is_dir():
            self.skipTest("IHP shipped models not installed")

    def test_shipped_models_stopped_by_sim_lis_problems(self):
        rec = tech.require("ihp")
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "op.sp").write_text(header_deck(rec, self.DUT, self.TB, pdk=IHP_SHIPPED))
            run(td, "op.sp")
            prob = sim.lis_problems(Path(td), "op")
        self.assertTrue(any(e.startswith("no MOSFET") for e in prob["errors"]), prob["errors"])

    def test_shipped_models_stopped_by_cardgen_run_hspice(self):
        rec = tech.require("ihp")
        deck = header_deck(rec, self.DUT, self.TB, pdk=IHP_SHIPPED)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(cardgen.SimError) as c:
                lic(cardgen.run_hspice, td, "nomos", deck)
        self.assertIn("no MOSFET", str(c.exception))

    def test_converted_copy_not_stopped(self):
        rec = tech.require("ihp")
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "op.sp").write_text(header_deck(rec, self.DUT, self.TB))
            r, lis = run(td, "op.sp")
            prob = sim.lis_problems(Path(td), "op")
        self.assertFalse(any(e.startswith("no MOSFET") for e in prob["errors"]), prob["errors"])
        self.assertEqual(mos_count(lis), 1)

    def test_saed90_not_stopped(self):
        rec = tech.require("saed90")
        dut = (ROOT / "circuits/da5/da5_nmos_ref.inc").read_text()
        tb = "Vdd vdd 0 1.2\nVin vinp 0 0.8\nVn vinn 0 0.8\nx1 vdd 0 vinp vinn vout da5_nmos_ref\n.op\n.dc Vdd 1.2 1.2 1\n"
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "op.sp").write_text(header_deck(rec, dut, tb))
            run(td, "op.sp")
            prob = sim.lis_problems(Path(td), "op")
        self.assertFalse(any("no MOSFET" in e for e in prob["errors"]), prob["errors"])


SKY_PASSIVES = "~/pdks/sky130/hspice_copy"
SKY_OTA = """* SKY130 5T OTA with an RC lead (poly resistor + MIM cap) on the output, written for tMAGE M-16 test (not from a PDK or third-party source)
.subckt sky_ota5t vdd vss vinp vinn vout vbias
XM1 n1 vinp ntail vss sky130_fd_pr__nfet_01v8 w=2 l=0.5
XM2 vout vinn ntail vss sky130_fd_pr__nfet_01v8 w=2 l=0.5
XM3 n1 n1 vdd vdd sky130_fd_pr__pfet_01v8 w=3 l=0.5
XM4 vout n1 vdd vdd sky130_fd_pr__pfet_01v8 w=3 l=0.5
XM5 ntail vbias vss vss sky130_fd_pr__nfet_01v8 w=2 l=1
XR1 vout nrc vss sky130_fd_pr__res_high_po_1p41 w=1.41 l=5
XC1 nrc vss sky130_fd_pr__cap_mim_m3_1 w=5 l=5
.ends sky_ota5t
"""


@need_hspice
class Sky130Passives(TestCase):
    """M-16: SKY130 PDK poly resistor and MIM cap load from the local HSPICE copy and give values near the PDK nominal; a DUT using them builds a card."""

    def setUp(self):
        if not Path(SKY_PASSIVES).is_dir():
            self.skipTest("local SKY130 HSPICE copy not present")

    def test_values_near_pdk_nominal(self):
        rec = tech.require("sky130")
        net = ".subckt t a b c d e f\nXR1 a 0 0 sky130_fd_pr__res_high_po_1p41 w=1.41 l=10\nXR2 b 0 0 sky130_fd_pr__res_xhigh_po_1p41 w=1.41 l=10\n" \
              "XC1 c d sky130_fd_pr__cap_mim_m3_1 w=10 l=10\nXC2 e f sky130_fd_pr__cap_mim_m3_2 w=10 l=10\n.ends\n"
        deck = "* sky130 passives\n" + tech.deck_header(rec, "TT", net) + "\n"
        deck += net + "V1 a 0 dc 0.1\nV2 b 0 dc 0.1\nV3 c 0 ac 1\nR3 d 0 1k\nV4 e 0 ac 1\nR4 f 0 1k\nXT a b c d e f t\n.op\n.ac dec 1 1meg 1meg\n" \
                "* current of V1/V2 and AC gain d/c via .print\n.print ac vm(d) vm(f)\n.print dc i(V1) i(V2)\n.end\n"
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "t.sp").write_text(deck)
            r, lis = run(td, "t.sp")
        self.assertNotIn("**error**", lis)
        cur = re.search(r"current\s+(-?[\d.]+[a-z]?)\s+(-?[\d.]+[a-z]?)", lis)
        self.assertIsNotNone(cur, lis[-800:])
        mult = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1}
        val = lambda t: float(re.match(r"-?[\d.]+", t).group()) * mult.get(t[-1] if t[-1].isalpha() else "", 1)
        r_high, r_xhigh = 0.1 / abs(val(cur.group(1))), 0.1 / abs(val(cur.group(2)))
        # body only: res_high_po rsheet 230.05 ohm/um (324 ohm/sq at w=1.41), l=10 -> 2300 ohm + 2 ends (PDK model, r+c typical);
        # res_xhigh_po 2000 ohm/sq * l/w = 14184 ohm (PDK documentation sheet resistance 2000 ohm/sq)
        self.assertAlmostEqual(r_high / 2560.0, 1.0, delta=0.05)
        self.assertAlmostEqual(r_xhigh / 14414.9, 1.0, delta=0.05)
        self.assertAlmostEqual(r_xhigh / (2000.0 * 10 / 1.41), 1.0, delta=0.03)
        vm = re.search(r"freq\s+voltage m\s+voltage m\s*\n\s+d\s+f\s*\n\s+1\.00000x\s+([\d.]+)([a-z]?)\s+([\d.]+)([a-z]?)", lis)
        self.assertIsNotNone(vm, lis[-800:])
        c = float(vm.group(1)) * mult[vm.group(2)] / (2 * 3.14159265 * 1e6 * 1e3)       # |Vd| = w R C at 1 MHz, R = 1 kohm
        carea = 2.0e-15 * 9.975 ** 2 + 0.19e-15 * 4 * 9.975                                 # camimc, cpmimc of the PDK (w + m3_dw = 9.975 um)
        self.assertAlmostEqual(c / carea, 1.0, delta=0.03)
        self.assertAlmostEqual(c / 200e-15, 1.0, delta=0.06)                                # nominal 2 fF/um2 x 100 um2

    def test_dut_with_mim_and_poly_resistor_builds_card_and_simulates(self):
        rec = tech.require("sky130")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "sky_ota5t.sp"
            f.write_text(SKY_OTA)
            card = lic(cardgen.generate_card, str(f), subckt="sky_ota5t", vdd=1.8, cl=100e-15, ibias=None, card_id="t_sky", work=td, out_dir=td,
                       tech_rec=rec, vbias_user={"*": 0.6})
        self.assertEqual(card["subckt"], "sky_ota5t")
        self.assertIn("vcm", card["bias"])


@need_hspice
class PassiveProbe(TestCase):
    """M-19: the HSPICE probe of a PDK passive instance gives the PDK nominal value (value measured, not computed from a formula)."""

    def probe(self, tid, kind, model, params, pins):
        rec = tech.require(tid)
        p = dict(name="X1", kind=kind, pdk_model=model, pdk_params=params, pdk_pins=pins, pdk_terminals=[0, 1])
        with tempfile.TemporaryDirectory() as td:
            for _ in range(2):
                try:
                    return passprobe.measure(rec, "TT", None, rec["temp_nom"], p, td, {}, cardgen.run_hspice)
                except passprobe.PassiveProbeError as e:
                    if "licen" not in str(e).lower():
                        raise
        raise unittest.SkipTest(SKIP_LIC)

    def test_gf180_mim_2p0ff(self):
        if not Path("~/pdks/gf180/pr/models/ngspice/sm141064.ngspice").exists():
            self.skipTest("local GF180 PDK not present")
        c = self.probe("gf180", "c", "mim_2p0fF", {"c_width": "1.68e-05", "c_length": "1.68e-05", "m": "1.0"}, 2)
        # sm141064.ngspice mim_2p0fF: c_cox = 1.99e-3 F/m2 (TT, mim_corner 1), c_capsw = 2.383e-10 F/m, 16.8 um square, 25 C -> 561.7 fF + 16.0 fF
        nominal = 1.99e-3 * 16.8e-6 ** 2 + 2.383e-10 * 4 * 16.8e-6
        self.assertAlmostEqual(c / nominal, 1.0, delta=0.02)

    def test_sky130_mim_m3_1(self):
        if not Path(SKY_PASSIVES).is_dir():
            self.skipTest("local SKY130 HSPICE copy not present")
        c = self.probe("sky130", "c", "sky130_fd_pr__cap_mim_m3_1", {"w": "10", "l": "10"}, 2)
        # PDK camimc 2 fF/um2 and cpmimc 0.19 fF/um (SKY130 MIM m3_1), drawn 10 um + m3_dw -> 9.975 um (same numbers as Sky130Passives above)
        nominal = 2.0e-15 * 9.975 ** 2 + 0.19e-15 * 4 * 9.975
        self.assertAlmostEqual(c / nominal, 1.0, delta=0.03)

    def test_sky130_poly_resistor(self):
        if not Path(SKY_PASSIVES).is_dir():
            self.skipTest("local SKY130 HSPICE copy not present")
        r = self.probe("sky130", "r", "sky130_fd_pr__res_high_po_1p41", {"w": "1.41", "l": "10"}, 3)
        self.assertAlmostEqual(r / 2560.0, 1.0, delta=0.05)           # same nominal as Sky130Passives (rsheet 230.05 ohm/um x 10 um + ends)


@need_hspice
class Gf180Wrapped(TestCase):
    """3. X-wrapped GF180 devices (nmos_3p3 / pmos_3p3, inner m0): mospath resolves each one and the .op values belong to the right device."""

    TB = """Vdd vdd 0 3.3
Vg g 0 1.1
Vgp gp 0 1.9
* netlist order xm3, xm1, xm2, xmp ; every NMOS has its own load resistor: Id = (3.3 - V(d))/R is an independent check of the table row
XM3 d3 g 0 0 nmos_3p3 w=40u l=1u
R3 vdd d3 40k
XM1 d1 g 0 0 nmos_3p3 w=10u l=1u
R1 vdd d1 10k
XM2 d2 g 0 0 nmos_3p3 w=20u l=1u
R2 vdd d2 20k
XMP dp gp vdd vdd pmos_3p3 w=10u l=1u
RP dp 0 10k
.op
.dc Vdd 3.3 3.3 1
.meas dc i1 find par('(3.3-v(d1))/10k') at=3.3
.meas dc i2 find par('(3.3-v(d2))/20k') at=3.3
.meas dc i3 find par('(3.3-v(d3))/40k') at=3.3
.meas dc ip find par('v(dp)/10k') at=3.3
"""

    def test_resolve_and_read(self):
        rec = tech.require("gf180")
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "g.sp").write_text(header_deck(rec, "", self.TB))
            r, lis = run(td, "g.sp")
            meas_vals = sim.read_measures(td, "g")
        tab = mospath.rows(lis)
        self.assertEqual(len(tab), 4)
        self.assertEqual({(r_["inst"].split(".")[-1], r_["element"]) for r_ in tab}, {("xm1", "m0"), ("xm2", "m0"), ("xm3", "m0"), ("xmp", "m0")})
        models = {"xm1": "nmos_3p3", "xm2": "nmos_3p3", "xm3": "nmos_3p3", "xmp": "pmos_3p3"}
        devs = ["xm3", "xm1", "xm2", "xmp"]
        paths, errs = mospath.resolve(devs, _top_table(lis), rec, models)
        self.assertEqual(errs, [])
        self.assertEqual(paths, {"xm3": "xm3.m0", "xm1": "xm1.m0", "xm2": "xm2.m0", "xmp": "xmp.m0"})
        got = _read(lis, devs, rec, models)
        for d in devs:
            v = got[d]
            self.assertTrue(v["in_table"], d)
            for k in ("vds", "vdsat", "vth", "gm", "id"):
                self.assertIsNotNone(v[k], f"{d}.{k}")
                self.assertTrue(math.isfinite(v[k]))
            self.assertGreater(abs(v["gm"]), 0)
        # independent attribution check: Id of each row equals the resistor current computed from the node voltage
        for d, m in (("xm1", "i1"), ("xm2", "i2"), ("xm3", "i3")):
            self.assertAlmostEqual(got[d]["id"] / meas_vals[m], 1.0, delta=2e-3, msg=d)
            self.assertGreater(got[d]["vds"], 0)
            self.assertGreater(got[d]["vth"], 0.3)
        self.assertLess(got["xmp"]["id"], 0)                               # PMOS: signed as in the table
        self.assertAlmostEqual(-got["xmp"]["id"] / meas_vals["ip"], 1.0, delta=2e-3)
        self.assertEqual(len({round(got[d]["id"], 12) for d in ("xm1", "xm2", "xm3")}), 3)


def _top_table(lis):
    """The table of this test deck has the DUT devices at top level (instance `x...` is absent: elements are `xm1.m0`): map to the xdut convention."""
    out = []
    for r in mospath.rows(lis):
        inst = r["inst"]
        out.append({"inst": "xdut." + inst, "element": r["element"], "path": f"xdut.{inst}.{r['element']}", "rel": f"{inst}.{r['element']}", "params": r["params"]})
    return out


def _read(lis, devs, rec, models):
    tab = _top_table(lis)
    res, _ = mospath._resolve(devs, tab, rec, models, None, "TT", "xdut")
    return {d: dict(path=f"xdut.{p}", in_table=row is not None, **{k: row["params"].get(k) for k in ("vds", "vdsat", "vth", "gm", "id")}) for d, (p, row) in res.items()}


@need_hspice
class SlowFollower(TestCase):
    """4. a slow follower (big C_L): timescale gives a microsecond pulse and both edges complete (all .meas of the edges succeed)."""

    def test_big_cl_gets_microsecond_pulse_and_both_edges_complete(self):
        rec = tech.require("saed90")
        card = json.loads((BASE / "da5_nmos_ref.card.json").read_text())
        card["bias"] = dict(card["bias"], cl=200e-12)
        dut = (ROOT / "circuits/da5/da5_nmos_ref.inc").read_text()
        sub = card["subckt"]
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            p0 = M.resolve("tran_slew", {}, card)
            vm = 0.5 * (p0["vl"] + p0["vh"])
            (b0, m0), pp = M.build("tran_slew", card, sub, {"vl": vm, "vh": vm})
            (wd / "op.sp").write_text(M.cout_probe_deck(header_deck(rec, dut, b0, m0), pp))
            r, lis = run(wd, "op.sp")
            ts = TS.predict(card, lis, float(pp["cl"]))
            self.assertNotIn("why", ts, ts.get("why"))
            self.assertGreater(ts["c_out"], 200e-12)
            (body, meas), p = M.build("tran_slew", card, sub, {}, ts=ts)
            pw = TS.pulse_pw(body)
            self.assertGreater(pw, 1e-6)                                     # microsecond range, not the old 20 ns
            self.assertLess(pw, 1e-3)
            (wd / "tr.sp").write_text(header_deck(rec, dut, body, meas))
            r, lis2 = run(wd, "tr.sp")
            vals, failed = sim.read_measures(wd, "tr", with_failed=True)
        self.assertEqual(failed, [])
        for k in ("t20", "t80", "f80", "f20", "sr_rise", "sr_fall", "slewrate", "vout_hi", "vout_lo"):
            self.assertIn(k, vals)
        self.assertGreater(vals["vout_hi"] - vals["vout_lo"], 0.3)          # the output made the whole step
        self.assertGreater(vals["f80"], vals["t80"])                         # fall happens after the rise: both edges inside the run
        self.assertGreater(vals["slewrate"], 0)
        q = vals["slewrate"] / (vals["itail"] / ts["c_out"]) if vals.get("itail") else None
        if q is not None:
            self.assertGreater(q, 0.8)
            self.assertLess(q, 1.3)

    def test_old_constants_do_not_complete_the_edge_for_big_cl(self):
        # the contrast that motivates S3a: with the old 20 ns pulse the same follower never reaches the top level
        rec = tech.require("saed90")
        card = json.loads((BASE / "da5_nmos_ref.card.json").read_text())
        card["bias"] = dict(card["bias"], cl=200e-12)
        dut = (ROOT / "circuits/da5/da5_nmos_ref.inc").read_text()
        with tempfile.TemporaryDirectory() as td:
            (body, meas), p = M.build("tran_slew", card, card["subckt"], {})
            (Path(td) / "old.sp").write_text(header_deck(rec, dut, body, meas))
            run(td, "old.sp")
            vals, failed = sim.read_measures(td, "old", with_failed=True)
        dv = p["vh"] - p["vl"]
        incomplete = bool(failed) or (vals.get("vout_hi", 0) - vals.get("vout_lo", 0)) < 0.9 * dv
        self.assertTrue(incomplete, "old 20 ns pulse unexpectedly completed a 200 pF edge")


@need_hspice
class FollowerRangeSweep(TestCase):
    """5. S3b: the follower DC sweep over the rails (follower_range_deck) read by parse_follower_range gives a tracking range that contains vcm."""

    def test_5t_follower_tracking_range(self):
        rec = tech.require("saed90")
        card = json.loads((BASE / "da5_nmos_ref.card.json").read_text())
        dut = (ROOT / "circuits/da5/da5_nmos_ref.inc").read_text()
        b = card["bias"]
        vdd, vss, vcm = float(b["vdd"]), float(b.get("vss", 0.0)), float(b["vcm"])
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            (body, meas), p = M.build("tran_slew", card, card["subckt"], {"vl": vcm, "vh": vcm})
            (wd / "sw.sp").write_text(M.follower_range_deck(header_deck(rec, dut, body, meas), vss, vdd))
            r, lis = run(wd, "sw.sp")
        rng = M.parse_follower_range(lis, vcm, M.OUT_TOL_FRAC * vdd)
        self.assertIsNotNone(rng, "no tracking range parsed from the sweep")
        self.assertLess(rng[0], vcm)
        self.assertGreater(rng[1], vcm)
        self.assertGreater(rng[1] - rng[0], M.min_step(vdd))
        self.assertGreaterEqual(rng[0], vss - 1e-9)
        self.assertLessEqual(rng[1], vdd + 1e-9)


@need_hspice
class IhpPmosMargin(TestCase):
    """S3fix N1: IHP (PSP) prints a second .op block with positive PMOS vds; the guard margin of a saturated PMOS must be positive."""

    DUT = "* tb\n.subckt cs in out vdd vss\nXp out in vdd vdd sg13_lv_pmos w=2u l=0.5u\nRl out vss 20k\n.ends cs\n"
    TB = "Vdd vdd 0 1.5\nVin in 0 0.8\nX1 in out vdd 0 cs\n.op\n"

    def test_pmos_margin_positive_and_vds_negative(self):
        rec = tech.require("ihp")
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "op.sp").write_text(header_deck(rec, self.DUT, self.TB))
            r, lis = run(td, "op.sp")
        if "PSP official" not in lis:
            self.skipTest("this model prints no second PSP block")
        d = [v for k, v in mospath.table_items(lis)] if hasattr(mospath, "table_items") else [r_["params"] for r_ in mospath.rows(lis)]
        self.assertEqual(len(d), 1)
        self.assertLess(d[0]["vds"], 0)                    # block 1, signed
        self.assertLess(d[0]["vdsat"], 0)
        m = guards.margins(lis, {"xp": "xp.msg13_lv_pmos"})
        self.assertTrue(m, "no margin read")
        self.assertGreater(min(m.values()), -0.1)           # with vds of block 2 it was about -(|vds|+|vdsat|), below -0.3 V
        self.assertEqual(min(m.values()), min(abs(d[0]["vds"]) - abs(d[0]["vdsat"]), 1e9))


if __name__ == "__main__":
    unittest.main()
