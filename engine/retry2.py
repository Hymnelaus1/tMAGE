#!/usr/bin/env python3
"""tMAGE retry policy v2 on top of engine/errcodes.py (standard library only; no edits to running files).

Contents
    detect_loop / loop_info      repetition-loop detector (a chunk repeated >= 12 times (default; 8 is possible, see scripts/retry_replay.py --loop-eval) at the end of a reply)
    salvage_json                 closes the JSON of a looped / cut reply after the first copy of the loop
    strip_print_lines / sanitize remove .print/.plot/.probe/.option post lines from stimulus decks
    chat_stream                  Ollama /api/chat with stream=true; aborts as soon as detect_loop fires
    attempt_options              per-attempt sampling options (repeat_penalty 1.1, 1.2 after a loop, schema after a parse failure)
    plan_attempt2 / plan_attempt3  compact repair message / one call per remaining failing test
    retry_stage                  the whole policy for one stage (attempt 2, attempt 3) around a user-supplied call function
Importing this module switches errcodes to knowledge/error_cards_v2.json (two extra cards). E_REPEAT_LOOP is not fatal when the message names a test
(after salvage_json only that test is rewritten); without a test id errcodes already asks for all tests.
"""
import copy
import json
import re
import time
import urllib.request
from pathlib import Path

try:
    from . import errcodes
except ImportError:                      # run as a script from engine/
    import errcodes

CARDS_V2 = Path(__file__).resolve().parent.parent / "knowledge" / "error_cards_v2.json"
LIST_KEY = errcodes.LIST_KEY
PER_TEST_TOKENS = {"stimulus": 450, "measure": 250}      # real replies average ~180 tokens per stimulus test, p90 ~180, twin decks up to ~400
BASE_TOKENS = 150
MAX_REPLY = {"stimulus": 3500, "measure": 2500}
MIN_REPLY = 500
LOOP_MESSAGE = "reply degenerated into a repetition loop (the same text repeated many times: {chunk!r}); write each line once"


def use_v2_cards():
    errcodes.CARDS_FILE = CARDS_V2


use_v2_cards()

# ------------------------------------------------------------------ loop detector
_TAIL = 4000


def _find(tail, min_repeats, tail_slack, min_total):
    rx = re.compile(r"(.{4,300}?)\1{%d,}" % (min_repeats - 1), re.S)
    pos = 0
    while True:
        m = rx.search(tail, pos)
        if not m:
            return None
        chunk = m.group(1)
        total = m.end() - m.start()
        # the run must reach the end of the text (the last, possibly partial copy and closing characters follow it)
        if re.sub(r"(\\n|\s)+", "", chunk) and total >= min_total and len(tail) - m.end() <= tail_slack:
            return m
        pos = m.start() + 1
        if pos > len(tail):
            return None


