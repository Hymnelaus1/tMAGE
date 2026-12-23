"""Ollama (Jetson) chat call, plus local CLI backends (model names `cli:claude[:alias]`, `cli:codex[:model]`). Standard library only."""
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request


def _cli_chat(model, messages, timeout, json_mode):
    """Runs the system-installed `claude` or `codex` CLI with the account already logged in there (no API key handled here).
    model: cli:claude, cli:claude:<alias>, cli:codex, cli:codex:<model>. Tools are disabled; the CLI only answers text."""
    kind, _, alias = model[4:].partition(":")
    exe = shutil.which(kind)
    if kind not in ("claude", "codex") or not exe:
        raise RuntimeError(f"CLI backend '{kind}' not found on PATH")
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    user = "\n\n".join(m["content"] for m in messages if m["role"] != "system")
    if json_mode:
        user += "\n\nReply with a single JSON object only, no prose, no code fence."
    t0 = time.time()
    with tempfile.TemporaryDirectory() as cwd:           # empty cwd: the CLI sees no project files, no CLAUDE.md
        if kind == "claude":
            cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--no-session-persistence", "--disable-slash-commands",
                   "--setting-sources", "", "--system-prompt", system or "You are a careful assistant."] + (["--model", alias] if alias else [])
            p = subprocess.run(cmd, input=user, cwd=cwd, capture_output=True, text=True, timeout=timeout)
            if p.returncode:
                raise RuntimeError("claude CLI failed: " + (p.stderr or p.stdout)[:300])
            d = json.loads(p.stdout)
            u = d.get("usage") or {}
            return {"text": d.get("result", ""), "ms": int((time.time() - t0) * 1000), "prompt_tokens": u.get("input_tokens"),
                    "output_tokens": u.get("output_tokens"), "model": model, "done_reason": None}
        cmd = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only"] + (["-m", alias] if alias else []) + ["-"]
        p = subprocess.run(cmd, input=(system + "\n\n" + user) if system else user, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        if p.returncode:
            raise RuntimeError("codex CLI failed: " + (p.stderr or p.stdout)[:300])
        return {"text": p.stdout, "ms": int((time.time() - t0) * 1000), "prompt_tokens": None, "output_tokens": None, "model": model, "done_reason": None}


class ContextLengthError(RuntimeError):
    pass


# Context-fill guard. Ollama silently cuts a prompt longer than num_ctx; prompt_eval_count in the reply shows how much was used.
CTX_WARN_FRACTION = 0.75   # deneysel (experimental, no book source): warn from 75 % of num_ctx (6144 of 8192)
CTX_FULL_MARGIN = 256      # deneysel (experimental, no book source): within this many tokens of num_ctx the prompt is treated as truncated


def check_ctx_fill(prompt_tokens, num_ctx, model):
    """No-op without a token count. Raises ContextLengthError when the prompt filled the context (probably truncated); warns above CTX_WARN_FRACTION."""
    if not prompt_tokens or not num_ctx:
        return
    if prompt_tokens >= num_ctx - CTX_FULL_MARGIN:
        raise ContextLengthError(f"prompt used {prompt_tokens} of {num_ctx} context tokens; the input was probably truncated, falling back to the script")
    if prompt_tokens >= CTX_WARN_FRACTION * num_ctx:
        from log import glog
        glog(f"LLM context {prompt_tokens}/{num_ctx} tokens used ({model}); close to the limit", "WARN")


# Empirical: Ollama on the Jetson host sometimes answers HTTP 500 and succeeds on the next call (validation/xpdk_llm/REPORT.md section 4, P4).
HTTP_5XX_RETRIES = 1        # empirical: one extra attempt on HTTP 5xx only
HTTP_5XX_PAUSE_S = 2.0      # empirical: short pause before the retry


def _post_chat(req, timeout):
    attempt = 0
    while True:
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            if 500 <= e.code < 600 and attempt < HTTP_5XX_RETRIES:
                attempt += 1
                from log import glog
                glog(f"LLM HTTP {e.code} from {req.full_url}; retry {attempt}/{HTTP_5XX_RETRIES} after {HTTP_5XX_PAUSE_S} s", "WARN")
                time.sleep(HTTP_5XX_PAUSE_S)
                continue
            from errcodes import card_by_code
            detail = e.read(8192).decode(errors="replace")
            if any(rx.search(detail) for rx in card_by_code("E_CONTEXT_LENGTH")["_re"]):
                raise ContextLengthError("backend reported context overflow") from e
            e.detail = detail   # the body is read once here; callers (chat_message: 'does not support tools') use e.detail
            raise


def chat(url, model, messages, temperature=0.2, timeout=600, json_mode=True, schema=None, num_predict=None, num_ctx=8192):
    if str(model).startswith("cli:"):
        return _cli_chat(model, messages, timeout, json_mode)
    base = re.sub(r"/v1/?$", "", url.rstrip("/"))
    body = {"model": model, "messages": messages, "stream": False, "think": False,
            "options": {"temperature": temperature, "num_ctx": num_ctx}}
    if schema:
        body["format"] = schema  # yapılandırılmış çıktı: model şemaya uymak zorunda
    elif json_mode:
        body["format"] = "json"
    if num_predict:
        body["options"]["num_predict"] = num_predict
    body["options"]["stop"] = ["\\n\\n\\n\\n\\n\\n"]  # JSON içinde satır sonu döngüsü (\n\n\n...) başlarsa üretimi erken kes
    t0 = time.time()
    req = urllib.request.Request(base + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        d = _post_chat(req, timeout)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        body.pop("think", None)  # bazı modeller "think" alanını desteklemez
        req = urllib.request.Request(base + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        d = _post_chat(req, timeout)
    check_ctx_fill(d.get("prompt_eval_count"), num_ctx, model)
    return {"text": d.get("message", {}).get("content", ""), "ms": int((time.time() - t0) * 1000),
            "prompt_tokens": d.get("prompt_eval_count"), "output_tokens": d.get("eval_count"), "model": model, "done_reason": d.get("done_reason")}


def parse_json(text):
    """Model çıktısından JSON nesnesini çıkarır (kod bloğu veya fazladan metin olsa da)."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        return json.loads(t, strict=False)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        if m:
            return json.loads(m.group(0), strict=False)
        raise


# ---------------------------------------------------------------- tool calling (docs/62 decision field, skills of engine/skills.py)
TOOL_PROTOCOLS = ("native", "text")


def tools_schema(skills):
    """Ollama /api/chat `tools` list from [{name, description, parameters}]."""
    return [{"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["parameters"]}} for s in skills]


def chat_message(url, model, messages, tools=None, temperature=0.2, timeout=600, fmt=None, num_predict=None, num_ctx=8192, think=False):
    """One /api/chat call that returns the whole message (content and tool_calls). `fmt` is "json" or a JSON schema (not combined with tools).
    -> {"text", "tool_calls": [{"name", "args"}], "ms", "prompt_tokens", "output_tokens", "done_reason"}.
    HTTP 400 mentioning tools raises ToolsUnsupported so that the caller can switch to the text protocol."""
    base = re.sub(r"/v1/?$", "", url.rstrip("/"))
    body = {"model": model, "messages": messages, "stream": False, "think": bool(think), "options": {"temperature": temperature, "num_ctx": num_ctx}}
    if tools:
        body["tools"] = tools
    elif fmt:
        body["format"] = fmt
    if num_predict:
        body["options"]["num_predict"] = num_predict
    t0 = time.time()
    req = urllib.request.Request(base + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        d = _post_chat(req, timeout)
    except urllib.error.HTTPError as e:
        detail = getattr(e, "detail", "") or ""
        if not detail:
            try:
                detail = e.read(2048).decode(errors="replace")
            except Exception:
                pass
        if e.code == 400 and tools and "tool" in detail.lower():
            raise ToolsUnsupported(detail[:200]) from e
        if e.code != 400:
            raise
        body.pop("think", None)
        req = urllib.request.Request(base + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        d = _post_chat(req, timeout)
    check_ctx_fill(d.get("prompt_eval_count"), num_ctx, model)
    m = d.get("message", {}) or {}
    calls = []
    for c in m.get("tool_calls") or []:
        f = c.get("function") or {}
        a = f.get("arguments")
        if isinstance(a, str):
            try:
                a = json.loads(a)
            except ValueError:
                a = {}
        calls.append({"name": f.get("name"), "args": a if isinstance(a, dict) else {}})
    return {"text": m.get("content", "") or "", "tool_calls": calls, "ms": int((time.time() - t0) * 1000),
            "prompt_tokens": d.get("prompt_eval_count"), "output_tokens": d.get("eval_count"), "done_reason": d.get("done_reason")}


class ToolsUnsupported(RuntimeError):
    pass


def _text_call(text):
    """Fallback protocol: a reply that is exactly {"call": "<skill>", "args": {...}} -> (name, args), else None."""
    try:
        d = parse_json(text)
    except Exception:
        return None
    if isinstance(d, dict) and isinstance(d.get("call"), str) and "pick" not in d:
        a = d.get("args")
        return d["call"], a if isinstance(a, dict) else {}
    return None


TEXT_PROTOCOL_NOTE = ("To call a skill reply with ONLY {\"call\": \"<skill name>\", \"args\": {...}}. You get the result in the next message. "
                      "When you have what you need reply with the final JSON answer only.")


def run_tool_loop(url, model, messages, skills, run_skill, max_calls=4, protocol="auto", chat=None, num_ctx=8192, num_predict=400,
                  temperature=0.2, timeout=600, final_schema=None, time_budget_s=None):
    """Model -> tool call -> run_skill(name, args) -> tool result -> model, until the model returns a final answer or max_calls skill calls were made.
    protocol: "native" (Ollama tools), "text" (JSON {"call","args"} protocol) or "auto" (native; text when the server refuses tools or the model writes the call as text).
    chat: injectable function with the signature of chat_message (tests use a fake). run_skill returns a JSON-serialisable dict; it may raise, the error text is the result.
    -> {"text": final reply text, "calls": [{"name","args","result"}], "protocol", "limit_hit": bool, "ms", "rounds", "tokens"}.
    After the limit the model is asked once more WITHOUT tools to answer now (the answer still has to pass the script's validation)."""
    chat = chat or chat_message
    msgs = [dict(m) for m in messages]
    calls, ms, toks, rounds = [], 0, {"prompt": 0, "output": 0}, 0
    proto = "native" if protocol == "auto" else protocol
    sk = tools_schema(skills)
    t_start = time.time()
    if proto == "text":
        msgs = _with_text_protocol(msgs, skills)
    limit_hit = False

    def ask(use_tools, fmt):
        nonlocal ms, rounds
        r = chat(url, model, msgs, tools=sk if use_tools and proto == "native" else None, temperature=temperature, timeout=timeout,
                 fmt=fmt, num_predict=num_predict, num_ctx=num_ctx)
        ms += r.get("ms") or 0
        rounds += 1
        toks["prompt"] += r.get("prompt_tokens") or 0
        toks["output"] += r.get("output_tokens") or 0
        return r

    while True:
        over_time = time_budget_s is not None and time.time() - t_start > time_budget_s
        if len(calls) >= max_calls or over_time:
            limit_hit = True
            msgs.append({"role": "user", "content": "Skill call limit reached. Answer now with the final JSON only; no more skill calls."})
            r = ask(False, final_schema or "json")
            return {"text": r["text"], "calls": calls, "protocol": proto, "limit_hit": True, "ms": ms, "rounds": rounds, "tokens": toks}
        try:
            r = ask(True, "json" if proto == "text" else None)
        except ToolsUnsupported:
            proto = "text"
            msgs = _with_text_protocol(msgs, skills)
            continue
        wanted = [(c["name"], c["args"]) for c in r["tool_calls"]]
        if not wanted:
            tc = _text_call(r["text"])
            if tc:
                if protocol == "auto" and proto == "native":
                    proto = "text"   # the model writes calls as text: keep to that protocol from now on
                    msgs = _with_text_protocol(msgs, skills)
                wanted = [tc]
        if not wanted:
            return {"text": r["text"], "calls": calls, "protocol": proto, "limit_hit": False, "ms": ms, "rounds": rounds, "tokens": toks}
        if proto == "native" and r["tool_calls"]:
            msgs.append({"role": "assistant", "content": r["text"], "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in wanted]})
        else:
            msgs.append({"role": "assistant", "content": r["text"] or json.dumps({"call": wanted[0][0], "args": wanted[0][1]})})
        for name, args in wanted:
            if len(calls) >= max_calls:
                result = {"error": "skill call limit reached"}
            else:
                try:
                    result = run_skill(name, args)
                except Exception as e:   # the model sees the error text, the run goes on
                    result = {"error": f"{type(e).__name__}: {e}"[:300]}
            calls.append({"name": name, "args": args, "result": result})
            content = json.dumps(result, ensure_ascii=False, separators=(",", ":"), default=str)
            if proto == "native":
                msgs.append({"role": "tool", "tool_name": name, "content": content})
            else:
                msgs.append({"role": "user", "content": json.dumps({"skill_result": name, "result": result}, ensure_ascii=False, separators=(",", ":"), default=str)})


def _with_text_protocol(msgs, skills):
    """Adds the text-protocol note and the skill list to the first system message (fallback for models without native tools)."""
    lst = "; ".join(f"{s['name']}({', '.join(s['parameters'].get('properties', {}))})" for s in skills)
    out = [dict(m) for m in msgs]
    note = "\n" + TEXT_PROTOCOL_NOTE + " Skills: " + lst + "."
    for m in out:
        if m["role"] == "system":
            if TEXT_PROTOCOL_NOTE not in m["content"]:
                m["content"] += note
            return out
    return [{"role": "system", "content": note.strip()}] + out
