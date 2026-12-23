"""D4 fixes (docs/62, 2026-12-22): script cause -> class table, non-overlapping class labels, evidence rule for a deviation, think flag. Layer 1."""
import json
import re
import tempfile
import unittest

from common import ROOT, TestCase  # noqa: F401
import d4tables as T
import decisions as DC
import skills as SK
from test_decisions import Fake, reply, call

M_NEG = "device xm15 margin -248 mV < 50 mV ... xm17 -237, xm19 -201"                      # regex default real_circuit_property
M_PIN = "Run error: list index out of range; the ibias pin is the source of a PMOS diode"   # default structural_pin_or_bias


def mk(fake, msg, **kw):
    kw.setdefault("use_skills", False)
    env = SK.SkillEnv(card={"topology": "fco"}, tech="gf180", messages=[msg])
    return DC.Decider(env, run=tempfile.mkdtemp(), url="u", model="m", chat=fake, **kw)


class CauseTable(TestCase):
    def test_every_diagnose_cause_has_a_class(self):
        src = (ROOT / "engine/diagnose.py").read_text()
        ids = set(re.findall(r'_cause\("([a-z_0-9]+)"', src))
        self.assertTrue(ids)
        for cid in ids - {"other"}:
            self.assertIn(cid, T.CAUSE_CLASS, cid)
        for cls in T.CAUSE_CLASS.values():
            self.assertIn(cls, DC.CLASSES)

    def test_evidence_maps_causes_and_reports_agreement(self):
        ev = T.evidence(M_NEG, "real_circuit_property", ["sat_wrong_bias", "sat_thin_margin"])
        self.assertEqual(ev["top_cause_class"], "structural_pin_or_bias")
        self.assertFalse(ev["agree"])
        self.assertIn("structural_pin_or_bias", ev["class_support"])
        self.assertIn("real_circuit_property", ev["class_support"])   # from the negative_margin flag
        self.assertTrue(T.evidence(M_NEG, "real_circuit_property", ["sat_thin_margin"])["agree"])

    def test_skill_returns_class_without_run_data(self):
        env = SK.SkillEnv(card={"topology": "fco"}, messages=[M_NEG])
        r = SK.call(env, "diagnose_rank", {"test_id": "ac_loop"})
        self.assertEqual(r["script_class"], "real_circuit_property")
        self.assertEqual([f["flag"] for f in r["message_flags"]], ["negative_margin"])
        self.assertNotIn("error", r)


class ToolLimitRegex(TestCase):
    def test_real_negative_margin_is_not_a_tool_limit(self):
        self.assertEqual(DC.script_class("device xm4 margin -1050 mV < 50 mV"), "real_circuit_property")

    def test_remaining_tool_limit_cases(self):
        for msg in ("second PSP Operation Point block", "the official PSP-free Operation Point table", "second block of the .op", "0 subckts found", "device xm4 margin -1048 mV < 50 mV while the .op table says Saturation", "netlist.sch is not a netlist"):
            self.assertEqual(DC.script_class(msg), "tool_limit_known", msg)


class Labels(TestCase):
    def test_ids_unchanged_and_no_overlap_words(self):
        self.assertEqual(DC.CLASSES, ("param_fixable", "structural_card", "structural_pin_or_bias", "structural_tech", "real_circuit_property", "tool_limit_known"))
        self.assertEqual(set(DC.CLASS_LABEL), set(DC.CLASSES))
        card_label = re.sub(r"\(example:.*\)", "", DC.CLASS_LABEL["structural_card"]).lower()
        for w in ("bias", "pin role"):
            self.assertNotIn(w, card_label)
        self.assertIn("bias", DC.CLASS_LABEL["structural_pin_or_bias"])
        self.assertIn("vcm", DC.CLASS_LABEL["structural_card"].lower())


