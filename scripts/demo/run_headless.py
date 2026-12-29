#!/usr/bin/env python3
"""tMAGE demo: run one circuit headless through the SAME HTTP path the UI uses.
  /api/parse -> pin map -> /api/jobs (card is built by the run) -> /api/run/start -> poll /api/run/log -> results.
usage: run_headless.py CIRCUIT [--url http://127.0.0.1:8865] [--llm-url URL] [--model qwen3:8b]
CIRCUIT = DA90_golden | name of scripts/demo/foreign/<name>.json | path to a spec json.
Exit codes: 0 ok, 2 failed (one line 'FAIL [stage] message' on stderr)."""
import argparse, json, re, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = {"ac_loop": ["gain", "bw", "ugf", "phase_margin"], "cmrr": ["cmrr"], "psrr": ["psrr"],
         "tran_slew": ["slewrate"], "offset": ["vos"], "power_area": ["power"]}
UI_ROLE = {"vinp": "vinp", "vinn": "vinn", "vout": "vout", "vdd": "vdd", "vss": "vss", "bias_voltage": "vbias", "bias_current": "ibias",
           "input_pos": "vinp", "input_neg": "vinn", "output": "vout", "supply_pos": "vdd", "supply_neg": "vss", "vout_n": "vout_n", "output_neg": "vout_n"}
T0 = time.time()


def say(msg):
    print("[%6.1fs] %s" % (time.time() - T0, msg), flush=True)


class Fail(Exception):
    def __init__(self, stage, msg):
        super().__init__(msg); self.stage = stage


