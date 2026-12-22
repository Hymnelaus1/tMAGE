"""Case base of old runs (v5.1 Part B, docs/68): the `similar_runs` memory skill reads it.

`python3 engine/casebase.py build [RUNS_DIR] [OUT]` scans RUNS_DIR (default ~/tmagev3/runs, read only) and writes knowledge/llm_memory/cases.jsonl
(gitignored: the rows derive from third-party circuits). A run folder is a directory holding card.json and diagnostics.json (work/, logs/, stages/ are not entered).
One row per failed / warned check of a run (diagnosis.json groups; failed analyses without a diagnosis; a stopped precheck). Clean runs give no row.
Foreign material (runs/web_foreign, any path or netlist path containing 'foreign', the IHP/JKU runs) is never read.
Identical rows (same fields except run path / date) are merged into one row with n_runs. Nothing here is physics: every field is copied from the run's own files.

Hold-out: a row is `holdout: true` when its circuit id (netlist file : subckt) belongs to an evaluation case (faults/F*, the 28-case report set v5_report_check*) or when its
message matches one of the D4 S-FAIL messages (validation/llm_decisions/eval.py FAIL). `query()` never returns a row with the same circuit id (or the same netlist hash) as the current run,
and none with holdout true when the evaluator sets TMAGE_HOLDOUT=1 (the S-FAIL envs carry no circuit id).
Switch: TMAGE_SIMRUNS=0 turns the skill off (ablation). Score = exact field matches (script-computed, SCORE below); the LLM only cites the case_id.
"""
import ast
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "knowledge" / "llm_memory" / "cases.jsonl"
DEFAULT_RUNS = Path(os.path.expanduser("~/tmagev3/runs"))
SKIP_DIRS = {"work", "logs", "stages", "llm", "__pycache__"}
SCORE = {"topology": 4, "pdk": 2, "check_test": 3, "check_group": 2, "cause": 3}   # structured match weights; the check must match (test or group), else no row
TOPO_KEYS = (("two_stage", "tso"), ("folded", "fco"), ("telescopic", "tel"), ("symmetrical", "sym"), ("single_stage", "da"))
SHORT = ("tso", "fco", "tel", "sym", "da", "lpcas", "fcpm")
EVAL_RUN_RX = re.compile(r"(^|/)(faults_F\d+|v5_report_check[^/]*)(/|$)")


def norm_topo(t):
    """'auto:two_stage_OTA_miller' / 'TSO90' / 'tso' -> 'tso' (short class code of engine/skills._topo_alias); unknown text -> lower-case stem."""
    t = str(t or "").lower().replace("auto:", "")
    for k, v in TOPO_KEYS:
        if k in t:
            return v
    for s in SHORT:
        if t.startswith(s):
            return s
    return re.sub(r"[\d_]+$", "", t)


def enabled():
    return os.environ.get("TMAGE_SIMRUNS", "1") != "0"


def _jload(p):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return None


def _sha(path):
    try:
        return hashlib.sha1(re.sub(r"\s+", " ", Path(path).read_text(errors="replace")).strip().lower().encode()).hexdigest()[:10]
    except Exception:
        return None


def _mdate(p):
    import time
    try:
        return time.strftime("%Y-%m-%d", time.localtime(Path(p).stat().st_mtime))
    except OSError:
        return ""


def circuit_id(ctx):
    c = (ctx or {}).get("circuit") or {}
    return f"{c.get('file') or '?'}:{c.get('subckt') or '?'}"


def _sfail_messages():
    """Messages of the D4 S-FAIL set, parsed (not imported) from validation/llm_decisions/eval.py."""
    try:
        tree = ast.parse((ROOT / "validation" / "llm_decisions" / "eval.py").read_text())
        for n in tree.body:
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "FAIL":
                return [t[4] for t in ast.literal_eval(n.value)]
    except Exception:
        pass
    return []


def _is_foreign(rel, ctx, job):
    low = rel.lower()
    if "foreign" in low or "jku" in low or "ihp" in low:
        return True
    tech = ((ctx or {}).get("technology") or {}).get("id", "")
    cpath = str(((job or {}).get("circuit") or {}).get("path", "")).lower()
    return str(tech).startswith("ihp") or "foreign" in cpath or "jku" in cpath


def find_runs(runs_dir):
    out = []
    for dp, dns, fns in os.walk(runs_dir):
        rel = os.path.relpath(dp, runs_dir)
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and "foreign" not in d.lower())
        if "card.json" in fns and "diagnostics.json" in fns:
            out.append(Path(dp))
            dns[:] = []
    return out


