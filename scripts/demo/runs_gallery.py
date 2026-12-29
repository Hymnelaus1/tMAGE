"""Collect finished non-SAED90 runs into one page (no new runs).
Sources: validation/system_1218/partB/* (system test) and runs/*_demo_* (demo page runs).
Output: runs/gallery/index.html (gitignored: it embeds third-party schematics).
Run: /usr/bin/python3 -I scripts/demo/runs_gallery.py"""
import json, re, html, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/gallery"; OUT.mkdir(parents=True, exist_ok=True)
ASSETS = ROOT / "runs/demo_assets"
TESTS = ["ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area"]
TNAME = {"ac_loop": "AC loop", "cmrr": "CMRR", "psrr": "PSRR", "tran_slew": "Slew", "offset": "Offset", "power_area": "Power"}
PDK = {"sky130": ("SKY130", "#7b3fa0"), "gf180": ("GF180", "#b8621b"), "ihp": ("IHP SG13G2", "#1f6fb8"), "ptm130": ("PTM130", "#2f7d4f")}
CIRC = {"kburp": ("kburp folded cascode", "sky130", "kburp_sky130"), "lpcas": ("LPCAS folded cascode", "gf180", "lpcas_gf180"),
        "jku5t": ("JKU 5T DA", "ihp", "jku5t_ihp"), "baico": ("BAIcO folded cascode", "ptm130", "baico_fc_ptm130")}
PUB = {"lpcas": {"gain": 79.8, "ugf": 381e3, "phase_margin": 89.3, "psrr": 78.1, "power": 61.9e-6}, "kburp": {"gain": 60.2}}
KEY = {"ac_loop": [("gain", "gain", "dB", 1), ("ugf", "UGF", "Hz", 1), ("phase_margin", "PM", "°", 1)], "cmrr": [("cmrr", "CMRR", "dB", 1)],
       "psrr": [("psrr", "PSRR", "dB", 1)], "tran_slew": [("sr_rise", "SR↑", "V/µs", 1e-6), ("sr_fall", "SR↓", "V/µs", 1e-6), ("sr_ratio_rise", "ratio↑", "", 1), ("sr_ratio_fall", "ratio↓", "", 1)],
       "offset": [("vos", "V_os", "mV", 1e3)], "power_area": [("power", "power", "µW", 1e6), ("power_bias_ext", "external bias", "µW", 1e6), ("power_total", "total", "µW", 1e6)]}


def circuit_of(name):
    for k in CIRC:
        if k in name.lower(): return k
    return None


def eng(v):
    a = abs(v)
    for s, f in (("G", 1e9), ("M", 1e6), ("k", 1e3)):
        if a >= f: return f"{v/f:.3g} {s}"
    return f"{v:.4g} "


def read_run(folder, source, engine, when, llm, forced):
    d = {"folder": str(folder), "source": source, "engine": engine, "when": when, "llm": llm, "forced": forced, "tests": {}, "stop": None}
    rep = folder / "report.md"; diag = folder / "diagnostics.json"
    if diag.exists():
        dj = json.loads(diag.read_text())
        for a in dj.get("analyses", []):
            if a.get("candidate", 0) != 0: continue
            msgs = [str(x) for x in (a.get("errors") or []) + (a.get("warnings") or [])]
            d["tests"][a["test_id"]] = {"status": a.get("status"), "source": a.get("source"), "measures": a.get("measures") or {}, "msgs": msgs}
    if rep.exists():
        t = rep.read_text()
        m = re.search(r"## Run stopped[^\n]*\n+(.*?)(\n## |\Z)", t, re.S)
        if m: d["stop"] = m.group(0).strip()[:900]
        rows = re.findall(r"^\| (ac_loop|cmrr|psrr|tran_slew|offset|power_area) \|[^|]*\|[^|]*\|[^|]*\| (.*?) \|$", t, re.M)
        for tid, find in rows:
            if tid in d["tests"] and find.strip() not in ("-", ""):
                d["tests"][tid]["msgs"].insert(0, find.strip())
    log = folder / "run.log"
    if not d["tests"] and not d["stop"] and log.exists():
        errs = [l for l in log.read_text(errors="replace").splitlines() if "ERROR" in l or "error" in l.lower()]
        d["stop"] = "\n".join(errs[-3:])[:900] or "rapor yok"
    if not d["tests"] and not d["stop"]:
        d["stop"] = "run not completed (no report)"
    return d


