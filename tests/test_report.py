"""docs/67 report: deterministic render from report_data, SI units, script-only values, LLM comments validated against the data. Layer 1."""
import json
import unittest

from common import ROOT, TestCase  # noqa: F401
import report as RP

INP = {"meta": {"name": "demo", "time": "2026-12-22 10:00:00", "version": "abc1234", "run": "/x/run", "llm": RP.SYSTEM_LABEL, "systematic_label": "systematic (no mismatch), TT, 25 °C"},
       "inputs": [{"name": "VDD", "value": "1.2 V", "source": "PDK default (config/tech/saed90.json)"}], "card": {"lines": [("Topology", "Two-stage")]},
       "tests": {"ac_loop": {"measures": {"gain": 84.1695}, "warnings": ["WARN device xm15 margin 61 mV"]}, "tran_slew": {"measures": {"sr_rise": 3.6e7, "sr_fall": 3.1e7, "sr_ratio_rise": 0.98, "sr_ratio_fall": 1.02}, "warnings": []}},
       "metrics": {"gain": 84.1695, "ugf": 41530000.0, "phase_margin": 82.86, "bw": 2585.0, "cmrr": 100.96, "psrr": 98.2, "slewrate": 3.1e7, "vos": 1.728e-05, "power": 0.0001699},
       "analyses": [{"test_id": "ac_loop", "status": "measured"}, {"test_id": "tran_slew", "status": "measured"}], "rules": {"gain": [0, 140], "ugf": [1, 1e12]},
       "decisions": [{"decision": "D3", "question": "Which step?", "default_id": "mid", "final_id": "mid", "provenance": "llm_agree", "skill_calls": [{"name": "slew_window"}], "why": "default"}],
       "diagnosis": [], "observations": [{"text": "Device xm15: VDS-VDSAT 61 mV; warning level 100 mV.", "value": "61 mV", "threshold": 100, "source": "Gray 4e p.483"}], "flags": [], "vcm_lines": [], "files": ["diagnostics.json"]}


class Units(TestCase):
    def test_si(self):
        self.assertEqual(RP.si(2.176e7, "V/s"), "21.76 V/µs")
        self.assertEqual(RP.si(41530000.0, "Hz"), "41.53 MHz")
        self.assertEqual(RP.si(1.728e-5, "V"), "17.28 µV")
        self.assertEqual(RP.si(0.0001699, "W"), "169.9 µW")
        self.assertEqual(RP.si(84.1695, "dB"), "84.17 dB")
        self.assertEqual(RP.si(None, "V"), "—")


class Render(TestCase):
    def test_byte_identical_and_no_raw_exponents(self):
        d = RP.build(INP)
        a, b = RP.render(d), RP.render(RP.build(json.loads(json.dumps(INP))))
        self.assertEqual(a, b)
        self.assertNotRegex(a, r"\d[eE][+-]\d\d")
        self.assertIn("LLM not used", a)
        self.assertIn("84.17", a)
        self.assertIn("PDK default (config/tech/saed90.json)", a)
        for n in range(0, 12):
            self.assertIn("## %d. " % n if n else "# tMAGE raporu", a) if n not in (0,) else None

    def test_raw_values_stay_in_the_data(self):
        d = RP.build(INP)
        self.assertEqual(next(r["raw"] for r in d["measurements"] if r["code"] == "ugf"), 41530000.0)

    def test_warning_cannot_be_hidden_by_comments(self):
        d = RP.build(INP)
        d["comments"] = RP.validate_comments({"genel": "Everything is fine.", "testler": {}, "gozlemler": "", "kullaniciya_sorular": []}, d)   # dropped: no item
        self.assertIn("xm15 margin 61 mV", RP.render(d))


GOOD = "Warning W1 is a risk because device xm15 has a margin of only 61 mV."


class NoExponent(TestCase):
    def test_deexp(self):
        self.assertEqual(RP.deexp("fall slew rate 3.7e+07 V/s is only 0.83x = 4.48e+07 V/s"), "fall slew rate 37 V/µs is only 0.83x = 44.8 V/µs")
        self.assertEqual(RP.deexp("cc=5e-13 F; c=2.5E-12"), "cc=500 fF; c=0.0000000000025")
        self.assertEqual(RP.deexp("run_1e5x, 12345"), "run_1e5x, 12345")

    def test_free_text_of_a_diagnosis_has_no_exponent(self):
        inp = dict(INP, diagnosis=[{"title": "t", "tests": ["tran_slew"], "kind": "FAIL", "problem": "rise slew rate 2.11e+07 V/s", "cause": "c", "options": ["o"], "source": "s", "evidence": "x=1e-9"}])
        md = RP.render(RP.build(inp))
        self.assertNotRegex(md, r"\d[eE][+-]?\d")
        self.assertIn("21.1 V/µs", md)


