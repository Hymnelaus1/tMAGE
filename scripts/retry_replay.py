#!/usr/bin/env python3
"""Offline A/B of the retry step on recorded failed attempt-1 stimulus calls (batch/rag_ablation_20261128/C*/*/*/rep*/logs/llm).

old  = pipeline.call_stage today: previous reply appended as assistant turn + free-text error list, plain chat, 3 attempts.
new  = engine/retry2.py: attempt 2 compact repair (no previous text, salvage of looped replies, smaller num_predict, repeat_penalty,
       streaming loop abort), attempt 3 split per failing test when the code set did not shrink.
'checker passes' = the static pipeline checks (check_stimulus rules re-implemented here from the circuit card in the recorded prompt);
HSPICE is NOT run.  Live LLM calls only when the 4060 benchmark log contains '4060 chain finished'; otherwise use --dry.

  python3 scripts/retry_replay.py --dry                 sizes only, no LLM
  python3 scripts/retry_replay.py --loop-eval           detector precision/recall on all recorded replies
  python3 scripts/retry_replay.py --n 40 --model qwen3:4b-instruct [--url http://100.105.14.59:11434]
"""
import argparse
import glob
import json
import random
import re
import statistics as st
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import errcodes  # noqa: E402
import retry2  # noqa: E402
import llm  # noqa: E402  (read only: chat, parse_json)

BATCH = ROOT / "batch" / "rag_ablation_20261128"
GUARD_LOG = ROOT / "batch" / "rag_ablation_20261128_4060.log"
GUARD_TEXT = "4060 chain finished"
NUM_CTX = 8192
MAX_V4 = {"stimulus": 3500, "measure": 2500}


def benchmark_finished():
    try:
        return GUARD_TEXT in GUARD_LOG.read_text(errors="replace")
    except OSError:
        return False


# ---------------------------------------------------------------- recorded calls
def load_calls(model=None):
    out = []
    for f in sorted(glob.glob(str(BATCH / "C[123]" / "*" / "*" / "rep*" / "logs" / "llm" / "*.json"))):
        d = json.load(open(f))
        if d["stage"] != "stimulus" or d["attempt"] != 1 or not d["errors"] or (model and d["model"] != model):
            continue
        try:
            card = json.loads(d["messages"][-1]["content"])
            cc = card["circuit_card"]
            test_ids = [t["id"] for t in card["tests"]]
        except (ValueError, KeyError):
            continue
        d["file"] = f
        d["card"], d["test_ids"] = cc, test_ids
        out.append(d)
    return out


def make_checker(card, test_ids):
    """Static re-implementation of Pipeline.check_stimulus (+ missing-test check) for the recorded card."""
    sub, pins, roles = card["subckt"], card["pins"], card.get("roles", {})
    vp = next((p for p in pins if roles.get(p) == "supply_pos"), None)

    def check(d):
        tb = d.get("testbenches") if isinstance(d, dict) else None
        if not isinstance(tb, list) or not tb:
            return ["testbenches must not be empty"]
        errs, seen = [], set()
        for x in tb:
            if not isinstance(x, dict):
                continue
            t, n = x.get("test_id"), str(x.get("netlist_text", ""))
            seen.add(t)
            if "\n" not in n and "\\n" in n:
                n = n.replace("\\n", "\n")
            if not n.strip():
                errs.append(f"{t}: netlist_text is empty")
                continue
            if "{" in n or "context." in n:
                errs.append(f"{t}: placeholder ({{...}} or 'context.') found; write literal numbers")
            if not re.search(r"(?im)^\s*x\w*\s.*\b" + re.escape(sub) + r"\s*$", n):
                errs.append(f"{t}: missing CUT instance (X0 ... {sub})")
            else:
                for m in re.finditer(r"(?im)^\s*x\w*\s+(.*?)\s+" + re.escape(sub) + r"\s*$", n):
                    if len(m.group(1).split()) != len(pins):
                        errs.append(f"{t}: instance line has {len(m.group(1).split())} nodes, {sub} needs exactly {len(pins)} in the order: {' '.join(pins)}")
            if not re.search(r"(?im)^\s*v\w+\s", n):
                errs.append(f"{t}: no voltage source (V...); write supply and input sources")
            if not re.search(r"(?im)^\s*\.(ac|tran|dc|op|noise)\b", n):
                errs.append(f"{t}: no analysis card (.ac/.tran/.dc/.op)")
            if re.search(r"(?im)^\s*\.ac\b", n) and not re.search(r"(?im)^\s*v\w+\s.*\bac\b", n):
                errs.append(f"{t}: .ac analysis but no source has 'AC <magnitude>'")
            if "psrr" in str(t).lower() and vp and not re.search(r"(?im)^\s*v\w+\s+" + re.escape(vp) + r"\w*\s+\S+\s.*\bac\b", n):
                errs.append(f"{t}: for PSRR the supply source needs 'AC 1' (e.g. Vdd {vp} 0 1.2 AC 1)")
        for t in test_ids:
            if t not in seen:
                errs.append(f"stimulus: testbench '{t}' was missing from the model output")
        return errs
    return check


