#!/usr/bin/env python3
"""tMAGE error codes: classify raw checker/HSPICE messages, build compact retry messages, merge partial retries.

Pure standard library, no LLM and no HSPICE calls.  Not wired into the pipeline yet (see docs/36).

Public API
    classify(message, stage=None, test_ids=None) -> {"code", "test_id"?, "detail"}
    split_errors(errors)                          -> list of single messages
    code_table(stage, budget_tokens=250)          -> compact text for the system prompt
    cards_for(codes, budget_tokens=400)           -> list of detailed fix cards
    build_retry(stage, previous_output, errors, test_ids, attempt=2)
                                                  -> (json_string, ok_tests, fix_tests)
    merge(stage, previous_output, retry_output, ok_tests) -> merged stage output
"""
import copy
import json
import re
from pathlib import Path

CARDS_FILE = Path(__file__).resolve().parent.parent / "knowledge" / "error_cards.json"
LIST_KEY = {"stimulus": "testbenches", "measure": "measurements"}
# codes that make the whole reply unusable: the model must answer all tests again
FATAL = {"E_CONTEXT_LENGTH", "E_JSON_CUT", "E_JSON_PARSE", "E_INFRA"}
# benign HSPICE noise that is never an error for the model
IGNORE = [re.compile(p, re.I) for p in (
    r"Acde = .* may be too small", r"\.PLOT is obsolete", r"Capacitance of .* is too high", r"Inductance for the inductor",
    r"^Candidate \d+ could not be produced", r"did not produce valid output in \d+ attempts", r"Koşu hatası",
    r"zero value is used for the non-existance", r"Traceback")]
# metric name -> usual test id (used when a sanity-rule message names only the metric)
METRIC_TEST = {"gain": "ac_loop", "gainvv": "ac_loop", "bw": "ac_loop", "ugf": "ac_loop", "gbw": "ac_loop", "bw_3db": "ac_loop",
               "phase_margin": "ac_loop", "cmrr": "cmrr", "psrr": "psrr", "slewrate": "tran_slew", "tsettle": "tran_slew",
               "cl_gain": "cl_gain", "cl_gain_err": "cl_gain", "cl_bw": "cl_gain", "vos": "offset", "vos_max": "vos_temp",
               "vos_min": "vos_temp", "vos_drift": "vos_temp", "zpower": "power_area", "power": "power_area", "ppm": "vos_temp"}
_NOT_TEST = {"stimulus", "measure", "json", "candidate", "none", "llm call failed", "hspice", "problem", "warning", "error"}

_cache = {}


def load_cards(path=None):
    """Cards in file order (the order is the match priority); patterns are compiled lazily."""
    key = str(path or CARDS_FILE)
    if key not in _cache:
        cards = json.loads(Path(key).read_text())
        for c in cards:
            c["_re"] = [re.compile(p, re.I) for p in c.get("patterns", [])]
        _cache[key] = cards
    return _cache[key]


def card_by_code(code):
    return next((c for c in load_cards() if c["code"] == code), None)


def _est(text):
    return (len(text) + 3) // 4


# ---------------------------------------------------------------- classification
def split_errors(errors):
    """One list entry may hold several problems (joined with '; ' or ' | '); returns single messages."""
    out = []
    for e in errors or []:
        e = str(e).strip()
        if not e:
            continue
        m = re.match(r"^([\w\-]+): simulation error: (.*)$", e, re.S)
        if m:
            out += [m.group(1) + ": " + p.strip() for p in m.group(2).split(" | ") if p.strip()]
            continue
        parts = re.split(r";\s+(?=[A-Za-z0-9_]+(?:=|:\s))", e)
        out += [p.strip() for p in parts if p.strip()]
    return out


def _clean_detail(msg, test_id):
    d = msg
    if test_id and d.startswith(test_id + ":"):
        d = d[len(test_id) + 1:]
    d = re.sub(r"\*\*(error|warning)\*\*", "", d, flags=re.I)
    d = re.sub(r"\(\s*[\w\-.]+\.sp:\d+\s*\)", "", d)          # file and line of the assembled deck mean nothing to the model
    d = re.sub(r"\(\s*:\d+\s*\)", "", d)
    d = re.sub(r"\s+", " ", d).strip(" :-|")
    return d if len(d) <= 160 else d[:157] + "..."


