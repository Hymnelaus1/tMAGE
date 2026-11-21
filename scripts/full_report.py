#!/usr/bin/env python3
"""Read-only: one report over every benchmark run of every prompt version. Writes docs/32_Full_Run_Report.md.

Re-scores each saved candidate (scripts/recompute_scores.py logic: fixed parser, sanity rules, 5 % clustering, accuracy vs the hand reference).
Usage: python3 scripts/full_report.py
"""
import collections
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.argv = [sys.argv[0]]
sys.path.insert(0, str(ROOT / "scripts"))
import recompute_scores as rs  # noqa: E402
from collect_logs import FIXES  # noqa: E402

OUT = ROOT / "docs" / "32_Full_Run_Report.md"
TOPOS = ("DA", "FCO", "TSO")
VERSION = {"20261025_204154": "v1", "20261025_220928_v2": "v1", "model_bench_20261026": "v2"}      # everything else: v3
VDESC = {"v1": "v1 old prompts (Turkish stage goals, no manual rules), code v0.1-v0.2, parser bug present when run",
         "v2": "v2 manual (English goals, 8 measure rules, 3 pitfalls), code v0.3.0",
         "v3": "v3 pitfalls (v2 + 6 measure + 4 stimulus pitfalls), parser fixed, code v0.3.1+"}


def version(path):
    parts = path.relative_to(ROOT / "batch").parts
    return VERSION.get(parts[0], "v3")


def score(mdir):
    sj = json.loads((mdir / "summary.json").read_text())
    mf = json.loads((mdir / "manifest.json").read_text()) if (mdir / "manifest.json").exists() else {}
    voters = mf.get("voters") or []
    label = voters[0] if len(set(voters)) == 1 else " + ".join(voters) if voters else mdir.name
    rows = []
    for topo, reps in sj.items():
        for r in reps:
            cands = []
            for cdir in sorted((mdir / topo / f"rep{r['rep']}" / "work").glob("cand*")):
                res = rs.rescore_candidate(cdir)
                if res:
                    m, probs, failed, fb = res
                    cands.append({"metrics": m, "ok": not probs, "fb": len(fb)})
            good = [c for c in cands if c["ok"]]
            groups = rs.cluster(good)
            win = groups[0][0] if groups and len(groups[0]) >= 2 else None
            an = ak = 0
            if win:
                for k, v in rs.REF[topo].items():
                    if k in win["metrics"]:
                        an += 1
                        ak += abs(win["metrics"][k] - v) <= 0.10 * abs(v)
            rows.append({"topo": topo, "status": r["status"], "sec": r.get("seconds"), "cands": len(cands), "ok": len(good), "win": bool(win), "acc": (ak, an), "fb": sum(c["fb"] for c in cands)})
    return label, rows


