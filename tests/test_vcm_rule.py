"""v5.7 WP07b: card["vcm_source"], the report VCM row and the one-time designer-VCM question. No HSPICE."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import autocard    # noqa: E402
import docconds    # noqa: E402
import report      # noqa: E402


class Log:
    def __init__(self):
        self.lines = []

    def info(self, m, **k):
        self.lines.append(m)

    warn = info


class VcmRule(unittest.TestCase):
    def test_non_interactive_never_asks(self):
        state, lg = {}, Log()
        with mock.patch.object(autocard, "ALLOW_VCM_PROMPT", True), mock.patch.dict(os.environ, {"TMAGE_NONINTERACTIVE": "1"}), \
                mock.patch("builtins.input", side_effect=AssertionError("asked")):
            self.assertIsNone(autocard.vcm_asker(lg, state, 0.0, 1.2)(0.6, [0.3, 0.9]))
        self.assertTrue(state["skipped"])
        self.assertIn("vcm_prompt_skipped", lg.lines[0])

    def test_library_use_never_asks(self):
        self.assertFalse(autocard.vcm_prompt_on())

    def test_asks_once(self):
        for text, want in (("", None), ("0,4", 0.4), ("7", None), ("abc", None)):
            ask = autocard.vcm_asker(Log(), {}, 0.0, 1.2)
            with mock.patch.object(autocard, "vcm_prompt_on", return_value=True), mock.patch("builtins.input", return_value=text) as inp:
                self.assertEqual(ask(0.6, None), want)
                self.assertEqual(ask(0.6, None), want)
            self.assertEqual(inp.call_count, 1)

    def test_docconds_marks_testbench(self):
        ov = docconds.to_overrides({"conditions": [{"field": "vcm", "value": 0.4}], "conflicts": []})
        self.assertEqual(ov["pin_map"], {"vcm_v": 0.4, "vcm_from": "testbench"})

    def test_report_row(self):
        mid = report.vcm_row_source({"vcm_source": "script_icmr_mid"}, "script rule")
        self.assertIn("deneysel: ICMR midpoint", mid)
        self.assertIn("27/27", mid)
        adj = report.vcm_row_source({"vcm_source": "script_icmr_adjusted"}, "script rule")
        self.assertIn("script_icmr_adjusted", adj)
        self.assertIn("not the plain midpoint", adj)
        self.assertEqual(report.vcm_row_source({"vcm_source": "user_given"}, "user"), "VCM given: user (user_given)")
        self.assertTrue(report.vcm_row_source({"vcm_source": "testbench"}, "user").startswith("VCM given: testbench"))
        self.assertEqual(report.vcm_row_source({}, "user"), "user")


if __name__ == "__main__":
    unittest.main()