# ---------------------------------------------------------------- methods
def est_tok(msgs):
    return retry2.est_tokens(msgs)


def old_num_predict(msgs):
    return max(1500, min(MAX_V4["stimulus"], NUM_CTX - est_tok(msgs) - 300))


def run_old(url, model, d, check, timeout):
    msgs = d["messages"]
    errs, text = d["errors"], d["response"]
    res = {"attempts": [], "ok": False, "prompt_tokens": 0, "overflow": 0, "ms": 0}
    for attempt in (2, 3):
        msgs = msgs + retry2.old_feedback(text, errs)
        r = llm.chat(url, model, msgs, temperature=0.2, timeout=timeout, json_mode=False, num_predict=old_num_predict(msgs))
        pt, ot = r.get("prompt_tokens") or est_tok(msgs), r.get("output_tokens") or 0
        res["prompt_tokens"] += pt
        res["ms"] += r["ms"]
        res["overflow"] += int(pt + ot >= 8000)
        text = r["text"]
        if r.get("done_reason") == "length":
            errs = ["JSON could not be parsed: output was cut off at the token limit; answer with shorter, compact single-line JSON"]
        else:
            try:
                data = llm.parse_json(text)
                retry2.sanitize("stimulus", data) if False else None   # the old pipeline does not strip print lines
                errs = check(data)
            except ValueError as e:
                errs = [f"JSON could not be parsed: {e}"]
        res["attempts"].append({"attempt": attempt, "errors": len(errs), "pt": pt, "ot": ot})
        if not errs:
            res["ok"] = True
            res["ok_attempt"] = attempt
            break
    return res


def first_state(d, check):
    """What retry2 knows after the recorded attempt 1: salvaged partial output (loop) or parsed output, with its errors."""
    text = d["response"]
    loop = retry2.detect_loop(text)
    if loop:
        sal = retry2.salvage_json(text)
        if sal and isinstance(sal.get("testbenches"), list) and sal["testbenches"]:
            data, e = retry2.prepare_salvage("stimulus", sal, d["test_ids"], loop)
            return {"data": data, "errors": e + check(data), "looped": True}
        return {"data": None, "errors": [retry2.LOOP_MESSAGE.format(chunk=loop[:60])], "looped": True}
    try:
        data = llm.parse_json(text)
    except ValueError as e:
        return {"data": None, "errors": [f"JSON could not be parsed: {e}"], "looped": False}
    retry2.sanitize("stimulus", data)
    return {"data": data, "errors": check(data), "looped": False}


def run_new(url, model, d, check, timeout):
    st0 = first_state(d, check)
    res = {"ok": False, "prompt_tokens": 0, "overflow": 0, "ms": 0, "aborted": 0, "attempts": []}
    if not st0["errors"]:
        res["ok"], res["ok_attempt"] = True, 1
        return res
    base = d["messages"]

    def call(messages, opts, schema, npred):
        r = retry2.chat_stream(url, model, messages, temperature=opts["temperature"], timeout=timeout, json_mode=opts["json_mode"] and not schema,
                               schema=schema, num_predict=npred, num_ctx=NUM_CTX, repeat_penalty=opts["repeat_penalty"])
        pt, ot = r.get("prompt_tokens") or est_tok(messages), r.get("output_tokens") or 0
        res["prompt_tokens"] += pt
        res["ms"] += r["ms"]
        res["overflow"] += int(pt + ot >= 8000)
        res["aborted"] += int(r["aborted"])
        return r

    out = retry2.retry_stage("stimulus", base, st0, d["test_ids"], check, call, num_ctx=NUM_CTX, log=lambda rec: res["attempts"].append(
        {"attempt": rec["attempt"], "mode": rec["mode"], "errors": len(rec["errors"]), "codes": rec["codes"], "calls": len(rec["calls"])}))
    res["ok"] = out["ok"]
    if out["ok"]:
        res["ok_attempt"] = out["attempts"][-1]["attempt"]
    return res


# ---------------------------------------------------------------- dry run
def dry(calls):
    rows = []
    for d in calls:
        check = make_checker(d["card"], d["test_ids"])
        s0 = first_state(d, check)
        old_msgs = d["messages"] + retry2.old_feedback(d["response"], d["errors"])
        p = retry2.plan_attempt2("stimulus", d["messages"], s0["data"], s0["errors"], d["test_ids"])
        o_est, n_est = est_tok(old_msgs), est_tok(p["messages"])
        o3 = o_est + est_tok([{"content": d["response"]}]) + est_tok([{"content": "; ".join(d["errors"])}])   # attempt 3 adds a second reply of similar size
        n3 = max((est_tok(q["messages"]) for q in retry2.plan_attempt3("stimulus", d["messages"], s0["data"], s0["errors"], d["test_ids"])), default=n_est)
        rows.append({"old3": o3, "new3": n3, "old3_over": o3 + 1500 >= 8000, "model": d["model"], "cut": any("cut off" in e for e in d["errors"]), "loop": s0["looped"],
                     "old_prompt": o_est, "new_prompt": n_est, "old_np": old_np(old_msgs), "new_np": retry2.reply_budget("stimulus", p["n_fix"], n_est, NUM_CTX),
                     "old_over": o_est + old_np(old_msgs) >= 8000, "n_fix": p["n_fix"], "n_tests": len(d["test_ids"]), "salvaged": bool(s0["data"]) and s0["looped"]})
    return rows


