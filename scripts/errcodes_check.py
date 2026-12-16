#!/usr/bin/env python3
"""Checks engine/errcodes.py against the historical data.

  python3 scripts/errcodes_check.py                # coverage + size report + merge tests
  python3 scripts/errcodes_check.py --coverage     # only (a)
  python3 scripts/errcodes_check.py --size         # only (b)
  python3 scripts/errcodes_check.py --tests        # only (c)
  python3 scripts/errcodes_check.py --write-counts # also store the per-code counts in knowledge/error_cards.json

Read-only on all run data; standard library only.
"""
import argparse
import collections
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import errcodes  # noqa: E402

LIS_WARN = re.compile(r"Unable to find|exceeds analysis limit|Invalid keyword|Undefined parameter|RESMIN|period too small|redefined|"
                      r"singular supplies|outputs specified|does not exists|cannot be a function|duplicate|Multiple analysis|"
                      r"connected together|measured variable|unknown command|declared without|Unrecognized output|"
                      r"No independent|No DC path from", re.I)


def norm(m):
    return re.sub(r"\b[-+]?\d+(\.\d+)?([eE][-+]?\d+)?[a-zA-Z]*\b", "N", m)


def llm_logs():
    return sorted(glob.glob(str(ROOT / "runs/*/logs/llm/*.json")) + glob.glob(str(ROOT / "batch/**/logs/llm/*.json"), recursive=True))


def corpus():
    """Yields (source, message). Sources: llm (checker errors of a call), events (pipeline warnings), lis (HSPICE output)."""
    for f in llm_logs():
        try:
            d = json.load(open(f))
        except Exception:
            continue
        for e in d.get("errors") or []:
            yield "llm", e
    ev = glob.glob(str(ROOT / "runs/*/logs/events.jsonl")) + glob.glob(str(ROOT / "batch/**/logs/events.jsonl"), recursive=True)
    for f in ev:
        for ln in open(f, errors="replace"):
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            m = d.get("msg", "")
            if d.get("level") == "ERROR" and m.startswith("LLM call failed"):
                yield "events", m
                continue
            if d.get("level") != "WARN":
                continue
            if re.search(r"attempt \d+ failed: |deneme \d+ başarısız: ", m):
                for p in errcodes.split_errors([re.split(r"failed: |başarısız: ", m, 1)[1]]):
                    yield "events", p
            elif re.search(r"model output failed|missing from the model output|wrote no measurements|model çıktısında yoktu|"
                           r"model ölçüm yazmadı|model çıktısı çalışmadı", m):
                yield "events", m
    lis = glob.glob(str(ROOT / "runs/*/work/cand*/*.lis")) + glob.glob(str(ROOT / "batch/**/work/cand*/*.lis"), recursive=True)
    for f in lis:
        try:
            txt = open(f, errors="replace").read()
        except OSError:
            continue
        seen = set()
        for ln in txt.splitlines():
            low = ln.lower()
            is_err = "**error**" in low
            is_warn = "**warning**" in low or "no dc path from" in low
            if not (is_err or (is_warn and LIS_WARN.search(ln))):
                continue
            rest = re.sub(r"\*\*(error|warning)\*\*", "", ln, flags=re.I).strip()
            if is_err and (len(rest) < 8 or rest.startswith(('"', "'"))):   # continuation fragment of a multi-line error
                continue
            k = norm(ln.strip())[:100]
            if k in seen:
                continue
            seen.add(k)
            yield "lis", ln.strip()


def coverage(write_counts=False):
    cnt, bysrc = collections.Counter(), collections.defaultdict(collections.Counter)
    unmapped, ignored = collections.Counter(), 0
    ex = {}
    for src, msg in corpus():
        for part in errcodes.split_errors([msg]):
            c = errcodes.classify(part)
            if c["code"] == "E_IGNORE":
                ignored += 1
                continue
            cnt[c["code"]] += 1
            bysrc[src][c["code"]] += 1
            if c["code"] == "E_OTHER":
                k = norm(re.sub(r"^[\w\-]+: ", "", part))[:120]
                unmapped[k] += 1
                ex.setdefault(k, part)
    tot = sum(cnt.values())
    other = cnt.get("E_OTHER", 0)
    print("== (a) coverage ==")
    print("occurrences (benign noise excluded: %d): %d; mapped to a real code: %d = %.1f %%" % (ignored, tot, tot - other, 100.0 * (tot - other) / max(tot, 1)))
    for s in ("llm", "events", "lis"):
        t = sum(bysrc[s].values())
        o = bysrc[s].get("E_OTHER", 0)
        print("  source %-6s %6d occurrences, %.1f %% mapped" % (s, t, 100.0 * (t - o) / max(t, 1)))
    print("\ncode counts:")
    cards = errcodes.load_cards()
    for c in sorted(cards, key=lambda c: -cnt.get(c["code"], 0)):
        print("  %-22s %6d  (%s)" % (c["code"], cnt.get(c["code"], 0), ", ".join("%s %d" % (s, bysrc[s].get(c["code"], 0)) for s in ("llm", "events", "lis"))))
    print("\ntop unmapped messages:")
    for k, n in unmapped.most_common(15):
        print("  %5d  %s" % (n, ex[k][:150]))
    if write_counts:
        p = ROOT / "knowledge" / "error_cards.json"
        raw = json.loads(p.read_text())
        for c in raw:
            c["count"] = cnt.get(c["code"], 0)
        p.write_text(json.dumps(raw, indent=1, ensure_ascii=False))
        print("\ncounts written to", p)
    return cnt


