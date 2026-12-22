"""R1: VDD/VSS default from the technology record; user values win; no hidden 1.2 V. Layer 1."""
import unittest

from common import ROOT, TestCase  # noqa: F401
import methods as M
import tech as T


class Supply(TestCase):
    def test_record_values(self):
        rec = T.require("gf180")
        self.assertEqual(T.vdd_of(rec, None), 3.3)
        self.assertEqual(T.vss_of(rec, None), 0.0)

    def test_user_wins_including_zero_vss(self):
        rec = T.require("gf180")
        self.assertEqual(T.vdd_of(rec, "1.8"), 1.8)
        self.assertEqual(T.vss_of(rec, 0), 0.0)
        self.assertEqual(T.vss_of(rec, "-0.5"), -0.5)

    def test_missing_everywhere_stops_with_problem_cause_options(self):
        for fn in (T.vdd_of, T.vss_of):
            with self.assertRaises(T.TechError) as c:
                fn({}, None)
            self.assertTrue(all(w in str(c.exception) for w in ("Problem:", "Cause:", "What to do:")))

    def test_source_wording(self):
        rec = T.require("saed90")
        self.assertEqual(T.supply_source(rec, None), "PDK varsayılanı (config/tech/saed90.json)")
        self.assertEqual(T.supply_source(rec, 1.0), "kullanıcı")
        self.assertEqual(T.supply_source(rec, 0, "vss"), "kullanıcı")

    def test_no_hidden_vdd_in_methods(self):
        with self.assertRaises(ValueError) as c:
            M.suggestions({"bias": {}, "icmr": [0.1, 0.5]})
        self.assertIn("Problem:", str(c.exception))
        self.assertEqual(M.card_vdd({"bias": {"vdd": 3.3}}), 3.3)

    def test_all_records_have_vdd_and_vss(self):
        for i in T.ids():
            rec = T.require(i)
            self.assertIsNotNone(rec.get("vdd"), i)
            self.assertIsNotNone(rec.get("vss"), i)


if __name__ == "__main__":
    unittest.main()