def old_np(msgs):
    return old_num_predict(msgs)


def report_dry(rows):
    print(f"{len(rows)} recorded failed attempt-1 stimulus calls ({sum(r['cut'] for r in rows)} cut off, {sum(r['loop'] for r in rows)} loops detected, "
          f"{sum(r['salvaged'] for r in rows)} salvaged)")
    print("attempt 3 (est. tokens): old = whole conversation grows by a second reply; new = split plan, one failing test per call")
    for m in sorted({r["model"] for r in rows}) + [None]:
        rs = [r for r in rows if m is None or r["model"] == m]
        print(f"  {(m or 'ALL'):22} old avg/max {st.mean(r['old3'] for r in rs):6.0f}/{max(r['old3'] for r in rs):<6d} would overflow (prompt+1500>=8000): {sum(r['old3_over'] for r in rs)}/{len(rs)}   "
              f"new avg/max {st.mean(r['new3'] for r in rs):6.0f}/{max(r['new3'] for r in rs):<6d}")
    print(f"{'model':22} {'n':>4} {'old prompt avg/max':>20} {'new prompt avg/max':>20} {'old np avg':>10} {'new np avg':>10} {'old overflow':>13} {'new overflow':>13}")
    for m in sorted({r["model"] for r in rows}) + [None]:
        rs = [r for r in rows if m is None or r["model"] == m]
        f = lambda k: f"{st.mean(r[k] for r in rs):6.0f}/{max(r[k] for r in rs):<6d}"
        print(f"{(m or 'ALL'):22} {len(rs):4d} {f('old_prompt'):>20} {f('new_prompt'):>20} {st.mean(r['old_np'] for r in rs):10.0f} {st.mean(r['new_np'] for r in rs):10.0f} "
              f"{sum(r['old_over'] for r in rs):6d}/{len(rs):<6d} {sum(r['new_prompt'] + r['new_np'] >= 8000 for r in rs):6d}/{len(rs):<6d}")


def loop_eval():
    tp = fp = fn = tn = 0
    for mr in (8, 12, 16):
        tp = fp = fn = tn = 0
        for f in glob.glob(str(BATCH / "C[123]" / "*" / "*" / "rep*" / "logs" / "llm" / "*.json")):
            d = json.load(open(f))
            cut = any("cut off" in e for e in d["errors"])
            hit = retry2.detect_loop(d["response"], min_repeats=mr) is not None
            tp += cut and hit
            fn += cut and not hit
            fp += (not cut) and hit
            tn += (not cut) and not hit
        print(f"min_repeats={mr}: cut replies {tp + fn}: detected {tp} (recall {tp / max(1, tp + fn):.3f}); non-cut {fp + tn}: flagged {fp} (precision {tp / max(1, tp + fp):.3f})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://100.105.14.59:11434")
    ap.add_argument("--model", default=None)
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--loop-eval", action="store_true")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--only", choices=["old", "new"], default=None)
    a = ap.parse_args()
    if a.loop_eval:
        return loop_eval()
    calls = load_calls(a.model)
    if a.dry:
        return report_dry(dry(calls))
    if not benchmark_finished():
        sys.exit(f"refusing to call the LLM: '{GUARD_TEXT}' not found in {GUARD_LOG.name}; use --dry")
    random.Random(a.seed).shuffle(calls)
    calls = calls[:a.n]
    tot = {"old": [], "new": []}
    for i, d in enumerate(calls, 1):
        check = make_checker(d["card"], d["test_ids"])
        for name, fn in (("old", run_old), ("new", run_new)):
            if a.only and a.only != name:
                continue
            try:
                r = fn(a.url, d["model"], d, check, a.timeout)
            except Exception as e:  # network / timeout
                r = {"ok": False, "prompt_tokens": 0, "overflow": 0, "ms": 0, "error": str(e)}
            tot[name].append(r)
            print(f"[{i}/{len(calls)}] {d['model']} {Path(d['file']).parent.parent.parent.name} {name}: ok={r['ok']} {r.get('ok_attempt', '-')} pt={r['prompt_tokens']} over={r['overflow']} {r['ms']}ms")
    print("\nmethod  n  success  ok@2  ok@3  prompt_tokens(sum)  overflows  seconds")
    for name, rs in tot.items():
        if rs:
            print(f"{name:6} {len(rs):3d} {sum(r['ok'] for r in rs) / len(rs):7.1%} {sum(r.get('ok_attempt') == 2 for r in rs):5d} {sum(r.get('ok_attempt') == 3 for r in rs):5d} "
                  f"{sum(r['prompt_tokens'] for r in rs):18d} {sum(r['overflow'] for r in rs):10d} {sum(r['ms'] for r in rs) / 1000:8.0f}")


if __name__ == "__main__":
    main()