def agg(rows):
    n = len(rows)
    secs = [r["sec"] for r in rows if r["sec"]]
    return {"runs": n, "done": sum(1 for r in rows if r["status"] == "done"), "clean": sum(1 for r in rows if r["win"]),
            "acc": f"{sum(r['acc'][0] for r in rows)}/{sum(r['acc'][1] for r in rows)}", "sec": sum(secs) // len(secs) if secs else 0, "fb": sum(r["fb"] for r in rows)}


def main():
    groups = []                                   # (batch path, version, label, rows)
    for sj in sorted((ROOT / "batch").glob("**/summary.json")):
        if "failed_start" in str(sj):
            continue
        mdir = sj.parent
        label, rows = score(mdir)
        groups.append((mdir.relative_to(ROOT / "batch"), version(mdir), label, rows))
    allrows = [r for g in groups for r in g[3]]
    L = ["# Full run report: every benchmark run, every prompt version", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `scripts/full_report.py`. {len(groups)} batch folders, {len(allrows)} benchmark runs (3 candidates each), all re-scored from the saved HSPICE files with the fixed parser "
         "(no HSPICE or LLM calls). Hand reference: DA 42.58 dB / 70 MHz / 63.6 deg / PSRR 72.4 dB / Vos -1.6 mV / 0.161 mW (FCO and TSO in `23_Model_Benchmark_Report.md`).", "",
         "**Definitions.** *Clean majority* = at least 2 of the 3 candidates pass the sanity rules (no failed `.meas`, values in range) and agree within 5 %. "
         "*Accuracy* = metrics of the winning cluster within 10 % of the hand reference. *Draft fallbacks* = tests where the model output did not run and the script draft was used. "
         "*Done* = the run finished; it says nothing about a majority.", "",
         "## 1. Versions", "", "| Version | What it is |", "|---|---|"] + [f"| {v} | {d} |" for v, d in VDESC.items()]
    L += ["", "Other changes between the versions: parser fix for failed `.meas` (commit 070b21b, 2026-10-27, scores recomputed); drafts-first pipeline (v0.2.0); `cli:*` backends added 2026-11-20 (not used in any run).", "",
          "Excluded: `failed_start_20261029_ui_down` (54 runs refused connection, UI server was down after a reboot).", "",
          "## 2. Every batch", "", "| Batch | Prompts | Configuration (voters) | Circuit | Runs | Done | Clean majority | Accuracy | Avg time | Draft fallbacks |", "|---|---|---|---|---|---|---|---|---|---|"]
    for path, ver, label, rows in groups:
        for t in TOPOS:
            rr = [r for r in rows if r["topo"] == t]
            if rr:
                a = agg(rr)
                L.append(f"| {path} | {ver} | {label} | {t} | {a['runs']} | {a['done']} | {a['clean']} | {a['acc']} | {a['sec']} s | {a['fb']} |")
    # model x version (single-model batches: all voters equal)
    single = collections.defaultdict(lambda: collections.defaultdict(list))
    for path, ver, label, rows in groups:
        if " + " not in label and "interrupted" not in str(path):
            single[label][ver] += rows
    L += ["", "## 3. Each model alone, by prompt version", "", "Clean majorities out of the runs made (9 = 3 circuits x 3 runs). `*` marks a result affected by an infrastructure error (see section 6).", "",
          "| Model | v1 | v2 | v3 |", "|---|---|---|---|"]
    STAR = {("qwen3:4b-instruct-2507-q8_0", "v3"): "*"}
    for m in sorted(single, key=lambda k: -max(agg(single[k][v])["clean"] for v in single[k])):
        cells = []
        for v in ("v1", "v2", "v3"):
            rr = single[m].get(v)
            cells.append("-" if not rr else f"{agg(rr)['clean']}/{len(rr)}{STAR.get((m, v), '')} ({agg(rr)['acc']} acc, {agg(rr)['sec']} s)")
        L.append(f"| {m} | " + " | ".join(cells) + " |")
    # votes
    L += ["", "## 4. Votes with different models per candidate", "", "| Batch | Prompts | Voters | DA | FCO | TSO |", "|---|---|---|---|---|---|"]
    mix = collections.defaultdict(lambda: collections.defaultdict(list))
    for path, ver, label, rows in groups:
        if " + " in label and "interrupted" not in str(path):
            key = (str(path.parts[0]) if path.parts[0] != "random_triples_20261028" else f"{path.parts[0]}/{path.parts[1]}", ver, label)
            for r in rows:
                mix[key][r["topo"]].append(r)
    for (b, ver, label), d in mix.items():
        L.append(f"| {b} | {ver} | {label} | " + " | ".join(f"{agg(d[t])['clean']}/{len(d[t])}" if d.get(t) else "-" for t in TOPOS) + " |")
    # circuits
    L += ["", "## 5. Circuits and versions", "", "Share of runs with a clean majority, all configurations pooled (single-model and votes).", "",
          "| Circuit | " + " | ".join(f"{v} runs / clean" for v in VDESC) + " | Avg time (v3) |", "|---|---|---|---|---|"]
    for t in TOPOS:
        cells = []
        for v in VDESC:
            rr = [r for p, vv, l, rows in groups if vv == v for r in rows if r["topo"] == t]
            cells.append(f"{len(rr)} / {sum(1 for r in rr if r['win'])} ({100 * sum(1 for r in rr if r['win']) // len(rr)} %)" if rr else "-")
        v3 = [r for p, vv, l, rows in groups if vv == "v3" for r in rows if r["topo"] == t]
        L.append(f"| {t} | " + " | ".join(cells) + f" | {agg(v3)['sec']} s |")
    L += ["", "## 6. Incidents that distort individual results", "",
          "* **qwen3:4b-instruct-2507-q8_0, FCO, prompts v3:** every LLM call returned `HTTP Error 400` within 1 s (9 calls per run, 3 runs) - result 0/3 is not model quality (v2: 3/3). The same 400s hit the Q8 and Q4 candidates in triple T4 FCO. Cause not found yet.",
          "* **Triple T4, DA runs 2-3:** run 2 failed (script draft gave no open-loop gain); run 3 hit the 45-minute cap with no log.",
          "* **Reboot 2026-11-09** interrupted triple T1 (FCO partial kept as `FCO_interrupted_20261109`, rerun on 2026-11-20).",
          "* **Timeouts:** ministral-3:8b (v2) 3 runs hit the 45-minute cap; status stays `running` in the summary.",
          "* **Parser bug before 2026-10-27:** a failed `.meas` was read as 25.0 / 1.0; every score here is re-computed with the fix, v1 numbers from earlier documents are not comparable.",
          "* **Shared drafts:** winners are mostly candidate 0 and parts of every candidate come from the same script drafts, so agreement overstates independence.", "",
          "## 7. Errors seen and their fixes", "", FIXES.split("\n", 2)[2].lstrip(), "",
          "## 8. Reading the evidence (for the decision)", "",
          "1. **Keep:** command-r7b (9/9 on v3, 40/40 accuracy, about 1013 s per run) and qwen3:4b-instruct Q4 (9/9, 48/48, 658 s) - the only models that never failed a circuit on the final prompts. qwen3:8b (7/9, 1309 s) and llama3.1:8b (6/9) are usable but slower or weaker.",
          "2. **Drop or park:** deepseek-coder:6.7b (4 on v2, 1 on v3, `measure` stage fails most calls), gemma4:e4b and nemotron-3-nano:4b (0 clean majorities, most calls rejected), yi-coder:9b and glm4:9b (2-3 of 9, 1500-1900 s per run), plus the offline v2 models (all at most 3 of 9).",
          "3. **Votes do not beat the best single models:** the best triple (qwen3:8b + command-r7b + Q8) reaches 7 of 9; command-r7b or Q4 alone reach 9 of 9. Weak voters (deepseek) lower a triple. A vote only helps if voters are about as good as the best single model and make independent errors.",
          "4. **Prompt version effect (same model, v2 -> v3):** command-r7b 8 -> 9, Q4 9 -> 9, deepseek 4 -> 1 (the new pitfalls do not rescue a model that cannot produce the JSON); Q8 8 -> 6 is an infrastructure artifact.",
          "5. **Weakest tests for every model:** `tran_slew`, `power_area`, `vos_temp`, `cl_gain`, `offset` (see `28_LLM_Run_Report.md`); the models mostly fall back to the script drafts there. A model with a clean majority can still be largely the script's work.",
          "6. **Open before final conclusions:** rerun Q8 FCO and T4 (cause of the 400s), same-prompt comparison is otherwise complete; fix clustering (per-metric tolerance, minimum common metrics); measure each model's own contribution; ablation (no RAG, no pitfalls, no sanity rules, one candidate vs vote); BGR/LNA/COMP/OSC circuits not run yet.", ""]
    OUT.write_text("\n".join(L))
    print("wrote", OUT, f"{len(groups)} batches, {len(allrows)} runs")


if __name__ == "__main__":
    main()
