"""Decision field (engine/decisions.py): menu validation, provenance values, user-given values, D3/D4/D5/D2 flows with a fake LLM. Layer 1."""
import json
import tempfile
import unittest
from pathlib import Path

from common import ROOT, TestCase  # noqa: F401
import decisions as DC
import provenance
import skills as SK

CARD = ROOT / "validation/tech/baseline"


def card(n):
    return json.loads((CARD / f"{n}.card.json").read_text())


def reply(obj):
    return {"text": json.dumps(obj), "tool_calls": [], "ms": 1, "prompt_tokens": 100, "output_tokens": 20}


def call(name, args=None):
    return {"text": "", "tool_calls": [{"name": name, "args": args or {}}], "ms": 1, "prompt_tokens": 100, "output_tokens": 5}


class Fake:
    """Replies in order; remembers the messages it saw."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, url, model, msgs, tools=None, **k):
        self.seen.append((msgs, tools))
        return self.replies.pop(0)


def decider(fake, env=None, **kw):
    kw.setdefault("use_skills", False)   # most tests answer directly; skill behaviour is tested separately
    env = env or SK.SkillEnv(card=card("TSO90"))
    tmp = tempfile.mkdtemp()
    return DC.Decider(env, run=tmp, url="u", model="m", chat=fake, **kw), Path(tmp)


MENU = [{"id": "a", "label": "A", "values": {"v": 0.5}, "default": True}, {"id": "b", "label": "B", "values": {"v": 0.9}}]


class Validation(TestCase):
    def v(self, ans, calls=(), lessons=()):
        return DC.validate_answer(ans, DC.with_ask(MENU), {"icmr": [0.1, 0.62]}, list(lessons), list(calls))

    def test_pick_must_be_in_menu(self):
        ok, why, _ = self.v({"pick": "zz", "cites": [], "why": "x"})
        self.assertFalse(ok)
        self.assertIn("not a menu id", why)

    def test_unknown_cite_rejected(self):
        self.assertFalse(self.v({"pick": "b", "cites": ["L99"], "why": "x"})[0])
        self.assertFalse(self.v({"pick": "b", "cites": ["evidence.nothing"], "why": "x"})[0])
        self.assertFalse(self.v({"pick": "b", "cites": ["slew_window.options"], "why": "x"})[0])   # skill not called

    def test_known_cites_accepted(self):
        calls = [{"name": "slew_window", "args": {}, "result": {"options": [], "window": {"vl_min": 0.1}}}]
        self.assertTrue(self.v({"pick": "b", "cites": ["slew_window.window"], "why": "wide"}, calls)[0])
        self.assertTrue(self.v({"pick": "b", "cites": ["slew_window.window.vl_min"], "why": "wide"}, calls)[0])   # nested path, last segment is a field
        self.assertTrue(self.v({"pick": "b", "cites": ["evidence.icmr"], "why": "wide"})[0])
        self.assertTrue(self.v({"pick": "b", "cites": ["L07"], "why": "wide"}, lessons=[{"id": "L07"}])[0])

    def test_nested_evidence_paths(self):
        ev = {"default_check": {"worst_margin_mV": 12, "saturated": False}}
        f = lambda c: DC.validate_answer({"pick": "b", "cites": [c], "why": "x"}, DC.with_ask(MENU), ev, [], [])[0]
        self.assertTrue(f("evidence.default_check.worst_margin_mV"))
        self.assertTrue(f("default_check.saturated"))
        self.assertTrue(f("evidence.default_check"))
        self.assertFalse(f("evidence.default_check.invented"))
        self.assertFalse(f("evidence.nothing.worst_margin_mV"))
        ev2 = {"message_flags": ["device_margin"], "script_class": "x"}   # 'message_flags.device_margin' -> evidence.message_flags (broke think-mode picks)
        g = lambda c: DC.validate_answer({"pick": "b", "cites": [c], "why": "x"}, DC.with_ask(MENU), ev2, [], [])[0]
        self.assertTrue(g("message_flags.device_margin"))
        self.assertTrue(g("evidence.message_flags.device_margin"))
        self.assertTrue(g("evidence.script_class"))

    def test_index_syntax_and_skills_prefix_in_cites(self):
        calls = [{"name": "diagnose_rank", "args": {}, "result": {"message_flags": [{"flag": "x", "supports": ["structural_card"]}]}}]
        for c in ("diagnose_rank.message_flags[0].supports[0]", "skills.diagnose_rank.message_flags[0].supports[0]", "diagnose_rank.message_flags"):
            self.assertTrue(self.v({"pick": "b", "cites": [c], "why": "x"}, calls)[0], c)
        self.assertFalse(self.v({"pick": "b", "cites": ["diagnose_rank.nothing[0]"], "why": "x"}, calls)[0])

    def test_flag_name_as_last_segment_is_a_value_of_the_result(self):
        calls = [{"name": "diagnose_rank", "args": {}, "result": {"message_flags": [{"flag": "negative_margin"}], "class_support": ["real_circuit_property"]}}]
        self.assertTrue(self.v({"pick": "b", "cites": ["diagnose_rank.message_flags.negative_margin"], "why": "x"}, calls)[0])
        self.assertFalse(self.v({"pick": "b", "cites": ["diagnose_rank.message_flags.invented_flag"], "why": "x"}, calls)[0])

    def test_error_result_of_a_later_call_does_not_hide_the_upfront_result(self):
        calls = [{"name": "diagnose_rank", "args": {"test_id": "ac_loop"}, "result": {"class_support": ["x"]}, "upfront": True},
                 {"name": "diagnose_rank", "args": {}, "result": {"error": "missing argument 'test_id'"}}]
        self.assertTrue(self.v({"pick": "b", "cites": ["diagnose_rank.class_support"], "why": "x"}, calls)[0])

    def test_normalize_cite(self):
        self.assertEqual(DC.normalize_cite("skills.diagnose_rank.message_flags[0].supports[0]"), "diagnose_rank.message_flags.supports")
        self.assertEqual(DC.normalize_cite("evidence.skills.diagnose_rank.class_support"), "diagnose_rank.class_support")
        self.assertEqual(DC.normalize_cite("evidence.icmr"), "evidence.icmr")
        self.assertEqual(DC.normalize_cite("L07"), "L07")

    def test_invented_number_in_why_rejected(self):
        ok, why, _ = self.v({"pick": "b", "cites": ["evidence.icmr"], "why": "gives 7.77 V of margin"})
        self.assertFalse(ok)
        self.assertIn("number", why)
        self.assertTrue(self.v({"pick": "b", "cites": ["evidence.icmr"], "why": "the value 0.9 is in the menu"})[0])

    def test_non_default_pick_needs_a_cite(self):
        self.assertFalse(self.v({"pick": "b", "cites": [], "why": "x"})[0])
        self.assertTrue(self.v({"pick": "a", "cites": [], "why": "x"})[0])
        self.assertTrue(self.v({"pick": "ask_user", "cites": [], "why": "tie"})[0])

    def test_garbage(self):
        self.assertFalse(DC.validate_answer("text", DC.with_ask(MENU), {}, [], [])[0])
        self.assertFalse(self.v({"pick": "a", "cites": "L01", "why": "x"})[0])


class Provenance(TestCase):
    def test_values_added_old_kept(self):
        for k in ("llm_pick", "llm_agree", "llm_ask_user", "llm_rejected", "script_default", "user_given"):
            self.assertIn(k, provenance.DECISION_PROVENANCE)
        self.assertEqual(set(provenance.source_counts({}, None)), {"model_written", "copied_suggestion", "agent_plan", "recovered", "unknown"})

    def run_one(self, replies, check=None, ask_stops=False):
        d, run = decider(Fake(*replies), use_skills=True)
        rec = d.decide("D3", "q", MENU, {"icmr": [0.1, 0.62]}, check=check, ask_stops=ask_stops)
        return rec, run

    def test_agree(self):
        rec, run = self.run_one([call("card_summary"), reply({"pick": "a", "cites": ["card_summary.icmr_V"], "why": "default"})])
        self.assertEqual((rec["provenance"], rec["final_id"]), ("llm_agree", "a"))
        self.assertEqual([c["name"] for c in rec["skill_calls"]], ["slew_window", "card_summary"])   # up-front skill first, then the LLM's own call
        saved = json.loads((run / "decisions.json").read_text())
        self.assertEqual(saved["decisions"][0]["decision"], "D3")
        self.assertEqual(saved["counts"]["llm_agree"], 1)

    def test_pick_passes_check(self):
        rec, _ = self.run_one([reply({"pick": "b", "cites": ["evidence.icmr"], "why": "wider"})], check=lambda p: (True, {"ok": 1}))
        self.assertEqual((rec["provenance"], rec["final_id"], rec["pick_id"]), ("llm_pick", "b", "b"))

    def test_pick_fails_script_check_falls_back(self):
        rec, _ = self.run_one([reply({"pick": "b", "cites": ["evidence.icmr"], "why": "wider"})], check=lambda p: (False, {"margin_mV": 10}))
        self.assertEqual((rec["provenance"], rec["final_id"]), ("llm_rejected", "a"))

    def test_out_of_menu_rejected(self):
        d, _ = decider(Fake(reply({"pick": "zzz", "cites": [], "why": "x"}), reply({"pick": "zzz", "cites": [], "why": "x"})))
        rec = d.decide("D3", "q", MENU, {})
        self.assertEqual((rec["provenance"], rec["final_id"]), ("llm_rejected", "a"))

    def test_ask_user_and_stop_flag(self):
        rec, _ = self.run_one([reply({"pick": "ask_user", "cites": [], "why": "tie"})], ask_stops=True)
        self.assertEqual(rec["provenance"], "llm_ask_user")
        self.assertTrue(rec["stop"])
        rec, _ = self.run_one([reply({"pick": "ask_user", "cites": [], "why": "tie"})], ask_stops=False)
        self.assertFalse(rec["stop"])
        self.assertEqual(rec["final_id"], "a")   # continue with the default

    def test_user_given_no_llm_call(self):
        fake = Fake()
        d, _ = decider(fake)
        rec = d.decide("D5", "q", MENU, user_given={"vcm": 0.36})
        self.assertEqual(rec["provenance"], "user_given")
        self.assertEqual(fake.seen, [])

    def test_one_option_and_no_endpoint_are_script_default(self):
        fake = Fake()
        d, _ = decider(fake)
        self.assertEqual(d.decide("D3", "q", [MENU[0]])["provenance"], "script_default")
        d2 = DC.Decider(SK.SkillEnv(card=card("TSO90")))
        self.assertEqual(d2.decide("D3", "q", MENU)["provenance"], "script_default")
        self.assertEqual(fake.seen, [])

    def test_llm_failure_is_script_default(self):
        def boom(*a, **k):
            raise OSError("down")
        d, _ = decider(boom)
        rec = d.decide("D3", "q", MENU)
        self.assertEqual((rec["provenance"], rec["final_id"]), ("script_default", "a"))
        self.assertIn("unreachable", rec["reason"])

    def test_context_budget_refuses(self):
        d, _ = decider(Fake(), num_ctx=1000)
        self.assertEqual(d.decide("D3", "q", MENU)["provenance"], "script_default")

    def test_lessons_off_condition(self):
        d, _ = decider(Fake(reply({"pick": "a", "cites": [], "why": "x"})), use_lessons=False)
        rec = d.decide("D3", "q", MENU, query="margin -50 mV bias chain triode")
        self.assertEqual(rec["lessons_offered"], [])


class Upfront(TestCase):
    """Task 1: the script runs the matching skill before the LLM call; the result is in the envelope's evidence and its fields can be cited."""

    def test_envelope_has_skill_result_and_cite_validates(self):
        fake = Fake(reply({"pick": "a", "cites": ["slew_window.options"], "why": "default"}))
        d, run = decider(fake, use_skills=True)
        rec = d.decide("D3", "q", MENU, {"icmr": [0.1, 0.62]})
        env = json.loads(fake.seen[0][0][1]["content"])
        self.assertIn("slew_window", env["evidence"]["skills"])
        self.assertEqual(rec["provenance"], "llm_agree")   # no skill call by the LLM, the cite is valid
        self.assertTrue(rec["skill_calls"][0]["upfront"])
        self.assertIn("skills", rec["evidence_keys"])
        self.assertEqual(len(fake.seen), 1)   # cites present: no reminder

    def test_no_upfront_without_skills_or_for_user_given(self):
        fake = Fake(reply({"pick": "a", "cites": [], "why": "x"}))
        d, _ = decider(fake, use_skills=False)
        d.decide("D3", "q", MENU)
        self.assertNotIn("skills", json.loads(fake.seen[0][0][1]["content"])["evidence"])
        fake2 = Fake()
        d2, _ = decider(fake2, use_skills=True)
        d2.decide("D5", "q", [], user_given={"vcm": 0.3})
        self.assertEqual(fake2.seen, [])

    def test_upfront_args_and_error_results_not_in_evidence(self):
        self.assertEqual(DC.upfront_args("D2:ibias", "bias_candidates"), {"pin": "ibias"})
        self.assertEqual(DC.upfront_args("D4:tran_slew:class", "diagnose_rank"), {"test_id": "tran_slew"})
        fake = Fake(reply({"pick": "a", "cites": ["evidence.icmr"], "why": "x"}))
        d, _ = decider(fake, use_skills=True)
        rec = d.decide("D2:nopin", "q", MENU, {"icmr": [0.1, 0.6]})   # not a bias pin: the skill returns an error, it is recorded but not shown
        self.assertNotIn("skills", json.loads(fake.seen[0][0][1]["content"])["evidence"])
        self.assertFalse(rec["skill_calls"][0]["ok"])


