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


NL = {"saed90": "m1 a b c d n12 w=1u l=1u\nm2 a b c d p12 w=1u l=1u\n", "sky130": "xm1 a b c d sky130_fd_pr__nfet_01v8 w=1 l=1\n", "gf180": "xm1 a b c d nfet_03v3 w=1u l=1u\n",
      "ptm130": "xm1 a b c d nmos3v3 w=1u l=1u\n", "ihp": "xm1 a b c d sg13_lv_nmos w=1u l=1u\n"}
VDD = {"saed90": 1.2, "sky130": 1.8, "gf180": 3.3, "ptm130": 3.3, "ihp": 1.5}


class Family(TestCase):
    def test_each_pdk_from_its_devices(self):
        for t, nl in NL.items():
            v, src = T.default_vdd(T.require(t), nl, None)
            self.assertEqual(v, VDD[t], t)
            self.assertIn("PDK varsayılanı:", src)
            self.assertIn("→ %g V (config/tech/%s.json)" % (VDD[t], t), src)

    def test_gf180_6v_family(self):
        v, src = T.default_vdd(T.require("gf180"), "xm1 a b c d nfet_06v0 w=1u l=1u\n", None)
        self.assertEqual(v, 6.0)

    def test_user_wins(self):
        v, src = T.default_vdd(T.require("gf180"), NL["gf180"], 1.8)
        self.assertEqual((v, src), (1.8, "kullanıcı"))

    def test_mixed_families_stop(self):
        with self.assertRaises(T.TechError) as c:
            T.default_vdd(T.require("gf180"), NL["gf180"] + "xm2 a b c d nfet_06v0 w=1u l=1u\n", None)
        self.assertTrue(all(w in str(c.exception) for w in ("Problem:", "Cause:", "What to do:")))
        v, _ = T.default_vdd(T.require("gf180"), NL["gf180"] + "xm2 a b c d nfet_06v0 w=1u l=1u\n", 3.3)   # the user's value still wins
        self.assertEqual(v, 3.3)

    def test_unknown_family_falls_back_to_record_vdd(self):
        v, src = T.default_vdd(T.require("saed90"), "xm1 a b c d weird w=1u\n", None)
        self.assertEqual(v, 1.2)
        self.assertIn("kayıt vdd", src)

    def test_every_record_map_has_source(self):
        for i in T.ids():
            for k, e in (T.require(i).get("vdd_by_device") or {}).items():
                self.assertIn("source", e, (i, k))
                self.assertIn(k, T.require(i)["devices"])


if __name__ == "__main__":
    unittest.main()