class StopReport(TestCase):
    """Task 3 (a): pre-check and run-error reports use the docs/67 renderer; sections that do not apply say 'not applied'."""
    def md(self):
        inp = {"meta": INP["meta"], "inputs": [{"name": "PDK / tech id", "value": "saed90", "source": "user"}], "card": {"lines": []}, "tests": {}, "metrics": {}, "analyses": [], "rules": {},
               "decisions": [], "diagnosis": [{"title": "t", "tests": ["ac_loop"], "kind": "FAIL", "problem": "p", "cause": "c", "options": ["o1", "o2"], "source": "s", "evidence": "e"}],
               "observations": [], "flags": [], "vcm_lines": [], "files": ["diagnostics.json"], "stopped": {"kind": "DUT precheck", "text": "autocard: the netlist could not be understood"}}
        return RP.render(RP.build(inp))

    def test_all_sections_present_and_not_applied_marked(self):
        md = self.md()
        for n in range(1, 12):
            self.assertIn("## %d. " % n, md)
        self.assertIn("## 0. Run stopped: DUT precheck", md)
        self.assertIn("autocard: the netlist could not be understood", md)
        self.assertEqual(md.count("Not applied |"), 6)
        self.assertIn("Not applied: no measurement (run stopped).", md)
        self.assertIn("Not applied: no check was made", md)
        self.assertIn("Not applied: the circuit card was not built.", md)
        self.assertIn("LLM not used", md)
        self.assertIn("### G1: t", md)
        self.assertNotRegex(md, r"\d[eE][+-]\d\d")

    def test_diagnose_still_reads_run_error_from_the_new_header(self):
        import re
        md = self.md()
        m = re.search(r"## (?:Run stopped by the DUT precheck|Run error|0\. Run stopped: (?:DUT precheck|run error))\n\n(.*?)(?:\n\n##|\Z)", md, re.S)
        self.assertIn("autocard", m.group(1))


class UiVdd(TestCase):
    def test_vdd_field_is_not_prefilled_and_only_typed_values_are_sent(self):
        h = (ROOT / "app/static/index.html").read_text()
        self.assertIn("vdd:'',", h)
        self.assertIn("S.vdd = ''; S.pdk = t.pdk;", h)
        self.assertIn("placeholder = 'PDK: '", h)
        self.assertIn("String(S.vdd).trim() !== '' ? {vdd:String(S.vdd).trim()} : {}", h)
        self.assertNotIn("S.vdd = String(t.vdd)", h)


class UserLabels(TestCase):
    """The project labels stay in the source; the rendered report shows 'empirical' / 'page to be checked' and no Turkish letters."""
    def test_mapping(self):
        self.assertEqual(RP.user_labels("x (deneysel); Deneysel; sayfa kontrol edilecek"), "x (empirical); Empirical; page to be checked")

    def test_legacy_report_goes_through_user_labels(self):
        import re as _re
        from pathlib import Path as _P
        src = (_P(__file__).resolve().parents[1] / "engine" / "pipeline.py").read_text()
        writes = _re.findall(r'report_legacy\.md"\)\.write_text\((.*?)\)', src)
        self.assertTrue(writes)
        for w in writes:
            self.assertTrue(w.startswith("_user_labels("), w)
        import pipeline as PL
        t = PL._user_labels("Safe VCM range: 0.4 V (the 10 % is deneysel); Allen (sayfa kontrol edilecek)")
        self.assertNotIn("deneysel", t)
        self.assertNotIn("sayfa kontrol edilecek", t)
        self.assertIn("empirical", t)
        self.assertIn("page to be checked", t)

    def test_decision_warning_line_is_english(self):
        inp = dict(INP, decisions=[{"decision": "D4:ac_loop:class", "question": "q", "default_id": "a", "final_id": "a", "provenance": "llm_rejected", "reason": "no contradicting evidence", "skill_calls": [], "why": ""}])
        md = RP.render(RP.build(inp))
        self.assertIn("Decision D4:ac_loop:class: llm_rejected", md)
        self.assertNotIn("Karar", md)

    def test_rendered_report_has_no_turkish_labels_or_letters(self):
        d = RP.build(INP)
        d["inputs"] = [{"name": "VDD", "value": "1.2 V", "source": "PDK default"}]
        d["observations"] = [{"id": "O1", "text": "x", "value": "1", "threshold": 1, "source": "Allen & Holberg (sayfa kontrol edilecek); VCM_MARGIN (deneysel)"}]
        md = RP.render(d)
        self.assertNotIn("deneysel", md)
        self.assertNotIn("sayfa kontrol edilecek", md)
        self.assertNotIn("Karar", md)
        self.assertIn("empirical", md)
        self.assertIn("page to be checked", md)
        import re
        self.assertEqual(re.findall("[çğıİöşüÇĞÖŞÜ]", md.replace("µ", "")), [])