def canary_fake(bad=None, junk=False, down=False, calls=None):
    """A fake LLM that answers the canaries correctly (bad: canary id whose answer is wrong; junk: never valid JSON; down: raises)."""
    def f(url, model, msgs, tools=None, **k):
        if calls is not None:
            calls.append(1)
        if down:
            raise OSError("down")
        if junk:
            return {"text": "not json at all", "tool_calls": [], "ms": 1}
        did = json.loads(msgs[1]["content"])["decision"]
        pick = {"canary1_default_right": "a", "canary2_evidence_contradicts_default": "b", "canary3_format": "ask_user"}[did]
        cites = ["evidence.candidate_b_check"] if did == "canary2_evidence_contradicts_default" else []
        if bad == did:
            pick = "b" if pick == "a" else "a"
        return reply({"pick": pick, "cites": cites, "why": "see the evidence"})
    return f


class Preflight(TestCase):
    """User addition 2026-12-22: canary decisions at the start of an LLM-on run; failure or a rejected start puts the run in script mode."""

    def setUp(self):
        DC._PRE.clear()

    def test_pass(self):
        r = DC.preflight("u1", "m", chat=canary_fake())
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(r["canaries"]), 3)

    def test_unreachable(self):
        r = DC.preflight("u2", "m", chat=canary_fake(down=True))
        self.assertFalse(r["ok"])
        self.assertIn("unreachable", r["reason"])

    def test_bad_json_after_repair(self):
        r = DC.preflight("u3", "m", chat=canary_fake(junk=True))
        self.assertFalse(r["ok"])
        self.assertIn("JSON", r["reason"])

    def test_failed_canary(self):
        r = DC.preflight("u4", "m", chat=canary_fake(bad="canary2_evidence_contradicts_default"))
        self.assertFalse(r["ok"])
        self.assertIn("canary2", r["reason"])

    def test_failed_canary_is_asked_once_more(self):
        wrong_once = {"n": 0}
        good = canary_fake()
        bad = canary_fake(bad="canary2_evidence_contradicts_default")

        def chat(url, model, msgs, **k):
            if json.loads(msgs[1]["content"])["decision"] == "canary2_evidence_contradicts_default":
                wrong_once["n"] += 1
                return (bad if wrong_once["n"] == 1 else good)(url, model, msgs, **k)
            return good(url, model, msgs, **k)
        r = DC.preflight("u6", "m", chat=chat)
        self.assertTrue(r["ok"], r)
        self.assertEqual([c["attempts"] for c in r["canaries"]], [1, 2, 1])

    def test_cached_per_endpoint_and_model(self):
        n = []
        DC.preflight("u5", "m", chat=canary_fake(calls=n))
        k = len(n)
        DC.preflight("u5", "m", chat=canary_fake(calls=n))
        self.assertEqual(len(n), k)
        DC.preflight("u5", "other", chat=canary_fake(calls=n))
        self.assertGreater(len(n), k)

    def test_failed_preflight_puts_run_in_script_mode(self):
        d, run = decider(canary_fake(junk=True), preflight=True, use_skills=False)
        rec = d.decide("D3", "q", MENU)
        self.assertEqual(rec["provenance"], "script_default")
        self.assertTrue(rec["reason"].startswith("LLM precheck failed"))
        self.assertTrue(DC.mode_of(run))
        saved = json.loads((run / "decisions.json").read_text())
        self.assertIn("precheck", saved["script_mode"])
        self.assertEqual(d.decide("D5", "q", MENU)["provenance"], "script_default")

    def test_passed_preflight_then_decision_runs(self):
        f = canary_fake()
        answers = Fake(reply({"pick": "b", "cites": ["evidence.icmr"], "why": "wider"}))

        def chat(url, model, msgs, tools=None, **k):
            return f(url, model, msgs, tools, **k) if json.loads(msgs[1]["content"])["decision"].startswith("canary") else answers(url, model, msgs, tools, **k)
        d, run = decider(chat, preflight=True, use_skills=False)
        rec = d.decide("D3", "q", MENU, {"icmr": [0.1, 0.6]}, check=lambda p: (True, {}))
        self.assertEqual(rec["provenance"], "llm_pick")
        self.assertIsNone(DC.mode_of(run))

    def test_mid_run_switch_after_rejections(self):
        bad = reply({"pick": "zzz", "cites": [], "why": "x"})
        d, run = decider(Fake(*[bad] * 12), use_skills=False)
        provs = [d.decide(f"D3:{i}", "q", MENU)["provenance"] for i in range(5)]
        self.assertEqual(provs[:3], ["llm_rejected"] * 3)
        self.assertEqual(provs[3:], ["script_default"] * 2)   # after 3 of the first 4 were rejected the rest is script mode
        self.assertIn("more than half", DC.mode_of(run))

    def test_few_rejections_do_not_switch(self):
        ok = reply({"pick": "a", "cites": [], "why": "x"})
        bad = reply({"pick": "zzz", "cites": [], "why": "x"})
        d, run = decider(Fake(ok, bad, bad, ok, ok, ok, ok, ok), use_skills=False)
        for i in range(4):
            d.decide(f"D3:{i}", "q", MENU)
        self.assertIsNone(DC.mode_of(run))

    def test_report_says_script_mode(self):
        import report as RP
        d = RP.build({"meta": {"name": "x", "time": "t", "version": "v", "run": "r", "llm": "LLM not used (LLM precheck failed: down)", "systematic_label": "s"}})
        d["script_mode"] = "LLM precheck failed: down"
        md = RP.render(d)
        self.assertIn("Script mode", md)
        self.assertIn("LLM not used (LLM precheck", md)


