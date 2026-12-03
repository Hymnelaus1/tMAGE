"""Structured output for the planning agents: JSON schema for Ollama's `format`, a tolerant parser and the deviation record.

The schema pins the method name (enum) and the numeric ranges of the parameters the model may set (engine/methods.py
model_params). The parser repairs the reply errors seen in earlier runs (an extra closing brace, trailing commas, a code
fence) and otherwise returns an error message with the position, which is sent back to the model.
"""
import json
import re

import methods as M

KEYS = ("vcm", "cl", "flo", "vl", "vh", "servo")


def schema_for(tests, card, handoff=None):
    props = {}
    for tid in tests:
        props[tid] = {"type": "object",
                      "properties": {"method": {"type": "string", "enum": [M.METHODS[tid]]},
                                     "params": {"type": "object", "properties": M.model_params(tid, card, handoff), "additionalProperties": False},
                                     "why": {"type": "string", "maxLength": 160}},
                      "required": ["method", "params", "why"]}
    return {"type": "object", "properties": {"plans": {"type": "object", "properties": props, "required": list(tests)}}, "required": ["plans"]}


def _strip(text):
    t = text.strip()
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I).strip()


def _balance(t):
    """Drop surplus closing brackets (outside strings) and close missing ones."""
    out, stack, in_s, esc = [], [], False, False
    for ch in t:
        if in_s:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_s = False
            continue
        if ch == '"':
            in_s = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if not stack:
                continue
            if stack[-1] != ch:
                continue
            stack.pop()
        out.append(ch)
    return "".join(out) + "".join(reversed(stack))


def _repairs(t):
    yield t
    u = re.sub(r",\s*([}\]])", r"\1", t)
    yield u
    try:  # "Extra data": keep the first complete JSON value
        obj, _ = json.JSONDecoder(strict=False).raw_decode(u)
        yield json.dumps(obj)
    except ValueError:
        pass
    yield _balance(u)


def parse_plans(text):
    """-> (plans {tid: dict}, error or None). Entries that are not objects are dropped."""
    t = _strip(text or "")
    first = None
    for cand in _repairs(t):
        try:
            d = json.loads(cand, strict=False)
        except ValueError as e:
            first = first or e
            continue
        plans = d.get("plans") if isinstance(d, dict) else None
        if isinstance(plans, dict):
            return {k: v for k, v in plans.items() if isinstance(v, dict)}, None
        return {}, "your reply is JSON but has no 'plans' object: expected {\"plans\": {\"<test_id>\": {\"method\": ..., \"params\": {...}, \"why\": ...}}}"
    e = first
    n = getattr(e, "pos", 0)
    return {}, f"your reply is not valid JSON: {getattr(e, 'msg', e)} at line {getattr(e, 'lineno', '?')} col {getattr(e, 'colno', '?')} (char {n}): ...{t[max(0, n - 40):n + 40]}..."


def diff_vs_suggestion(tid, params, card, suggested=None):
    """{key: {"suggested": s, "chosen": v}} for the model-settable keys whose value differs from the script suggestion."""
    s = dict(suggested or M.suggestions(card))
    out = {}
    for k, v in (params or {}).items():
        if k not in KEYS or k not in s:
            continue
        if k == "servo":
            if bool(v) != bool(s[k]):
                out[k] = {"suggested": bool(s[k]), "chosen": bool(v)}
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if abs(v - float(s[k])) > 1e-9 * max(1.0, abs(float(s[k]))):
            out[k] = {"suggested": s[k], "chosen": v}
    return out
