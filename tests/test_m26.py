"""M-26 (layer 1, no HSPICE): bias-move transparency and the systematic-offset cause."""
import unittest
from types import SimpleNamespace

import common  # noqa: F401
import biasmoves as BM
import cardgen as C
import d4tables as T
import diagnose as D


def synth(vos=-0.2782, margins=None, off=False):
    """The F3_t3 situation: every signal device saturated (thin margins), a big follower offset."""
    margins = margins or {"m1": 445.7, "m2": 97.5, "m3": 236.9, "m4": 423.8, "m5": 83.0}
    warn = ["WARN device m5 margin 83 mV is between 50 and 100 mV: saturated, but under the 100 mV margin of Gray, Hurst, Lewis, Meyer 4e p.483 (warning only)"]
    mk = lambda **m: {"errors": [], "warnings": warn, "measures": m, "obs": {"margin_all": dict(margins), "vcm_probe": []}}
    card = {"bias": {"vdd": 1.2, "vss": 0.0, "vcm": 1.09, "ibias": 4e-5}, "bias_source": {"ibias": "search"}, "icmr": [0.3, 0.9],
            "auto": {"margin_vcm": {"how": "kept", "best_worst_margin_mV": 89.0, "best_vcm": 1.1},
                     "bias_saturation": {"devices": {d: {"cls": "signal", "margin_mV": v, "off": off and d == "m1"} for d, v in margins.items()}}}}
    return {"tests": {"ac_loop": mk(gain=49.7), "offset": mk(vos=vos, vout_dc=0.8)}, "card": card, "run_errors": [], "measured": True}


class SysOffsetCause(unittest.TestCase):
    def test_outranks_vcm_and_thin_margin(self):
        bs = [b for b in D.build_menus(synth()) if b["group"] == "sat"]
        self.assertTrue(bs)
        for b in bs:
            self.assertEqual(b["ranking"][0], "systematic_offset_sizing")
            c = next(c for c in b["menu"] if c["id"] == "systematic_offset_sizing")
            self.assertTrue(c["eligible"])
            self.assertIn("Allen & Holberg", c["source"])
            self.assertIn("6.3-18", c["source"])
            self.assertIn("deneysel", c["source"])
            self.assertTrue(2 <= len(c["remedies"]) <= 4)

    def test_not_for_small_offset(self):
        for b in D.build_menus(synth(vos=-0.0005)):
            self.assertNotIn("systematic_offset_sizing", [c["id"] for c in b["menu"]])
        for b in D.build_menus(synth(vos=0.009)):   # 9 mV: below the 10 mV limit
            self.assertNotIn("systematic_offset_sizing", [c["id"] for c in b["menu"]])

    def test_not_when_a_device_is_linear(self):
        ctx = synth(margins={"m1": 445.7, "m5": -30.0})
        for b in D.build_menus(ctx):
            ids = {c["id"]: c["eligible"] for c in b["menu"]}
            self.assertFalse(ids.get("systematic_offset_sizing", False))
            self.assertNotEqual(b["ranking"][0], "systematic_offset_sizing")

    def test_class_table(self):
        self.assertEqual(T.CAUSE_CLASS["systematic_offset_sizing"], T.CAUSE_CLASS["sat_device_sizing"])


class BiasMoves(unittest.TestCase):
    def moves(self, factor):
        S = SimpleNamespace()
        C._record_bias_move(S, "ibias", "current", 80e-6, 80e-6 * factor, "fine current pass", (-0.02, 1.1, "m5"))
        return {"bias_moves": getattr(S, "bias_moves", [])}

    def test_record_and_line(self):
        card = self.moves(0.5)
        (k, v), = BM.lines(card)
        self.assertEqual(k, "Bias ibias")
        self.assertEqual(v, "40 µA (coarse search 80 µA, moved ×0.5 by the fine current pass; coarse point rejected: m5 linear (margin -20 mV) at best VCM 1.10 V)")

    def test_warning_threshold(self):
        self.assertEqual(len(BM.warnings(self.moves(0.5))), 1)
        self.assertEqual(len(BM.warnings(self.moves(2.0))), 1)
        self.assertEqual(BM.warnings(self.moves(2.0 ** 0.25)), [])
        self.assertEqual(BM.warnings(self.moves(2.0 ** -0.75)), [])
        self.assertIn("empirical", BM.warnings(self.moves(0.5))[0])

    def test_unmoved_not_recorded(self):
        self.assertEqual(self.moves(1.0)["bias_moves"], [])
        self.assertEqual(BM.lines({}), [])

    def test_user_bias_never_moved(self):
        # a user-fixed bias voltage is outside pins_v, so the search (and its fine pass) returns before touching it
        S = SimpleNamespace(vbias={}, pins=["vb"], vss=0.0, vdd=1.2)
        A = SimpleNamespace(roles={"vb": "bias_voltage"})
        log = []
        out = C.search_bias(S, A, [], {}, log, fixed={"vb": 0.55})
        self.assertEqual(out["vb"], 0.55)
        self.assertFalse(getattr(S, "bias_moves", None))
        # user current: generate() runs search_ibias only `if not ibias`; keep that guard
        src = open(C.__file__).read()
        self.assertIn("if not ibias and S.ibias:\n                search_ibias(", src)

    def test_report_shows_line_and_warning(self):
        import report as RP
        card = self.moves(0.5)
        inp = {"meta": {"name": "x", "time": "t", "version": "v", "run": "r", "llm": "l"}, "card": {"lines": BM.lines(card)}, "flags": BM.warnings(card), "tests": {}, "metrics": {}}
        md = RP.render(RP.build(inp))
        self.assertIn("- Bias ibias: 40 µA (coarse search 80 µA, moved ×0.5 by the fine current pass; coarse point rejected: m5 linear", md)
        self.assertIn("WARNING: bias ibias was moved ×0.5", md)


if __name__ == "__main__":
    unittest.main()