def _analyses(run):
    d = _jload(run / "diagnostics.json") or {}
    return d.get("analyses") or []


def _metric(an, test, key):
    for a in an:
        if a.get("test_id") == test and a.get("status") == "measured":
            v = (a.get("measures") or {}).get(key)
            if isinstance(v, (int, float)):
                return v
    return None


def run_rows(run, rel):
    """-> list of row dicts (without case_id / n_runs) of one run folder; [] when the run is foreign or clean."""
    card, ctx, job = _jload(run / "card.json") or {}, _jload(run / "context.json") or {}, _jload(run / "job.json") or {}
    if _is_foreign(rel, ctx, job):
        return []
    an = _analyses(run)
    diag = (_jload(run / "diagnosis.json") or {}).get("diagnoses") or []
    rd = _jload(run / "report_data.json") or {}
    import d4tables as T
    tech = (ctx.get("technology") or {}).get("id")
    base = {"run": rel, "topology": norm_topo(card.get("topology")), "pdk": tech, "circuit_id": circuit_id(ctx), "subckt": (ctx.get("circuit") or {}).get("subckt") or card.get("subckt"),
            "netlist_sha": _sha(run / "circuit.sp"), "date": str(ctx.get("created") or "")[:10] or _mdate(run / "diagnostics.json")}
    moves = [f"{m.get('pin')} x{m.get('factor'):.2g} by {m.get('moved_by')}" for m in card.get("bias_moves") or [] if isinstance(m.get("factor"), (int, float))]
    failed = {a["test_id"] for a in an if a.get("status") != "measured"}
    stopped = rd.get("stopped") or None
    rows = []
    for g in diag:
        tests = g.get("tests") or ["run"]
        top = g.get("script_top1") or g.get("chosen")
        msg = (g.get("trigger") or [""])[0]
        outcome = "stopped" if stopped else ("measured_with_failed_test" if set(tests) & failed else "measured")
        ch = [f"chosen {g.get('chosen')}"] + ([f"bias moves {'; '.join(moves)}"] if moves else [])
        rows.append(dict(base, test=tests[0], check=g.get("group"), kind=g.get("kind"), message=msg[:160], top_cause=top, cause_class=T.CAUSE_CLASS.get(top), changed="; ".join(ch), outcome=outcome))
    seen = {r["test"] for r in rows}
    for a in an:
        if a.get("status") != "measured" and a["test_id"] not in seen:
            rows.append(dict(base, test=a["test_id"], check="test", kind="fail", message=str((a.get("errors") or [""])[0])[:160], top_cause=None, cause_class=None,
                             changed=(f"bias moves {'; '.join(moves)}" if moves else ""), outcome="stopped" if stopped else "failed"))
    if stopped and not rows:
        rows.append(dict(base, test="run", check="precheck", kind="stop", message=str(stopped.get("text") or "")[:160], top_cause=None, cause_class=None, changed="", outcome="stopped"))
    for r in rows:
        r["_gain"] = _metric(an, "ac_loop", "gain")
    return rows


def build(runs_dir=None, out=None):
    runs_dir, out = Path(runs_dir or DEFAULT_RUNS), Path(out or CASES)
    merged, stats = {}, {"runs": 0, "foreign_or_clean": 0}
    for run in find_runs(runs_dir):
        rel = str(run.relative_to(runs_dir))
        rows = run_rows(run, rel)
        stats["runs"] += 1
        if not rows:
            stats["foreign_or_clean"] += 1
        for r in rows:
            key = json.dumps({k: v for k, v in r.items() if k not in ("run", "date", "_gain")}, sort_keys=True)
            m = merged.get(key)
            if m is None:
                merged[key] = dict(r, n_runs=1, _dates=[r["date"]])
            else:
                m["n_runs"] += 1
                m["_dates"].append(r["date"])
                if (r["date"], r["run"]) < (m["date"], m["run"]):
                    m.update(run=r["run"], date=r["date"], _gain=r["_gain"])
    rows = sorted(merged.values(), key=lambda r: (r["date"], r["run"], r["test"]))
    sf = [re.sub(r"\s+", " ", m)[:60] for m in _sfail_messages()]
    eval_ids = {r["circuit_id"] for r in rows if EVAL_RUN_RX.search(r["run"])}
    for r in rows:
        r["case_id"] = "K" + hashlib.sha1(json.dumps({k: v for k, v in r.items() if k not in ("run", "date", "_dates", "_gain", "n_runs")}, sort_keys=True).encode()).hexdigest()[:6]
        r["holdout"] = bool(r["circuit_id"] in eval_ids or EVAL_RUN_RX.search(r["run"]) or any(s and s[:40] in re.sub(r"\s+", " ", r["message"]) for s in sf))
    ids = set()
    for r in rows:   # a 6-hex collision is vanishingly rare; make it deterministic anyway
        while r["case_id"] in ids:
            r["case_id"] = "K" + hashlib.sha1(r["case_id"].encode()).hexdigest()[:6]
        ids.add(r["case_id"])
    groups = {}
    for r in rows:
        groups.setdefault((r["circuit_id"], r["pdk"], r["test"]), []).append(r)
    for g in groups.values():   # outcome of a later run of the same circuit / test (docs/68): which row follows and what the gain did
        g.sort(key=lambda r: (r["date"], r["run"]))
        for a, b in zip(g, g[1:]):
            a["later"] = {"case_id": b["case_id"], "outcome": b["outcome"]}
            if a.get("_gain") is not None and b.get("_gain") is not None:
                a["later"]["gain_db_delta"] = round(b["_gain"] - a["_gain"], 2)
    for r in rows:
        r.pop("_gain", None)
        r.pop("_dates", None)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows))
    stats.update(rows=len(rows), holdout=sum(r["holdout"] for r in rows))
    return stats


