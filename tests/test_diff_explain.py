"""validation/diag/diff_explain.py: classes of metric and deck differences, Golden90 regression flag, exit code. Synthetic records, no HSPICE."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from common import ROOT, TestCase

sys.path.insert(0, str(ROOT / "validation/diag"))
import diff_explain as D


def rec(name, ac=None, cm=None, pw=None, status="measured"):
    t = {"ac_loop": {"status": status, "measures": ac or {}}}
    if cm is not None: t["cmrr"] = {"status": "measured", "measures": cm}
    if pw is not None: t["power_area"] = {"status": "measured", "measures": pw}
    return {"name": name, "tests": t}


def tree(root, recs, decks=None, vss=0.0):
    """Write a regress27-like tree under root: nollm/<name>.record.json, nollm/<name>/card.json, optional decks {name: {relpath: text}}."""
    base = Path(root) / "nollm"; base.mkdir(parents=True)
    for r in recs:
        n = r["name"]; tag = n.replace("/", "_")
        (base / (tag + ".record.json")).write_text(json.dumps(r))
        (base / tag).mkdir()
        (base / tag / "card.json").write_text(json.dumps({"bias": {"vss": vss}}))
        for rel, txt in ((decks or {}).get(n) or {}).items():
            p = base / tag / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(txt)
    return Path(root)


def cmp(old, new, **kw):
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        ra = tree(Path(a) / "x", old, kw.get("old_decks")); rb = tree(Path(b) / "x", new, kw.get("new_decks"), kw.get("vss", 0.0))
        return D.build(ra, rb)


def classes(R):
    return {(r["test"], r["metric"]): r["cls"] for r in R["metrics"]}


class MetricClasses(TestCase):
    def test_identical_has_no_difference(self):
        r = rec("c1", {"gain": 40.0, "bw": 1e6})
        R = cmp([r], [r])
        self.assertEqual((R["n_metric_diffs"], R["n_unexplained"], R["ok"]), (0, 0, True))

    def test_gain_up_and_bw_follow(self):
        R = cmp([rec("c1", {"gain": 40.0, "bw": 1e6})], [rec("c1", {"gain": 40.2, "bw": 1.1e6})])
        c = classes(R)
        self.assertEqual(c[("ac_loop", "gain")], D.C_GAIN)
        self.assertEqual(c[("ac_loop", "bw")], D.C_BW)
        self.assertTrue(R["ok"])

    def test_gain_down_is_unexplained(self):
        R = cmp([rec("c1", {"gain": 40.0})], [rec("c1", {"gain": 39.0})])
        self.assertEqual(classes(R)[("ac_loop", "gain")], D.C_UNX)
        self.assertFalse(R["ok"])

    def test_bw_change_without_gain_change_unexplained(self):
        R = cmp([rec("c1", {"gain": 40.0, "bw": 1e6})], [rec("c1", {"gain": 40.0, "bw": 2e6})])
        self.assertEqual(classes(R)[("ac_loop", "bw")], D.C_UNX)

    def test_cmrr_psrr_gain_like(self):
        R = cmp([rec("c1", {}, cm={"ad_db": 30, "cmrr": 60})], [rec("c1", {}, cm={"ad_db": 30.1, "cmrr": 59})])
        c = classes(R)
        self.assertEqual(c[("cmrr", "ad_db")], D.C_GAIN)
        self.assertEqual(c[("cmrr", "cmrr")], D.C_UNX)

    def test_pm_unwrap_sign_and_360(self):
        R = cmp([rec("c1", {"ph": 120.0, "phase_margin": 300.0}), rec("c2", {"phase_margin": 60.0})],
                [rec("c1", {"ph": -240.0, "phase_margin": -60.0}), rec("c2", {"phase_margin": 50.0})])
        rows = {(r["circuit"], r["metric"]): r["cls"] for r in R["metrics"]}
        self.assertEqual(rows[("c1", "ph")], D.C_PM)
        self.assertEqual(rows[("c1", "phase_margin")], D.C_PM)
        self.assertEqual(rows[("c2", "phase_margin")], D.C_UNX)

    def test_power_span_needs_vss(self):
        o, n = [rec("c1", pw={"power": 1e-4, "isup": 1e-4})], [rec("c1", pw={"power": 2e-4, "isup": 1e-4})]
        self.assertEqual(classes(cmp(o, n, vss=-0.6))[("power_area", "power")], D.C_PWR)
        self.assertEqual(classes(cmp(o, n, vss=0.0))[("power_area", "power")], D.C_UNX)

    def test_new_field_informational_missing_field_fails(self):
        R = cmp([rec("c1", {"gain": 40.0, "old_only": 1.0})], [rec("c1", {"gain": 40.0, "gain_x10": 40.0})])
        c = classes(R)
        self.assertEqual(c[("ac_loop", "gain_x10")], D.C_NEW)
        self.assertEqual(c[("ac_loop", "old_only")], D.C_UNX)

    def test_status_change_unexplained(self):
        R = cmp([rec("c1", {"gain": 40.0})], [rec("c1", {"gain": 40.0}, status="failed")])
        self.assertFalse(R["ok"])

    def test_circuit_missing_in_new_fails(self):
        R = cmp([rec("da/saed90", {"gain": 40.0})], [])
        self.assertEqual(R["only_in_ref"], ["da/saed90"]); self.assertFalse(R["ok"])

    def test_ac_deck_required_when_decks_exist(self):
        old = {"c1": {"work/cand0/ac.sp": ".ac dec 20 1 10g\n.meas ac gain find vdb(o) at=10\n"}}
        same = {"c1": {"work/cand0/ac.sp": ".ac dec 20 1 10g\n.meas ac gain find vdb(o) at=10\n"}}
        R = cmp([rec("c1", {"gain": 40.0})], [rec("c1", {"gain": 41.0})], old_decks=old, new_decks=same)
        self.assertEqual(classes(R)[("ac_loop", "gain")], D.C_UNX)
        new = {"c1": {"work/cand0/ac.sp": ".option unwrap\n.ac dec 20 1m 10g\n.meas ac gain find vdb(o) at=10\n"}}
        R = cmp([rec("c1", {"gain": 40.0})], [rec("c1", {"gain": 41.0})], old_decks=old, new_decks=new)
        self.assertEqual(classes(R)[("ac_loop", "gain")], D.C_GAIN); self.assertTrue(R["ok"])


class Golden(TestCase):
    G = {"c1": {"gain": {"golden": 36.5, "tol": 0.5}, "slewrate": {"golden": 150.0, "tol": 7.5}}}

    def run_gold(self, old, new):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ref = D.load_records(tree(Path(a) / "x", [old])); nw = D.load_records(tree(Path(b) / "x", [new]))
            D.SAED.append("c1")
            try: return D.golden_check(ref, nw, self.G)
            finally: D.SAED.remove("c1")

    def test_farther_is_regression(self):
        rows = self.run_gold(rec("c1", {"gain": 36.4}), rec("c1", {"gain": 37.2}))
        self.assertEqual([(r["metric"], r["regression"], r["within_tol_new"]) for r in rows], [("gain", True, False)])

    def test_closer_or_equal_ok_and_slew_units(self):
        o = rec("c1", {"gain": 36.0}); o["tests"]["tran_slew"] = {"measures": {"slewrate": 1.5e8}}
        n = rec("c1", {"gain": 36.4}); n["tests"]["tran_slew"] = {"measures": {"slewrate": 1.5e8}}
        rows = {r["metric"]: r for r in self.run_gold(o, n)}
        self.assertFalse(rows["gain"]["regression"]); self.assertFalse(rows["slewrate"]["regression"])
        self.assertAlmostEqual(rows["slewrate"]["new"], 150.0)

    def test_real_golden_cards_load(self):
        g = D.load_golden()
        self.assertEqual(set(g), {"DA90_golden", "TSO90", "FCO90"}); self.assertAlmostEqual(g["DA90_golden"]["gain"]["golden"], 36.4985, 3)

    def test_golden_regression_fails_exit(self):
        R = cmp([rec("TSO90", {"gain": 84.5})], [rec("TSO90", {"gain": 83.0})])
        self.assertEqual(R["n_golden_regressions"], 1)
        R2 = cmp([rec("TSO90", {"gain": 83.0})], [rec("TSO90", {"gain": 84.5})])
        self.assertEqual(R2["n_golden_regressions"], 0)


class NoiseMargin(TestCase):
    def test_small_gain_move_is_noise_and_golden_ok(self):
        # 0.0014 dB is below the default equality tolerance (no metric row), the Golden90 check still sees it
        R = cmp([rec("TSO90", {"gain": 84.1695})], [rec("TSO90", {"gain": 84.1681})])
        g = R["golden"][0]
        self.assertEqual((g["noise"], g["regression"], R["ok"]), (True, False, True))
        md = D.to_markdown(R)
        self.assertIn("ok (within noise margin)", md); self.assertIn("0.05 dB", md)

    def test_gain_move_within_margin_has_noise_class(self):
        R = cmp([rec("TSO90", {"gain": 84.17})], [rec("TSO90", {"gain": 84.14})])
        self.assertEqual(classes(R)[("ac_loop", "gain")], D.C_NOISE)
        self.assertEqual((R["n_unexplained"], R["n_golden_regressions"], R["ok"]), (0, 0, True))

    def test_larger_gain_move_is_unexplained_and_regression(self):
        R = cmp([rec("TSO90", {"gain": 84.17})], [rec("TSO90", {"gain": 83.97})])
        self.assertEqual(classes(R)[("ac_loop", "gain")], D.C_UNX)
        self.assertEqual((R["n_golden_regressions"], R["ok"]), (1, False))

    def test_margins_by_unit(self):
        self.assertEqual((D.noise_margin("acm_db", -20.0), D.noise_margin("phase_margin", 60.0)), (0.05, 0.1))
        self.assertAlmostEqual(D.noise_margin("bw", 2585.0), 25.85)


class Decks(TestCase):
    def cls(self, a, b):
        return sorted({c for c, _, _ in D.diff_deck(a, b)})

    def test_noise_is_not_a_difference(self):
        a = "* c\n.INC '/x/y/model.inc'\n.ac dec 20 1 10g $ sweep\n\n"
        b = ".inc  '/other/dir/model.inc'\n.AC DEC 20 1 10G\n"
        self.assertEqual(D.diff_deck(a, b), [])

    def test_unwrap(self):
        self.assertEqual(self.cls(".option post\n.end\n", ".option post unwrap\n.end\n"), [D.D_UNWRAP])
        self.assertEqual(self.cls(".end\n", ".option unwrap\n.end\n"), [D.D_UNWRAP])

    def test_ac_start(self):
        self.assertEqual(self.cls(".ac dec 20 1 10g\n", ".ac dec 20 1m 10g\n"), [D.D_START])
        self.assertEqual(self.cls(".ac dec 20 1 10g\n", ".ac dec 50 1 10g\n"), [D.D_OTHER])

    def test_meas_and_other(self):
        self.assertEqual(self.cls(".meas ac gain find vdb(o) at=10\n", ".meas ac gain find vdb(o) at=0.1\n.meas ac gain_x10 find vdb(o) at=1\n"), [D.D_MEAS])
        self.assertEqual(self.cls("r1 a b 1k\n", "r1 a b 2k\n"), [D.D_OTHER])

    def test_gate_dirs_and_new_file(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            (Path(a) / "x.sp").write_text(".ac dec 20 1 10g\nr1 a b 1k\n"); (Path(b) / "x.sp").write_text(".ac dec 20 1m 10g\nr1 a b 1k\n")
            (Path(b) / "n.sp").write_text("r1 a b 1k\n")
            R = D.build(Path(a), Path(b), a, b)
            cl = {r["file"]: r["classes"] for r in R["gate"]}
            self.assertEqual(cl, {"x.sp": [D.D_START], "n.sp": [D.D_NEWFILE]}); self.assertTrue(R["ok"])
            (Path(b) / "x.sp").write_text(".ac dec 20 1m 10g\nr1 a b 2k\n")
            self.assertFalse(D.build(Path(a), Path(b), a, b)["ok"])


class Cli(TestCase):
    def test_exit_codes_and_outputs(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b, tempfile.TemporaryDirectory() as o:
            ra = tree(Path(a) / "x", [rec("c1", {"gain": 40.0})]); rb = tree(Path(b) / "x", [rec("c1", {"gain": 39.0})])
            args = [str(ra), str(rb), "--md", str(Path(o) / "r.md"), "--json", str(Path(o) / "r.json")]
            self.assertEqual(D.main(args), 1)
            self.assertIn("unexplained", (Path(o) / "r.md").read_text())
            self.assertEqual(json.loads((Path(o) / "r.json").read_text())["n_unexplained"], 1)
            self.assertEqual(D.main([str(ra), str(ra)]), 0)


class V57(TestCase):
    AC0 = ".ac dec 20 1 10g\n.meas ac gain find vdb(o) at=10\n"
    AC1 = ".option unwrap\n.ac dec 20 1m 10g\n.meas ac gain find vdb(o) at=1m\n"

    def declared(self, tmp, text):
        p = Path(tmp) / "d.yaml"; p.write_text(text); return str(p)

    def test_deck_change_class_inside_margin_without_noise(self):
        o, n = [rec("c1", {"gain": 40.0, "bw": 1000.0})], [rec("c1", {"gain": 39.97, "bw": 1005.0})]
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ra = tree(Path(a) / "x", o, {"c1": {"work/cand0/ac.sp": self.AC0}}); rb = tree(Path(b) / "x", n, {"c1": {"work/cand0/ac.sp": self.AC1}})
            R = D.build(ra, rb, noise=False)
            self.assertEqual(set(classes(R).values()), {"deck_change:read_point"}); self.assertTrue(R["ok"])
            # another deck line in the circuit: the class does not apply
            (rb / "nollm/c1/work/cand0/ac.sp").write_text(self.AC1 + "r1 a b 1k\n")
            self.assertEqual(set(classes(D.build(ra, rb, noise=False)).values()), {D.C_UNX})

    def test_deck_change_keeps_the_margin_and_no_noise_without_decks(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ra = tree(Path(a) / "x", [rec("c1", {"gain": 40.0})], {"c1": {"work/cand0/ac.sp": self.AC0}})
            rb = tree(Path(b) / "x", [rec("c1", {"gain": 39.5})], {"c1": {"work/cand0/ac.sp": self.AC1}})
            self.assertEqual(classes(D.build(ra, rb))[("ac_loop", "gain")], D.C_UNX)
        self.assertEqual(classes(cmp([rec("c1", {"gain": 40.0})], [rec("c1", {"gain": 39.99})]))[("ac_loop", "gain")], D.C_NOISE)

    def test_new_meas_line_and_declared_deck_lines(self):
        self.assertEqual({c for c, _, _ in D.diff_deck(".end\n", ".meas tran t10 when v(out)=1\n.end\n")}, {D.D_NEWMEAS})
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            (Path(a) / "c__psrr.sp").write_text(".end\n"); (Path(b) / "c__psrr.sp").write_text("vss_t vss_t 0 dc 0 ac 1\n.end\n")
            self.assertFalse(D.build(Path(a), Path(b), a, b)["ok"])
            y = self.declared(b, "decks:\n  - {wp: WPx, files: ['*psrr*.sp'], lines: ['^vss_t ']}\n")
            R = D.build(Path(a), Path(b), a, b, declared=y)
            self.assertEqual(R["gate"][0]["classes"], [D.D_DECL]); self.assertTrue(R["ok"])
            (Path(a) / "c__psrr.sp").write_text("vss_t vss_t 0 dc 1\n.end\n")   # a CHANGED line is not covered without allow_change
            self.assertFalse(D.build(Path(a), Path(b), a, b, declared=y)["ok"])

    def test_declared_metric(self):
        with tempfile.TemporaryDirectory() as t:
            y = self.declared(t, "metrics:\n  - {wp: WPx, tests: [ac_loop], fields: ['bw*']}\n")
            ra = tree(Path(t) / "a", [rec("c1", {"bw": 1e6})]); rb = tree(Path(t) / "b", [rec("c1", {"bw": 2e6})])
            R = D.build(ra, rb, declared=y)
            self.assertEqual(classes(R)[("ac_loop", "bw")], "declared_change (WPx)"); self.assertTrue(R["ok"])
            with self.assertRaises(ValueError):
                D.load_declared(self.declared(t, "metrics:\n  - {wp: WPx}\n"))

    def test_shipped_declared_file_loads(self):
        D.load_declared(ROOT / "validation/diag/declared_changes/v5.7.yaml")

    def test_card_classes(self):
        old = {"notes": ["pair", "ICMR", "below", "Pin order"], "auto": {"log": ["bias sweep v=1 failed: no sweep data in x", "bias_voltage v: scanned 18 values, chose 0.5 V"]}}
        new = {"notes": ["pair", "VCM sweep bias_a: no DC convergence at 0 V", "VCM sweep bias_b: no DC convergence with x", "ICMR"],
               "auto": {"log": ["bias_voltage v: scanned 21 values, chose 0.5 V"], "icmr_not_examined_below": 0.06}}
        self.assertEqual({c[0] for c in D.card_changes(old, new)}, {D.D_CARD_NEW, D.D_ICMR})
        self.assertEqual({c[0] for c in D.card_changes({"icmr": [0.1, 1.0]}, {"icmr": [0.2, 1.0]})}, {D.D_OTHER})
        bad = dict(new, auto={"log": ["bias_voltage v: scanned 21 values, chose 0.6 V"]})   # the chosen value moved: not a restart message
        self.assertIn(D.D_OTHER, {c[0] for c in D.card_changes(old, bad)})


if __name__ == "__main__":
    unittest.main()