runs = []
pb = ROOT / "validation/system_1218/partB"
for f in sorted(pb.iterdir()) if pb.exists() else []:
    if not f.is_dir(): continue
    k = circuit_of(f.name)
    if not k: continue
    rec = json.loads((f / "partB_record.json").read_text()) if (f / "partB_record.json").exists() else {}
    r = read_run(f, "System test", "tech-S3c0 (before the fixes)", "18.12 morning", "nollm" not in f.name, "forced" in f.name)
    r["variant"] = f.name; r["circuit"] = k; r["seconds"] = rec.get("seconds")
    runs.append(r)
for f in sorted((ROOT / "runs").glob("*_demo_*")):
    k = circuit_of(f.name)
    if not k or not f.is_dir(): continue
    job = json.loads((f / "job.json").read_text()) if (f / "job.json").exists() else {}
    r = read_run(f, "Demo page", "tech-S3fix (after the fixes)", f"{f.name[6:8]}.{f.name[4:6]} {f.name[9:11]}:{f.name[11:13]}", True, bool(job.get("golden_card")))
    r["variant"] = f.name; r["circuit"] = k; r["seconds"] = None
    runs.append(r)


def cell(tid, t):
    if not t: return '<td class="nr">not run</td>'
    st, src = t["status"], t["source"]
    cls = "ok" if st == "measured" and src != "agent_default" else ("warn" if st == "measured" else "bad")
    lab = {"ok": "measured", "warn": "measured (fallback)", "bad": "FAIL"}[cls]
    vals = []
    for key, nm, unit, sc in KEY[tid]:
        v = t["measures"].get(key)
        if v is None: continue
        if key == "ugf": vals.append(f"{nm} {eng(v)}Hz")
        else: vals.append(f"{nm} {v*sc:.3g} {unit}".strip())
    return f'<td class="{cls}"><b>{lab}</b><br><span>{html.escape(" · ".join(vals))}</span></td>'


def pubrow(r):
    p = PUB.get(r["circuit"]);
    if not p: return ""
    m = {}
    for t in r["tests"].values(): m.update(t["measures"])
    out = []
    for k, v in p.items():
        if m.get(k) is not None:
            out.append(f"{k}: measured/published = {m[k]/v:.3f}")
    return ('<div class="pub">Against the published values: ' + " · ".join(out) + "</div>") if out else ""


parts = []
for k, (title, tech, aid) in CIRC.items():
    score = lambda r: (sum(1 for t in r["tests"].values() if t["status"] == "measured" and t["source"] != "agent_default"),
                       sum(1 for t in r["tests"].values() if t["status"] == "measured"), r["engine"].startswith("tech-S3fix"))
    rs = sorted([r for r in runs if r["circuit"] == k], key=score, reverse=True)
    if rs and rs[0]["tests"]: rs[0]["best"] = True
    if not rs: continue
    lab, col = PDK[tech]
    svg = ASSETS / aid / "circuit.svg"
    svgtxt = svg.read_text() if svg.exists() else "<p>no schematic</p>"
    rows = []
    for r in rs:
        flags = [r["source"], r["engine"], r["when"], "LLM" if r["llm"] else "no LLM", "card confirmed by hand" if r["forced"] else "automatic card"]
        if r["seconds"]: flags.append(f"{r['seconds']:.0f} s")
        if r["tests"]:
            cells = "".join(cell(t, r["tests"].get(t)) for t in TESTS)
            msgs = [f"<li><b>{TNAME[t]}:</b> {html.escape(m[:260])}</li>" for t in TESTS for m in (r["tests"].get(t) or {}).get("msgs", [])[:2]]
            body = f'<table><tr>{"".join(f"<th>{TNAME[t]}</th>" for t in TESTS)}</tr><tr>{cells}</tr></table>' + pubrow(r) + (f'<details><summary>Error / warning messages ({len(msgs)})</summary><ul>{"".join(msgs)}</ul></details>' if msgs else "")
        else:
            body = f'<div class="stop"><b>The run stopped, no test was measured.</b><pre>{html.escape(r["stop"] or "")}</pre></div>'
        rows.append(f'<div class="run{" best" if r.get("best") else ""}">{"<div class=bestlab>BEST RUN</div>" if r.get("best") else ""}<div class="flags">{" · ".join(html.escape(x) for x in flags)}</div><div class="var">{html.escape(r["variant"])}</div>{body}</div>')
    parts.append(f'''<section><h2><span class="pdk" style="background:{col}">{lab}</span> {html.escape(title)}</h2>
<div class="grid"><div class="svg">{svgtxt}</div><div>{"".join(rows)}</div></div></section>''')

