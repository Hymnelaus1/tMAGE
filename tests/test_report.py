"""docs/67 report: deterministic render from report_data, SI units, script-only values, LLM comments validated against the data. Layer 1."""
import json
import unittest

from common import ROOT, TestCase  # noqa: F401
import report as RP

INP = {"meta": {"name": "demo", "time": "2026-12-22 10:00:00", "version": "abc1234", "run": "/x/run", "llm": RP.SYSTEM_LABEL, "systematic_label": "systematic (no mismatch), TT, 25 °C"},
       "inputs": [{"name": "VDD", "value": "1.2 V", "source": "PDK varsayılanı (config/tech/saed90.json)"}], "card": {"lines": [("Topoloji", "Two-stage")]},
       "tests": {"ac_loop": {"measures": {"gain": 84.1695}, "warnings": ["WARN device xm15 margin 61 mV"]}, "tran_slew": {"measures": {"sr_rise": 3.6e7, "sr_fall": 3.1e7, "sr_ratio_rise": 0.98, "sr_ratio_fall": 1.02}, "warnings": []}},
       "metrics": {"gain": 84.1695, "ugf": 41530000.0, "phase_margin": 82.86, "bw": 2585.0, "cmrr": 100.96, "psrr": 98.2, "slewrate": 3.1e7, "vos": 1.728e-05, "power": 0.0001699},
       "analyses": [{"test_id": "ac_loop", "status": "measured"}, {"test_id": "tran_slew", "status": "measured"}], "rules": {"gain": [0, 140], "ugf": [1, 1e12]},
       "decisions": [{"decision": "D3", "question": "Which step?", "default_id": "mid", "final_id": "mid", "provenance": "llm_agree", "skill_calls": [{"name": "slew_window"}], "why": "default"}],
       "diagnosis": [], "observations": [{"text": "xm15 aygıtında VDS-VDSAT 61 mV; uyarı seviyesi 100 mV.", "value": "61 mV", "threshold": 100, "source": "Gray 4e p.483"}], "flags": [], "vcm_lines": [], "files": ["diagnostics.json"]}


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
        self.assertIn("LLM kullanılmadı", a)
        self.assertIn("84.17", a)
        self.assertIn("PDK varsayılanı (config/tech/saed90.json)", a)
        for n in range(0, 12):
            self.assertIn("## %d. " % n if n else "# tMAGE raporu", a) if n not in (0,) else None

    def test_raw_values_stay_in_the_data(self):
        d = RP.build(INP)
        self.assertEqual(next(r["raw"] for r in d["measurements"] if r["code"] == "ugf"), 41530000.0)

    def test_warning_cannot_be_hidden_by_comments(self):
        d = RP.build(INP)
        d["comments"] = RP.validate_comments({"genel": "Her şey yolunda.", "testler": {}, "gozlemler": "", "kullaniciya_sorular": []}, d)
        self.assertIn("xm15 margin 61 mV", RP.render(d))


class Comments(TestCase):
    def test_invented_number_and_identifier_dropped(self):
        d = RP.build(INP)
        rep = {"genel": "Kazanç 84.17 dB ölçüldü. Kazanç 77.7 dB olmalıydı.", "testler": {"ac_loop": "xm15 payı 61 mV. xm99 payı 40 mV."}, "gozlemler": "", "kullaniciya_sorular": ["VCM kaç V olsun?", "Neden 7.77 V?"]}
        r = RP.validate_comments(rep, d)
        self.assertEqual(r["genel"], "Kazanç 84.17 dB ölçüldü.")
        self.assertEqual(r["testler"]["ac_loop"], "xm15 payı 61 mV.")
        self.assertEqual(r["kullaniciya_sorular"], ["VCM kaç V olsun?"])
        self.assertEqual(r["dropped"], 3)

    def test_derived_number_dropped_and_limits(self):
        d = RP.build(INP)
        r = RP.validate_comments({"genel": "Fark 15.3 dB. Kazanç 84.17 dB. Kazanç 84.17 dB. Kazanç 84.17 dB. Kazanç 84.17 dB. Kazanç 84.17 dB.", "testler": {}, "gozlemler": "", "kullaniciya_sorular": []}, d)
        self.assertEqual(len(r["genel"].split(". ")), 4)

    def test_render_with_comments_counts_dropped(self):
        d = RP.build(INP)
        d["comments"] = RP.validate_comments({"genel": "Kazanç 84.17 dB. Sayı 123.4 uydurma.", "testler": {"ac_loop": "Kazanç 84.17 dB."}, "gozlemler": "", "kullaniciya_sorular": []}, d)
        md = RP.render(d)
        self.assertIn("1 cümle kontrolden geçmedi ve atıldı.", md)
        self.assertNotIn("123.4", md)

    def test_llm_failure_means_not_used(self):
        d = RP.build(INP)

        def boom(*a, **k):
            raise OSError("down")
        self.assertIsNone(RP.llm_comments(d, "u", "m", chat=boom))


if __name__ == "__main__":
    unittest.main()
