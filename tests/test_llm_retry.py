"""LLM HTTP 5xx retry (layer 1, no server): engine/llm.py _post_chat retries once on 5xx only; urlopen and glog are mocked."""
import io
import json
import unittest
import urllib.error
from unittest import mock

import common  # noqa: F401  (sets sys.path for engine/)
import llm


def http_err(code, body=b"{}"):
    return urllib.error.HTTPError("http://x/api/chat", code, "err", {}, io.BytesIO(body))


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ok():
    return Resp(json.dumps({"message": {"content": "hi"}}).encode())


class ToolsUnsupportedTests(unittest.TestCase):
    """phi4:14b answers HTTP 400 'does not support tools'; _post_chat reads the body once, chat_message must still see it and raise ToolsUnsupported (the text protocol takes over)."""
    def test_400_does_not_support_tools_raises_toolsunsupported(self):
        body = json.dumps({"error": "registry.ollama.ai/library/phi4:14b does not support tools"}).encode()
        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=[http_err(400, body)]):
            with self.assertRaises(llm.ToolsUnsupported):
                llm.chat_message("http://x", "phi4:14b", [{"role": "user", "content": "hi"}], tools=[{"type": "function", "function": {"name": "f", "description": "d", "parameters": {}}}])

    def test_loop_falls_back_to_text_protocol(self):
        calls = []

        def chat(url, model, msgs, tools=None, **k):
            calls.append(tools)
            if tools:
                raise llm.ToolsUnsupported("does not support tools")
            return {"text": json.dumps({"pick": "a"}), "tool_calls": [], "ms": 1, "prompt_tokens": 1, "output_tokens": 1}
        out = llm.run_tool_loop("u", "m", [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}], [{"name": "f", "description": "d", "parameters": {"type": "object", "properties": {}}}], lambda n, a: {}, chat=chat)
        self.assertEqual(out["protocol"], "text")
        self.assertEqual(json.loads(out["text"]), {"pick": "a"})


class RetryTests(unittest.TestCase):
    def run_post(self, effects):
        req = mock.Mock(full_url="http://x/api/chat")
        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=effects) as uo, \
                mock.patch.object(llm.time, "sleep") as sl, mock.patch("log.glog") as lg:
            try:
                r, exc = llm._post_chat(req, 5), None
            except Exception as e:  # noqa: BLE001
                r, exc = None, e
        return r, exc, uo, sl, lg

    def test_500_then_ok(self):
        r, exc, uo, sl, lg = self.run_post([http_err(500), ok()])
        self.assertIsNone(exc)
        self.assertEqual(r["message"]["content"], "hi")
        self.assertEqual(uo.call_count, 2)
        sl.assert_called_once_with(llm.HTTP_5XX_PAUSE_S)
        self.assertEqual(lg.call_count, 1)

    def test_500_twice_raises_same_error(self):
        r, exc, uo, sl, lg = self.run_post([http_err(500), http_err(500)])
        self.assertIsInstance(exc, urllib.error.HTTPError)
        self.assertEqual(exc.code, 500)
        self.assertEqual(uo.call_count, 2)

    def test_400_no_retry(self):
        r, exc, uo, sl, lg = self.run_post([http_err(400), ok()])
        self.assertIsInstance(exc, urllib.error.HTTPError)
        self.assertEqual(exc.code, 400)
        self.assertEqual(uo.call_count, 1)
        sl.assert_not_called()

    def test_timeout_no_retry(self):
        r, exc, uo, sl, lg = self.run_post([TimeoutError("t"), ok()])
        self.assertIsInstance(exc, TimeoutError)
        self.assertEqual(uo.call_count, 1)

    def test_malformed_json_no_retry(self):
        r, exc, uo, sl, lg = self.run_post([Resp(b"not json"), ok()])
        self.assertIsInstance(exc, json.JSONDecodeError)
        self.assertEqual(uo.call_count, 1)


class CtxFillGuardTests(unittest.TestCase):
    """check_ctx_fill: prompt_eval_count >= num_ctx - 256 raises ContextLengthError, >= 75 % warns, else silent (chat and chat_message)."""
    MSG = [{"role": "user", "content": "hi"}]

    def _fake(self, n):
        d = {"message": {"content": "{}"}, "eval_count": 5}
        if n is not None:
            d["prompt_eval_count"] = n
        return d

    def _run(self, fn, n):
        with mock.patch.object(llm, "_post_chat", return_value=self._fake(n)), mock.patch("log.glog") as g:
            err = None
            try:
                fn("http://x", "m", self.MSG)
            except llm.ContextLengthError as e:
                err = e
            return err, [c for c in g.call_args_list if len(c.args) > 1 and c.args[1] == "WARN"]

    def test_both_paths(self):
        for fn in (llm.chat, llm.chat_message):
            err, w = self._run(fn, 8000)
            self.assertIsNotNone(err)
            self.assertIn("8000 of 8192", str(err))
            self.assertIn("falling back to the script", str(err))
            err, w = self._run(fn, 6500)
            self.assertIsNone(err)
            self.assertEqual(len(w), 1)
            for n in (1000, None, 0):
                err, w = self._run(fn, n)
                self.assertIsNone(err)
                self.assertEqual(w, [])

    def test_boundary(self):
        llm.check_ctx_fill(8192 - 256 - 1, 8192, "m")
        with self.assertRaises(llm.ContextLengthError):
            llm.check_ctx_fill(8192 - 256, 8192, "m")

    def test_decision_falls_back_to_script_default(self):
        import decisions as DC
        import skills as SK
        import tempfile

        def full(*a, **k):
            raise llm.ContextLengthError("prompt used 8100 of 8192 context tokens; the input was probably truncated, falling back to the script")
        env = SK.SkillEnv(card=None)
        d = DC.Decider(env, run=tempfile.mkdtemp(), url="u", model="m", chat=full, use_skills=False)
        menu = [{"id": "a", "label": "A", "values": {"v": 0.5}, "default": True}, {"id": "b", "label": "B", "values": {"v": 0.9}}]
        rec = d.decide("D3", "q", menu)
        self.assertEqual((rec["provenance"], rec["final_id"]), ("script_default", "a"))
        self.assertIn("truncated", rec["reason"])


if __name__ == "__main__":
    unittest.main()
