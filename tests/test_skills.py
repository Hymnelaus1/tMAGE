"""Skills (engine/skills.py), lessons retrieval and the tool-call loop (engine/llm.py run_tool_loop) with a fake LLM. Layer 1, no HSPICE, no network."""
import json
import unittest

from common import ROOT, TestCase  # noqa: F401  (sets sys.path)
import llm
import skills as SK

CARD = ROOT / "validation/tech/baseline"


def card(name):
    return json.loads((CARD / f"{name}.card.json").read_text())


class SkillOutputs(TestCase):
    def test_deterministic_and_cached(self):
        env = SK.SkillEnv(card=card("TSO90"))
        a = SK.call(env, "card_summary", {})
        b = SK.call(env, "card_summary", {})
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertEqual([c["cached"] for c in env.log], [False, True])
        env2 = SK.SkillEnv(card=card("TSO90"))
        self.assertEqual(json.dumps(SK.call(env2, "slew_window", {}), sort_keys=True), json.dumps(SK.call(env2, "slew_window", {}), sort_keys=True))

    def test_card_summary_origins(self):
        r = SK.call(SK.SkillEnv(card=card("TSO90")), "card_summary", {})
        self.assertEqual(r["type"], "tso")
        self.assertEqual(r["bias"][0]["origin"], "user")
        self.assertIn("icmr_V", r)

    def test_slew_window_options_inside_window(self):
        for n in ("TSO90", "FCO90", "tso1_90", "fcpm_90"):
            env = SK.SkillEnv(card=card(n))
            r = SK.call(env, "slew_window", {})
            self.assertEqual(sum(1 for o in r["options"] if o.get("default")), 1, n)
            w = r["window"]
            for o in r["options"]:
                self.assertGreaterEqual(o["vl"], w["vl_min"] - 1e-9, n)
                self.assertLessEqual(o["vh"], w["vh_max"] + 1e-9, n)
            self.assertEqual(set(env.cands["D3"]), {o["id"] for o in r["options"]})

    def test_slew_default_row_is_the_script_suggestion(self):
        import methods as M
        c = card("TSO90")
        rows, _ = SK.slew_options(SK.SkillEnv(card=c))
        d = [r for r in rows if r.get("default")][0]
        s = M.suggestions(c)
        self.assertEqual((d["vl"], d["vh"]), (round(s["vl"], 3), round(s["vh"], 3)))

    def test_vcm_points_static(self):
        env = SK.SkillEnv(card=card("TSO90"))
        r = SK.call(env, "vcm_candidates", {})
        self.assertTrue(any(p["default"] for p in r["points"]))
        self.assertEqual(r["safe_range_V"][0] < r["safe_range_V"][1], True)

    def test_user_given_never_reaches_a_menu(self):
        c = card("TSO90")
        c["auto"]["vcm_source"] = "user"
        r = SK.call(SK.SkillEnv(card=c), "vcm_candidates", {})
        self.assertTrue(r["user_given"])
        self.assertNotIn("points", r)
        r = SK.call(SK.SkillEnv(card=card("TSO90"), user_given={"vl": 0.2, "vh": 0.5}), "slew_window", {})
        self.assertTrue(r["user_given"])
        self.assertNotIn("options", r)
        r = SK.call(SK.SkillEnv(card=card("TSO90"), user_given={"ibias": 20}), "bias_candidates", {"pin": "ibias"})
        self.assertTrue(r["user_given"])   # bias_source says user as well

    def test_bias_candidates_for_a_pin_without_user_value(self):
        c = card("TSO90")
        c["bias_source"] = {"ibias": "search"}
        tab = {"ibias": [{"value": 20.0, "unit": "uA", "ok": True, "nfail": 0, "width": 0.5, "vov": 0.1}, {"value": 40.0, "unit": "uA", "ok": False, "nfail": 2, "width": 0.2, "vov": 0.2}]}
        r = SK.call(SK.SkillEnv(card=c, bias_tables=tab), "bias_candidates", {"pin": "ibias"})
        self.assertEqual([x["id"] for x in r["candidates"]], ["b1", "b2"])
        self.assertTrue(r["candidates"][0]["default"])

    def test_argument_errors_are_results_not_exceptions(self):
        env = SK.SkillEnv(card=card("TSO90"))
        self.assertIn("error", SK.call(env, "nope", {}))
        self.assertIn("error", SK.call(env, "saturation_check", {"decision": "D9", "candidate": "x"}))
        self.assertIn("error", SK.call(env, "saturation_check", {"decision": "D3", "candidate": 0.5}))   # a number instead of an id
        self.assertEqual(SK.call(env, "card_summary", {"x": 1})["ignored_arguments"], ["x"])
        self.assertIn("error", SK.call(env, "saturation_check", {"decision": "D3", "candidate": "full"}))   # candidate not on the menu yet / no runner

    def test_every_skill_has_a_description_and_schema(self):
        for n, s in SK.SKILLS.items():
            self.assertGreater(len(s["description"]), 80, n)
            self.assertEqual(s["parameters"]["type"], "object")
        self.assertEqual(set(SK.SKILLS), set(SK._ALL))