def _find_test_id(msg, test_ids):
    for rx in (r"testbench '([^']+)'", r"measurements for '([^']+)'", r"^'([^']+)' (?:testbench|için)", r"^\s*([A-Za-z0-9_\-]+):\s"):
        m = re.search(rx, msg)
        if not m:
            continue
        t = m.group(1)
        if test_ids is not None:
            if t in test_ids:
                return t
            continue
        if t.lower() not in _NOT_TEST and not t.isdigit():
            return t
    m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=[-+0-9.eE]+ is outside", msg)
    if m and m.group(1) in METRIC_TEST:
        t = METRIC_TEST[m.group(1)]
        if test_ids is None or t in test_ids:
            return t
    return None


def classify(message, stage=None, test_ids=None):
    """Maps one raw message to {"code", "test_id" (if named), "detail"}; code E_IGNORE marks benign noise."""
    msg = str(message).strip()
    test_id = _find_test_id(msg, test_ids)
    inner = msg
    m = re.search(r"model output failed \((.*)\)(?:; script draft used)?$", msg, re.S)
    if m:
        inner = m.group(1)
    elif "simulation error:" in msg:
        inner = msg.split("simulation error:", 1)[1].strip()
    if any(p.search(msg) for p in IGNORE):
        return {"code": "E_IGNORE", "detail": _clean_detail(msg, test_id)}
    code = None
    for c in load_cards():
        if any(r.search(inner) for r in c["_re"]):
            code = c["code"]
            break
    if code is None and inner is not msg:
        for c in load_cards():
            if any(r.search(msg) for r in c["_re"]):
                code = c["code"]
                break
    if code is None:
        code = "E_OTHER"
    detail = _clean_detail(inner if inner is not msg else msg, test_id)
    if code == "E_TEST_MISSING" and test_id:
        detail = "no entry for test " + test_id
    detail = re.sub(r"^JSON could not be parsed:\s*", "", detail)
    out = {"code": code, "detail": detail}
    if test_id:
        out["test_id"] = test_id
    return out


# ---------------------------------------------------------------- prompt material
def code_table(stage, budget_tokens=250):
    """One line per code of the stage: 'CODE: meaning -> fix'. Golden-method codes first, then the most frequent; trimmed to the budget."""
    cards = [c for c in load_cards() if c.get("table") and c["stage"] in (stage, "any")]
    cards.sort(key=lambda c: (not c.get("golden"), -c.get("count", 0)))   # golden-method codes first, then by frequency
    head = "ERROR CODES (reported by the checker):"
    lines, used = [head], _est(head)
    for c in cards:
        ln = c["code"] + ": " + c["short"]
        if used + _est(ln) + 1 > budget_tokens:
            continue
        lines.append(ln)
        used += _est(ln) + 1
    return "\n".join(lines)


def cards_for(codes, budget_tokens=400):
    """Detailed fix cards for the codes that occurred (de-duplicated, in the given order), trimmed to the budget."""
    seen, picked = set(), []
    for code in codes:
        c = card_by_code(code)
        if c and code not in seen and code != "E_OTHER":
            seen.add(code)
            picked.append(c)

    def render(c, level):
        d = {"code": c["code"], "fix": c["fix"]}
        if level <= 1:
            d["meaning"] = c["meaning"]
        if level == 0:
            d["example"] = c["example"]
        return d

    for level in (0, 1, 2):
        out = [render(c, level) for c in picked]
        if _est(json.dumps(out, ensure_ascii=False)) <= budget_tokens:
            return out
    out, used = [], 2
    for c in picked:
        d = render(c, 2)
        n = _est(json.dumps(d, ensure_ascii=False))
        if used + n > budget_tokens:
            break
        out.append(d)
        used += n
    return out


# ---------------------------------------------------------------- retry message
def _entries(stage, output, test_id):
    if not isinstance(output, dict):
        return []
    return [x for x in output.get(LIST_KEY.get(stage, ""), []) if isinstance(x, dict) and x.get("test_id") == test_id]


def _excerpt(stage, output, test_id, code, detail):
    """At most 300 characters of the failing line(s) that the detail refers to (never the whole reply)."""
    ents = _entries(stage, output, test_id)
    if not ents:
        return ""
    lines = []
    if stage == "stimulus":
        lines = str(ents[0].get("netlist_text", "")).replace("\\n", "\n").splitlines()
    else:
        for e in ents:
            lines += str(e.get("statement", "")).replace("\\n", "\n").splitlines()
    keys = re.findall(r"node (\w+)|variable (\w+)|for \"(\w+)\"|definition \"(\w+)\"|failed \.meas: ([\w, ]+)|measure\(s\)[^:]*: ([\w, ]+)", detail)
    toks = [t.strip() for k in keys for g in k for t in g.split(",") if t.strip()]
    pick = []
    if code in ("E_PIN_COUNT", "E_CUT_MISSING"):
        pick = [l for l in lines if re.match(r"\s*x\w*\s", l, re.I)]
    elif code == "E_PSRR_AC":
        pick = [l for l in lines if re.match(r"\s*v\w*\s", l, re.I)][:2]
    elif toks:
        pick = [l for l in lines if any(re.search(r"\b" + re.escape(t) + r"\b", l) for t in toks)]
    if not pick and stage == "measure" and code.startswith(("E_MEAS", "E_HSPICE")):
        pick = lines[:2]
    text = " | ".join(l.strip() for l in pick[:3])
    return text if len(text) <= 300 else text[:297] + "..."