class Comments(TestCase):
    """docs/62 (b) check 2 plus Task 2: item id, English, cause/consequence word, plain ok metrics dropped, drops counted per reason."""
    def v(self, **kw):
        rep = {"genel": "", "testler": {}, "gozlemler": "", "kullaniciya_sorular": []}
        rep.update(kw)
        return RP.validate_comments(rep, RP.build(INP))

    def test_good_sentence_kept_and_ids_exist(self):
        d = RP.build(INP)
        self.assertEqual({w["id"] for w in d["warnings"]}, {"W1"})
        self.assertEqual(d["observations"][0]["id"], "O1")
        r = self.v(genel=GOOD)
        self.assertEqual(r["genel"], GOOD)
        self.assertEqual(r["dropped"], 0)

    def test_invented_number_and_identifier_dropped(self):
        r = self.v(genel=GOOD + " W1 matters because the gain should have been 77.7 dB.", testler={"ac_loop": "W1 may shift because xm99 has a margin of 40 mV."})
        self.assertEqual(r["genel"], GOOD)
        self.assertEqual(r["testler"], {})
        self.assertEqual(r["dropped_by"], {"number": 2})

    def test_comment_on_plain_ok_metric_dropped(self):
        r = self.v(testler={"tran_slew": "The slew rate is good, so the design is safe because of it.", "ac_loop": GOOD})
        self.assertEqual(list(r["testler"]), ["ac_loop"])
        self.assertEqual(r["dropped_by"], {"no_item": 1})

    def test_item_of_another_test_dropped(self):
        r = self.v(testler={"tran_slew": GOOD})   # W1 is a warning of ac_loop
        self.assertEqual(r["testler"], {})
        self.assertEqual(r["dropped_by"], {"item_not_for_test": 1})

    def test_sentence_without_item_id_dropped(self):
        r = self.v(genel="The margin is small because the device is close to the edge.")
        self.assertEqual(r["genel"], "")
        self.assertEqual(r["dropped_by"], {"no_item": 1})

    def test_value_restating_dropped(self):
        r = self.v(genel="Warning W1 reports a margin of 61 mV on xm15.")
        self.assertEqual(r["genel"], "")
        self.assertEqual(r["dropped_by"], {"restates_value": 1})

    def test_derived_number_dropped_and_limits(self):
        r = self.v(genel="W1 matters because the difference is 15.3 dB. " + " ".join([GOOD] * 6))
        self.assertEqual(len(r["genel"].split(". ")), 4)
        self.assertEqual(r["dropped_by"], {"number": 1, "limit": 2})

    def test_question_needs_item_but_no_cause(self):
        r = self.v(kullaniciya_sorular=["Should the VCM value change for warning W1?", "Why is the VCM value like this, did the user choose it?"])
        self.assertEqual(r["kullaniciya_sorular"], ["Should the VCM value change for warning W1?"])
        self.assertEqual(r["dropped_by"], {"no_item": 1})

    def test_failed_test_and_not_ok_check_are_items(self):
        d = RP.build(dict(INP, analyses=[{"test_id": "tran_slew", "status": "failed"}]))
        d["techbrief_checks"] = [{"id": "c4", "status": "warn", "detail": "x"}, {"id": "c1", "status": "ok", "detail": "y"}]
        it = RP.items(d)
        self.assertIn("tran_slew", it)
        self.assertEqual(it["c4"], {"ac_loop", "psrr", "offset", "power_area"})
        self.assertNotIn("c1", it)
        self.assertIn("c4", RP.compact(d)["atif_yapilabilir_kimlikler"])

    def test_render_with_comments_counts_dropped_per_reason(self):
        d = RP.build(INP)
        d["comments"] = RP.validate_comments({"genel": GOOD + " The number 123.4 is made up.", "testler": {"tran_slew": "The slew value is very high."}, "gozlemler": "", "kullaniciya_sorular": []}, d)
        md = RP.render(d)
        self.assertIn("2 sentence(s) failed the check and were dropped", md)
        self.assertIn("number or name not in the data: 1", md)
        self.assertIn("not tied to a specific item", md)
        self.assertNotIn("123.4", md)

    def test_llm_failure_means_not_used(self):
        d = RP.build(INP)

        def boom(*a, **k):
            raise OSError("down")
        self.assertIsNone(RP.llm_comments(d, "u", "m", chat=boom))


if __name__ == "__main__":
    unittest.main()
