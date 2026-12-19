"""Test conditions from a document (layer 1, no server): engine/docconds.py with synthetic READMEs written for this test."""
import json
import unittest

import common  # noqa: F401  (sets sys.path for engine/)
import docconds as dc

README = """# Demo amplifier (synthetic)

Two-stage Miller op-amp. Characterised with VDD = 1.8 V, load CL = 10 pF,
bias current Ibias = 20 uA at 27 degC in the typical corner.

| metric | value |
|---|---|
| DC gain | 62.5 dB |
| Phase margin | 71 deg |
"""
TECH = dict(id="x", vdd=1.8, lib_lines={"TT": [], "SS": []})


def reply(**kw):
    return json.dumps(kw)


class Conditions(unittest.TestCase):
    def test_regex_path_alone(self):
        r = dc.extract({"R": README}, llm_fn=None, tech=TECH)
        by = {c["field"]: c for c in r["conditions"]}
        self.assertEqual(r["mode"], "regex")
        self.assertAlmostEqual(by["vdd"]["value"], 1.8)
        self.assertAlmostEqual(by["cl"]["value"], 10e-12)
        self.assertAlmostEqual(by["ibias"]["value"], 20e-6)
        self.assertEqual(by["temperature"]["value"], 27.0)
        self.assertEqual(by["corner"]["value"], "TT")
        self.assertTrue(all(c["provenance"] == "script_regex" for c in r["conditions"]))
        ref = {m["metric"]: m for m in r["reference"]}
        self.assertAlmostEqual(ref["pm"]["value"], 71.0)

    def test_regex_ambiguous_stays_empty_and_conflict_is_listed_with_llm(self):
        doc = "Measured at VDD = 1.8 V. The stress test also uses VDD = 1.98 V.\nLoad CL = 2 pF."
        r = dc.extract({"R": doc}, tech=TECH)
        self.assertNotIn("vdd", [c["field"] for c in r["conditions"]])
        self.assertIn("cl", [c["field"] for c in r["conditions"]])
        llm = lambda m: reply(vdd=[dict(value=1.8, unit="V", quote="VDD = 1.8 V"), dict(value=1.98, unit="V", quote="VDD = 1.98 V")])  # noqa: E731
        r = dc.extract({"R": doc}, llm_fn=llm, tech=TECH, regex_fallback=False)
        self.assertEqual([c["field"] for c in r["conflicts"]], ["vdd"])
        self.assertEqual(len(r["conflicts"][0]["candidates"]), 2)
        self.assertNotIn("vdd", [c["field"] for c in r["conditions"]])
        self.assertIn("Problem", r["conflicts"][0]["ask"])

    def test_llm_happy_path(self):
        calls = []

        def llm(msgs):
            calls.append(msgs)
            return reply(vdd=dict(value=1.8, unit="V", quote="VDD = 1.8 V"), cl=dict(value=10, unit="pF", quote="CL = 10 pF"),
                         ibias=dict(value=20, unit="uA", quote="Ibias = 20 uA", pin="ibias"), corner=dict(value="typical", unit=None, quote="the typical corner"),
                         temperature=None, metrics=dict(gain=dict(value=62.5, unit="dB", quote="DC gain | 62.5 dB", condition="VDD = 1.8 V, load CL = 10 pF")))
        r = dc.extract({"R": README}, llm_fn=llm, tech=TECH, regex_fallback=False)
        by = {c["field"]: c for c in r["conditions"]}
        self.assertEqual(len(calls), 1)
        self.assertAlmostEqual(by["cl"]["value"], 10e-12)          # converted by the script, not the LLM
        self.assertEqual(by["ibias"]["pin"], "ibias")
        self.assertEqual(by["vdd"]["provenance"], "llm_extracted")
        self.assertEqual(by["corner"]["value"], "TT")
        self.assertNotIn("temperature", by)
        self.assertAlmostEqual(r["reference"][0]["value"], 62.5)
        self.assertIsNotNone(r["reference"][0]["condition"])
        ov = dc.to_overrides(r)
        self.assertAlmostEqual(ov["params"]["cl"], 10.0)            # pF, the unit analyses[].params.cl uses
        self.assertAlmostEqual(ov["params"]["ibias"], 20.0)         # uA
        job = dc.apply_confirmed({"technology": {"id": "x"}, "analyses": [{"params": {"cl": "1"}}]}, r, ["cl", "vdd"])
        self.assertEqual(job["analyses"][0]["params"]["cl"], "10")
        self.assertEqual(job["technology"]["vdd"], 1.8)
        self.assertNotIn("corners", job["technology"])               # not confirmed -> not applied

    def test_verbatim_failure_then_reask(self):
        n = []

        def llm(msgs):
            n.append(len(msgs))
            if len(n) == 1:
                return reply(vdd=dict(value=1.8, unit="V", quote="supply of 1.8 V"))   # not in the text
            return reply(vdd=dict(value=1.8, unit="V", quote="VDD = 1.8 V"))
        r = dc.extract({"R": README}, llm_fn=llm, tech=TECH, regex_fallback=False)
        self.assertEqual(n, [2, 4])
        self.assertEqual(r["conditions"][0]["quote"], "VDD = 1.8 V")
        self.assertIn("verbatim", r["rejected"][0]["reason"])

    def test_verbatim_failure_stays_empty(self):
        llm = lambda m: reply(vdd=dict(value=1.8, unit="V", quote="invented 1.8 V"))  # noqa: E731
        r = dc.extract({"R": README}, llm_fn=llm, tech=TECH, regex_fallback=False)
        self.assertEqual(r["conditions"], [])
        self.assertEqual(len(r["rejected"]), 2)                      # first answer + the one re-ask

    def test_unit_mismatch(self):
        llm = lambda m: reply(cl=dict(value=10, unit="nF", quote="CL = 10 pF"))  # noqa: E731
        r = dc.extract({"R": README}, llm_fn=llm, tech=TECH, regex_fallback=False)
        self.assertEqual(r["conditions"], [])
        self.assertIn("unit mismatch", r["rejected"][0]["reason"])
        llm = lambda m: reply(cl=dict(value=10, unit="V", quote="CL = 10 pF"))  # noqa: E731
        r = dc.extract({"R": README}, llm_fn=llm, tech=TECH, regex_fallback=False)
        self.assertIn("unit mismatch", r["rejected"][0]["reason"])

    def test_out_of_range(self):
        doc = "Bench: VDD = 9 V, CL = 5 uF, temperature 300 degC, Ibias = 50 A."
        r = dc.extract({"D": doc}, tech=TECH)
        self.assertEqual(r["conditions"], [])
        ok, why = dc.in_range("vdd", 9.0, TECH)
        self.assertFalse(ok)
        self.assertIn("deneysel", why)
        self.assertFalse(dc.in_range("cl", 5e-6)[0])
        self.assertFalse(dc.in_range("temperature", 200.0)[0])
        self.assertTrue(dc.in_range("temperature", -55.0)[0])
        self.assertFalse(dc.in_range("ibias", 0.5e-9)[0])
        llm = lambda m: reply(vdd=dict(value=9, unit="V", quote="VDD = 9 V"))  # noqa: E731
        r = dc.extract({"D": doc}, llm_fn=llm, tech=TECH, regex_fallback=False)
        self.assertEqual(r["conditions"], [])
        self.assertIn("outside the plausible range", r["rejected"][0]["reason"])

    def test_kv_layout_and_html_entities(self):
        doc = "## Default Conditions\n\n- vdd\n  + Unit: V\n  + Typical: 5.0\n- ib\n  + Unit: A\n  + Typical: 4.25u\n\n<td>Load</td><td>1k&Omega;</td> RL"
        r = dc.extract({"K": doc})
        by = {c["field"]: c for c in r["conditions"]}
        self.assertAlmostEqual(by["vdd"]["value"], 5.0)
        self.assertAlmostEqual(by["ibias"]["value"], 4.25e-6)
        llm = lambda m: reply(rl=dict(value=1, unit="kOhm", quote="1kΩ"))  # noqa: E731
        r = dc.extract({"K": doc}, llm_fn=llm, regex_fallback=False)
        self.assertAlmostEqual(r["conditions"][0]["value"], 1000.0)

    def test_reference_compare(self):
        rows = dc.compare_reference([dict(metric="gain", value=60.0, unit="dB")], {"gain": 57.0})
        self.assertAlmostEqual(rows[0]["delta_pct"], -5.0)


if __name__ == "__main__":
    unittest.main()