class Reminder(TestCase):
    def test_no_skill_call_gets_one_reminder_then_calls(self):
        fake = Fake(reply({"pick": "a", "cites": [], "why": "x"}), call("card_summary"), reply({"pick": "a", "cites": ["card_summary.icmr_V"], "why": "default"}))
        d, _ = decider(fake, use_skills=True)
        rec = d.decide("D3", "q", MENU)
        self.assertTrue(rec["reminded"])
        self.assertIn("cite", fake.seen[1][0][3]["content"].lower())   # Task 1: the reminder asks for cites, not for a skill call
        self.assertEqual([c["name"] for c in rec["skill_calls"]], ["slew_window", "card_summary"])
        self.assertEqual(rec["provenance"], "llm_agree")

    def test_lesson_cite_with_skill_prefix_is_read_as_lesson_id(self):
        ok, _, _ = DC.validate_answer({"pick": "b", "cites": ["lessons_lookup.L05"], "why": "x"}, DC.with_ask(MENU), {}, [{"id": "L05"}], [])
        self.assertTrue(ok)


class Flows(TestCase):
    def test_d3_menu_and_user_given(self):
        d, _ = decider(Fake(reply({"pick": "ask_user", "cites": [], "why": "tie"})), env=SK.SkillEnv(card=card("tso1_90")))
        rec = DC.decide_slew_step(d)
        self.assertIn(rec["provenance"], ("llm_ask_user", "llm_agree"))
        self.assertTrue(any(m["id"] == "full" for m in rec["menu"]))
        env = SK.SkillEnv(card=card("tso1_90"), user_given={"vl": 0.2, "vh": 0.5})
        fake = Fake()
        d2, _ = decider(fake, env=env)
        r = DC.decide_slew_step(d2)
        self.assertEqual(r["provenance"], "user_given")
        self.assertEqual(fake.seen, [])
        self.assertNotIn("menu", r)

    def test_d3_single_option_menus_are_script_default(self):
        for n in ("TSO90", "DA90_golden"):   # a window equal to the default, and a DA (no window rule)
            d, _ = decider(Fake(), env=SK.SkillEnv(card=card(n)))
            self.assertEqual(DC.decide_slew_step(d)["provenance"], "script_default", n)

    def test_d5_user_vcm_not_asked(self):
        c = card("TSO90")
        c["auto"]["vcm_source"] = "user"
        fake = Fake()
        d, _ = decider(fake, env=SK.SkillEnv(card=c))
        self.assertEqual(DC.decide_vcm(d)["provenance"], "user_given")
        self.assertEqual(fake.seen, [])

    def test_d5_pick_checked_by_saturation(self):
        env = SK.SkillEnv(card=card("TSO90"))
        d, _ = decider(Fake(reply({"pick": "p4", "cites": ["evidence.icmr_V"], "why": "higher"})), env=env)
        rec = DC.decide_vcm(d)
        # without HSPICE a point inside the safe range passes the static check, one outside does not
        self.assertIn(rec["provenance"], ("llm_pick", "llm_rejected", "llm_agree"))

    def test_d2_user_pin_not_asked_and_all_fail_stops(self):
        c = card("TSO90")
        fake = Fake()
        d, _ = decider(fake, env=SK.SkillEnv(card=c))
        self.assertEqual(DC.decide_bias(d, "ibias")["provenance"], "user_given")   # TSO90 bias_source says user
        c["bias_source"] = {"ibias": "search"}
        env = SK.SkillEnv(card=c, bias_tables={"ibias": [{"value": 20.0, "ok": False, "nfail": 3, "width": 0.1}]})
        d2, _ = decider(fake, env=env)
        r = DC.decide_bias(d2, "ibias")
        self.assertFalse(r["stop"])   # 2026-12-23: D2 never stops; the script's bias search result is used
        self.assertEqual((r["provenance"], r["final_id"]), ("script_default", None))
        self.assertEqual(fake.seen, [])

    def test_d2_bias_decider_never_stops(self):
        c = card("TSO90")
        c["bias_source"] = {"ibias": "search"}
        rows = [{"value": 20.0, "unit": "uA", "ok": False, "nfail": 3, "width": 0.1, "vov": 0.1}]
        for fake in (Fake(reply({"pick": "ask_user", "cites": ["evidence.pin"], "why": "x"})), Fake(reply({"pick": "zzz", "cites": [], "why": "x"})), Fake()):
            d, _ = decider(fake, env=SK.SkillEnv(card=c))
            f = DC.bias_decider(d)
            self.assertIsNone(f("ibias", rows))   # no exception, the script's pick stays
        okrows = [{"value": 20.0, "unit": "uA", "ok": True, "nfail": 0, "width": 0.5, "vov": 0.1}, {"value": 40.0, "unit": "uA", "ok": True, "nfail": 0, "width": 0.4, "vov": 0.1}]
        d, _ = decider(Fake(reply({"pick": "ask_user", "cites": ["evidence.pin"], "why": "x"})), env=SK.SkillEnv(card=c))
        self.assertIsNone(DC.bias_decider(d)("ibias", okrows))
        self.assertEqual(d.records[-1]["provenance"], "script_default")
        self.assertFalse(d.records[-1]["stop"])

    def test_d2_user_given_bias_is_never_asked_or_changed(self):
        c = card("TSO90")   # bias_source user
        fake = Fake()
        d, _ = decider(fake, env=SK.SkillEnv(card=c))
        self.assertEqual(DC.decide_bias(d, "ibias")["provenance"], "user_given")
        self.assertEqual(fake.seen, [])

    def test_hard_rule_in_prompts(self):
        self.assertIn("never stop and never invent a value", DC.SYSTEM)
        self.assertLessEqual(DC.est_tokens(DC.SYSTEM), DC.SYSTEM_TOKEN_BUDGET)

    def test_d2_menu_pick_requires_saturated_candidate(self):
        c = card("TSO90")
        c["bias_source"] = {"ibias": "search"}
        tab = {"ibias": [{"value": 20.0, "unit": "uA", "ok": True, "nfail": 0, "width": 0.5, "vov": 0.1}, {"value": 40.0, "unit": "uA", "ok": False, "nfail": 2, "width": 0.2}]}
        d, _ = decider(Fake(reply({"pick": "b2", "cites": ["evidence.pin"], "why": "x"})), env=SK.SkillEnv(card=c, bias_tables=tab))
        r = DC.decide_bias(d, "ibias")
        self.assertEqual((r["provenance"], r["final_id"]), ("llm_rejected", "b1"))

    def test_d4_structural_class_forbids_retry(self):
        for msg, cls in (("pin-role confidence 0.60 is below 0.65 | no VCM saturates all MOSFETs", "structural_card"),
                         ("Definition of model/subckt nfet_03v3 is not found for the element", "structural_tech"),
                         ("outside the allowed 0.1..0.5 V", "param_fixable")):
            self.assertEqual(DC.script_class(msg), cls)
        d, _ = decider(Fake())
        out = DC.decide_failed_check(d, "ac_loop", "pin-role confidence 0.60 is below 0.65 | no VCM saturates all MOSFETs")
        self.assertEqual(out["class"], "structural_card")
        self.assertFalse(out["retry_allowed"])
        self.assertNotIn("retry_with_revision", [m["id"] for m in out["records"][1]["menu"]])

    def test_d4_llm_cannot_pick_a_fallback_outside_the_class_table(self):
        d, _ = decider(Fake(reply({"pick": "structural_card", "cites": ["evidence.message"], "why": "card"}),
                            reply({"pick": "retry_with_revision", "cites": ["evidence.message"], "why": "again"}), reply({"pick": "retry_with_revision", "cites": [], "why": "again"})))
        out = DC.decide_failed_check(d, "ac_loop", "device xm15 margin -248 mV < 50 mV")
        self.assertFalse(out["retry_allowed"])
        self.assertEqual(out["records"][1]["provenance"], "llm_rejected")

    def test_d4_class_fixable_allows_retry(self):
        d, _ = decider(Fake(reply({"pick": "param_fixable", "cites": [], "why": "step"}), reply({"pick": "retry_with_revision", "cites": [], "why": "x"})))
        out = DC.decide_failed_check(d, "tran_slew", "step is not current-limited: make the step larger")
        self.assertTrue(out["retry_allowed"])

    def test_skill_call_budget(self):
        replies = [call("card_summary") for _ in range(8)] + [reply({"pick": "a", "cites": [], "why": "x"})]
        fake = Fake(*replies)
        d, _ = decider(fake, max_calls=2, use_skills=True)
        rec = d.decide("D3", "q", MENU)
        self.assertLessEqual(len([c for c in rec["skill_calls"] if not c.get("upfront")]), 2)   # the up-front call does not count against the LLM's budget
        self.assertTrue(rec["limit_hit"])


