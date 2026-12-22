"""Task 1 (engine/techbrief.py): facts, checks c1-c8 on the docs/62b cases, reply validation, script warnings never hidden. Layer 1."""
import json
import unittest

from common import ROOT, TestCase  # noqa: F401
import techbrief as TB

BR = ROOT / "validation/llm_decisions/briefs"


def brief(name, tech):
    return TB.build(tech, (BR / f"{name}.sp").read_text())


def st(b):
    return {c["id"]: c["status"] for c in b["checks"] if c["status"] != "ok"}


class Checks(TestCase):
    def test_clean_briefs_have_no_findings(self):
        self.assertEqual(st(brief("saed90_clean", "saed90")), {})
        self.assertEqual(st(brief("ihp_clean", "ihp")), {})

    def test_gf180_lpcas_c7(self):
        self.assertEqual(st(brief("gf180_lpcas", "gf180")), {"c7": "warn"})

    def test_planted_cases(self):
        self.assertEqual(st(brief("p1_sky130_with_gf180", "gf180")), {"c1": "error", "c3": "error", "c4": "warn", "c8": "warn"})
        self.assertEqual(st(brief("p2_ihp_shipped", "ihp")), {"c3": "error"})
        self.assertEqual(st(brief("p3_saed90_wrong_supply_temp", "saed90")), {"c4": "warn", "c5": "warn"})

    def test_byte_equal_for_same_inputs(self):
        a, b = brief("p1_sky130_with_gf180", "gf180"), brief("p1_sky130_with_gf180", "gf180")
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_unreadable_facts_are_null_with_a_reason(self):
        b = TB.build("saed90", None)
        f = {x["id"]: x for x in b["facts"]}
        self.assertIsNone(f["net.models"]["value"])
        self.assertIn("no netlist", f["net.models"]["src"])
        self.assertIsNone(f["s4.vth_n"]["value"])
        self.assertTrue(all(c["status"] == "ok" for c in b["checks"]))


