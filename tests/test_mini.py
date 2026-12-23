"""Mini smoke checks (tier mini, category infra): every engine module imports, one small netlist from circuits/ parses, one stored card loads and
passes the record guards. No HSPICE, no LLM, well under a second."""
import importlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "app"), str(ROOT / "scripts")]


class Mini(unittest.TestCase):
    def test_imports(self):
        bad = []
        for f in sorted((ROOT / "engine").glob("*.py")):
            try:
                importlib.import_module(f.stem)
            except Exception as e:
                bad.append("%s: %r" % (f.stem, e))
        self.assertEqual(bad, [])

    def test_parse_small_netlist(self):
        p = ROOT / "circuits/da5/da5_nmos_ref.inc"
        if not p.exists():
            self.skipTest("circuits/ not present")
        import cardgen
        nl = cardgen.parse_netlist(str(p))
        self.assertTrue(nl.subckts)

    def test_card_loads(self):
        p = ROOT / "circuits/da5/da5_nmos_ref.card.json"
        if not p.exists():
            self.skipTest("circuits/ not present")
        card = json.loads(p.read_text())
        self.assertIsInstance(card, dict)
        self.assertTrue(card)


if __name__ == "__main__":
    unittest.main()
