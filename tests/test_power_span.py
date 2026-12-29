"""power_area counts the full supply span (VDD - VSS): dual supply and VSS = 0 cases. Allen & Holberg 2e Eq. 5.2-47 (Pdiss = (VDD + |VSS|) I). Deck text only, no HSPICE."""
import copy
import json
import re

from common import ROOT, TestCase

import methods as M

BASE = ROOT / "validation/tech/baseline"


def power_meas(c):
    (body, meas), p = M.build("power_area", c, c["subckt"], {})
    return meas


class PowerSpan(TestCase):
    def setUp(self):
        self.c = json.loads((BASE / "DA90_golden.card.json").read_text())

    def test_vss_zero_is_vdd_times_current(self):
        c = copy.deepcopy(self.c)
        c["bias"]["vss"] = 0.0
        vdd = c["bias"]["vdd"]
        m = re.search(r"param='isup\*([0-9.eE+-]+)'", power_meas(c))
        self.assertAlmostEqual(float(m.group(1)), vdd, places=9)

    def test_dual_supply_counts_both_rails(self):
        c = copy.deepcopy(self.c)
        c["bias"]["vdd"], c["bias"]["vss"] = 1.8, -1.8
        c.pop("vss_ground", None)
        m = re.search(r"param='isup\*([0-9.eE+-]+)'", power_meas(c))
        self.assertAlmostEqual(float(m.group(1)), 3.6, places=9)


class PowerBoundary(TestCase):
    """WP4: power = current through the circuit's supply pin; bias sources tMAGE adds on the supply side are fed from vddb_d (power_bias_ext); total = both."""

    def setUp(self):
        self.c = json.loads((BASE / "DAI90.card.json").read_text())   # bias_current pin; direction "source" = NMOS-diode reference fed from the supply
        self.c["bias_current_dir"] = "source"
        self.c.pop("bias_current_dirs", None)

    def deck(self, test, c=None):
        c = c or self.c
        return M.build(test, c, c["subckt"], {})[0]

    def test_supply_side_source_is_outside_power(self):
        body, meas = self.deck("power_area")
        self.assertRegex(body, r"(?m)^ib_\S+ vddb_d ib_\S+ dc ")
        self.assertNotRegex(body, r"(?m)^ib_\S+ vdd_d ")
        self.assertRegex(body, r"(?m)^vddb_d vddb_d 0 dc ")
        self.assertIn("isup find par('abs(i(vdd_d))')", meas)
        self.assertIn("isup_ext find par('abs(i(vddb_d))')", meas)
        self.assertIn(".meas dc power_total param='power+power_bias_ext'", meas)

    def test_rejection_decks_keep_the_source_on_the_rippled_supply(self):
        for t in ("cmrr", "psrr"):
            body = self.deck(t)[0]
            self.assertNotIn("vddb", body)
            self.assertRegex(body, r"(?m)^ib_\S+ vdd_\S+ ib_")

    def test_sink_source_stays_in_power(self):
        c = copy.deepcopy(self.c)
        c["bias_current_dir"] = "sink"
        body, meas = self.deck("power_area", c)
        self.assertNotIn("vddb", body + meas)
        self.assertNotIn("power_total", meas)

    def test_combined_export(self):
        import combined
        b = combined.build(self.c, self.c["subckt"])
        lines = b["tb1"] + b["common"]
        self.assertTrue(any(re.match(r"ib_\S+_d vddb_d ", x) for x in lines))
        self.assertTrue(any(x.startswith("vddb_d ") for x in lines))

    def test_spec_note_and_textbook_say_which_row(self):
        import specs
        import textbook
        m = {"power": 1e-4, "power_bias_ext": 5e-5, "power_total": 1.5e-4}
        row = specs.evaluate({"power_uw_max": 120}, m)["rows"][0]
        self.assertEqual((row["status"], row["value"]), ("pass", 1e-4))
        self.assertIn("150 uW", row["note"])
        self.assertNotIn("note", specs.evaluate({"power_uw_max": 120}, {"power": 1e-4})["rows"][0])
        self.assertTrue(textbook.compare({"power_w": 1.5e-4, "ref_branch": True}, m)[0]["ok"])
        self.assertTrue(textbook.compare({"power_w": 1e-4, "ref_branch": False}, m)[0]["ok"])

    def test_report_three_rows_only_when_external(self):
        import report as RP
        from test_report import INP
        one = RP.render(RP.build(json.loads(json.dumps(INP))))
        self.assertNotIn("external bias", one)
        inp = json.loads(json.dumps(INP))
        ext = {"power": 1e-4, "power_bias_ext": 5e-5, "power_total": 1.5e-4}
        inp["metrics"].update(ext)
        inp["tests"]["power_area"] = {"measures": ext, "warnings": []}
        md = RP.render(RP.build(inp))
        for text in ("| Power, circuit (power) | 100 |", "| Power, external bias sources (power_bias_ext) | 50 |", "| Power, total (power_total) | 150 |",
                     RP.POWER_NOTE, "circuit 100 µW, external bias 50 µW, total 150 µW"):
            self.assertIn(text, md)
