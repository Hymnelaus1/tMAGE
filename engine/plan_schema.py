"""Structured output for the v7 planning agent (ported from tMAGE V2, adapted to V3's methods and context budget).

* schema_for(): JSON schema for Ollama's `format`; pins each test's method name (enum) and the numeric ranges of the
  parameters that method accepts (methods.ranges). Parameters stay optional: a missing one takes the suggestion.
* parse_plans(): tolerant parser; repairs the reply errors seen in earlier runs (extra closing brace, trailing comma,
  code fence) and otherwise returns a short error with the position, which is sent back to the model.
* output_need(): output tokens a plan reply for these tests needs, so the context budget can refuse before a call
  instead of getting a cut JSON.
"""
import json
import re

import methods as M

PARAMS = {"ac_response": ("vcm", "flo", "servo"), "ac_rejection": ("flo", "servo"),   # cl fixed by the card (E7)
          "slew_follower": ("vl", "vh"), "supply_power": ("vcm", "servo"), "offset_follower": ()}  # E9: CMRR/PSRR/offset at the card's balanced vcm
WHY_MAX = 160
TOKENS_PER_TEST = 90     # observed: 6 plans = 359-371 output tokens (12-12 live run); margin for the "why" text
TOKENS_FIXED = 60
ERR_MAX = 300            # characters of parse feedback sent back (bounded retry, no full reply echoed)


def _props(tid, card):
    rg = M.ranges(card)
    out = {}
    for k in PARAMS[M.METHODS[tid]]:
        out[k] = {"type": "boolean"} if k == "servo" else {"type": "number", "minimum": rg[k][0], "maximum": rg[k][1]}
    return out


def schema_for(tests, card):
    props = {tid: {"type": "object",
                   "properties": {"method": {"type": "string", "enum": [M.METHODS[tid]]},
                                  "params": {"type": "object", "properties": _props(tid, card), "additionalProperties": False},
                                  "why": {"type": "string", "maxLength": WHY_MAX}},
                   "required": ["method", "params", "why"]} for tid in tests}
    return {"type": "object", "properties": {"plans": {"type": "object", "properties": props, "required": list(tests)}}, "required": ["plans"]}


def output_need(tests):
    return TOKENS_FIXED + TOKENS_PER_TEST * len(tests)


def _strip(text):
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip(), flags=re.I).strip()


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
            if not stack or stack[-1] != ch:
                continue
            stack.pop()
        out.append(ch)
    return "".join(out) + "".join(reversed(stack))


def _repairs(t):
    yield t
    u = re.sub(r",\s*([}\]])", r"\1", t)
    yield u
    yield _balance(u)          # before raw_decode: an early extra "}" must not cut the remaining plans away
    try:
        obj, _ = json.JSONDecoder(strict=False).raw_decode(u)
        yield json.dumps(obj)
    except ValueError:
        pass


def parse_plans(text):
    """-> (plans {tid: dict}, error or None, repaired: bool). Entries that are not objects are dropped."""
    t = _strip(text)
    first = None
    for i, cand in enumerate(_repairs(t)):
        try:
            d = json.loads(cand, strict=False)
        except ValueError as e:
            first = first or e
            continue
        plans = d.get("plans") if isinstance(d, dict) else None
        if isinstance(plans, dict):
            return {k: v for k, v in plans.items() if isinstance(v, dict)}, None, i > 0
        return {}, "reply is JSON but has no 'plans' object; expected {\"plans\": {\"<test_id>\": {\"method\", \"params\", \"why\"}}}", False
    n = getattr(first, "pos", 0) or 0
    msg = f"reply is not valid JSON: {getattr(first, 'msg', first)} at char {n}: ...{t[max(0, n - 40):n + 40]}..."
    return {}, msg[:ERR_MAX], False
