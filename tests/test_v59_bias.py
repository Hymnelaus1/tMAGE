"""M-158: a bias value given under the pin's own name (vbias1, ibias1) is used, never dropped silently. No HSPICE."""
from common import TestCase

import autocard as A


def pm(pins, bias):
    return {"pins": dict({"vinp": "p", "vinn": "n", "vout": "o", "vdd": "vdd"}, **pins), "bias": bias}


class GivenBias(TestCase):
    def test_single_voltage_pin_under_any_name(self):
        self.assertEqual(A._vbias_user(pm({"vbias1": "vb"}, {"vbias1_v": "0.73"})), {"*": 0.73})
        self.assertEqual(A._vbias_user(pm({"vbias": "vb"}, {"vbias_v": "0.73"})), {"*": 0.73})
        self.assertEqual(A._vbias_user(pm({"vbias1": "vb"}, {"vbias_v": "0.73"})), {"*": 0.73})
        self.assertIsNone(A._vbias_user(pm({"vbias1": "vb"}, {})))

    def test_several_voltage_pins_unchanged(self):
        self.assertEqual(A._vbias_user(pm({"vbias1": "a", "vbias2": "b"}, {"vbias1_v": "0.7", "vbias2_v": "0.8"})), {"a": 0.7, "b": 0.8})

    def test_current_pins(self):
        self.assertEqual(A._ibias_user(pm({"ibias": "ib"}, {"ibias_ua": "10"})), 10)
        self.assertEqual(A._ibias_user(pm({"ibias1": "ib"}, {"ibias1_ua": "10"})), 10)
        self.assertEqual(A._ibias_user(pm({"ibias": "a", "ibias2": "b"}, {"ibias_ua": "10"})), 10)
        self.assertEqual(A._ibias_user(pm({"ibias1": "a", "ibias2": "b"}, {"ibias1_ua": "10", "ibias2_ua": "10"})), 10)
        self.assertIsNone(A._ibias_user(pm({"ibias": "a"}, {})))
        with self.assertRaises(A.CardError) as e:
            A._ibias_user(pm({"ibias1": "a", "ibias2": "b"}, {"ibias1_ua": "10", "ibias2_ua": "20"}))
        self.assertIn("one common value", str(e.exception))
