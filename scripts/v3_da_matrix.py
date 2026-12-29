#!/usr/bin/env python3
"""V3 DA matrix: 9 DA circuits x models x repeats, agent mode (default config), one candidate, serial.

Circuits
  sizing  DA90 golden / half / small   DA-lab card (same path as v3_live_check.py); reference = DA-lab golden-method TB
  variant DAX90 / DAP90 / DAI90        user path: autocard + the user's pin map (as entered in the UI pin panel)
  da5     3 new 5-pin DAs              user path: autocard, no pin map (circuits/da5/)
The card of a user-path circuit is generated in its first run and reused (same as a cached UI card) by the later ones.

Usage: source config/env.sh; python3 scripts/v3_da_matrix.py --url URL --models a,b --repeats 4 [--only name,...] [--execute]
Results: runs/v3_matrix_<ts>/matrix.jsonl (one line per run) and the run folders under runs/.
"""
import argparse
import os
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "app"), str(ROOT / "scripts")]
import da_lab  # noqa: E402
import da_lab_llm  # noqa: E402
import handoff  # noqa: E402
import pipeline  # noqa: E402
import server  # noqa: E402

SIZINGS = {"DA90_golden": {},
           "DA90_half": {"w_in": 2, "l_in": 0.6, "nf_in": 1, "w_mir": 4, "l_mir": 0.6, "nf_mir": 1, "w_tail": 4, "l_tail": 0.6, "nf_tail": 1},
           "DA90_small": {"w_in": 1.6, "w_mir": 3.5, "w_tail": 8}}
VARIANTS = {"DAX90": "knowledge/da_variants/DAX90.json", "DAP90": "knowledge/da_variants/DAP90.json", "DAI90": "knowledge/da_variants/DAI90.json"}
# TSO/FCO (2026-12-14): golden Golden90 cards and 130 nm -> SAED90 ports (circuits/tso, circuits/fco), all through the UI pin map path
VARIANTS.update({"TSO90": "knowledge/golden90/circuits/TSO90.json", "FCO90": "knowledge/golden90/circuits/FCO90.json",
                 "tso1_90": "circuits/tso/tso1_90.card.json", "tso2_90": "circuits/tso/tso2_90.card.json",
                 "fcpm_90": "circuits/fco/fcpm_90.card.json", "fcpml_90": "circuits/fco/fcpml_90.card.json"})
DA5 = {"da5_nmos_ref": "circuits/da5/da5_nmos_ref.inc", "da5_pmos_ref": "circuits/da5/da5_pmos_ref.inc", "da5_nmos_res": "circuits/da5/da5_nmos_res.inc"}
ROLE_TO_UI = {v: k for k, v in {"vinp": "input_pos", "vinn": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg",
                                 "vbias": "bias_voltage", "ibias": "bias_current"}.items()}
ANALYSES = ["ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area"]
CARDS = {}
USER_BIAS = {}   # circuit -> {"ibias_ua": x} / {"vbias_v": y}, as typed next to the UI pin map (--bias)


def lab_job(name, run, model, url):
    p = da_lab.clean_params(SIZINGS[name])
    dut = run / "circuit.sp"
    dut.write_text(da_lab.dut_text(p))
    bias = dict(vdd=p["vdd"], vbias=p["vbias"], vcm=p["vcm"], cl=p["cl_pf"] * 1e-12)
    card = da_lab_llm.build_card(None, bias, dut)
    catalog = server.load_catalog()
    job = da_lab_llm.make_job(card, run.name, dict(config="v4_cards_books", rag="cards_books", n=1, model=model, url=url),
                              lambda _: catalog, lambda _, body: {"parsed": server.parse_netlist(body["text"])})
    job["rag"]["detdecks"] = "agent"   # default config = agent mode (make_job's v4_cards_books alone means the old raw path)
    return job, catalog


def user_job(name, run, model, url):
    if name in VARIANTS:
        vc = json.loads((ROOT / VARIANTS[name]).read_text())
        text = (ROOT / vc["dut_file"]).read_text()
        pin_map = {"subckt": vc["subckt"], "pins": {}}
        nbias = 0   # 1st/2nd/3rd bias_voltage pin (port order) -> vbias / vbias2 / vbias3
        for p in (vc.get("pins") or list(vc["roles"])):
            if p not in vc["roles"]:
                continue
            ui = ROLE_TO_UI[vc["roles"][p]]
            if ui == "vbias":
                nbias += 1
                ui = ("vbias", "vbias2", "vbias3")[nbias - 1]
            pin_map["pins"][ui] = p
        if name in USER_BIAS:
            pin_map["bias"] = dict(USER_BIAS[name])
        # v5.8: the VCM is a required user input. Golden90 circuits get the designer VCM of the golden card (bias.vcm) as user_given ("VCM given", the headline):
        # the documented user answer to the v5.7 one-time VCM question. TMAGE_GOLDEN_VCM=0 runs "VCM not given (fallback)" (the script picks the VCM).
        if VARIANTS[name].startswith("knowledge/golden90/") and os.environ.get("TMAGE_GOLDEN_VCM", "1") != "0" and (vc.get("bias") or {}).get("vcm") is not None:
            pin_map["vcm_v"] = vc["bias"]["vcm"]
        ibias = (vc.get("bias") or {}).get("ibias")
    else:
        text, pin_map, ibias = (ROOT / DA5[name]).read_text(), None, None
    (run / "circuit.sp").write_text(text)
    parsed = server.parse_netlist(text)
    sub = (parsed.get("subckts") or [{}])[0]
    catalog = server.load_catalog()
    an = []
    for x in catalog["analyses"]:
        if x["id"] in ANALYSES:
            params = {q["k"]: str(q["d"]) for q in x["params"]}
            if "cl" in params:
                params["cl"] = "1"
            if ibias and "ibias" in params:
                params["ibias"] = "%g" % (ibias * 1e6)
            an.append({"id": x["id"], "label": x["label"], "spice": x["spice"], "metrics": da_lab_llm.GOLDEN_ANALYSES[x["id"]], "params": params})
    job = {"name": run.name, "topology": "DA",
           "technology": {"id": "saed90", "simulator": "hspice", "vdd": "1.2", "pdk": da_lab_llm.PDK, "temps": "25", "corners": ["TT"]},
           "circuit": {"path": str(run / "circuit.sp"), "name": Path(name).name + ".inc", "parsed": parsed, "subckt": sub.get("name")},
           "netlist_text": text, "netlist_original": text, "analyses": an,
           "rag": {"prompt": "v4", "rag": "cards_books", "loo": True, "drafts": False, "num_ctx": 8192, "detdecks": "agent"},
           "verification": {"method": "voting", "n": 1, "tolerance_pct": 5},
           "llm": {"backend": "ollama", "url": url, "voters": [model],
                   "agents": {k: model for k in ("spec", "scenario", "stimulus", "measure", "judge")}}}
    if pin_map:
        job["pin_map"] = pin_map
    if name in CARDS:  # cached card from this circuit's first run
        job["golden_card"] = CARDS[name]
    return job, catalog


