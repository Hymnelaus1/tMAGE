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
        return {"implications": [{"test": "power_area", "statement": "The power result shifts because the supply differs from the record.", "cites": ["c4", "vdd"]}],
                "inconsistencies": [{"check_id": "c4", "statement": "The netlist supply voltage differs from the PDK record, which may bias the results.", "cites": ["net.supply", "vdd"], "severity": "warn"},
                                    {"check_id": "c5", "statement": "The netlist temperature differs from the PDK record, which may shift the results.", "cites": ["net.temp", "temp_nom"], "severity": "warn"}],
                "unknown": [{"what": "Vth of the devices", "needs": "s4.vth_n"}], "ask_user": [{"question": "Which supply voltage does the user want, and why is the value different?", "cites": ["net.supply", "vdd"]}], "summary": "Besleme ve sıcaklık kayıttan farklı."}

    def test_good_reply_passes(self):
        clean, dropped, added = TB.validate_reply(self.good(), self.b)
        self.assertEqual(dropped, [])
        self.assertEqual(len(clean["inconsistencies"]), 2)
        self.assertEqual(added, [])

    def test_invented_number_is_dropped(self):
        r = self.good()
        r["implications"][0]["statement"] = "A 2.4 V overdrive because of the supply difference distorts the power result."
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual(clean["implications"], [])
        self.assertIn("number", dropped[0]["reason"])

    def test_derived_number_is_dropped(self):
        r = self.good()
        r["inconsistencies"][0]["statement"] = "The supply is 2.1 V above the record, so the result shifts because of it."   # 3.3 - 1.2 is not in the brief
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual([i["check_id"] for i in clean["inconsistencies"]], ["c5"])

    def test_unknown_cite_and_empty_cites_dropped(self):
        r = self.good()
        r["implications"].append({"test": "psrr", "statement": "The value shifts because of the supply.", "cites": ["nonsense"]})
        r["implications"].append({"test": "psrr", "statement": "The value shifts because of the supply.", "cites": []})
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual(len(clean["implications"]), 1)
        self.assertEqual(len(dropped), 2)

    def test_check_that_is_ok_cannot_be_flagged(self):
        r = self.good()
        r["inconsistencies"] = [{"check_id": "c1", "statement": "The result is invalid because the models are wrong.", "cites": ["net.models", "devices"], "severity": "error"}]
        clean, dropped, _ = TB.validate_reply(r, self.b)
        self.assertEqual(clean["inconsistencies"], [])

    def test_null_check_remark_needs_two_cites_and_is_labelled(self):
        r = self.good()
        r["inconsistencies"] = [{"check_id": None, "statement": "The library and the supply look inconsistent, which may bias the result.", "cites": ["net.libs"], "severity": "warn"},
                                {"check_id": None, "statement": "The library and the supply look inconsistent, which may bias the result.", "cites": ["net.libs", "pdk"], "severity": "warn"}]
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
        self.assertIn("script warning, not named by the model", page)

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


class EnglishAndTouched(TestCase):
    """Task 2 (b) English sentences, (d) implications only for tests touched by a non-ok check, (c) cause word."""
    def setUp(self):
        self.b = brief("p3_saed90_wrong_supply_temp", "saed90")

    def rep(self, **kw):
        base = {"implications": [], "inconsistencies": [], "unknown": [], "ask_user": [], "summary": ""}
        base.update(kw)
        return base

    def test_english_sentence_with_id_and_cause_passes(self):
        clean, dropped, _ = TB.validate_reply(self.rep(inconsistencies=[{"check_id": "c4", "statement": "Check c4 fails because the supply differs from the record supply.", "cites": ["c4", "vdd"], "severity": "warn"}]), self.b)
        self.assertEqual(len(clean["inconsistencies"]), 1)
        self.assertEqual(dropped, [])

    def test_implication_for_untouched_test_dropped(self):
        clean, dropped, _ = TB.validate_reply(self.rep(implications=[{"test": "cmrr", "statement": "CMRR shifts because the supply is wrong.", "cites": ["c4"]}]), self.b)
        self.assertEqual(clean["implications"], [])
        self.assertEqual(dropped[0]["code"], "no_nonok_check")

    def test_clean_brief_has_no_implications(self):
        b = brief("saed90_clean", "saed90")
        clean, dropped, _ = TB.validate_reply(self.rep(implications=[{"test": "power_area", "statement": "Power shifts because the supply is wrong.", "cites": ["vdd"]}]), b)
        self.assertEqual(clean["implications"], [])
        self.assertEqual(dropped[0]["code"], "no_nonok_check")

    def test_restating_sentence_without_cause_dropped(self):
        clean, dropped, _ = TB.validate_reply(self.rep(implications=[{"test": "power_area", "statement": "The power was measured at the supply voltage.", "cites": ["c4"]}]), self.b)
        self.assertEqual(clean["implications"], [])
        self.assertEqual(dropped[0]["code"], "restates_value")

    def test_page_counts_reasons(self):
        clean, dropped, added = TB.validate_reply(self.rep(implications=[{"test": "cmrr", "statement": "CMRR shifts because the supply is wrong.", "cites": ["c4"]}]), self.b)
        self.assertIn("Model sentences dropped by the check: 1", TB.page_md(self.b, clean, dropped, added))


class Cites(TestCase):
    def test_prefixed_cites_are_normalised(self):
        b = brief("p3_saed90_wrong_supply_temp", "saed90")
        r = {"implications": [{"test": "power_area", "statement": "The power result shifts because the supply differs from the record.", "cites": ["tech_brief", "checks.c4", "facts.vdd"]}],
             "inconsistencies": [{"check_id": "c4", "statement": "There is a deviation because the supply is different.", "cites": ["checks.c4", "facts.net.supply"], "severity": "warn"}],
             "unknown": [{"what": "Vth değeri", "needs": "facts.s4.vth_n"}], "ask_user": [], "summary": ""}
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
