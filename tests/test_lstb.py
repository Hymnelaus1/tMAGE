"""WP08b: stb_loop deck and report rows (no HSPICE). Written, run at the milestone."""
import unittest

from common import *   # noqa: F401,F403  (puts engine/ on sys.path)
import methods as M
import report as RP

CARD = {"pins": ["vinp", "vinn", "vout", "vdd", "vss"], "roles": {"vinp": "input_pos", "vinn": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg"},
        "bias": {"vcm": 0.6, "cl": 1e-12, "vdd": 1.2}}


class StbLoop(unittest.TestCase):
    def test_deck(self):
        body, meas = M.build_stb_loop(CARD, "ota", {"vcm": 0.6, "vdd": 1.2, "cl": 1e-12, "flo": 1e-3, "servo": True})
        self.assertIn("vbrk_d out_d inn_d 0", body)
        self.assertIn(".lstb mode=single vsource=vbrk_d", body)
        self.assertNotIn("lfb_d", body)
        for k in ("loop_t0_db", "loop_ugf", "loop_pm"):
            self.assertIn(k, meas)

    def test_report_rows_info_only(self):
        ex = {"stb_loop": {"status": "measured", "measures": {"loop_t0_db": 84.0, "loop_ugf": 4e7, "loop_pm": 82.0, "vcm": 0.4, "vout_dc": 0.4}}}
        rows = [r for r in RP.extra_rows(ex) if r["test"] == "stb_loop"]
        self.assertEqual([r["code"] for r in rows], ["loop_t0_db", "loop_ugf", "loop_pm"])
        self.assertTrue(all(r["status"] == "info" for r in rows))

    def test_absent_key_adds_nothing(self):
        self.assertFalse([r for r in RP.extra_rows({"noise": {}}) if r["test"] == "stb_loop"])


if __name__ == "__main__":
    unittest.main()