# ================================================================== query
_CACHE = {}


def load(path=None):
    p = Path(path or os.environ.get("TMAGE_CASES") or CASES)
    try:
        st = p.stat()
    except OSError:
        return []
    k = (str(p), st.st_mtime_ns)
    if k not in _CACHE:
        _CACHE.clear()
        _CACHE[k] = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    return _CACHE[k]


def identity(run, subckt_file=None):
    """(circuit id or None, netlist hash or None) of the current run folder, read the same way build() reads it."""
    if not run:
        return None, None
    ctx = _jload(Path(run) / "context.json")
    return (circuit_id(ctx) if ctx else None), _sha(Path(run) / "circuit.sp")


def query(topology, pdk, check, cause=None, cur_id=None, cur_sha=None, holdout=None, n=3, cases=None):
    """Top n rows by the structured match score. The check (test id or group) must match. Never the current circuit; never holdout rows when holdout is on. -> [(score, row)]"""
    holdout = os.environ.get("TMAGE_HOLDOUT") == "1" if holdout is None else holdout
    topo = norm_topo(topology)
    chk = str(check or "").lower()
    out = []
    for r in cases if cases is not None else load():
        if cur_id and r.get("circuit_id") == cur_id or cur_sha and r.get("netlist_sha") == cur_sha or holdout and r.get("holdout"):
            continue
        s = 0
        if chk and chk == str(r.get("test", "")).lower():
            s += SCORE["check_test"]
        elif chk and chk == str(r.get("check", "")).lower():
            s += SCORE["check_group"]
        else:
            continue
        s += SCORE["topology"] * (topo == r.get("topology")) + SCORE["pdk"] * (bool(pdk) and str(pdk).lower() == str(r.get("pdk") or "").lower())
        s += SCORE["cause"] * (bool(cause) and cause == r.get("top_cause"))
        out.append((s, r))
    out.sort(key=lambda x: (-x[0], -x[1].get("n_runs", 1), [-ord(c) for c in x[1].get("date", "")], x[1]["case_id"]))
    res, seen = [], set()
    for sc, r in out:   # rows that read the same (different circuit, same story) fill one slot only
        k = (r.get("topology"), r.get("pdk"), r.get("test"), r.get("check"), r.get("kind"), r.get("top_cause"), r.get("changed"), r.get("outcome"))
        if k not in seen:
            seen.add(k)
            res.append((sc, r))
    return res[:n]


def line(score, r):
    later = r.get("later")
    tail = f"; later run {later['case_id']}: {later['outcome']}" + (f", gain {later['gain_db_delta']:+g} dB" if "gain_db_delta" in later else "") if later else ""
    cause = f"cause {r['top_cause']}" + (f" ({r['cause_class']})" if r.get("cause_class") else "") if r.get("top_cause") else "no ranked cause"
    return (f"{r['case_id']} [{r['topology']} {r['pdk']} {r['test']} {r['check']}/{r['kind']}] {cause}; {r['changed'] or 'no change'}; outcome {r['outcome']}{tail}; "
            f"match {s_fmt(score)}, seen in {r.get('n_runs', 1)} run(s)")[:330]


def s_fmt(s):
    return f"{s}/{sum(SCORE[k] for k in ('topology', 'pdk', 'check_test', 'cause'))}"


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "build":
        sys.path.insert(0, str(ROOT / "engine"))
        print(json.dumps(build(*sys.argv[2:4])))
    else:
        print(__doc__)
