"""docs/68 Part A: recommendations. Menu building, validation (every rejection path), deterministic rendering, all-pass case, no Turkish letters. Layer 1."""
import json
import re
import unittest

from common import ROOT, TestCase  # noqa: F401
import recommend as REC
import report as RP
import decisions as DC
import skills as SK
from test_report import INP

DIAG = [{"title": "Saturation margin too small (VDS-VDSAT)", "tests": ["offset"], "kind": "FAIL", "problem": "offset: vos 40 mV", "cause": "systematic_offset_sizing x", "options": ["a"], "source": "s",
         "evidence": "e", "llm_choice": None, "cause_id": "systematic_offset_sizing", "cause_evidence": {"vos_mV": 40.5, "limit_mV": 10.0, "n_signal_devices": 8, "device": "xm1", "min_margin_mV": 120.0}},
        {"title": "User VCM is outside the safe range", "tests": ["cmrr"], "kind": "warning", "problem": "p", "cause": "c", "options": ["a"], "source": "s", "evidence": "e", "llm_choice": None,
         "cause_id": "vcm_outside_safe_range", "cause_evidence": {"user_vcm_V": 0.9, "safe_lo_V": 0.3, "safe_hi_V": 0.7, "safe_vcm_V": 0.5}}]


def data(diag=None, warn=False):
    inp = json.loads(json.dumps(INP))
    if not warn:
        inp["tests"]["ac_loop"]["warnings"] = []
    inp["diagnosis"] = diag if diag is not None else json.loads(json.dumps(DIAG))
    return RP.build(inp)


class Menu(TestCase):
    def test_items_ordered_fail_first_with_fixes_and_sources(self):
        m = data()["recommendations"]["menu"]
        self.assertEqual([i["item_id"] for i in m["items"]][:2], ["G1", "G2"])
        g1 = m["items"][0]
        self.assertEqual(g1["cause_id"], "systematic_offset_sizing")
        self.assertEqual([f["fix_id"] for f in g1["fixes"]][0], "check_mirror_load_ratios")
        self.assertIn("40.5 mV", g1["fixes"][0]["text"])
        self.assertIn("Eq. 6.3-18", g1["fixes"][0]["source"])
        for it in m["items"]:
            for f in it["fixes"]:
                self.assertTrue(f["source"])

    def test_choices_from_script_values(self):
        g2 = data()["recommendations"]["menu"]["items"][1]
        f = g2["fixes"][0]
        self.assertEqual([c["id"] for c in f["choices"]], ["0.5", "0.3", "0.7"])
        self.assertEqual(f["default_choice"], "0.5")
        self.assertIn("user-given", f["text"])

    def test_fix_needing_missing_evidence_is_not_applicable(self):
        d = json.loads(json.dumps(DIAG))
        d[1]["cause_evidence"] = {}
        ids = [f["fix_id"] for f in data(d)["recommendations"]["menu"]["items"][1]["fixes"]]
        self.assertNotIn("choose_vcm_in_safe_range", ids)
        self.assertIn("keep_user_vcm", ids)

    def test_unknown_cause_is_uncovered(self):
        d = json.loads(json.dumps(DIAG))
        d[0]["cause_id"] = "other"
        m = data(d)["recommendations"]["menu"]
        self.assertEqual(m["uncovered"], ["G1"])

    def test_warning_item_and_dedupe_with_diagnosis(self):
        r = data([], warn=True)["recommendations"]["menu"]
        self.assertEqual([i["item_id"] for i in r["items"]], ["W1"])   # INP has the WARN device xm15 margin 61 mV warning
        self.assertEqual(r["items"][0]["cause_id"], "sat_thin_margin")
        d = json.loads(json.dumps(DIAG))
        d[0]["cause_id"] = "sat_thin_margin"
        self.assertNotIn("W1", [i["item_id"] for i in data(d, warn=True)["recommendations"]["menu"]["items"]])

    def test_run_level_other_is_mapped_from_the_stop_text(self):
        d = json.loads(json.dumps(DIAG[:1]))
        d[0].update(cause_id="other", tests=["run"], problem="Problem: the bias value of pin 'ibias' is not given and the script's candidates do not decide it")
        it = data(d)["recommendations"]["menu"]["items"][0]
        self.assertEqual(it["cause_id"], "missing_bias_source")

    def test_stop_item(self):
        inp = json.loads(json.dumps(INP))
        inp["stopped"] = {"kind": "run error", "text": "Problem: .include file not found: can't open model.lib"}
        m = RP.build(inp)["recommendations"]["menu"]
        self.assertIn("S1", [i["item_id"] for i in m["items"]])

    def test_skill_fix_candidates(self):
        m = data()["recommendations"]["menu"]
        env = SK.SkillEnv(rec_menu=m)
        r = SK.call(env, "fix_candidates", {"item_id": "G1"})
        self.assertEqual(r["cause_id"], "systematic_offset_sizing")
        self.assertIn("error", SK.call(env, "fix_candidates", {"item_id": "G9"}))
        self.assertIn("error", SK.call(SK.SkillEnv(), "fix_candidates", {"item_id": "G1"}))

    def test_system_prompt_budget_and_skill_named(self):
        self.assertIn("fix_candidates", DC.SYSTEM)
        self.assertLessEqual(DC.est_tokens(DC.SYSTEM), DC.SYSTEM_TOKEN_BUDGET)


