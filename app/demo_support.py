"""tMAGE demo page support (additive; no existing UI behaviour changed).
Scenario files: scripts/demo/scenarios/*.json (SAED90, tracked) and runs/demo_scenarios/*.json (third-party, gitignored).
Saved results: runs/demo_saved/<id>/ ; schematics: runs/demo_assets/<id>/{circuit.svg,testbench_<test>.svg}."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIRS = [ROOT / "scripts/demo/scenarios", ROOT / "runs/demo_scenarios"]
ASSETS = ROOT / "runs/demo_assets"
SAVED = ROOT / "runs/demo_saved"
TESTS = {"ac_loop": ["gain", "bw", "ugf", "phase_margin"], "cmrr": ["cmrr"], "psrr": ["psrr"],
         "tran_slew": ["slewrate"], "offset": ["vos"], "power_area": ["power"]}
TEST_ORDER = ["ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area"]


def _safe(s):
    return re.sub(r"[^\w\-]", "", s or "")


def scenario_file(sid):
    for d in DIRS:
        f = d / (_safe(sid) + ".json")
        if f.exists():
            return f
    return None


def load(sid):
    f = scenario_file(sid)
    return json.loads(f.read_text()) if f else None


def _path(p):
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def listing():
    out = []
    for d in DIRS:
        for f in sorted(d.glob("*.json")):
            try:
                s = json.loads(f.read_text())
            except Exception:
                continue
            if "id" not in s:
                continue
            a = ASSETS / s["id"]
            _refresh_testbenches(s["id"], a)
            s["assets"] = {"circuit": (a / "circuit.svg").exists(),
                           "testbenches": sorted(p.name[len("testbench_"):-4] for p in a.glob("testbench_*.svg")) if a.exists() else []}
            sv = SAVED / s["id"]
            s["has_saved"] = (sv / "report.md").exists()
            s["forced"] = bool(s.get("force_card") and s.get("forced_card"))
            s.pop("netlist_file", None); s.pop("forced_card", None)
            out.append(s)
    return sorted(out, key=lambda x: x.get("order", 99))


def build_job(sid, llm_url, model, srv=None):
    """Job body identical to what the UI posts to /api/jobs (see scripts/demo/run_headless.py); the page posts it itself."""
    s = load(sid)
    if not s:
        raise KeyError(sid)
    text = _path(s["netlist_file"]).read_text()
    server = srv
    p = {"parsed": server.parse_netlist(text)}
    sub = next((x for x in p["parsed"]["subckts"] if x["name"] == s["subckt"]), None)
    if not sub:
        raise ValueError("subckt %s not found in the netlist" % s["subckt"])
    catalog = server.load_catalog()
    an = []
    for x in catalog["analyses"]:
        if x["id"] in TESTS:
            params = {q["k"]: str(q["d"]) for q in x["params"]}
            if "cl" in params:
                params["cl"] = "%g" % s["cl_pf"]
            an.append({"id": x["id"], "label": x["label"], "spice": x["spice"], "metrics": TESTS[x["id"]], "params": params})
    job = {"name": "demo_" + re.sub(r"\W+", "_", s["id"]), "topology": s["topo"],
           "technology": {"id": s["tech"], "simulator": "hspice", "vdd": str(s["vdd"]), "pdk": s.get("pdk", ""), "temps": "25", "corners": ["TT"]},
           "circuit": {"path": "", "name": s["id"] + ".inc", "parsed": p["parsed"], "subckt": sub["name"]},
           "netlist_text": text, "netlist_original": text, "analyses": an,
           "rag": {"prompt": "v4", "rag": "cards", "loo": True, "drafts": False, "num_ctx": 8192, "detdecks": "agent"},
           "verification": {"method": "voting", "n": 1, "tolerance_pct": 5},
           "llm": {"backend": "ollama", "url": llm_url, "voters": [],
                   "agents": {k: model for k in ("spec", "scenario", "stimulus", "measure", "judge")}},
           "pin_map": {"topology": s["topo"], "subckt": sub["name"], "pins": s["pins"], "bias": s.get("bias", {})}}
    if s.get("force_card") and s.get("forced_card"):   # system-test workaround: card approved by hand (see the scenario's forced_note)
        job["golden_card"] = json.loads(_path(s["forced_card"]).read_text())
    return job


_EXNAME = {"da90_golden": "DA90_golden", "tso90": "TSO90", "fco90": "FCO90", "jku5t_ihp": "JKU5T_IHP", "baico_fc_ptm130": "BAICO_FC_PTM130",
           "kburp_sky130": "KBURP_FC_SKY130", "lpcas_gf180": "LPCAS_FC_GF180"}


def _refresh_testbenches(sid, a):
    """Draw the testbench SVGs from the newest finished demo run when it is newer than the drawings (scripts/schematic, stdlib, ~1 s)."""
    import subprocess, sys as _sys
    runs = [r for r in sorted((ASSETS.parent).glob(f"*_demo_{sid}"), reverse=True) if list((r / "work/cand0").glob("*_agent.sp"))]
    if not runs or sid not in _EXNAME:
        return
    newest = max(f.stat().st_mtime for f in (runs[0] / "work/cand0").glob("*_agent.sp"))
    old = [f.stat().st_mtime for f in a.glob("testbench_*.svg")] if a.exists() else []
    if old and min(old) >= newest:
        return
    mk = ASSETS.parents[1] / "scripts/schematic/make_all.py"
    subprocess.run([_sys.executable, "-I", str(mk), _EXNAME[sid]], capture_output=True, timeout=60)



def asset(sid, name):
    n = _safe(name.replace(".svg", "")) + ".svg"
    f = ASSETS / _safe(sid) / n
    return f if f.exists() else None


SAVED_FILES = ("report.md", "diagnostics.json", "job.json", "pin_map.json", "logs/run.log", "logs/status.json")


def saved(sid):
    d = SAVED / _safe(sid)
    if not (d / "report.md").exists():
        return None
    rd = lambda r: (d / r).read_text(errors="replace") if (d / r).exists() else ""
    st = rd("logs/status.json")
    return {"report": rd("report.md"), "diagnostics": json.loads(rd("diagnostics.json") or "{}"), "log": rd("logs/run.log").splitlines(),
            "status": json.loads(st) if st else {}, "run": d.name}


def copy_saved(run_dir, sid):
    """Keep a finished run as the fallback result (used by the dry run)."""
    import shutil
    d = SAVED / _safe(sid)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for r in SAVED_FILES:
        s = Path(run_dir) / r
        if s.exists():
            (d / r).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(s, d / r)
    w = Path(run_dir) / "work"
    if w.exists():
        shutil.copytree(w, d / "work", ignore=shutil.ignore_patterns("*.tr0", "*.ac0", "*.sw0", "*.ms0", "*.mt0", "*.ma0", "*.st0", "*.pa0", "*.lis", "*.ic*"))
    (d / "source_run.txt").write_text(str(run_dir))
    return d


def summarize(diag):
    """Key numbers of a finished run (same fields the page shows)."""
    m, st = {}, {}
    for x in diag.get("analyses", []):
        m[x["test_id"]] = x.get("measures") or {}
        st[x["test_id"]] = {"status": x.get("status"), "provenance": x.get("provenance"), "warnings": len(x.get("warnings") or []),
                            "errors": [str(e)[:200] for e in (x.get("errors") or [])]}
    g = lambda t, k: (m.get(t) or {}).get(k)
    r = lambda v, n: None if v is None else round(v, n)
    ts = m.get("tran_slew") or {}
    return {"gain_db": r(g("ac_loop", "gain"), 2), "ugf_mhz": r((g("ac_loop", "ugf") or 0) / 1e6 if g("ac_loop", "ugf") is not None else None, 3),
            "pm_deg": r(g("ac_loop", "phase_margin"), 1), "cmrr_db": r(g("cmrr", "cmrr"), 1), "psrr_db": r(g("psrr", "psrr"), 1),
            "sr_rise_vus": r((ts.get("sr_rise") or 0) / 1e6 if ts.get("sr_rise") is not None else None, 3),
            "sr_fall_vus": r((ts.get("sr_fall") or 0) / 1e6 if ts.get("sr_fall") is not None else None, 3),
            "sr_ratio_rise": r(ts.get("sr_ratio_rise"), 3), "sr_ratio_fall": r(ts.get("sr_ratio_fall"), 3),
            "vos_mv": r((g("offset", "vos") or 0) * 1e3 if g("offset", "vos") is not None else None, 2),
            "power_uw": r((g("power_area", "power") or 0) * 1e6 if g("power_area", "power") is not None else None, 2),
            "power_bias_ext_uw": r(g("power_area", "power_bias_ext") * 1e6 if g("power_area", "power_bias_ext") is not None else None, 2),
            "power_total_uw": r(g("power_area", "power_total") * 1e6 if g("power_area", "power_total") is not None else None, 2),
            "tests": st, "measured": sum(1 for v in st.values() if v["status"] == "measured"), "n_tests": len(st)}