def est(text):
    return (len(text) + 3) // 4


def size_report(n_max=20):
    print("\n== (b) retry prompt size: old (system + user + previous reply + feedback) vs new (compact JSON retry message) ==")
    files = sorted(glob.glob(str(ROOT / "batch/rag_ablation_20261128/C1/*/*/rep*/logs/llm/*.json")))
    rows, seen = [], set()
    for f in files:
        d = json.load(open(f))
        if d.get("attempt") != 1 or not d.get("errors"):
            continue
        # the attempt-2 call is the next file of the same stage/tag in the same run directory
        nxt = Path(f).with_name("%03d_%s" % (int(Path(f).name[:3]) + 1, Path(f).name[4:]))
        if not nxt.exists():
            continue
        d2 = json.load(open(nxt))
        if d2.get("attempt") != 2:
            continue
        run = Path(f).parents[2]
        ctx = json.load(open(run / "context.json"))
        test_ids = [a["id"] for a in ctx.get("analyses", [])]
        stage = d["stage"]
        try:
            prev = json.loads(d["response"])
        except ValueError:
            prev = d["response"]
        msg, ok, fix = errcodes.build_retry(stage, prev, d["errors"], test_ids)
        # logged prompt_tokens are unreliable (Ollama leaves cached prefix tokens out), so both sides use the chars/3.5 estimate
        p1 = int(sum(len(m["content"]) for m in d["messages"]) / 3.5)      # system + user of attempt 1
        old_tok = int(sum(len(m["content"]) for m in d2["messages"]) / 3.5)  # attempt 2 incl. previous reply + error text
        logged = d2.get("prompt_tokens") or 0
        tbl = est(errcodes.code_table(stage))                  # the code table that the new scheme adds to the system prompt
        mtok = int(len(msg) / 3.5) + 1                         # same chars/3.5 estimate as pipeline.call_stage
        rows.append((str(run.relative_to(ROOT / "batch/rag_ablation_20261128/C1")), stage, d["errors"][0][:45], old_tok,
                     p1 + tbl + mtok, mtok, len(ok), len(fix), logged))
        if len(rows) >= n_max * 3:
            break
    # prefer a spread over models: take every k-th row
    step = max(1, len(rows) // n_max)
    rows = rows[::step][:n_max]
    print("%-34s %-8s %-46s %8s %8s %6s %7s %s" % ("run", "stage", "first error", "old_tok", "new_tok", "msg", "ok/fix", "logged_old"))
    for r in rows:
        print("%-34s %-8s %-46s %8d %8d %6d %3d/%-3d %d" % (r[0][:34], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8]))
    if rows:
        so, sn = sum(r[3] for r in rows), sum(r[4] for r in rows)
        print("average old %d tokens, new %d tokens, saving %.0f %%; max old %d, max new %d (context limit 8192)"
              % (so // len(rows), sn // len(rows), 100.0 * (so - sn) / max(so, 1), max(r[3] for r in rows), max(r[4] for r in rows)))
        print("old_tok = chars/3.5 of the attempt-2 prompt; new_tok = chars/3.5 of the attempt-1 prompt + code table + retry message; "
              "msg = retry message alone; logged_old = Ollama prompt_tokens of attempt 2 (cache-affected).")
    return rows


def run_tests():
    print("\n== (c) merge / retry tests (knowledge/errcodes_tests/*.json) ==")
    bad = 0
    for f in sorted(glob.glob(str(ROOT / "knowledge/errcodes_tests/*.json"))):
        t = json.load(open(f))
        kind = t.get("kind", "merge")
        ok_flag, why = True, ""
        if kind == "merge":
            got = errcodes.merge(t["stage"], t["previous"], t["retry"], t["ok_tests"])
            ok_flag = got == t["expect"]
            why = json.dumps(got)[:300]
        elif kind == "retry":
            msg, ok, fix = errcodes.build_retry(t["stage"], t["previous"], t["errors"], t["test_ids"])
            d = json.loads(msg)
            e = t["expect"]
            if "ok_tests" in e and d["ok_tests"] != e["ok_tests"]:
                ok_flag, why = False, "ok_tests %s" % d["ok_tests"]
            if "fix_tests" in e and {k: [i["code"] for i in v] for k, v in d["fix_tests"].items()} != e["fix_tests"]:
                ok_flag, why = False, "fix_tests %s" % d["fix_tests"]
            if "global" in e and [i["code"] for i in d["global"]] != e["global"]:
                ok_flag, why = False, "global %s" % d["global"]
            if "reply_all" in e and d["reply_with"].startswith("all") != e["reply_all"]:
                ok_flag, why = False, "reply_with " + d["reply_with"]
            if "previous_text_absent" in e and e["previous_text_absent"] in msg:
                ok_flag, why = False, "previous reply text leaked into the message"
        elif kind == "classify":
            ok_flag = all(errcodes.classify(m, t.get("stage"))["code"] == c for m, c in t["cases"])
        print("  %-4s %s" % ("PASS" if ok_flag else "FAIL", Path(f).name + ("" if ok_flag else "  " + why)))
        bad += 0 if ok_flag else 1
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coverage", action="store_true")
    ap.add_argument("--size", action="store_true")
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--write-counts", action="store_true")
    a = ap.parse_args()
    allr = not (a.coverage or a.size or a.tests)
    bad = 0
    if allr or a.coverage or a.write_counts:
        coverage(a.write_counts)
    if allr or a.size:
        size_report()
    if allr or a.tests:
        bad = run_tests()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