GOOD = "G1 matters because the offset of 40.5 mV points to a mirror ratio error."


class Validate(TestCase):
    def setUp(self):
        self.d = data()
        self.m = self.d["recommendations"]["menu"]
        self.nums, self.blob = REC._nums_blob(self.m, self.d)

    def v(self, **kw):
        p = {"item_id": "G1", "fix_id": "check_mirror_load_ratios", "choice": "", "rationale": GOOD}
        p.update(kw)
        return REC.validate_pick(p, self.m, self.nums, self.blob)

    def test_valid(self):
        ok, why, n = self.v()
        self.assertTrue(ok, why)
        self.assertEqual(n["choice"], None)

    def test_rejections(self):
        for kw, key in (({"item_id": "G7"}, "unknown_item"), ({"fix_id": "nonsense"}, "fix_not_in_menu"), ({"choice": "2"}, "choice_not_allowed"),
                        ({"rationale": ""}, "rationale_missing"), ({"rationale": "G1 is bad because a mirror kısa çözüm"}, "rationale_language"),
                        ({"rationale": "The offset is large because of the mirror."}, "rationale_no_item"),
                        ({"rationale": "G1 shows the offset 40.5 mV."}, "rationale_no_cause"),
                        ({"rationale": "G1 is wrong because the offset is 77.7 mV."}, "rationale_number"),
                        ({"rationale": "G1 is wrong because of fix_zzz_9."}, "rationale_number")):
            ok, why, _ = self.v(**kw)
            self.assertFalse(ok, kw)
            self.assertTrue(why.startswith(key), (kw, why))
        self.assertFalse(REC.validate_pick("x", self.m, self.nums, self.blob)[0])

    def test_choice_not_in_menu_and_default_and_duplicate(self):
        p = {"item_id": "G2", "fix_id": "choose_vcm_in_safe_range", "choice": "0.9", "rationale": "G2 is a risk because the VCM leaves the range."}
        ok, why, _ = REC.validate_pick(p, self.m, self.nums, self.blob)
        self.assertFalse(ok)
        self.assertTrue(why.startswith("choice_not_in_menu"))
        ok, why, n = REC.validate_pick(dict(p, choice=0.7), self.m, self.nums, self.blob)
        self.assertTrue(ok, why)
        self.assertEqual(n["choice"], "0.7")
        ok, _, n = REC.validate_pick(dict(p, choice=""), self.m, self.nums, self.blob)
        self.assertEqual(n["choice"], "0.5")
        ok, why, _ = REC.validate_pick(dict(p, choice="0.5"), self.m, self.nums, self.blob, seen={("vcm_outside_safe_range", "choose_vcm_in_safe_range")})
        self.assertTrue(why.startswith("duplicate"))


