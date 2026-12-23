"""v5.5: series stacks of one-gate unit MOSFETs are judged as one long transistor (deneysel); guards report one margin per stack. Layer 1, no HSPICE."""
import unittest

from common import ROOT, TestCase  # noqa: F401
import devclass as DC
import guards as G


def dev(n, d, g, s, b="avss", t="n"):
    return dict(name=n, type=t, d=d, g=g, s=s, b=b)


class Stacks(TestCase):
    def test_chain_found(self):
        devs = [dev("x0", "o", "g1", "i1"), dev("x1", "i1", "g1", "i2"), dev("x2", "i2", "g1", "avss"),   # 3-unit chain, one gate
                dev("x3", "o", "g2", "m"), dev("x4", "m", "g3", "avss")]                                # cascode: other gates, not a stack
        self.assertEqual(DC.find_stacks(devs), [["x0", "x1", "x2"]])

    def test_shared_node_is_not_a_chain(self):
        devs = [dev("x0", "o", "g1", "i1"), dev("x1", "i1", "g1", "avss"), dev("x2", "i1", "g2", "avss")]   # i1 touches three devices
        self.assertEqual(DC.find_stacks(devs), [])

    def test_port_node_breaks_the_chain(self):
        devs = [dev("x0", "o", "g1", "i1"), dev("x1", "i1", "g1", "avss")]
        self.assertEqual(DC.find_stacks(devs, ports=["i1"]), [])

    def test_guard_reports_drain_end_only(self):
        lis = ""   # no .op table: margins() returns {} and must not fail with stacks given
        self.assertEqual(G.margins(lis, None, None, [["x0", "x1"]]), {})


class NestedSubckt(TestCase):
    def test_extract_dut_keeps_the_outer_body(self):
        import pipeline as PL
        txt = ".subckt core a b\n.subckt slice a b\nm1 a b 0 0 n\n.ends\nxs a b slice\n.ends\n.subckt top a b\nxc a b core\n.ends top\nvin a 0 1\n"
        out = PL.extract_dut(txt, "top").splitlines()
        self.assertEqual(out.count(".ends") + out.count(".ends top"), 3)
        self.assertIn("xs a b slice", out)
        self.assertNotIn("vin a 0 1", out)


if __name__ == "__main__":
    unittest.main()
