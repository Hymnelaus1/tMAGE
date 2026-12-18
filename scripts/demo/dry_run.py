#!/usr/bin/env python3
"""Dry run of one demo scenario through the HTTP path the demo page uses (/api/demo/job -> /api/jobs -> /api/run/start -> /api/run/log).
Records status, time and key numbers into the scenario JSON ('expected') and keeps the finished run under runs/demo_saved/<id>/ (fallback).
usage: dry_run.py ID [--url http://127.0.0.1:8866] [--no-save]"""
import argparse, json, re, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))
import demo_support  # noqa: E402


def api(base, path, body=None, timeout=120):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("id"); ap.add_argument("--url", default="http://127.0.0.1:8866"); ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--timeout", type=int, default=1500); a = ap.parse_args()
    t0 = time.time(); rec = {"id": a.id}
    try:
        job = api(a.url, "/api/demo/job?id=" + a.id)["job"]
        d = api(a.url, "/api/jobs", job)
        if not d.get("ok"): raise RuntimeError("job: %s" % d.get("error"))
        run = Path(d["dir"]).name; rec["run"] = run
        r = api(a.url, "/api/run/start", {"dir": run})
        if not r.get("ok"): raise RuntimeError("start: %s" % r.get("error"))
        seen = 0; st = None; L = {}
        while time.time() - t0 < a.timeout:
            time.sleep(3)
            L = api(a.url, "/api/run/log?dir=%s&since=%d" % (run, seen)); seen = L["total"]
            for ln in L["lines"]:
                if re.search(r"\[ERROR\]|agent \w+ round|Run finished|autocard:", ln): print("[%5.0fs] %s" % (time.time() - t0, ln[20:190]), flush=True)
            st = (L.get("status") or {}).get("state")
            if st in ("done", "error", "failed", "cancelled", "stopped"): break
        rec["state"] = st; rec["seconds"] = round(time.time() - t0, 1)
        log = api(a.url, "/api/run/log?dir=%s&since=0" % run)
        errs = [re.sub(r"^\S+ \S+ ", "", x)[:400] for x in log["lines"] if "[ERROR]" in x]
        rec["errors"] = errs[-3:]
        if st == "done":
            rec["summary"] = demo_support.summarize(log.get("diagnostics") or {})
            rec["finished"] = (L.get("status") or {}).get("seconds")
            if not a.no_save: demo_support.copy_saved(ROOT / "runs" / run, a.id)
    except Exception as e:
        rec["exception"] = repr(e); rec["seconds"] = round(time.time() - t0, 1)
    out = ROOT / "runs/demo_dry" ; out.mkdir(exist_ok=True)
    (out / (a.id + ".json")).write_text(json.dumps(rec, indent=1, ensure_ascii=False)); print(json.dumps(rec, indent=1, ensure_ascii=False)[:3000])


main()
