"""v5.6: dev-set fixes of the unseen2 benchmark (held-output sweep convergence ladder, narrow ICMR with a user VCM). Layer 1, no HSPICE (run_hspice is mocked)."""
import re
import types
import unittest
from unittest import mock

from common import ROOT, TestCase  # noqa: F401
import autocard
import cardgen
import methods as M


class SweepLadder(TestCase):
    def _run(self, ok_when):
        """ok_when(deck) -> True when the mocked simulator converges for that deck."""
        decks = []

        def fake(work, tag, deck, **kw):
            decks.append(deck)
            return "VOLT\nx\n" if ok_when(deck) else " **error** no convergence in dc sweep curves at  0.18000\n"
        S = types.SimpleNamespace(vdd=1.8, vss=0.0, pos_pin="vinp", neg_pin="vinn", out_pin="vout", work="/nonexistent", vref=None)
        with mock.patch.object(cardgen, "run_hspice", fake), mock.patch.object(cardgen, "build_deck", lambda S_, b, an, t: t + "\n" + "\n".join(b + an)), \
                mock.patch.object(cardgen, "parse_dc_prints", lambda lis: ([0.0, 1.0], {}) if lis.startswith("VOLT") else ([], {})), \
                mock.patch.object(cardgen, "eval_sweep", lambda *a: "RES"):
            r = cardgen.run_vcm_sweep(S, "icmr_fine", [], {}, 0.01)
        return r, decks, S

    def test_converging_first_point_unchanged(self):
        r, decks, S = self._run(lambda d: True)
        self.assertEqual(len(decks), 1)
        self.assertIn("ecg_fb vinn 0 vout cg_ref 1e4 ", decks[0])
        self.assertFalse(getattr(S, "sweep_gain_note", None))

    def test_gain_lowered_when_every_start_fails_at_1e4(self):
        r, decks, S = self._run(lambda d: "cg_ref 1e2 " in d)
        self.assertEqual(r, "RES")
        self.assertIn("gain 1e2", S.sweep_gain_note)
        self.assertTrue(any("cg_ref 1e3 " in d for d in decks))

    def test_start_offset_steps_up_from_one_percent(self):
        r, decks, S = self._run(lambda d: ".dc vcg_sw 0.09 " in d)
        self.assertEqual(len(decks), 3)   # rail, 1 % (0.02 V), 5 % (0.09 V)
        self.assertIn(".dc vcg_sw 0.02 ", decks[1])
        self.assertFalse(getattr(S, "sweep_gain_note", None))
        self.assertIn("started at 0.09", S.sweep_start_note)
        self.assertIn("below 0.09 V is not examined", S.sweep_start_note)
        self.assertEqual(S.sweep_start_v, 0.09)

    def test_smallest_offset_is_enough(self):
        r, decks, S = self._run(lambda d: ".dc vcg_sw 0.02 " in d)
        self.assertEqual(S.sweep_start_v, 0.02)

    def test_never_converging_is_an_error_not_an_icmr(self):
        with self.assertRaises(cardgen.SimError):
            self._run(lambda d: False)


class NarrowIcmrUserVcm(TestCase):
    def card(self, src):
        return {"topology": "auto:two_stage_OTA", "icmr": [0.42, 0.5], "roles": {}, "bias": {"vcm": 0.3},
                "auto": {"confidence": {"overall": 0.9}, "devices": [], "open_questions": [], "vcm_source": src}}

    def test_user_vcm_wins_over_narrow_icmr(self):
        with mock.patch.object(autocard.M, "applicable", return_value=(True, "")):
            c = self.card("user")
            why = autocard.reject_reasons(c)
        self.assertEqual(why, [])
        self.assertIn("0.420-0.500", c["narrow_icmr_warning"])

    def test_without_user_vcm_still_stops(self):
        with mock.patch.object(autocard.M, "applicable", return_value=(True, "")):
            why = autocard.reject_reasons(self.card("fixed-output sweep"))
        self.assertTrue(any("no usable input common-mode range" in w for w in why), why)

    def test_missing_icmr_still_stops_with_user_vcm(self):
        c = self.card("user")
        c["icmr"] = None
        with mock.patch.object(autocard.M, "applicable", return_value=(True, "")):
            why = autocard.reject_reasons(c)
        self.assertTrue(any("no usable input common-mode range" in w for w in why), why)


class GainFrequency(TestCase):
    CARD = {"roles": {"vinp": "input_pos", "vinn": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg"},
            "pins": ["vinp", "vinn", "vout", "vdd", "vss"], "bias": {"vdd": 1.8, "vcm": 0.9, "cl": 1e-12}, "icmr": [0.3, 1.2]}

    def test_flat_check_directions(self):
        self.assertEqual(M.flo_slope(100.0, 99.96), 0)    # 0.04 dB: flat
        self.assertEqual(M.flo_slope(100.0, 99.9), 1)     # rolling off: dominant pole near f0
        self.assertEqual(M.flo_slope(54.8, 74.7), -1)     # rising: the DC servo's high-pass zone (Sau_CFCC at 1 uHz)
        self.assertEqual(M.flo_slope(None, 99.9), 0)      # missing value: cannot judge

    def test_ladder_bounds(self):
        self.assertAlmostEqual(M.next_flo(1e-3, 1), 1e-4)
        self.assertAlmostEqual(M.next_flo(1e-5, 1), 1e-6)
        self.assertIsNone(M.next_flo(1e-6, 1))
        self.assertAlmostEqual(M.next_flo(1e-3, -1), 1e-2)
        self.assertIsNone(M.next_flo(1.0, -1))
        self.assertIsNone(M.next_flo(1e-3, 0))

    def test_script_may_raise_the_read_point_the_llm_may_not(self):
        (body, meas), p = M.build("ac_loop", self.CARD, "amp", {"flo_script": 1e-2})
        self.assertIn("at=0.01", meas)
        (body, meas), p = M.build("ac_loop", self.CARD, "amp", {"flo": 1e-2})
        self.assertIn("at=0.001", meas)

    def test_bandwidth_warning(self):
        self.assertIsNone(M.bw_warning(1e-3, 1e3))
        self.assertIn("low-frequency gain", M.bw_warning(1e-3, 5e-3))
        self.assertIsNone(M.bw_warning(1e-3, None))

    def test_decks_start_at_1mhz_and_read_the_first_point(self):
        for tid, key in (("ac_loop", "gain"), ("cmrr", "cmrr"), ("psrr", "psrr")):
            (body, meas), p = M.build(tid, self.CARD, "amp", {})
            self.assertRegex(body, r"\.ac dec 20 0.001 ")
            self.assertIn("at=0.001", meas)
        (body, meas), p = M.build("ac_loop", self.CARD, "amp", {})
        self.assertIn(".meas ac gain_x10 find vdb(out_d) at=0.01", meas)

    def test_llm_cannot_move_the_read_point_up(self):
        (body, meas), p = M.build("ac_loop", self.CARD, "amp", {"flo": 1000})
        self.assertEqual(p["flo"], M.FLO_DEFAULT)
        (body, meas), p = M.build("ac_loop", self.CARD, "amp", {"flo": 1e-5})
        self.assertIn("at=1e-05", meas)
        self.assertTrue(M.check_params("ac_loop", {"flo": 1000}, dict(self.CARD)))   # reported as an error to the model


if __name__ == "__main__":
    unittest.main()