def api(base, path, body=None, timeout=60):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def load_spec(name):
    if name == "DA90_golden":
        vc = json.loads((ROOT / "knowledge/golden90/circuits/DA90.json").read_text())
        pins, nb = {}, 0
        for p in vc["pins"]:
            ui = UI_ROLE[vc["roles"][p]]
            if ui == "vbias":
                nb += 1; ui = ("vbias", "vbias2", "vbias3")[nb - 1]
            pins[ui] = p
        return dict(name=name, text=(ROOT / vc["dut_file"]).read_text(), tech="saed90", vdd="1.2", cl_pf=vc["bias"]["cl"] * 1e12,
                    topo="DA90", pins=pins, bias={"vbias_v": vc["bias"]["vbias"]}, pdk="", subckt=vc["subckt"])
    f = Path(name) if name.endswith(".json") else ROOT / "scripts/demo/foreign" / (name + ".json")
    if not f.exists():
        raise Fail("spec", "no circuit spec %s (use DA90_golden or scripts/demo/foreign/<name>.json)" % f)
    s = json.loads(f.read_text())
    if s.get("PLACEHOLDER"):
        raise Fail("spec", "%s is a placeholder: the planner has not chosen the foreign circuit yet" % f.name)
    nl = Path(s["netlist_file"]); nl = nl if nl.is_absolute() else f.parent / nl
    return dict(name=s["name"], text=nl.read_text(), tech=s["tech"], vdd=str(s["vdd"]), cl_pf=s["cl_pf"], topo=s["topo"],
                pins=s["pins"], bias=s.get("bias", {}), pdk=s.get("pdk", ""), subckt=s.get("subckt"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("circuit"); ap.add_argument("--url", default="http://127.0.0.1:8865")
    ap.add_argument("--llm-url", default="http://127.0.0.1:11434"); ap.add_argument("--model", default="qwen3:8b")
    ap.add_argument("--timeout", type=int, default=1500)
    a = ap.parse_args()
    stage = "spec"
    try:
        s = load_spec(a.circuit)
        say("CIRCUIT %s  tech=%s  topology=%s  Vdd=%s V  CL=%g pF" % (s["name"], s["tech"], s["topo"], s["vdd"], s["cl_pf"]))
        stage = "parse"
        p = api(a.url, "/api/parse", {"text": s["text"], "name": s["name"]})
        subs = p["parsed"].get("subckts") or []
        if not subs:
            raise Fail("parse", "no .subckt found in the netlist")
        sub = next((x for x in subs if x["name"] == s["subckt"]), subs[0])
        say("PARSE ok: subckt %s, %d ports (%s), detected tech %s" % (sub["name"], len(sub["ports"]), " ".join(sub["ports"]), p.get("tech")))
        stage = "pin map"
        bad = [v for v in s["pins"].values() if v not in sub["ports"]]
        if bad:
            raise Fail("pin map", "pins not in the subckt ports: %s" % bad)
        say("PIN MAP (given by the user, never guessed): " + ", ".join("%s=%s" % kv for kv in s["pins"].items()) + (" | bias " + json.dumps(s["bias"]) if s["bias"] else ""))
        stage = "job"
        analyses = []
        catalog = json.loads((ROOT / "config/catalog.json").read_text())
        for x in catalog["analyses"]:
            if x["id"] in TESTS:
                params = {q["k"]: str(q["d"]) for q in x["params"]}
                if "cl" in params:
                    params["cl"] = "%g" % s["cl_pf"]
                analyses.append({"id": x["id"], "label": x["label"], "spice": x["spice"], "metrics": TESTS[x["id"]], "params": params})
        job = {"name": "demo_" + re.sub(r"\W+", "_", s["name"]), "topology": s["topo"],
               "technology": {"id": s["tech"], "simulator": "hspice", "vdd": s["vdd"], "pdk": s["pdk"], "temps": "25", "corners": ["TT"]},
               "circuit": {"path": "", "name": s["name"] + ".inc", "parsed": p["parsed"], "subckt": sub["name"]},
               "netlist_text": s["text"], "netlist_original": s["text"], "analyses": analyses,
               "rag": {"prompt": "v4", "rag": "cards", "loo": True, "drafts": False, "num_ctx": 8192, "detdecks": "agent"},
               "verification": {"method": "voting", "n": 1, "tolerance_pct": 5},
               "llm": {"backend": "ollama", "url": a.llm_url, "voters": [],
                       "agents": {k: a.model for k in ("spec", "scenario", "stimulus", "measure", "judge")}},
               "pin_map": {"topology": s["topo"], "subckt": sub["name"], "pins": s["pins"], "bias": s["bias"]}}
        d = api(a.url, "/api/jobs", job)
        if not d.get("ok"):
            raise Fail("job", str(d.get("error")))
        run = Path(d["dir"]).name
        say("JOB saved, run folder: %s" % d["dir"])
        stage = "start"
        r = api(a.url, "/api/run/start", {"dir": run})
        if not r.get("ok"):
            raise Fail("start", str(r.get("error")))
        stage = "run"
        seen, last_t, t_run = 0, time.time(), time.time()
        KEY = re.compile(r"spec \(card\)|scenario|Candidate|LLM call|LLM reply|agent \w+ round|verify:|report written|Run finished|\[ERROR\]|\[WARN\]")
        while True:
            time.sleep(2)
            L = api(a.url, "/api/run/log?dir=%s&since=%d" % (run, seen))
            for ln in L["lines"]:
                if KEY.search(ln):
                    now = time.time()
                    print("[%6.1fs] (+%5.1fs) %s" % (now - T0, now - last_t, re.sub(r"^\S+ \S+ ", "", ln)[:170]), flush=True)
                    last_t = now
            seen = L["total"]
            st = (L.get("status") or {}).get("state")
            if st in ("done", "error", "failed", "cancelled", "stopped"):
                break
            if time.time() - t_run > a.timeout:
                raise Fail("run", "timeout after %d s" % a.timeout)
        if st != "done":
            errs = [x for x in L["lines"] if "[ERROR]" in x] or [json.dumps(L.get("status"))]
            raise Fail((L.get("status") or {}).get("stage") or "run", re.sub(r"^\S+ \S+ ", "", errs[-1])[:300])
        say("RUN finished in %s s (state %s)" % ((L["status"] or {}).get("seconds"), st))
        results(a, run, L.get("diagnostics") or {})
        return 0
    except Fail as e:
        print("FAIL [%s] %s" % (e.stage, e), file=sys.stderr); return 2
    except Exception as e:
        print("FAIL [%s] %r" % (stage, e), file=sys.stderr); return 2


def results(a, run, diag):
    m = {}
    prov = {}
    for x in diag.get("analyses", []):
        m[x["test_id"]] = x.get("measures") or {}
        prov[x["test_id"]] = (x.get("provenance"), x.get("status"))
    g = lambda t, k: m.get(t, {}).get(k)
    f = lambda v, sc=1.0, fmt="%.4g": "n/a" if v is None else fmt % (v * sc)
    ts = m.get("tran_slew", {})
    lim = ts.get("sr_limit")
    ratio = lambda v: "n/a" if v is None or not lim else "%.3f" % (abs(v) / lim)
    print("\n================ RESULTS (%s) ================" % run)
    rows = [("Gain (dB)", f(g("ac_loop", "gain"))), ("UGF (MHz)", f(g("ac_loop", "ugf"), 1e-6)), ("Phase margin (deg)", f(g("ac_loop", "phase_margin"))),
            ("CMRR (dB)", f(g("cmrr", "cmrr"))), ("PSRR (dB)", f(g("psrr", "psrr"))),
            ("SR rise (V/us)", f(ts.get("sr_rise"), 1e-6) + "   ratio to limit " + ratio(ts.get("sr_rise"))),
            ("SR fall (V/us)", f(ts.get("sr_fall"), 1e-6) + "   ratio to limit " + ratio(ts.get("sr_fall"))),
            ("SR limit I/Ctot (V/us)", f(lim, 1e-6)), ("Vos (mV)", f(g("offset", "vos"), 1e3)), ("Power (uW)", f(g("power_area", "power"), 1e6))]
    if g("power_area", "power_bias_ext"):
        rows[-1] = ("Power circuit (uW)", rows[-1][1])
        rows += [("Power ext. bias (uW)", f(g("power_area", "power_bias_ext"), 1e6)), ("Power total (uW)", f(g("power_area", "power_total"), 1e6))]
    for k, v in rows:
        print("  %-24s %s" % (k, v))
    print("\nLLM provenance per test (who decided the parameters):")
    for t, (pv, stt) in prov.items():
        print("  %-12s %-20s %s" % (t, pv, stt))
    n = sum(1 for pv, _ in prov.values() if pv == "copied_suggestion")
    print("  -> %d of %d plans copied the script suggestion" % (n, len(prov)))
    print("\nRun folder: %s/runs/%s   (report.md, diagnostics.json, work/ = testbenches)" % (ROOT, run))
    print("UI view  : %s  (select the run under 'Recent runs' / Run)" % a.url)


if __name__ == "__main__":
    sys.exit(main())