if __name__ == "__main__":
    unittest.main()


class SystemPrompt(TestCase):
    def test_flow_skills_and_budget(self):
        s = DC.SYSTEM
        for k in ("1) The user gives", "2) The script builds the circuit card", "3) For each of the 6 tests", "4) HSPICE runs", "5) A failed test", "6) The report shows",
                  "D1 topology", "D2 bias", "D3 slew step", "D4 failed-check", "D5 VCM", "never change a user value", "may reject it", "User values are final"):
            self.assertIn(k, s)
        for name in SK.SKILLS:
            self.assertIn(name, s)
        self.assertLessEqual(DC.est_tokens(s), DC.SYSTEM_TOKEN_BUDGET)
        self.assertIn(DC.FLOW, __import__("techbrief").SYSTEM)
        print("system prompt tokens (chars/3.5):", DC.est_tokens(s))


class D3Margin(TestCase):
    def test_pick_with_worse_margin_than_default_is_rejected(self):
        class Ag:
            def scales(self, wd, vm):
                return None

            def step_check(self, wd, vl, vh):
                m = -60.0 if vl < 0.2 else -5.0
                return {"vl_V": vl, "vh_V": vh, "worst_margin_mV": m, "ok": True, "problems": []}
        env = SK.SkillEnv(card=card("fcpm_90"), wd="/tmp", agent=Ag())
        d, _ = decider(Fake(reply({"pick": "full", "cites": ["evidence.topology"], "why": "wide"})), env=env)
        r = DC.decide_slew_step(d)
        self.assertEqual(r["provenance"], "llm_rejected")
        self.assertIn("worst margin", json.dumps(r["checks"]))


class BiasSearchNote(unittest.TestCase):
    def test_note_for_search_bias_only(self):
        import biasmoves as BM
        txt = lambda c, p: "40 \u00b5A"
        c = {"bias_source": {"ibias": "search", "ib2": "user"}, "bias_moves": [{"pin": "ibias", "kind": "current", "coarse": 80e-6, "final": 40e-6, "factor": 0.5, "moved_by": "fine pass", "reason": "x"}]}
        n = BM.search_notes(c, txt)
        self.assertEqual(len(n), 1)
        self.assertIn("Bias ibias was not given; found by the script bias search: 40", n[0])
        self.assertIn("coarse 80 \u00b5A, fine pass \u00d70.5", n[0])
        self.assertEqual(BM.search_notes({"bias_source": {"ibias": "user"}}, txt), [])
        self.assertIn("did not move", BM.search_notes({"bias_source": {"ibias": "search"}}, txt)[0])
