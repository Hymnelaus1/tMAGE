"""S1 tests (layer 1): engine/tech.py, handoff.lib_line, provenance.set_temp, sim.lis_problems no-MOSFET, cardgen.generate_card record guards."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from common import ROOT, stats, TestCase

import tech
import handoff
import provenance
import sim

CATALOG = json.loads((ROOT / "config/catalog.json").read_text())


class Records(TestCase):
    def test_every_record_loads_and_is_complete(self):
        ids = tech.ids()
        self.assertGreaterEqual(len(ids), 5)
        for tid in ids:
            with self.subTest(tech=tid):
                r = tech.require(tid)
                self.assertEqual(r["id"], tid)
                for k in ("vdd", "temp_nom", "pdk", "lib_lines", "devices"):
                    self.assertIn(k, r)
                self.assertGreater(float(r["vdd"]), 0)
                self.assertIn("TT", r["lib_lines"])
                self.assertTrue(tech.lib_lines(r, "TT"))
                self.assertIn(r.get("device_style"), ("m", "x"))
                for role, rx in r["devices"].items():
                    re.compile(rx)                      # every device regex compiles
                if r["device_style"] == "x":
                    re.compile(r["inner_element"])      # wrapper technologies name their inner element
                for lines in r["lib_lines"].values():
                    for ln in lines:
                        self.assertRegex(ln, r"^\.(lib|inc|include|option|param)\s", ln)
                self.assertNotIn("{pdk}", "\n".join(tech.lib_lines(r, "TT")))

    def test_the_expected_technologies(self):
        self.assertEqual(set(tech.ids()), {"saed90", "gf180", "gf180_05v0", "sky130", "ihp", "ptm130"})

    def test_unknown_id(self):
        self.assertIsNone(tech.load("nope"))
        with self.assertRaises(tech.TechError) as c:
            tech.require("nope")
        self.assertIn("nope", str(c.exception))

    def test_id_with_path_characters_is_not_loaded(self):
        for bad in ("../catalog", "", "saed90/../gf180x"):
            with self.subTest(bad=bad):
                r = tech.load(bad)
                self.assertTrue(r is None or r.get("id") != "")   # must not crash; (see test_path_traversal for the finding)

    def test_path_traversal_id_reads_outside_tech_dir(self):
        # tech.load("../catalog") reads config/catalog.json as a record (no id check): a record with no `id` field
        r = tech.load("../catalog")
        self.assertIsNone(r, "load() returned a file from outside config/tech")
        for bad in ("..", "a/b", "a\\b", "x..y", "/etc/passwd", "saed90\n", "sa ed", None, 5):
            with self.subTest(bad=bad):
                self.assertIsNone(tech.load(bad))
        for good in ("saed90", "gf180"):
            self.assertEqual(tech.load(good)["id"], good)

    def test_catalog_fallback_when_no_record(self):
        cat = {"technologies": [{"id": "zz", "label": "Z", "vdd": 1.8, "pdk": "/p/", "corners": ["TT", "SS"], "lib_file": "a/b.lib", "lib_section": "{corner}_X"}]}
        r = tech.load("zz", cat)
        self.assertEqual(r["vdd"], 1.8)
        self.assertEqual(tech.lib_lines(r, "ss"), [".lib '/p/a/b.lib' SS_X"])
        r2 = tech.load("zz", {"technologies": [{"id": "zz", "inc": ".inc 'x.inc'"}]})
        self.assertEqual(tech.lib_lines(r2, "TT"), [".inc 'x.inc'"])
        self.assertIsNone(tech.load("zz", {"technologies": []}))
        self.assertIsNone(tech.load("zz", {}))


class VddTemp(TestCase):
    def test_vdd_user_wins(self):
        self.assertEqual(tech.vdd_of({"vdd": 1.2}, "3.3"), 3.3)
        self.assertEqual(tech.vdd_of({"vdd": 1.2}, 1.8), 1.8)

    def test_vdd_from_record(self):
        self.assertEqual(tech.vdd_of({"vdd": 1.5}), 1.5)
        self.assertEqual(tech.vdd_of({"vdd": "1.5"}, ""), 1.5)

    def test_missing_vdd_raises_no_silent_1_2(self):
        for rec in ({}, {"vdd": None}, {"vdd": 0}, {"vdd": ""}, {"vdd": "abc"}, None):
            with self.subTest(rec=rec):
                with self.assertRaises(tech.TechError):
                    tech.vdd_of(rec)
                with self.assertRaises(tech.TechError):
                    tech.vdd_of(rec, None)

    def test_user_garbage_falls_through_to_record(self):
        self.assertEqual(tech.vdd_of({"vdd": 2.5}, "abc"), 2.5)
        self.assertEqual(tech.vdd_of({"vdd": 2.5}, 0), 2.5)

    def test_negative_vdd_accepted_as_given(self):
        # documented behaviour: only None/""/0 are "not given"; a negative supply is the caller's business
        self.assertEqual(tech.vdd_of({"vdd": -1.0}), -1.0)

    def test_temp_nom(self):
        self.assertEqual(tech.temp_nom({"temp_nom": 27}), 27.0)
        self.assertEqual(tech.temp_nom({"temp_nom": 0}), 0.0)          # 0 C is a value, not "missing"
        self.assertEqual(tech.temp_nom({"temp_nom": -40}), -40.0)
        for rec in ({}, {"temp_nom": None}, None):
            with self.subTest(rec=rec):
                with self.assertRaises(tech.TechError):
                    tech.temp_nom(rec)

    def test_each_record_temp_matches_its_file(self):
        self.assertEqual(tech.temp_nom(tech.require("saed90")), 25.0)
        self.assertEqual(tech.temp_nom(tech.require("ihp")), 27.0)
        self.assertEqual(tech.temp_nom(tech.require("gf180")), 25.0)


class LibLines(TestCase):
    REC = {"id": "x", "pdk": "/root/pdk/", "temp_nom": 27, "lib_lines": {"TT": [".include '{pdk}/a.inc'", ".lib '{pdk}/b.lib' typ"], "ss": [".lib '{pdk}/b.lib' ss"]},
           "extra_libs": {"TT": [".lib '{pdk}/b.lib' BJT"]}, "extra_libs_if": r"\bQP\b"}

    def test_pdk_substitution_and_trailing_slash(self):
        self.assertEqual(tech.lib_lines(self.REC, "TT"), [".include '/root/pdk/a.inc'", ".lib '/root/pdk/b.lib' typ"])

    def test_pdk_override_wins(self):
        self.assertEqual(tech.lib_lines(self.REC, "TT", "/other//")[0], ".include '/other/a.inc'")

    def test_empty_pdk_leaves_root_path(self):
        r = dict(self.REC, pdk="")
        self.assertEqual(tech.lib_lines(r, "TT")[0], ".include '/a.inc'")   # documented: empty pdk is not an error (absolute path from "")

    def test_corner_case_insensitive(self):
        self.assertEqual(tech.lib_lines(self.REC, "SS"), [".lib '/root/pdk/b.lib' ss"])
        self.assertEqual(tech.lib_lines(self.REC, "tt"), tech.lib_lines(self.REC, "TT"))

    def test_corner_missing_gives_empty_then_clear_error(self):
        self.assertEqual(tech.lib_lines(self.REC, "FF"), [])
        with self.assertRaises(tech.TechError) as c:
            tech.deck_header(self.REC, "FF")
        self.assertIn("no library line for corner 'FF'", str(c.exception))
        self.assertIn("config/tech/x.json", str(c.exception))

    def test_sky130_and_ptm_have_only_tt(self):
        for tid in ("sky130", "ptm130"):
            with self.subTest(tech=tid):
                r = tech.require(tid)
                if set(k.upper() for k in r["lib_lines"]) == {"TT"}:
                    with self.assertRaises(tech.TechError):
                        tech.deck_header(r, "SS")

    def test_deck_header_temp(self):
        h = tech.deck_header(self.REC, "TT")
        self.assertTrue(h.endswith(".temp 27\n"))
        self.assertTrue(tech.deck_header(self.REC, "TT", temp=-40).endswith(".temp -40\n"))
        self.assertTrue(tech.deck_header(self.REC, "TT", temp=0).endswith(".temp 0\n"))   # 0 is not "missing"
        self.assertTrue(tech.deck_header(self.REC, "TT", temp=27.5).endswith(".temp 27.5\n"))

    def test_deck_header_without_temp_nom_raises(self):
        r = dict(self.REC)
        del r["temp_nom"]
        with self.assertRaises(tech.TechError):
            tech.deck_header(r, "TT")

    def test_extra_libs_only_when_dut_matches(self):
        self.assertEqual(tech.extra_lines(self.REC, "TT", "xq1 a b c QN"), [])
        self.assertEqual(tech.extra_lines(self.REC, "TT", "xq1 a b c QP"), [".lib '/root/pdk/b.lib' BJT"])
        self.assertEqual(tech.extra_lines(self.REC, "SS", "QP"), [])      # corner without extras
        self.assertEqual(tech.extra_lines(dict(self.REC, extra_libs_if=None), "TT", ""), [".lib '/root/pdk/b.lib' BJT"])   # no condition: always

    def test_saed90_extra_bjt_only_with_pnp(self):
        r = tech.require("saed90")
        self.assertEqual(tech.extra_lines(r, "TT", "VPNP"), [])           # TT_12 already has BJT_12
        self.assertEqual(len(tech.extra_lines(r, "FF", "m1 a b c d n12\nq1 VPNP")), 1)
        self.assertEqual(tech.extra_lines(r, "FF", "m1 a b c d n12"), [])
        self.assertEqual(tech.extra_lines(r, "FF", "xVPNPx"), [])        # word boundary

    def test_context_lib_line_forms(self):
        self.assertEqual(tech.context_lib_line({"pdk": "/p", "lib_lines": {"TT": [".lib '{pdk}/x.lib' TT_12"]}}, "TT"), "/p/x.lib TT_12")
        self.assertEqual(tech.context_lib_line({"pdk": "/p", "lib_lines": {"TT": [".lib \"{pdk}/x.lib\" TT_12"]}}, "TT"), "/p/x.lib TT_12")
        two = tech.context_lib_line(self.REC, "TT")
        self.assertEqual(two, ".include '/root/pdk/a.inc'\n.lib '/root/pdk/b.lib' typ")
        self.assertEqual(tech.context_lib_line(self.REC, "FF"), "")
        # a single .inc line stays as it is
        self.assertEqual(tech.context_lib_line({"pdk": "/p", "lib_lines": {"TT": [".inc '{pdk}/m.inc'"]}}, "TT"), ".inc '/p/m.inc'")

    def test_lib_files(self):
        self.assertEqual(tech.lib_files(self.REC, "TT"), ["/root/pdk/a.inc", "/root/pdk/b.lib"])

    def test_role_of_model(self):
        r = tech.require("gf180")
        self.assertEqual(tech.role_of_model(r, "nmos_3p3"), "nmos")
        self.assertEqual(tech.role_of_model(r, "PMOS_3P3"), "pmos")      # case-insensitive
        self.assertEqual(tech.role_of_model(r, "nmos_6p0"), "nmos_hvt")
        self.assertIsNone(tech.role_of_model(r, "n12"))
        self.assertIsNone(tech.role_of_model(r, "nmos_3p3x"))            # anchored regex
        self.assertIsNone(tech.role_of_model({"devices": {"a": "("}}, "q"))   # bad regex is skipped, not raised


class Saed90Identity(TestCase):
    """SAED90 record lines equal the old catalog lines byte for byte."""

    def setUp(self):
        self.cat = next(t for t in CATALOG["technologies"] if t["id"] == "saed90")
        self.rec = tech.require("saed90")

    def old_line(self, corner):   # the pre-S1 handoff.lib_line formula (tag tech-S0)
        return f"{self.cat['pdk'].rstrip('/')}/{self.cat['lib_file']} {self.cat['lib_section'].format(corner=corner.upper())}"

    def test_context_lines_all_corners(self):
        for c in self.cat["corners"]:
            with self.subTest(corner=c):
                self.assertEqual(handoff.lib_line({"id": "saed90", "pdk": self.cat["pdk"]}, c), self.old_line(c))
                self.assertEqual(tech.context_lib_line(self.rec, c), self.old_line(c))

    def test_pdk_trailing_slash_and_override_like_old(self):
        self.assertEqual(handoff.lib_line({"id": "saed90", "pdk": self.cat["pdk"] + "/"}, "tt"), self.old_line("TT"))
        self.assertEqual(handoff.lib_line({"id": "saed90", "pdk": "/q/pdk/"}, "SS"), "/q/pdk/hspice/SAED90nm.lib SS_12")

    def test_empty_pdk_uses_record_pdk(self):
        self.assertEqual(handoff.lib_line({"id": "saed90", "pdk": ""}, "TT"), self.old_line("TT"))

    def test_deck_lines_equal_old_hardcoded_line(self):
        self.assertEqual(tech.lib_lines(self.rec, "TT"), [".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"])
        self.assertEqual(tech.deck_header(self.rec, "TT"), ".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12\n.temp 25\n")

    def test_catalog_conversion_equals_record(self):
        conv = tech._from_catalog("saed90")
        for c in self.cat["corners"]:
            self.assertEqual(tech.lib_lines(conv, c), tech.lib_lines(self.rec, c))

    def test_corner_set_equal(self):
        self.assertEqual({k.upper() for k in self.rec["lib_lines"]}, {c.upper() for c in self.cat["corners"]})

    def test_extra_libs_equal_catalog(self):
        for c in ("FF", "SS", "FS", "SF"):
            ex = tech.extra_lines(self.rec, c, "xx VPNP")
            self.assertEqual(ex, [f".lib '{self.cat['pdk']}/{self.cat['lib_file']}' {b}" for b in self.cat["extra_libs"]])

    def test_unknown_tech_in_handoff(self):
        self.assertEqual(handoff.lib_line({"id": "doesnotexist"}, "TT"), "")

    def test_other_tech_lines_come_from_record(self):
        self.assertEqual(handoff.lib_line({"id": "gf180", "pdk": ""}, "TT"),
                         ".include '~/pdks/gf180/pr/models/ngspice/design.ngspice'\n.lib '~/pdks/gf180/pr/models/ngspice/sm141064.ngspice' typical")


class SetTemp(TestCase):
    def tearDown(self):
        provenance.set_temp(25)

    def test_default_is_25(self):
        provenance.set_temp(25)
        self.assertEqual(provenance.TEMP_C, 25)
        self.assertIn("25 °C", provenance.SYSTEMATIC_LABEL)

    def test_from_temp_nom(self):
        for rec_id, want in (("ihp", 27), ("saed90", 25), ("gf180", 25)):
            with self.subTest(tech=rec_id):
                provenance.set_temp(tech.temp_nom(tech.require(rec_id)))
                self.assertEqual(provenance.TEMP_C, want)
                self.assertIsInstance(provenance.TEMP_C, int)
                self.assertTrue(provenance.SYSTEMATIC_LABEL.endswith(f"TT, {want} °C"))

    def test_fractional_negative_zero(self):
        provenance.set_temp(27.5)
        self.assertEqual(provenance.TEMP_C, 27.5)
        self.assertIn("27.5 °C", provenance.SYSTEMATIC_LABEL)
        provenance.set_temp(-40)
        self.assertEqual(provenance.TEMP_C, -40)
        provenance.set_temp(0.0)
        self.assertEqual(provenance.TEMP_C, 0)
        self.assertIn("TT, 0 °C", provenance.SYSTEMATIC_LABEL)

    def test_string_number_accepted_none_rejected(self):
        provenance.set_temp("27")
        self.assertEqual(provenance.TEMP_C, 27)
        with self.assertRaises((TypeError, ValueError)):
            provenance.set_temp(None)
        self.assertEqual(provenance.TEMP_C, 27)   # a failed call must not change the state

    def test_label_not_stale_after_failed_call(self):
        provenance.set_temp(30)
        try:
            provenance.set_temp("x")
        except ValueError:
            pass
        self.assertIn("30 °C", provenance.SYSTEMATIC_LABEL)


class NoMosfet(TestCase):
    def _run(self, lis, sp, device_rx=None):
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            (wd / "t.lis").write_text(lis)
            if sp is not None:
                (wd / "t.sp").write_text(sp)
            return sim.lis_problems(wd, "t", device_rx)

    def has(self, prob):
        return any(e.startswith("no MOSFET") for e in prob["errors"])

    def test_fires_with_m_element(self):
        self.assertTrue(self.has(self._run(stats(0), "* d\nM1 d g s b nch w=1u l=1u\n.end\n")))

    def test_fires_with_x_wrapper(self):
        self.assertTrue(self.has(self._run(stats(0), "* d\nXm1 d g s b sg13_lv_nmos w=1u\n.end\n")))
        self.assertTrue(self.has(self._run(stats(0), "* d\nXm1 d g s b nmos_3p3 w=1u\n.end\n")))
        self.assertTrue(self.has(self._run(stats(0), "* d\nXm1 d g s b n12 w=1u\n.end\n")))   # ^[np]\d

    def test_does_not_fire_when_mosfets_present(self):
        self.assertFalse(self.has(self._run(stats(5), "M1 d g s b nch w=1u l=1u\n")))

    def test_passive_only_deck(self):
        self.assertFalse(self.has(self._run(stats(0), "* rc\nR1 a b 1k\nC1 b 0 1p\nV1 a 0 1\nL1 b c 1n\nXr a b myres\n.end\n")))

    def test_comment_and_directive_lines_do_not_count(self):
        sp = "* M1 d g s b nch\n.subckt foo a b\n+ M2 d g s b nch\n.ends\nR1 a b 1k\n"
        self.assertFalse(self.has(self._run(stats(0), sp)))

    def test_inline_dollar_comment_is_cut(self):
        self.assertFalse(self.has(self._run(stats(0), "R1 a b 1k $ M1 d g s b nch\n")))

    def test_short_m_line_not_a_transistor(self):
        self.assertFalse(self.has(self._run(stats(0), "M1 a b c\n")))   # fewer than 6 tokens

    def test_no_stats_line_no_error(self):
        self.assertFalse(self.has(self._run("no statistics here", "M1 d g s b nch w=1u l=1u\n")))

    def test_max_over_several_stat_blocks(self):
        self.assertFalse(self.has(self._run(stats(0) + stats(3), "M1 d g s b nch w=1u l=1u\n")))
        self.assertTrue(self.has(self._run(stats(0) + stats(0), "M1 d g s b nch w=1u l=1u\n")))

    def test_deck_file_missing(self):
        self.assertFalse(self.has(self._run(stats(0), None)))

    def test_device_rx_from_record(self):
        sp = "Xq a b c d weirdname w=1u\n"
        self.assertFalse(self.has(self._run(stats(0), sp)))
        self.assertTrue(self.has(self._run(stats(0), sp, ["^weirdname$"])))

    def test_x_subckt_name_heuristic_false_positive(self):
        # DOCUMENTED LIMIT: the X-line heuristic looks at the sub-circuit NAME (mos|fet|nch|pch|^[np]\d); a macro-model named
        # like that but containing no transistor still fires when '# mosfets = 0' -- which is then correct, as the lis says 0.
        self.assertTrue(self.has(self._run(stats(0), "X1 a b c opamp_mosfet_bias\n")))

    def test_errors_listed_after_hspice_errors_and_other_fields(self):
        p = self._run(stats(0) + "\n **error** bad thing\n", "M1 d g s b nch w=1u l=1u\n")
        self.assertEqual(len(p["errors"]), 2)
        self.assertTrue(p["errors"][-1].startswith("no MOSFET"))
        self.assertEqual(p["license"], "")

    def test_no_lis(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(sim.lis_problems(td, "zz")["errors"], ["output (.lis) was not created"])

    def test_rc_nonzero_reported(self):
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            (wd / "t.lis").write_text(stats(3))
            (wd / "t.sim.json").write_text(json.dumps({"rc": 7, "stdout": "boom"}))
            self.assertIn("exited with code 7", sim.lis_problems(wd, "t")["errors"][0])

    def test_message_text(self):
        p = self._run(stats(0), "M1 d g s b nch w=1u l=1u\n")
        self.assertIn("# mosfets = 0", p["errors"][0])
        self.assertIn("HSPICE-converted copy", p["errors"][0])

    def test_deck_has_transistors_direct(self):
        self.assertTrue(sim.deck_has_transistors("m1 d g s b nch\n"))
        self.assertFalse(sim.deck_has_transistors("+ m1 d g s b nch w=1\n.model nch nmos\n"))
        self.assertFalse(sim.deck_has_transistors(""))


class CardgenRecordGuards(TestCase):
    """generate_card refuses to run without a vdd / corner / temperature (checked before any file is opened)."""

    def _call(self, rec, **kw):
        import cardgen
        return cardgen.generate_card("/nonexistent/x.sp", tech_rec=rec, **kw)

    def test_no_vdd_in_record_or_call(self):
        with self.assertRaises(ValueError) as c:
            self._call({"id": "t", "lib_lines": {"TT": [".lib 'x' TT"]}, "temp_nom": 25})
        self.assertIn("VDD is not given", str(c.exception))

    def test_missing_corner(self):
        with self.assertRaises(ValueError) as c:
            self._call(dict(tech.require("sky130")), corner="SS", vdd=1.8)
        self.assertIn("no library line for corner 'SS'", str(c.exception))

    def test_missing_temp_nom(self):
        with self.assertRaises(ValueError) as c:
            self._call({"id": "t", "vdd": 1.0, "lib_lines": {"TT": [".lib 'x' TT"]}})
        self.assertIn("nominal temperature", str(c.exception))


if __name__ == "__main__":
    unittest.main()