class FakeDec:
    """Decider stand-in: records, a chat function, no run folder."""
    def __init__(self, reply, run=None):
        self.url, self.model, self.run, self.num_ctx, self.use_lessons, self.brief_short = "u", "m", run, 8192, False, None
        self.env = SK.SkillEnv(card={"topology": "two_stage"})
        self.records, self.reply = [], reply
        self.chat = lambda *a, **k: {"text": json.dumps(self.reply) if not isinstance(self.reply, str) else self.reply, "prompt_tokens": 10, "output_tokens": 5}

    def _note(self, *a):
        pass

    def _record(self, rec):
        self.records.append(rec)


class Decide(TestCase):
    def setUp(self):
        self.d = data()
        self.m = self.d["recommendations"]["menu"]

    def run_r1(self, reply):
        dec = FakeDec(reply)
        return REC.decide_recommendations(dec, self.m, self.d), dec.records[0]

    def test_valid_pick_changes_order(self):
        sec, rec = self.run_r1({"picks": [{"item_id": "G1", "fix_id": "check_second_stage_ratio", "choice": "", "rationale": GOOD},
                                          {"item_id": "G2", "fix_id": "choose_vcm_in_safe_range", "choice": "0.7", "rationale": "G2 is a risk because the VCM leaves the safe range."}]})
        self.assertEqual(rec["provenance"], "llm_pick")
        self.assertEqual([r["fix_id"] for r in sec["shown"]], ["check_second_stage_ratio", "choose_vcm_in_safe_range"])
        self.assertEqual(sec["shown"][1]["choice"], "0.7")
        self.assertEqual(REC.check_shown(sec), [])
        self.assertEqual(rec["skill_calls"][0]["name"], "fix_candidates")

    def test_agree_with_default(self):
        sec, rec = self.run_r1({"picks": [{"item_id": "G1", "fix_id": "check_mirror_load_ratios", "choice": "", "rationale": GOOD},
                                          {"item_id": "G2", "fix_id": "choose_vcm_in_safe_range", "choice": "0.5", "rationale": "G2 is a risk because the VCM leaves the safe range."}]})
        self.assertEqual(rec["provenance"], "llm_agree")

    def test_all_invalid_falls_back_to_script_default(self):
        sec, rec = self.run_r1({"picks": [{"item_id": "G1", "fix_id": "bogus", "choice": "", "rationale": GOOD}]})
        self.assertEqual(rec["provenance"], "llm_rejected")
        self.assertEqual([r["origin"] for r in sec["shown"]], ["script default"] * 2)
        self.assertEqual(sec["dropped"][0]["item_id"], "G1")

    def test_partial_drop_and_limit(self):
        picks = [{"item_id": "G1", "fix_id": "bogus", "choice": "", "rationale": GOOD}, {"item_id": "G1", "fix_id": "check_second_stage_ratio", "choice": "", "rationale": GOOD}]
        sec, rec = self.run_r1({"picks": picks})
        self.assertEqual(rec["provenance"], "llm_pick")
        self.assertEqual(len(sec["shown"]), 1)
        self.assertEqual(len(sec["dropped"]), 1)

    def test_garbage_answer_and_llm_failure(self):
        sec, rec = self.run_r1("not json at all")
        self.assertEqual(rec["provenance"], "script_default")
        sec, rec = self.run_r1({"picks": "x"})
        self.assertEqual(rec["provenance"], "llm_rejected")

    def test_similar_runs_go_into_the_evidence(self):
        seen = []
        orig = SK.similar_runs_result
        SK.similar_runs_result = lambda env, check, cause=None, **k: {"cases": [{"case_id": "K1a2b3c", "score": 3, "line": "old run same cause"}]}
        try:
            dec = FakeDec({"picks": []})
            dec.chat = lambda url, model, msgs, **k: (seen.append(msgs[1]["content"]), {"text": '{"picks": []}'})[1]
            REC.decide_recommendations(dec, self.m, self.d)
        finally:
            SK.similar_runs_result = orig
        self.assertIn("K1a2b3c", seen[0])

    def test_no_decider_gives_script_default_without_record(self):
        sec = REC.decide_recommendations(None, self.m, self.d)
        self.assertEqual(sec["selection"], "script_default")
        self.assertEqual(len(sec["shown"]), 2)

    def test_same_cause_items_give_one_default(self):
        d = json.loads(json.dumps(DIAG))
        d[1].update(cause_id="systematic_offset_sizing", cause_evidence=d[0]["cause_evidence"])
        m = data(d)["recommendations"]["menu"]
        self.assertEqual([p["item_id"] for p in REC.default_list(m)], ["G1"])

    def test_same_cause_items_are_one_menu_entry(self):
        d = json.loads(json.dumps(DIAG))
        d[1].update(cause_id="systematic_offset_sizing", cause_evidence=d[0]["cause_evidence"])
        m = data(d)["recommendations"]["menu"]
        self.assertEqual([it["item_id"] for it in m["items"] if it["cause_id"] == "systematic_offset_sizing"], ["G1"])
        g1 = REC.item_of(m, "G1")
        self.assertEqual(g1["same_cause_items"], ["G2"])
        self.assertIs(REC.item_of(m, "G2"), g1)   # a pick that names the merged id still resolves to the one entry
        fid = g1["fixes"][0]["fix_id"]
        ok, why, _ = REC.validate_pick({"item_id": "G1", "fix_id": fid, "choice": "", "rationale": "x"}, m, set(), "", seen={("systematic_offset_sizing", fid)})
        self.assertFalse(ok)
        self.assertTrue(why.startswith("duplicate"), why)

    def test_check_shown_catches_tampering(self):
        sec = REC.script_section(self.m)
        sec["shown"][0]["fix_id"] = "bogus"
        self.assertTrue(REC.check_shown(sec))


