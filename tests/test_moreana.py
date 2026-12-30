"""v5.9a: additional analyses (engine/moreana.py). Layer 1, no HSPICE."""
import math
import unittest
from types import SimpleNamespace

from common import ROOT, TestCase  # noqa: F401
import moreana as MA
import report as RP
from test_report import INP


def pl(job=None, ctx=None):
    return SimpleNamespace(job=job or {}, ctx=ctx or {})


class Request(TestCase):
    def test_off_by_default_and_names(self):
        import os
        os.environ.pop("TMAGE_ANALYSES", None)
        self.assertEqual(MA.requested(pl()), [])
        self.assertEqual(MA.requested(pl(job={"analyses_extra": "settling, rejection"})), ["rejection", "settling"])
        self.assertEqual(MA.requested(pl(ctx={"analyses_extra": ["all"]})), list(MA.EXTRA_NAMES + MA.NAMES))
        self.assertEqual(MA.requested(pl(job={"analyses_extra": ["nonsense"]})), [])


class Linear(TestCase):
    def test_sine_integral(self):
        self.assertAlmostEqual(MA.si_integral(1.0), 0.946083, places=5)
        self.assertAlmostEqual(MA.si_integral(10.0), 1.658348, places=5)

    def test_single_pole_settling(self):
        fc = 1e6
        f = [10 ** (i / 40) for i in range(0, 40 * 10 + 1)]
        re_h = [1 / (1 + (x / fc) ** 2) for x in f]
        ts, why = MA.linear_settling(f, re_h, 0.01, 60 / (2 * math.pi * fc))
        self.assertEqual(why, "")
        self.assertAlmostEqual(ts * 2 * math.pi * fc, math.log(100), delta=0.15)

    def test_feedthrough(self):
        fc, k = 1e6, 0.05
        f = [10 ** (i / 40) for i in range(0, 40 * 10 + 1)]
        re_h = [k + (1 - k) / (1 + (x / fc) ** 2) for x in f]
        ts, why = MA.linear_settling(f, re_h, 0.01, 60 / (2 * math.pi * fc))
        self.assertEqual(why, "")
        self.assertAlmostEqual(ts * 2 * math.pi * fc, math.log(95), delta=0.15)

    def test_short_sweep_refused(self):
        f = [10 ** (i / 40) for i in range(0, 200)]
        ts, why = MA.linear_settling(f, [1 / (1 + (x / 5e4) ** 2) for x in f], 0.01, 1e-3)   # sweep ends at 1e5 Hz, pole at 5e4 Hz
        self.assertIsNone(ts)
        self.assertIn("sweep stops", why)


class Edge(TestCase):
    def rows(self, tau=1e-9, gain=1.0):
        out = []
        for i in range(4001):
            t = i * 1e-11
            v = 0.5 + gain * 0.02 * (1 - math.exp(-(t - 5e-9) / tau)) if t > 5e-9 else 0.5
            out.append((t, v, 0.0))
        return out

    def test_settle_edge(self):
        r = MA.settle_edge(self.rows(), 5e-9, 40e-9, 0.02, 0.01)
        self.assertAlmostEqual(r["t"], math.log(100) * 1e-9, delta=5e-11)
        self.assertAlmostEqual(r["t_double_band"], math.log(50) * 1e-9, delta=5e-11)
        self.assertAlmostEqual(r["t_half_band"], math.log(200) * 1e-9, delta=5e-11)

    def test_not_following(self):
        self.assertIn("does not follow", MA.settle_edge(self.rows(gain=0.5), 5e-9, 40e-9, 0.02, 0.01)["why"])

    def test_not_settled(self):
        self.assertTrue(MA.settle_edge(self.rows(tau=2e-8), 5e-9, 40e-9, 0.02, 0.01).get("retry"))

    def test_step_levels(self):
        lo, hi, _ = MA.step_levels(None, 0.9, 0.0, 1.8)
        self.assertAlmostEqual(hi - lo, 0.036)
        self.assertEqual(MA.step_levels([0.2, 0.4], 0.9, 0.0, 1.8)[:2], (0.2, 0.4))
        with self.assertRaises(ValueError):
            MA.step_levels(5.0, 0.9, 0.0, 1.8)


