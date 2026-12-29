"""v5.8 topology fixes (layer 1, no HSPICE): WP2 stacked / parallel tail (M-91), WP6 MOS nulling resistor (M-86)."""
from common import ROOT, TestCase

import devclass
import methods as M
import topo as T

ROLES = {"vp": "input_pos", "vm": "input_neg", "vout": "output", "vdd": "supply_pos", "vb1": "bias_voltage", "vb2": "bias_voltage", "vb3": "bias_voltage"}


def _d(name, d, g, s, t="n"):
    return dict(name=name, type=t, d=d, g=g, s=s, b="0" if t == "n" else "vdd", w=1e-6, l=1e-7, nf=1, m=1)


def _tel(tail):
    """NMOS telescopic OTA without its tail: pair, cascodes, PMOS mirror."""
    core = [_d("m1", "x1", "vp", "tn"), _d("m2", "x2", "vm", "tn"), _d("c1", "y1", "vb1", "x1"), _d("c2", "vout", "vb1", "x2"),
            _d("p3", "y1", "y1", "z1", "p"), _d("p4", "vout", "y1", "z2", "p"), _d("p1", "z1", "z1", "vdd", "p"), _d("p2", "z2", "z1", "vdd", "p")]
    return {"roles": dict(ROLES), "auto": {"devices": core + tail}}


STACKS = [_d("ta", "tn", "vb2", "a"), _d("tb", "tn", "vb2", "b"), _d("ra", "a", "vb3", "0"), _d("rb", "b", "vb3", "0")]
MEAS = dict(vl=0.2, vh=0.8, cl=1e-12, vdd=1.8)


class StackedTail(TestCase):
    def test_parallel_stacks_sum(self):
        c = _tel(STACKS)
        t = T.classify(c)
        self.assertEqual(t["type"], "tel")
        self.assertEqual((t["tail"], t["tail_into"]), ("ra", ["ta", "tb"]))
        lines = M._slew_meas(c, MEAS, "0.3", "0.7", 1e-9)
        itail = [x for x in lines if x.startswith(".meas tran itail_r ")][0]
        self.assertIn("par('abs(i1(xdut.ta))+abs(i1(xdut.tb))')", itail)

    def test_single_stack(self):
        t = T.classify(_tel([STACKS[0], STACKS[2]]))
        self.assertEqual((t["type"], t["tail"], t["tail_into"]), ("tel", "ra", ["ta"]))

    def test_single_rail_tail_unchanged(self):
        c = _tel([_d("t0", "tn", "vb2", "0")])
        t = T.classify(c)
        self.assertEqual(t["tail"], "t0")
        self.assertNotIn("tail_into", t)
        itail = [x for x in M._slew_meas(c, MEAS, "0.3", "0.7", 1e-9) if x.startswith(".meas tran itail_r ")][0]
        self.assertIn("par('abs(i1(xdut.t0))')", itail)

    def test_off_dummy_on_tail_node_not_summed(self):
        t = T.classify(_tel([_d("t0", "tn", "vb2", "0"), _d("dm", "tn", "0", "0")]))
        self.assertNotIn("tail_into", t)

    def test_no_clean_chain_is_refused(self):
        self.assertIsNone(T.classify(_tel([_d("ta", "tn", "vb2", "a")])))                  # floating source


class NullingResistor(TestCase):
    """PMOS-input two-stage with a MOS Rz (gate on vdd) between the first-stage output x2 and the Miller capacitor node n1."""
    ROLES = {"vp": "input_pos", "vm": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg", "vb": "bias_voltage"}
    DEVS = [_d("m1", "x1", "vm", "tp", "p"), _d("m2", "x2", "vp", "tp", "p"), _d("m5", "tp", "vb", "vdd", "p"), _d("m3", "x1", "x1", "vss"), _d("m4", "x2", "x1", "vss"),
            _d("m6", "vout", "x2", "vss"), _d("m7", "vout", "vb", "vdd", "p"), _d("rz", "n1", "vdd", "x2")]
    CC = [{"name": "cc", "kind": "c", "nodes": ["n1", "vout"]}]

    def cls(self, devs=None, passives=None, name="rz"):
        c = devclass.classify(devs or self.DEVS, self.ROLES, ["m1", "m2"], passives=self.CC if passives is None else passives, ports=list(self.ROLES))
        return c[name]["class"]

    def test_exempt(self):
        self.assertEqual(self.cls(), "rz_triode")
        other = [n for n in (d["name"] for d in self.DEVS) if n != "rz"]
        for n in other:
            self.assertEqual(self.cls(name=n), "signal", n)
        self.assertEqual(self.cls(devs=self.DEVS + [_d("rzp", "n1", "vss", "x2", "p")]), "rz_triode")

    def test_signal_device_is_not_exempt(self):
        self.assertEqual(self.cls(passives=[]), "signal")                                                        # no capacitor on the node
        self.assertEqual(self.cls(passives=self.CC + [{"name": "r1", "kind": "r", "nodes": ["n1", "vss"]}]), "signal")   # a DC path through a resistor
        self.assertEqual(self.cls(devs=self.DEVS + [_d("mx", "n1", "vb", "vss")]), "signal")                     # another channel on the node
        self.assertEqual(self.cls(passives=[{"name": "c1", "kind": "c", "nodes": ["n1", "vss"]}]), "signal")     # capacitor to a rail only
        devs = self.DEVS[:-1] + [_d("rz", "n1", "x2", "x1")]                                                     # gate driven by the signal path
        self.assertEqual(self.cls(devs=devs), "signal")
        for n in ("m4", "m6"):                                                                                   # a capacitor on a signal node changes nothing
            self.assertEqual(self.cls(passives=self.CC + [{"name": "c2", "kind": "c", "nodes": ["x2", "vout"]}], name=n), "signal")


class SharedInputGates(TestCase):
    """M-104: two PMOS-input stages on the same two input pins are still input pairs; bias-pin current sources are not."""
    NET = """.subckt a vinp vinn vout vdd vss vb
m1 x1 vinp t1 vdd pmos w=1u l=0.1u
m2 x2 vinn t1 vdd pmos w=1u l=0.1u
m8 y1 vinp t2 vdd pmos w=1u l=0.1u
m9 y2 vinn t2 vdd pmos w=1u l=0.1u
m5 t1 vb vdd vdd pmos w=2u l=0.1u
m10 t2 vb vdd vdd pmos w=2u l=0.1u
m3 x1 x1 vss vss nmos w=1u l=0.1u
m4 x2 x1 vss vss nmos w=1u l=0.1u
m11 y1 y1 vss vss nmos w=1u l=0.1u
m12 y2 y1 vss vss nmos w=1u l=0.1u
m6 vout x2 vss vss nmos w=4u l=0.1u
m7 vout vb vdd vdd pmos w=4u l=0.1u
.ends
"""

    def test_one_pair_reported(self):
        import blocks as B
        r = B.analyze(self.NET)
        pairs = [b for b in r["blocks"] if b["kind"] == "diff_pair"]
        self.assertEqual(len(pairs), 1)
        self.assertEqual({r["roles"][0]["inp"], r["roles"][0]["inn"]}, {"vinp", "vinn"})