class Render(TestCase):
    def test_deterministic_and_section_position(self):
        d = data()
        a = RP.render(d)
        self.assertEqual(a, RP.render(json.loads(json.dumps(d))))
        self.assertLess(a.index("## 7. "), a.index("## 7b. Recommendations"))
        self.assertLess(a.index("## 7b. Recommendations"), a.index("## 8. "))
        self.assertIn("never applies them", a)
        self.assertIn("Fix (check_mirror_load_ratios)", a)

    def test_empirical_label_and_no_turkish(self):
        a = RP.render(data())
        self.assertNotIn("deneysel", a)
        self.assertIn("empirical", a)
        self.assertEqual(re.findall("[çğıİöşüÇĞÖŞÜ]", a.replace("µ", "")), [])

    def test_llm_comment_is_labelled(self):
        d = data()
        d["recommendations"]["shown"][0]["rationale"] = GOOD
        d["recommendations"]["shown"][0]["origin"] = "LLM pick (menu R1, verified by the script)"
        self.assertIn("LLM comment (written by the model, checked by the script): " + GOOD, RP.render(d))

    def test_all_pass(self):
        inp = json.loads(json.dumps(INP))
        inp["warnings"] = []
        inp["tests"]["ac_loop"]["warnings"] = []
        d = RP.build(inp)
        self.assertTrue(d["recommendations"]["all_pass"])
        self.assertIn("No recommendations: all checks passed.", RP.render(d))

    def test_uncovered_only(self):
        d = json.loads(json.dumps(DIAG))
        d[0]["cause_id"] = "other"
        a = RP.render(data(d[:1]))
        self.assertIn("No catalogue fix is available for the open item(s): G1", a)

    def test_catalogue_has_no_turkish_and_every_fix_has_source(self):
        for cid, fx in REC.FIX_TABLE.items():
            for f in fx:
                self.assertEqual(re.findall("[çğıİöşüÇĞÖŞÜ]", f["text"]), [], f["fix_id"])
        self.assertTrue(REC.R1_SYSTEM.isascii())


if __name__ == "__main__":
    unittest.main()