n_meas = sum(1 for r in runs for t in r["tests"].values() if t["status"] == "measured")
n_all = sum(len(r["tests"]) for r in runs)
page = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>tMAGE: runs on different PDKs</title>
<style>
body{{font-family:Calibri,Arial,sans-serif;margin:24px auto;max-width:1400px;color:#12355b;padding:0 16px}}
h1{{margin-bottom:2px}} .sub{{color:#5b6475;margin-bottom:18px}}
section{{border:1px solid #e3e7ee;border-radius:10px;padding:14px 18px;margin:18px 0}}
.pdk{{color:#fff;border-radius:12px;padding:2px 10px;font-size:14px;vertical-align:3px}}
.grid{{display:grid;grid-template-columns:430px 1fr;gap:18px}} .svg svg{{width:100%;height:auto;border:1px solid #eee;border-radius:6px}}
.run{{border-top:1px solid #eef1f6;padding:10px 0}} .best{{background:#f3faf5;border:2px solid #1f8a4c;border-radius:8px;padding:10px}} .bestlab{{color:#1f8a4c;font-weight:bold;font-size:13px}} .flags{{font-size:13px;color:#5b6475}} .var{{font-size:11px;color:#9aa3b2}}
table{{border-collapse:collapse;width:100%;margin:6px 0;font-size:13px}} th{{background:#eef2f8;padding:4px}} td{{border:1px solid #e3e7ee;padding:5px;vertical-align:top}}
td span{{color:#44506a;font-size:12px}} td.ok{{background:#e6f5ea}} td.warn{{background:#fff3d6}} td.bad{{background:#f9dede}} td.nr{{color:#9aa3b2}}
.stop{{background:#f9dede;border-radius:6px;padding:8px 10px}} pre{{white-space:pre-wrap;font-size:12px;margin:6px 0 0}}
.pub{{font-size:13px;background:#eef2f8;border-radius:6px;padding:5px 8px;margin:4px 0}} details{{font-size:12.5px;margin-top:4px}} li{{margin:3px 0}}
.legend span{{display:inline-block;padding:2px 8px;border-radius:6px;margin-right:6px;font-size:13px}}
</style></head><body>
<h1>Runs made on different PDKs</h1>
<div class="sub">No new run was made; the existing runs were collected. {len(runs)} runs, {n_meas}/{n_all} tests measured.
The system-test runs were made with the engine before the fixes, the demo-page runs with the engine after the fixes.</div>
<div class="legend"><span style="background:#e6f5ea">measured</span><span style="background:#fff3d6">measured (fallback: the LLM plan failed the check, script default)</span><span style="background:#f9dede">FAIL / stopped</span></div>
{"".join(parts)}
</body></html>'''
sys.path.insert(0, str(ROOT / "engine")); import report as _RP
(OUT / "index.html").write_text(_RP.user_labels(page))
print(OUT / "index.html", len(runs), "runs")
