"""v5.9 P5 (bias current pin that reaches a diode connection through a resistor, Razavi 2e Fig. 5.16(a) p.142). Layer 1, no HSPICE."""
from types import SimpleNamespace as NS

from common import TestCase

import cardgen as G


def mos(name, d, g, s, typ="n"):
    return NS(name=name, d=d, g=g, s=s, b="0", typ=typ)


def res(a, b):
    return {"kind": "r", "nodes": [a, b]}


class DiodeThroughResistor(TestCase):
    MOS = [mos("x5a", "8", "ib", "vss"), mos("x5b", "1", "ib", "vss")]

    def test_resistor_between_gate_and_drain(self):
        self.assertEqual([m.name for m in G.current_pin_diodes(self.MOS, [res("ib", "8")], "ib")], ["x5a"])

    def test_resistor_to_another_node_does_not_count(self):
        self.assertEqual(G.current_pin_diodes(self.MOS, [res("ib", "9")], "ib"), [])
        self.assertEqual(G.current_pin_diodes(self.MOS, [], "ib"), [])