class Lessons(TestCase):
    def test_keys_present_and_process_lesson_out(self):
        ids = {l["id"] for l in SK.load_lessons()}
        self.assertNotIn("L16", ids)
        self.assertIn("L05", ids)

    def test_retrieval_on_saved_messages(self):
        cases = [("device xm15 margin -248 mV < 50 mV; xm17 -237 mV; bias chain in triode", "L05"),
                 ("the input pair is not fully switched during the transition (off-side device keeps 42% of I_tail); sr_fall slow", "L02"),
                 ("WARN saturation margin unavailable ... xd.m1 appears twice (cut names such as xd.xota.xm.m1)", "L25"),
                 ("WARN time scales: not derived (no input pair / tail device found in the card) multi-finger", "L24"),
                 ("`Run finished: SUCCESS` ... open findings", "L27"),
                 ("[ERROR] Run error: list index out of range  bias_current pin gate and drain on that pin", "L20")]
        for text, want in cases:
            got = [l["id"] for l in SK.retrieve(text, "fco")]
            self.assertIn(want, got, text)
            self.assertLessEqual(len(got), 3)
        self.assertEqual(SK.retrieve("nothing relevant here at all", "fco"), [])

    def test_retrieval_is_deterministic_and_compact(self):
        a = SK.retrieve("margin -50 mV bias chain triode", "tso", "gf180")
        self.assertEqual(a, SK.retrieve("margin -50 mV bias chain triode", "tso", "gf180"))
        for l in a:
            self.assertEqual(set(l), {"id", "trigger", "action", "source"})


def tool_call(name, args):
    return {"text": "", "tool_calls": [{"name": name, "args": args}], "ms": 1, "prompt_tokens": 10, "output_tokens": 5}


def final(text):
    return {"text": text, "tool_calls": [], "ms": 1, "prompt_tokens": 10, "output_tokens": 5}


class ToolLoop(TestCase):
    SK = SK.specs(["card_summary", "lessons_lookup"])

    def run_loop(self, replies, **kw):
        it = iter(replies)
        seen = []

        def chat(url, model, msgs, tools=None, **k):
            seen.append({"tools": bool(tools), "n": len(msgs), "fmt": k.get("fmt")})
            return next(it)

        out = llm.run_tool_loop("u", "m", [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}], self.SK, lambda n, a: {"echo": n}, chat=chat, **kw)
        return out, seen

    def test_native_call_then_final(self):
        out, seen = self.run_loop([tool_call("card_summary", {}), final('{"pick":"a"}')])
        self.assertEqual(out["protocol"], "native")
        self.assertEqual([c["name"] for c in out["calls"]], ["card_summary"])
        self.assertEqual(out["text"], '{"pick":"a"}')
        self.assertTrue(seen[0]["tools"])
        self.assertEqual(seen[1]["n"], 4)   # system, user, assistant tool_calls, tool result

    def test_text_protocol_detected_automatically(self):
        out, seen = self.run_loop([final('{"call": "card_summary", "args": {}}'), final('{"pick":"a"}')])
        self.assertEqual(out["protocol"], "text")
        self.assertEqual(len(out["calls"]), 1)
        self.assertFalse(seen[1]["tools"])   # after detection no native tools are sent

    def test_text_protocol_when_server_refuses_tools(self):
        n = [0]

        def chat(url, model, msgs, tools=None, **k):
            n[0] += 1
            if tools:
                raise llm.ToolsUnsupported("model does not support tools")
            return final('{"call": "lessons_lookup", "args": {}}') if n[0] == 2 else final('{"pick":"a"}')

        out = llm.run_tool_loop("u", "m", [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}], self.SK, lambda n_, a: {"x": 1}, chat=chat)
        self.assertEqual(out["protocol"], "text")
        self.assertEqual(out["text"], '{"pick":"a"}')

    def test_call_limit(self):
        replies = [tool_call("card_summary", {}) for _ in range(6)] + [final('{"pick":"a"}')]
        out, seen = self.run_loop(replies, max_calls=2)
        self.assertEqual(len(out["calls"]), 2)
        self.assertTrue(out["limit_hit"])
        self.assertFalse(seen[-1]["tools"])   # the last ask has no tools: answer now

    def test_skill_exception_becomes_a_result(self):
        it = iter([tool_call("card_summary", {}), final('{"pick":"a"}')])

        def boom(n, a):
            raise ValueError("bad")

        out = llm.run_tool_loop("u", "m", [{"role": "user", "content": "q"}], self.SK, boom, chat=lambda *a, **k: next(it))
        self.assertIn("error", out["calls"][0]["result"])


if __name__ == "__main__":
    unittest.main()


class IgnoredArgs(TestCase):
    def test_unknown_keys_are_dropped_and_named(self):
        env = SK.SkillEnv(card=card("TSO90"))
        r = SK.call(env, "slew_window", {"icmr_V": [0.1, 0.6], "topology": "x"})
        self.assertNotIn("error", r)
        self.assertEqual(r["ignored_arguments"], ["icmr_V", "topology"])
        self.assertEqual(env.log[-1]["args"], {})
        self.assertIn("error", SK.call(env, "saturation_check", {"decision": "D3", "candidate": 0.5}))   # a wrong type for a real argument is still an error