def loop_info(text, min_repeats=12, tail_slack=100, min_total=60):
    """None, or {"chunk", "repeats", "start", "end"} (original text coordinates) of a repeated chunk that runs to the end of the text.
    Two passes: exact text, then with digit runs normalised (catches '.dc vdd24 ...', '.dc vdd25 ...' counters)."""
    if not text:
        return None
    off = max(0, len(text) - _TAIL)
    tail = text[off:]
    m = _find(tail, min_repeats, tail_slack, min_total)
    if m:
        return {"chunk": m.group(1), "repeats": (m.end() - m.start()) // len(m.group(1)), "start": off + m.start(), "end": off + m.end()}
    norm, idx = [], []
    for t in re.finditer(r"\d+|\D", tail):
        norm.append("0" if t.group(0).isdigit() else t.group(0))
        idx.append(t.start())
    idx.append(len(tail))
    n = "".join(norm)
    m = _find(n, min_repeats, tail_slack, min_total)
    if m:
        s, e = idx[m.start()], idx[min(m.end(), len(idx) - 1)]
        return {"chunk": tail[s:s + len(m.group(1))], "repeats": (m.end() - m.start()) // len(m.group(1)), "start": off + s, "end": off + e}
    return None


def detect_loop(text, min_repeats=12, tail_slack=100, min_total=60):
    """Returns the repeated chunk (str) or None."""
    r = loop_info(text, min_repeats, tail_slack, min_total)
    return r["chunk"] if r else None


def salvage_json(text):
    """Cut the reply after the first copy of a loop (or at the end if it is just cut off), close strings/brackets, parse.
    Returns a dict or None.  The test the loop sat in is the last entry: the caller must treat it as broken."""
    info = loop_info(text, tail_slack=400)
    t = text[:info["start"] + len(info["chunk"])] if info else text
    for cut in (len(t), max(t.rfind("},"), -1) + 1):         # second try: drop the last, unfinished entry
        if cut <= 0:
            continue
        s = t[:cut].rstrip().rstrip(",")
        stack, in_s, esc = [], False, False
        for ch in s:
            if in_s:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_s = False
            elif ch == '"':
                in_s = True
            elif ch in "{[":
                stack.append("}" if ch == "{" else "]")
            elif ch in "}]" and stack:
                stack.pop()
        if esc:
            s = s[:-1]
        s += ('"' if in_s else "") + "".join(reversed(stack))
        try:
            d = json.loads(s, strict=False)
            return d if isinstance(d, dict) else None
        except ValueError:
            continue
    return None


# ------------------------------------------------------------------ print / plot / probe lines
_DROP = re.compile(r"^\s*\.(print|plot|probe|graph)\b", re.I)
_OPT = re.compile(r"^\s*\.options?\b(.*)$", re.I)
_OPT_NOISE = re.compile(r"\b(post|probe|list|nomod|ingold|measout|nopage)\b(\s*=\s*\w+)?", re.I)


def strip_print_lines(netlist):
    """Returns (cleaned netlist, [removed line, ...]). '.option post ...' lines lose only output options; other options stay."""
    out, gone = [], []
    for ln in str(netlist).split("\n"):
        if _DROP.match(ln):
            gone.append(ln.strip())
            continue
        m = _OPT.match(ln)
        if m and _OPT_NOISE.search(m.group(1)):
            rest = _OPT_NOISE.sub("", m.group(1)).strip()
            gone.append(ln.strip())
            if rest:
                out.append(".option " + rest)
            continue
        out.append(ln)
    return "\n".join(out), gone


def sanitize(stage, data):
    """In place on a parsed stage output: strips print/plot/probe lines from every netlist_text. Returns {test_id: [removed lines]}."""
    removed = {}
    if stage == "stimulus" and isinstance(data, dict):
        for x in data.get("testbenches") or []:
            if isinstance(x, dict) and not x.get("test_id") and x.get("file"):
                x["test_id"] = Path(str(x["file"])).stem
            if isinstance(x, dict) and isinstance(x.get("netlist_text"), str):
                n = x["netlist_text"]
                if "\n" not in n and "\\n" in n:
                    n = n.replace("\\n", "\n")
                x["netlist_text"], gone = strip_print_lines(n)
                if gone:
                    removed[x.get("test_id")] = gone
    return removed


def print_directive_notes(removed):
    """E_PRINT_DIRECTIVE records for the log/statistics (they do not trigger a retry because the lines are stripped)."""
    return [{"code": "E_PRINT_DIRECTIVE", "test_id": t, "n": len(v)} for t, v in removed.items()]


# ------------------------------------------------------------------ streaming chat with loop abort
def chat_stream(url, model, messages, temperature=0.2, timeout=600, json_mode=True, schema=None, num_predict=None, num_ctx=8192,
                repeat_penalty=None, abort_on_loop=True, check_every=250, min_repeats=12):
    """Ollama /api/chat, stream=true.  Aborts (closes the connection) when detect_loop fires on the text so far.
    Returns the llm.chat dict plus {"aborted": bool, "loop": chunk-or-None, "done_reason": "loop" when aborted}."""
    base = re.sub(r"/v1/?$", "", url.rstrip("/"))
    opts = {"temperature": temperature, "num_ctx": num_ctx, "stop": ["\\n\\n\\n\\n\\n\\n"]}
    if num_predict:
        opts["num_predict"] = num_predict
    if repeat_penalty:
        opts["repeat_penalty"] = repeat_penalty
    body = {"model": model, "messages": messages, "stream": True, "think": False, "options": opts}
    if schema:
        body["format"] = schema
    elif json_mode:
        body["format"] = "json"
    t0 = time.time()
    req = urllib.request.Request(base + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    parts, n, last_chk, aborted, loop, final = [], 0, 0, False, None, {}
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            raw = raw.strip()
            if not raw:
                continue
            d = json.loads(raw)
            parts.append(d.get("message", {}).get("content", ""))
            n += 1
            if d.get("done"):
                final = d
                break
            if abort_on_loop and sum(map(len, parts)) - last_chk >= check_every:
                text = "".join(parts)
                last_chk = len(text)
                loop = detect_loop(text, min_repeats=min_repeats, tail_slack=320)
                if loop:
                    aborted = True
                    break
    text = "".join(parts)
    return {"text": text, "ms": int((time.time() - t0) * 1000), "prompt_tokens": final.get("prompt_eval_count"),
            "output_tokens": final.get("eval_count") or n, "model": model,
            "done_reason": "loop" if aborted else final.get("done_reason"), "aborted": aborted, "loop": loop}


# ------------------------------------------------------------------ per-attempt options
def attempt_options(attempt, prev_codes=(), looped=False):
    """Sampling/format options for one attempt.  prev_codes: codes of the previous attempt.
    repeat_penalty 1.1 (1.2 after a loop); schema enforcement only after a JSON parse failure; otherwise free text JSON."""
    codes = set(prev_codes)
    loop = looped or "E_REPEAT_LOOP" in codes
    return {"repeat_penalty": 1.2 if loop else 1.1, "use_schema": "E_JSON_PARSE" in codes and not loop, "json_mode": True,
            "temperature": 0.2}


def schema_for(stage, only=None):
    """Minimal Ollama format schema (same shape as handoff.schema_for, without needing a run context)."""
    S = {"type": "string"}
    if stage == "stimulus":
        t = {"type": "object", "properties": {"test_id": S, "file": S, "netlist_text": S}, "required": ["test_id", "file", "netlist_text"]}
        return {"type": "object", "properties": {"testbenches": {"type": "array", "items": t}}, "required": ["testbenches"]}
    e = {"type": "object", "properties": {"min": {"type": "number"}, "max": {"type": "number"}, "unit": S}, "required": ["min", "max", "unit"]}
    m = {"type": "object", "properties": {"test_id": S, "name": S, "statement": S, "expect": e}, "required": ["test_id", "name", "statement", "expect"]}
    return {"type": "object", "properties": {"measurements": {"type": "array", "items": m}}, "required": ["measurements"]}


def reply_budget(stage, n_tests, prompt_tokens, num_ctx=8192):
    """num_predict sized to the number of tests to rewrite, and never more than the room left in the context."""
    want = BASE_TOKENS + PER_TEST_TOKENS.get(stage, 400) * max(1, n_tests)
    room = num_ctx - int(prompt_tokens) - 200
    return int(max(MIN_REPLY, min(want, MAX_REPLY.get(stage, 3000), room)))


def est_tokens(messages):
    return int(sum(len(m["content"]) for m in messages) / 3.5)


# ------------------------------------------------------------------ message building
def old_feedback(prev_text, errors, hint=""):
    """The current pipeline.call_stage retry turn (previous reply + free-text errors); used for the A/B baseline only."""
    return [{"role": "assistant", "content": prev_text},
            {"role": "user", "content": "Your output has problems: " + "; ".join(errors) + ". Reply with ONE corrected compact JSON object only." + (("\n" + hint) if hint else "")}]


def _with_retry(base_msgs, retry_json):
    """Original messages with the compact retry summary appended to the last user message (no assistant turn, no previous text)."""
    msgs = copy.deepcopy(base_msgs)
    extra = ("\n\nRETRY. Summary of your previous attempt (JSON): " + retry_json +
             "\nReply with ONE compact JSON object in the same format as before, containing only what reply_with asks for. "
             "Write every line once, no .print/.plot/.probe lines, no comments.")
    for m in reversed(msgs):
        if m["role"] == "user":
            m["content"] += extra
            return msgs
    msgs.append({"role": "user", "content": extra.strip()})
    return msgs


def code_pairs(stage, errors, test_ids):
    """Set of (test_id or None, code) of a list of raw errors (E_IGNORE dropped)."""
    out = set()
    for e in errcodes.split_errors(errors):
        c = errcodes.classify(e, stage, list(test_ids))
        if c["code"] != "E_IGNORE":
            out.add((c.get("test_id"), c["code"]))
    return out


def prepare_salvage(stage, salvaged, test_ids, chunk):
    """A salvaged looped reply: the last entry is the one the loop sat in, so it is dropped.  Returns (data, raw errors) where the
    errors name that test (or the first absent test when the entry had no test_id) with the loop message."""
    key = LIST_KEY[stage]
    data = copy.deepcopy(salvaged)
    sanitize(stage, data)
    ents = [x for x in data.get(key, []) if isinstance(x, dict)]
    last = ents[-1].get("test_id") if ents else None
    data[key] = ents[:-1]
    present = {x.get("test_id") for x in data[key]}
    tid = last if last in test_ids else next((t for t in test_ids if t not in present), None)
    msg = LOOP_MESSAGE.format(chunk=chunk[:60])
    return data, [(f"{tid}: " + msg) if tid else msg]


def drop_entry(stage, data, test_id):
    d = copy.deepcopy(data)
    d[LIST_KEY[stage]] = [x for x in d[LIST_KEY[stage]] if not (isinstance(x, dict) and x.get("test_id") == test_id)]
    return d


def plan_attempt2(stage, base_msgs, prev_output, errors, test_ids):
    """Compact repair: returns {"messages", "ok", "fix", "n_fix", "retry_json"}.  Never contains the previous text."""
    js, ok, fix = errcodes.build_retry(stage, prev_output, errors, test_ids, attempt=2)
    n = len(fix) if ok or fix else len(test_ids)
    n = len(fix) if fix and (ok or len(fix) < len(test_ids)) else len(test_ids)
    return {"messages": _with_retry(base_msgs, js), "ok": ok, "fix": fix, "n_fix": n, "retry_json": js}


def plan_attempt3(stage, base_msgs, prev_output, errors, test_ids):
    """Split: one plan per remaining failing test (the others are shown only as ok).  Returns a list of
    {"test_id", "messages", "ok", "fix", "n_fix": 1}."""
    js, ok, fix = errcodes.build_retry(stage, prev_output, errors, test_ids, attempt=3)
    targets = list(fix) if fix else list(test_ids)
    plans = []
    for t in targets:
        items = fix.get(t) or [{"code": "E_TEST_MISSING", "detail": "write the test " + t}]
        cards = errcodes.cards_for([i["code"] for i in items])
        msg = {"attempt": 3, "ok_tests": [x for x in test_ids if x != t], "fix_tests": {t: items}, "global": [],
               "reply_with": "only the test " + t + " (same compact JSON format as before)", "fix_cards": cards}
        rj = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
        plans.append({"test_id": t, "messages": _with_retry(base_msgs, rj), "ok": msg["ok_tests"], "fix": {t: items}, "n_fix": 1, "retry_json": rj})
    return plans


# ------------------------------------------------------------------ the policy
def _analyse(stage, r, test_ids, check, post=None):
    """Turns one raw reply into (data or None, errors, looped, removed_print). Handles loop / cut / parse / checker."""
    try:
        from . import llm
    except ImportError:
        import llm
    text = r.get("text", "")
    loop = r.get("loop") or detect_loop(text)
    if loop:
        sal = salvage_json(text)
        if sal and isinstance(sal.get(LIST_KEY[stage]), list) and sal[LIST_KEY[stage]]:
            data, e = prepare_salvage(stage, sal, test_ids, loop)
            return data, e, True, {}
        return None, [LOOP_MESSAGE.format(chunk=loop[:60])], True, {}
    if r.get("done_reason") == "length":
        sal = salvage_json(text)
        err = ["output was cut off at the token limit; answer with shorter, compact single-line JSON"]
        return None, err, False, {}
    try:
        data = llm.parse_json(text)
    except ValueError as e:
        return None, [f"JSON could not be parsed: {e}"], False, {}
    removed = sanitize(stage, data)
    if post:
        data = post(stage, data)
    return data, check(data), False, removed


def retry_stage(stage, base_msgs, first, test_ids, check, call, num_ctx=8192, post=None, max_attempts=3, log=None):
    """Policy for one stage after a failed attempt 1.
    attempt 2 = compact repair.  attempt 3 = split (one call per remaining failing test) if the code set did not shrink,
    otherwise compact repair again.
    first: {"data": parsed output or None (a salvaged partial output is fine), "errors": [...], "looped": bool}
    check(data) -> list of error strings;  call(messages, options, schema, num_predict) -> reply dict (text, done_reason, loop, ...)
    Returns {"data", "ok", "attempts": [{"attempt","mode","calls","prompt_tokens","errors","codes","shrunk"}]}."""
    cur, errs, looped = first.get("data"), list(first.get("errors") or []), bool(first.get("looped"))
    pairs = code_pairs(stage, errs, test_ids)
    hist, shrunk = [], True
    for attempt in range(2, max_attempts + 1):
        if not errs:
            break
        split = attempt >= 3 and not shrunk
        plans = plan_attempt3(stage, base_msgs, cur, errs, test_ids) if split else [plan_attempt2(stage, base_msgs, cur, errs, test_ids)]
        opts = attempt_options(attempt, [c for _, c in pairs], looped)
        rec = {"attempt": attempt, "mode": "split" if split else "compact", "calls": [], "prompt_tokens": 0}
        new_looped = False
        for p in plans:
            ptok = est_tokens(p["messages"])
            npred = reply_budget(stage, p["n_fix"], ptok, num_ctx)
            r = call(p["messages"], opts, schema_for(stage) if opts["use_schema"] else None, npred)
            rec["calls"].append({"tests": list(p["fix"]) or "all", "num_predict": npred, "prompt_est": ptok, "prompt_tokens": r.get("prompt_tokens"),
                                 "output_tokens": r.get("output_tokens"), "ms": r.get("ms"), "done_reason": r.get("done_reason")})
            rec["prompt_tokens"] += r.get("prompt_tokens") or ptok
            reply, e, lp, _ = _analyse(stage, r, test_ids, lambda d: [], post)       # structural problems only; the full check follows the merge
            new_looped = new_looped or lp
            if reply is None or (e and e[0].startswith(("JSON", "output was"))):
                continue
            cur = errcodes.merge(stage, cur, reply, p["ok"]) if cur is not None else reply
        if cur is not None:
            sanitize(stage, cur)
            errs = check(cur)
        else:
            errs = ["JSON could not be parsed: no usable reply"]
        if new_looped:
            errs = errs + [LOOP_MESSAGE.format(chunk="...")]
        looped = new_looped
        new_pairs = code_pairs(stage, errs, test_ids)
        shrunk = len(new_pairs) < len(pairs)
        rec.update(errors=errs, codes=sorted({c for _, c in new_pairs}), shrunk=shrunk)
        hist.append(rec)
        if log:
            log(rec)
        pairs = new_pairs
    return {"data": cur, "ok": not errs, "attempts": hist}
