"""v5.6: dev-set fixes of the unseen2 benchmark (held-output sweep convergence ladder, narrow ICMR with a user VCM). Layer 1, no HSPICE (run_hspice is mocked)."""
import re
import types
import unittest
from unittest import mock

from common import ROOT, TestCase  # noqa: F401
import autocard
import cardgen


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

    def test_start_restart_keeps_gain(self):
        r, decks, S = self._run(lambda d: ".dc vcg_sw 0.18 " in d)
        self.assertEqual(len(decks), 2)
        self.assertFalse(getattr(S, "sweep_gain_note", None))
        self.assertIn("started at 0.18", S.sweep_start_note)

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


if __name__ == "__main__":
    unittest.main()