class Deviation(TestCase):
    def test_default_pick_needs_no_evidence(self):
        d = mk(Fake(reply({"pick": "real_circuit_property", "cites": [], "why": "margins"}), reply({"pick": "use_script_default_and_flag", "cites": [], "why": "x"})), M_NEG)
        out = DC.decide_failed_check(d, "ac_loop", M_NEG)
        self.assertEqual(out["records"][0]["provenance"], "llm_agree")

    def test_deviation_without_contradicting_evidence_is_rejected(self):
        d = mk(Fake(reply({"pick": "structural_card", "cites": ["evidence.message"], "why": "card"}), reply({"pick": "use_script_default_and_flag", "cites": [], "why": "x"})), M_NEG)
        out = DC.decide_failed_check(d, "ac_loop", M_NEG)
        a = out["records"][0]
        self.assertEqual((a["provenance"], a["reason"]), ("llm_rejected", "no contradicting evidence for the deviation"))
        self.assertEqual(out["class"], "real_circuit_property")   # the script class stays

    def test_deviation_with_class_support_is_accepted(self):
        msg = "device xm4 margin -1048 mV < 50 mV while the .op table says Saturation (second PSP Operation Point block)"
        self.assertEqual(DC.script_class(msg), "tool_limit_known")
        # message has the negative_margin flag -> real_circuit_property is supported; cite the class-bearing evidence field
        d = mk(Fake(reply({"pick": "real_circuit_property", "cites": ["evidence.class_support"], "why": "margin"}), reply({"pick": "use_script_default_and_flag", "cites": [], "why": "x"})), msg)
        out = DC.decide_failed_check(d, "ac_loop", msg)
        self.assertEqual(out["records"][0]["provenance"], "llm_pick")
        self.assertEqual(out["class"], "real_circuit_property")

    def test_indexed_and_prefixed_cites_count_for_the_evidence_rule(self):
        msg = "device xm4 margin -1048 mV < 50 mV while the .op table says Saturation (second PSP Operation Point block)"
        for cite in ("diagnose_rank.message_flags[0].supports[0]", "skills.diagnose_rank.class_support", "evidence.skills.diagnose_rank.class_support"):
            d = mk(Fake(reply({"pick": "real_circuit_property", "cites": [cite], "why": "margin"}), reply({"pick": "use_script_default_and_flag", "cites": [], "why": "x"})), msg, use_skills=True)
            out = DC.decide_failed_check(d, "ac_loop", msg)
            self.assertEqual(out["records"][0]["provenance"], "llm_pick", cite)

    def test_cite_present_but_class_not_supported_is_rejected(self):
        d = mk(Fake(reply({"pick": "structural_tech", "cites": ["evidence.class_support"], "why": "tech"}), reply({"pick": "use_script_default_and_flag", "cites": [], "why": "x"})), M_NEG)
        out = DC.decide_failed_check(d, "ac_loop", M_NEG)
        self.assertEqual(out["records"][0]["provenance"], "llm_rejected")

    def test_supported_class_without_class_bearing_cite_is_rejected(self):
        msg = "device xm4 margin -1048 mV < 50 mV while the .op table says Saturation"
        d = mk(Fake(reply({"pick": "real_circuit_property", "cites": ["evidence.test"], "why": "margin"}), reply({"pick": "use_script_default_and_flag", "cites": [], "why": "x"})), msg)
        self.assertEqual(DC.decide_failed_check(d, "ac_loop", msg)["records"][0]["provenance"], "llm_rejected")

    def test_skill_cite_counts(self):
        msg = "device xm4 margin -1048 mV < 50 mV while the .op table says Saturation"
        d = mk(Fake(call("diagnose_rank", {"test_id": "ac_loop"}), reply({"pick": "real_circuit_property", "cites": ["diagnose_rank.class_support"], "why": "margin"}),
                    reply({"pick": "use_script_default_and_flag", "cites": [], "why": "x"})), msg, use_skills=True)
        out = DC.decide_failed_check(d, "ac_loop", msg)
        self.assertEqual(out["records"][0]["provenance"], "llm_pick")

    def test_top_cause_class_from_ranking_supports_pick(self):
        ev = T.evidence("some message", "structural_card", ["sat_wrong_bias"])
        self.assertTrue(T.deviation_check("structural_pin_or_bias", "structural_card", ["diagnose_rank.top_cause_class"], ev)[0])
        self.assertFalse(T.deviation_check("structural_pin_or_bias", "structural_card", ["diagnose_rank.title"], ev)[0])


class Think(TestCase):
    def test_think_flag_only_for_d4(self):
        seen = []

        def chat(url, model, msgs, tools=None, **k):
            seen.append(k.get("num_predict"))
            return reply({"pick": "a", "cites": [], "why": "x"})
        env = SK.SkillEnv(card={"topology": "fco"})
        menu = [{"id": "a", "label": "A", "default": True}, {"id": "b", "label": "B"}]
        d = DC.Decider(env, run=tempfile.mkdtemp(), url="u", model="m", chat=chat, use_skills=False, think_d4=True)
        self.assertTrue(d.decide("D4:t:class", "q", menu)["think"])
        self.assertFalse(d.decide("D3", "q", menu)["think"])
        self.assertEqual(seen, [DC.THINK_NUM_PREDICT, DC.NUM_PREDICT])

    def test_no_llm_path_unchanged(self):
        env = SK.SkillEnv(card={"topology": "fco"}, messages=[M_NEG])
        d = DC.Decider(env, run=tempfile.mkdtemp())   # no url, no chat
        out = DC.decide_failed_check(d, "ac_loop", M_NEG)
        self.assertEqual(out["class"], "real_circuit_property")
        self.assertEqual([r["provenance"] for r in out["records"]], ["script_default", "script_default"])


if __name__ == "__main__":
    unittest.main()
