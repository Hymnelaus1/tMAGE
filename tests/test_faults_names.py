"""v5.7 L3: fault-case files, EXPECTED v2 labels and score.py rule table stay consistent (no HSPICE)."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "validation/unseen_1218/faults"
NEW = ("F2r_t3_saed90", "F2r_t4_sky130", "F3b_t4_sky130")


def body(p):
    return [l.strip() for l in (ROOT / p).read_text().splitlines() if l.strip() and not l.startswith("*")]


class FaultNames(unittest.TestCase):
    man = json.loads((F / "faults.json").read_text())

    def test_files_and_names(self):
        for name, e in self.man.items():
            self.assertRegex(name, r"^F\d[a-z]?_t\d_\w+$")
            self.assertEqual(name.split("_")[0], e["fault"])
            self.assertTrue((ROOT / e["netlist"]).is_file(), name)
            self.assertTrue((F / (name + "_tb.sp")).is_file(), name)
        self.assertTrue(set(NEW) <= set(self.man))

    def test_new_cases_differ_from_parent_in_one_line(self):
        for name in NEW:
            e = self.man[name]
            a, b = body(e["parent"]), body(e["netlist"])
            self.assertEqual(len(a), len(b))
            self.assertEqual(sum(x != y for x, y in zip(a, b)), 1, name)

    def test_controls_equal_parent(self):
        for name, e in self.man.items():
            if e["fault"] == "F2":
                self.assertEqual(body(e["parent"]), body(e["netlist"]))

    def test_expected_v2_covers_new_cases(self):
        t = (F / "EXPECTED.md").read_text().split("## EXPECTED v2")[1]
        s = (ROOT / "validation/diag/score.py").read_text()
        for k in ("F2r", "F3b"):
            self.assertIn(k, t)
            self.assertIn('"%s"' % k, s)
        for name in ("F2r_t3_saed90", "F2r_t4_sky130"):
            self.assertGreater(self.man[name]["run_ibias_ua"], 0)


if __name__ == "__main__":
    unittest.main()