def summarize(run, name, model, rep, ok, secs):
    rd = lambda f: json.loads((run / f).read_text()) if (run / f).exists() else None
    out = {"circuit": name, "model": model, "repeat": rep, "run": run.name, "ok": bool(ok), "seconds": round(secs, 1)}
    v = rd("stages/05_verify.json") or {}
    diag = rd("diagnostics.json") or {}
    out["verify"] = {k: v.get(k) for k in ("winner", "flags") if k in v}
    out["diagnostics"] = diag if len(json.dumps(diag)) < 20000 else {"note": "large, see run folder"}
    log = (run / "logs" / "run.log").read_text(errors="replace") if (run / "logs" / "run.log").exists() else ""
    out["log_flags"] = {k: log.count(k) for k in ("E_VALIDATION", "E_CONTEXT_LENGTH", "E_OUTPUT_TRUNCATED", "not valid JSON",
                                                    "repaired by script", "agent_default", "missing from your plans", "refused", "ERROR")}
    out["agent_rounds_ok"] = [l.split("agent ", 1)[1][:60] for l in log.splitlines() if "] agent " in l and (": ok" in l)]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--models", default="qwen3:4b-instruct,qwen3:8b")
    ap.add_argument("--repeats", type=int, default=4)
    ap.add_argument("--only", default="")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--bias", default="", help="user bias values, e.g. DAI90:ibias_ua=80,DAP90:vbias_v=0.7 (vbias2_v / vbias3_v for 2nd/3rd bias-voltage pin)")
    ap.add_argument("--tag", default="", help="suffix for run folder names")
    a = ap.parse_args()
    for item in filter(None, a.bias.split(",")):
        c, kv = item.split(":"); k, v = kv.split("=")
        USER_BIAS.setdefault(c, {})[k] = float(v)
    names = list(SIZINGS) + list(VARIANTS) + list(DA5)
    if a.only:
        names = [n for n in names if n in a.only.split(",")]
    models = a.models.split(",")
    plan = [(r, m, n) for r in range(1, a.repeats + 1) for m in models for n in names]  # interleaved: partial results stay balanced
    print(json.dumps({"runs": len(plan), "circuits": names, "models": models, "repeats": a.repeats}, indent=1), flush=True)
    if not a.execute:
        return 0
    if not pipeline.license_reachable():
        print("BLOCKED: HSPICE license unreachable", file=sys.stderr)
        return 2
    mdir = ROOT / "runs" / ("v3_matrix_" + time.strftime("%Y%m%d_%H%M%S") + a.tag + "_" + models[0].replace(":", "-"))
    mdir.mkdir()
    refs = {}
    for n in SIZINGS:  # golden-method reference on the same schematic (developer reference only)
        if n in names:
            try:
                refs[n] = da_lab.simulate_p(da_lab.clean_params(SIZINGS[n]))
            except Exception as e:
                refs[n] = {"error": str(e)}
    (mdir / "references.json").write_text(json.dumps(refs, indent=1, default=str))
    for i, (rep, model, name) in enumerate(plan, 1):
        run = ROOT / "runs" / f"v3m_{time.strftime('%Y%m%d_%H%M%S')}_{name}{a.tag}_{model.replace(':', '-')}_r{rep}"
        run.mkdir()
        t0 = time.time()
        try:
            job, catalog = (lab_job if name in SIZINGS else user_job)(name, run, model, a.url)
            job["analyses"] = [x for x in job["analyses"] if x["id"] in ANALYSES]
            assert job["rag"]["detdecks"] == "agent", "matrix must run agent mode"
            (run / "job.json").write_text(json.dumps(job, indent=1))
            handoff.init_run(run, job, catalog)
            ok = pipeline.Pipeline(run).go()
        except Exception as e:
            ok = False
            (run / "matrix_error.txt").write_text(repr(e))
        if name not in SIZINGS and name not in CARDS and (run / "card.json").exists():
            CARDS[name] = json.loads((run / "card.json").read_text())
        s = summarize(run, name, model, rep, ok, time.time() - t0)
        with open(mdir / "matrix.jsonl", "a") as f:
            f.write(json.dumps(s, default=str) + "\n")
        print(f"[{i}/{len(plan)}] {name} {model} r{rep}: {'OK' if ok else 'FAIL'} {s['seconds']} s", flush=True)
    print("matrix:", mdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
