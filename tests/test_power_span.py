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