class ClosedLoop(TestCase):
    def test_common_mode_term(self):
        g = 20 * math.log10(1.005)   # gain above 1: only the common-mode term can explain it
        vals = {"cl_lf": g}
        self.assertFalse(MA.closed_loop_eval(vals, 95.0, None, None)[1][0]["ok"])
        self.assertTrue(MA.closed_loop_eval(vals, 95.0, None, None, 45.6)[1][0]["ok"])
        self.assertIsNone(MA.closed_loop_eval(vals, None, None, None)[1][0]["ok"])

    def test_bound_only_label(self):
        g = 20 * math.log10(100 / 101)
        weak = MA.closed_loop_eval({"cl_lf": g}, 40.0, None, None, 30.0)[1][0]   # 1/CMRR = 3.2 % > 1/(1+T0) = 0.99 %
        strong = MA.closed_loop_eval({"cl_lf": g}, 40.0, None, None, 80.0)[1][0]
        self.assertTrue(weak["bound_only"] and weak["name"].endswith("(bound only)") and weak["text"].startswith("bound only"))
        self.assertFalse(strong["bound_only"] or "bound only" in strong["name"] + strong["text"])
        line = "\n".join(MA.report_lines({"closed_loop": {"status": "measured", "measures": {"gain_err_pct": 0.99, "bw_hz": 1e6, "peaking_db": 0.0}, "method": "", "metrics": {}, "checks": [weak], "warnings": []}}))
        self.assertIn("bound only", line)

    def test_checks(self):
        a0 = 40.0
        g = 20 * math.log10(100 / 101)
        m, c = MA.closed_loop_eval({"cl_lf": g, "cl_bw": 1.01e6, "cl_max": g}, a0, 1e6, 80.0)
        self.assertAlmostEqual(m["gain_err_pct"], m["gain_err_pred_pct"], places=6)
        self.assertEqual([x["ok"] for x in c], [True, True])
        _, c = MA.closed_loop_eval({"cl_lf": g, "cl_bw": 3e6}, None, 1e6, 30.0)
        self.assertEqual([x["ok"] for x in c], [None, None])


class Extras(TestCase):
    def test_request_names(self):
        self.assertEqual(MA.requested(pl(job={"analyses_extra": ["noise", "swing", "settling"]})), ["noise", "swing", "settling"])

    def test_numerical_zero_warning(self):
        import methods as M
        self.assertEqual(M.numerical_zero_notes({"cmrr": 120.0, "psrr": None}), [])
        n = M.numerical_zero_notes({"cmrr": 193.2, "psrr": 195.8, "psrr_vss_db": 100})
        self.assertEqual(len(n), 2)
        self.assertIn("do not use the number", n[0])


class Report(TestCase):
    def test_section_only_when_present(self):
        base = RP.render(RP.build(dict(INP)))
        self.assertNotIn("Additional analyses", base)
        inp = dict(INP, more={"settling": {"status": "not_measured", "reason": "why-x"}})
        out = RP.render(RP.build(inp))
        self.assertIn("## 4c. Additional analyses", out)
        self.assertIn("Not measured: why-x", out)
        self.assertEqual(out.split("## 4c.")[0], base.split("## 5. Checks")[0])

    def test_rejection_deck_adds_only_measures(self):
        deck = "* t\n.ac dec 20 1 1g\n.meas ac avss_db find vdb(out_t) at=10\n\n.end\n"
        card = {"roles": {"a": "output"}}
        cur = MA.rejection_curves(card, deck)
        self.assertEqual(set(cur), {"cmrr", "psrr", "psrrn"})
        new, spots = MA.rejection_deck(deck, cur, 10.0, 1e5)
        self.assertEqual(spots, [100.0, 1e3, 1e5])
        self.assertTrue(new.startswith(deck.split("\n.end")[0].rstrip()))


if __name__ == "__main__":
    unittest.main()