def build_retry(stage, previous_output, errors, test_ids, attempt=2):
    """Compact retry message. Returns (json_string, ok_tests, fix_tests) with fix_tests = {test_id: [{"code","detail"}]}."""
    test_ids = list(test_ids)
    cls = [classify(e, stage, test_ids) for e in split_errors(errors)]
    cls = [c for c in cls if c["code"] != "E_IGNORE"]
    key = LIST_KEY.get(stage)
    parsed = isinstance(previous_output, dict) and isinstance(previous_output.get(key), list)
    fix, glob, all_again = {}, [], not parsed
    for c in cls:
        item = {"code": c["code"], "detail": c["detail"]}
        tid = c.get("test_id")
        if c["code"] in FATAL:
            glob.append(item)
            all_again = True
        elif tid in test_ids:
            ex = _excerpt(stage, previous_output, tid, c["code"], c["detail"]) if parsed else ""
            if ex:
                item["line"] = ex
            fix.setdefault(tid, []).append(item)
        else:
            glob.append(item)
            if tid is None:                  # a problem that cannot be tied to one test: ask for everything again
                all_again = True
    present = {x.get("test_id") for x in previous_output.get(key, []) if isinstance(x, dict)} if parsed else set()
    if parsed:
        for t in test_ids:
            if t not in present and t not in fix:
                fix[t] = [{"code": "E_TEST_MISSING", "detail": "no " + ("testbench" if stage == "stimulus" else "measurement") + " for " + t}]
    if all_again:
        ok, fix_out = [], {}
        if fix:
            fix_out = fix
    else:
        ok = [t for t in test_ids if t not in fix]
        fix_out = fix
    if all_again:
        reply = "all tests (same compact JSON format as before)"
    else:
        reply = "only the tests in fix_tests (same compact JSON format as before)"
    codes = [i["code"] for v in fix_out.values() for i in v] + [i["code"] for i in glob]
    msg = {"attempt": attempt, "ok_tests": ok, "fix_tests": fix_out, "global": glob, "reply_with": reply, "fix_cards": cards_for(codes)}
    return json.dumps(msg, ensure_ascii=False, separators=(",", ":")), ok, fix_out


# ---------------------------------------------------------------- merge
def _by_test(stage, lst):
    d = {}
    for x in lst:
        if isinstance(x, dict):
            d.setdefault(x.get("test_id"), []).append(x)
    return d


def merge(stage, previous_output, retry_output, ok_tests):
    """Keeps the ok tests of the previous output, takes the rewritten tests from the retry; never loses an ok test.
    stimulus: keyed by test_id.  measure: keyed by (test_id, name); retry entries replace entries with the same key,
    previous entries of a fixed test that the retry did not repeat are kept."""
    key = LIST_KEY[stage]
    if not isinstance(previous_output, dict) or not isinstance(previous_output.get(key), list):
        return copy.deepcopy(retry_output) if retry_output is not None else previous_output
    if not isinstance(retry_output, dict) or not isinstance(retry_output.get(key), list):
        return copy.deepcopy(previous_output)
    ok = set(ok_tests)
    prev, new = copy.deepcopy(previous_output), copy.deepcopy(retry_output)
    pb, nb = _by_test(stage, prev[key]), _by_test(stage, new[key])
    order = [x.get("test_id") for x in prev[key] if isinstance(x, dict)]
    order = list(dict.fromkeys(order + [t for t in nb if t not in order]))
    merged = []
    for t in order:
        old, upd = pb.get(t, []), nb.get(t, []) if t is not None else []
        if t in ok or not upd:
            merged += old
        elif stage == "stimulus":
            merged.append(upd[0])
        else:
            names = {u.get("name") for u in upd}
            if None not in names:
                merged += [o for o in old if o.get("name") not in names]
            merged += upd
    out = prev
    for k, v in new.items():
        if k != key and k not in out:
            out[k] = v
    out[key] = merged
    return out


if __name__ == "__main__":
    import sys
    for line in sys.stdin:
        print(json.dumps(classify(line.rstrip("\n")), ensure_ascii=False))