class Validation(TestCase):
    def setUp(self):
        self.b = brief("p3_saed90_wrong_supply_temp", "saed90")

    def good(self):
        return {"implications": [{"test": "tran_slew", "statement": "The window of the slew test depends on the supply.", "cites": ["vdd"]}],
                "inconsistencies": [{"check_id": "c4", "statement": "The netlist supply is not the record supply.", "cites": ["net.supply", "vdd"], "severity": "warn"},
                                    {"check_id": "c5", "statement": "The netlist temperature is not the record temperature.", "cites": ["net.temp", "temp_nom"], "severity": "warn"}],
                "unknown": [{"what": "Vth of the devices", "needs": "s4.vth_n"}], "ask_user": [{"question": "Which supply is intended?", "cites": ["net.supply", "vdd"]}], "summary": "Supply and temperature differ."}

    def test_good_reply_passes(self):
        clean, dropped, added = TB.validate_reply(self.good(), self.b)
        self.assertEqual(dropped, [])
        self.assertEqual(len(clean["inconsistencies"]), 2)
        self.assertEqual(added, [])

    def test_invented_number_is_dropped(self):
        r = self.good()
        r["implications"][0]["statement"] = "At 2.4 V of overdrive the test is fast."
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual(clean["implications"], [])
        self.assertIn("number", dropped[0]["reason"])

    def test_derived_number_is_dropped(self):
        r = self.good()
        r["inconsistencies"][0]["statement"] = "The supply is 2.1 V above the record."   # 3.3 - 1.2 is not in the brief
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual([i["check_id"] for i in clean["inconsistencies"]], ["c5"])

    def test_unknown_cite_and_empty_cites_dropped(self):
        r = self.good()
        r["implications"].append({"test": "psrr", "statement": "x.", "cites": ["nonsense"]})
        r["implications"].append({"test": "cmrr", "statement": "y.", "cites": []})
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual(len(clean["implications"]), 1)
        self.assertEqual(len(dropped), 2)

    def test_check_that_is_ok_cannot_be_flagged(self):
        r = self.good()
        r["inconsistencies"] = [{"check_id": "c1", "statement": "Models are wrong.", "cites": ["net.models", "devices"], "severity": "error"}]
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual(clean["inconsistencies"], [])

    def test_null_check_remark_needs_two_cites_and_is_labelled(self):
        r = self.good()
        r["inconsistencies"] = [{"check_id": None, "statement": "Library and supply look odd.", "cites": ["net.libs"], "severity": "warn"},
                                {"check_id": None, "statement": "Library and supply look odd.", "cites": ["net.libs", "pdk"], "severity": "warn"}]
        clean, _, _ = TB.validate_reply(r, self.b)
        self.assertEqual(len(clean["inconsistencies"]), 1)
        self.assertIn("model remark", clean["inconsistencies"][0]["label"])

    def test_pdk_change_advice_dropped(self):
        b = brief("p1_sky130_with_gf180", "gf180")
        r = {"implications": [], "inconsistencies": [], "unknown": [], "summary": "",
             "ask_user": [{"question": "Should we switch to sky130 for this run?", "cites": ["net.models", "net.libs"]}]}
        clean, dropped, _ = TB.validate_reply(r, b)
        self.assertEqual(clean["ask_user"], [])
        self.assertIn("another technology", dropped[0]["reason"])

    def test_script_error_is_never_hidden(self):
        b = brief("p1_sky130_with_gf180", "gf180")
        clean, dropped, added = TB.validate_reply({"implications": [], "inconsistencies": [], "unknown": [], "ask_user": [], "summary": ""}, b)
        self.assertEqual(sorted(added), ["c1", "c3"])
        page = TB.page_md(b, clean, dropped, added)
        self.assertIn("c1 model_names_in_record", page)
        self.assertIn("betik uyarısı, model anmadı", page)

    def test_unknown_must_name_a_null_fact(self):
        r = self.good()
        r["unknown"] = [{"what": "supply", "needs": "vdd"}]
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual(clean["unknown"], [])

    def test_llm_flow_with_fake_chat(self):
        def chat(url, model, msgs, tools=None, **k):
            return {"text": json.dumps(self.good()), "tool_calls": [], "ms": 5, "prompt_tokens": 1, "output_tokens": 1}
        out = TB.llm_brief(self.b, "u", "m", chat=chat)
        self.assertEqual(out["provenance"], "llm")
        self.assertEqual(out["dropped"], [])

    def test_llm_failure_keeps_script_page(self):
        def boom(*a, **k):
            raise OSError("down")
        out = TB.llm_brief(brief("p1_sky130_with_gf180", "gf180"), "u", "m", chat=boom)
        self.assertEqual(out["provenance"], "script")
        self.assertEqual(sorted(out["added"]), ["c1", "c3"])


if __name__ == "__main__":
    unittest.main()


class Cites(TestCase):
    def test_prefixed_cites_are_normalised(self):
        b = brief("p3_saed90_wrong_supply_temp", "saed90")
        r = {"implications": [{"test": "tran_slew", "statement": "The window depends on the supply.", "cites": ["tech_brief", "facts.vdd"]}],
             "inconsistencies": [{"check_id": "c4", "statement": "Supply differs.", "cites": ["checks.c4", "facts.net.supply"], "severity": "warn"}],
             "unknown": [{"what": "Vth", "needs": "facts.s4.vth_n"}], "ask_user": [], "summary": ""}
        clean, dropped, _ = TB.validate_reply(r, b)
        self.assertEqual(dropped, [])
        self.assertEqual(len(clean["implications"]), 1)
        self.assertEqual(clean["unknown"][0]["needs"], "s4.vth_n")

    def test_broken_json_gets_one_repair_ask(self):
        n = [0]

        def chat(url, model, msgs, tools=None, **k):
            n[0] += 1
            return {"text": "{broken" if n[0] == 1 else json.dumps({"implications": [], "inconsistencies": [], "unknown": [], "ask_user": [], "summary": ""}), "tool_calls": [], "ms": 1}
        out = TB.llm_brief(brief("p3_saed90_wrong_supply_temp", "saed90"), "u", "m", chat=chat, use_skills=False)
        self.assertEqual(out["provenance"], "llm")
        self.assertEqual(n[0], 2)
