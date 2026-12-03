"""LLM testbench check for the DA lab (helper of app/da_lab.py).

Runs the tMAGE pipeline (LLM agents write testbenches and .meas) on the lab's modified DA netlist, through the UI
server API on 127.0.0.1:8765 exactly like engine/batch.py does for golden topologies, and compares the measured
metrics with (a) the golden-method decks of the lab on the same schematic, (b) the textbook formulas on the same
op point, (c) golden.json of the original sizes (reference only).

Engine modules are imported read-only (engine/cardgen.py for the ICMR). Nothing here writes into engine/, config/,
knowledge/ or app/server.py. Standard library only.
"""
import copy
import json
import math
import os
import re
import signal
import shutil
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_golden as sg  # noqa: E402  (read-only: TEST_OF, source_of, to_golden_unit)
import da_lab_wave as wave  # noqa: E402  (helper module in app/: .meas lines of a deck)

API = os.environ.get("TMAGE_API", "http://127.0.0.1:8865")
TMAGE_RUNS = ROOT / "runs"
CARD_PATH = ROOT / "knowledge" / "golden90" / "circuits" / "DA90.json"
PDK = "/opt/synopsys/edk/SAED90nm_PDK_10222017"

HOSTS = {"4060": "http://100.105.14.59:11434", "jetson": "http://100.113.87.120:11434"}
MODELS = ["qwen3:4b-instruct", "qwen3:8b", "command-r7b:latest"]
CONFIGS = {"v4": "off", "v4_cards": "cards", "v4_cards_books": "cards_books", "v5_mirror": "cards_books",
           "v4_det_defaults": "cards_books", "v4_det_slots": "cards_books", "v6_recipes": "cards_books", "v7_agent": "cards_books", "v8_sessions": "cards_books"}
# engine/detdecks.py: cmrr/psrr/tran_slew decks written by the script (slots = the model only fills VCM/VBIAS/CL/pulse levels)
DETDECKS = {"v4_det_defaults": "defaults", "v4_det_slots": "slots", "v6_recipes": "recipes", "v7_agent": "agent", "v8_sessions": "sessions"}
GOLDEN_ANALYSES = {"ac_loop": ["gain", "bw", "ugf", "phase_margin"], "cmrr": ["cmrr"], "psrr": ["psrr"],
                   "tran_slew": ["slewrate"], "offset": ["vos"], "power_area": ["power"]}
METRICS = ["gain", "bw", "ugf", "phase_margin", "cmrr", "psrr", "slewrate", "vos", "power"]
# card metric -> key of the lab result (metrics / textbook dicts of da_lab.simulate_p)
LAB_KEY = {"gain": "ad_db", "bw": "bw3db_hz", "ugf": "ugf_hz", "phase_margin": "pm_deg", "cmrr": "cmrr_db",
           "psrr": "psrr_db", "slewrate": "sr_pos", "vos": "vos_v", "power": "p_w"}
SOURCE_LABEL = {"model": "model", "agent_accepted": "model accepted the script suggestion (method and params unchanged)",
                "agent_changed": "model changed {X} from the script suggestion",
                "agent_changed_verified": "model changed {X}; the measured check found it not worse than the suggestion",
                "script_shared": "script: shared operating point (vcm, servo) of the ac session; vos and power are defined there, no model parameters",
                "agent_reverted": "model changed {X}, the measured check rejected it; suggestion used", "agent_plan": "model decided method and parameters, script built and validated the deck",
                "agent_default": "script defaults (the model's plan did not pass the checks)", "agent_default_rail": "script rail-step fallback for slew rate (no valid value inside the input range)", "skeleton_slots": "script skeleton (model supplied the slots)",
                "skeleton_default": "script skeleton (card defaults, no model contribution)", "draft_filled": "draft (model gaps filled from script draft)",
                "draft_stimulus": "draft (stimulus from script draft)", "draft_measure": "draft (.meas from script draft)",
                "draft_fallback": "draft (whole test fell back to the script draft)"}
RUN_TIMEOUT = 45 * 60

JOBS = {}                       # check id -> state dict
JOBS_LOCK = threading.Lock()
CARDGEN_LOCK = threading.Lock()  # cardgen.search_bias is swapped temporarily (not thread-safe)


class OptionError(ValueError):
    pass


# ---------------------------------------------------------------- options / hosts
def validate_options(raw):
    raw = raw if isinstance(raw, dict) else {}
    model = raw.get("model", MODELS[0])
    host = raw.get("host", "jetson")
    cfg = raw.get("config", "v4_cards")
    n = raw.get("candidates", 1)
    if model not in MODELS:
        raise OptionError("model must be one of: " + ", ".join(MODELS))
    if host not in HOSTS:
        raise OptionError("host must be one of: " + ", ".join(HOSTS))
    if cfg not in CONFIGS:
        raise OptionError("config must be one of: " + ", ".join(CONFIGS))
    if isinstance(n, bool) or n not in (1, 3, "1", "3"):
        raise OptionError("candidates must be 1 or 3")
    return {"model": model, "host": host, "url": HOSTS[host], "config": cfg, "rag": CONFIGS[cfg], "n": int(n)}


def host_status():
    """Reachability + installed models of both Ollama hosts (short timeout)."""
    out = {}
    for k, url in HOSTS.items():
        t0 = time.time()
        try:
            d = json.load(urllib.request.urlopen(url + "/api/tags", timeout=3))
            out[k] = {"url": url, "ok": True, "ms": int((time.time() - t0) * 1000),
                      "models": sorted(m["name"] for m in d.get("models", []))}
        except Exception as e:  # noqa: BLE001
            out[k] = {"url": url, "ok": False, "error": str(e)[:80], "models": []}
    try:
        urllib.request.urlopen(API + "/api/config", timeout=3).read(1)
        srv = True
    except Exception:  # noqa: BLE001
        srv = False
    return {"active_id": active_id(), "hosts": out, "tmage_server": srv, "models": MODELS, "configs": list(CONFIGS)}


# ---------------------------------------------------------------- circuit card for the modified DUT
def lab_icmr(dut_path, bias, work, log):
    """ICMR of the modified circuit with engine/cardgen.py (read-only use): the bias search is replaced by the lab's fixed
    VBIAS, then cardgen runs its normal VCM sweep (0.01 V steps, output held at the balanced point). Returns [lo, hi] or None."""
    import cardgen
    with CARDGEN_LOCK:
        orig = cardgen.search_bias

        def fixed(S, A, devs, mos_by_name, lg):
            for p in S.pins:
                if A.roles.get(p) == "bias_voltage":
                    S.vbias[p] = bias["vbias"]
            lg.append("bias fixed to the lab value %.3f V (search skipped)" % bias["vbias"])
            return dict(S.vbias)

        cardgen.search_bias = fixed
        try:
            c = cardgen.generate_card(str(dut_path), subckt="diffamp_basic", vdd=bias["vdd"], vss=0.0, cl=bias["cl"],
                                      card_id="da_lab_icmr", work=str(work / "cardgen"), out_dir=str(work / "cardgen"),
                                      simulate=True)
        finally:
            cardgen.search_bias = orig
    log.extend((c.get("auto") or {}).get("log", [])[:6])
    ic = c.get("icmr")
    ok = bool(ic) and ic[1] > ic[0]
    return [float(ic[0]), float(ic[1])] if ok else None


def fmt_si(v, unit):
    for s, f in (("G", 1e9), ("M", 1e6), ("k", 1e3), ("", 1.0), ("m", 1e-3), ("u", 1e-6), ("n", 1e-9), ("p", 1e-12)):
        if abs(v) >= f:
            return "%g%s%s" % (float("%.4g" % (v / f)), s, unit)
    return "%g%s" % (v, unit)


def slew_pulse(vcm, vdd):
    """DA Lab reference pulse arguments, in HSPICE order."""
    low = max(vcm - 0.2, 0.2)
    high = max(low + 0.05, min(vcm + 0.1, vdd - 0.1))
    return "%.6g %.6g 20n 100p 100p 150n 400n" % (low, high)


def build_card(icmr, bias, dut_file):
    """DA90 card with the lab's bias and the modified circuit's ICMR (icmr may be None only for tests)."""
    card = json.loads(CARD_PATH.read_text())
    card["dut_file"] = str(dut_file)
    card["bias"] = dict(card["bias"], vdd=bias["vdd"], vcm=bias["vcm"], vbias=bias["vbias"], cl=bias["cl"])
    card["icmr"] = [round(icmr[0], 2), round(icmr[1], 2)] if icmr else card["icmr"]
    card["slew_pulse"] = slew_pulse(bias["vcm"], bias["vdd"])
    card["bias_how"] = (
        "Ideal DC source on the bias pin: 'vbias vbias 0 %g'. Inputs share one common-mode source: 'vcm cm 0 %g' with "
        "'vinp vinp cm dc 0 ac 0.5' and 'vinn vinn cm dc 0 ac -0.5' (1 V differential AC); 'vdd vdd 0 %g', 'vss vss 0 0', "
        "'cl vout 0 %s'. Instance: 'xi0 vbias vdd vinn vinp vout vss diffamp_basic'."
        % (bias["vbias"], bias["vcm"], bias["vdd"], "%gp" % (bias["cl"] * 1e12)))
    card["notes"] = [n for n in card["notes"] if "0.9 V" not in n and "VCM 0.6" not in n]
    card["notes"].append("Use the input common mode %g V (inside the ICMR %s)." % (bias["vcm"], card["icmr"]))
    if "iref_ua" in bias:
        card["pins"].remove("vbias")
        del card["roles"]["vbias"]
        card["bias"]["vbias"] = None
        card["bias_how"] = ("Internal Iref = %g uA biases Mref and the tail mirror. Drive the five "
                            "external pins in order: vdd vinn vinp vout vss. Do not add an external "
                            "VBIAS pin or Iref source." % bias["iref_ua"])
        card["tail_mirror_ua"] = bias["iref_ua"]
        card["notes"].append("For tran_slew only, connect X0 vdd vout vin vout vss diffamp_basic, "
                             "Cder vout dsn 1f and Vder dsn 0 0.")
    return card


def make_job(card, name, opts, api_get, api_post):
    cat = api_get("/api/config")
    text = Path(card["dut_file"]).read_text()
    parsed = api_post("/api/parse", {"text": text, "name": "dut.inc"})
    sub = (parsed["parsed"].get("subckts") or [{}])[0]
    if sub.get("name") != card["subckt"] or list(sub.get("ports", [])) != list(card["pins"]):
        raise RuntimeError("parsed subckt %s %s differs from the card" % (sub.get("name"), sub.get("ports")))
    b = card["bias"]
    an = []
    for x in cat["analyses"]:
        if x["id"] not in GOLDEN_ANALYSES:
            continue
        params = {p["k"]: str(p["d"]) for p in x["params"]}
        if "cl" in params:
            params["cl"] = "%g" % (b["cl"] * 1e12)
        if "vcm" in params:
            params["vcm"] = "%g" % b["vcm"]
        an.append({"id": x["id"], "label": x["label"], "spice": x["spice"], "metrics": GOLDEN_ANALYSES[x["id"]], "params": params})
    return {"name": name, "topology": "DA90",
            "technology": {"id": "saed90", "simulator": "hspice", "vdd": "%g" % b["vdd"], "pdk": PDK, "temps": "27", "corners": ["TT"]},
            "circuit": {"path": card["dut_file"], "name": "dut.inc", "parsed": parsed["parsed"]},
            "netlist_text": text, "netlist_original": text,
            "analyses": an, "golden_card": card,
            "rag": {"prompt": "v5" if opts["config"] == "v5_mirror" else "v4", "rag": opts["rag"], "loo": True, "drafts": False, "num_ctx": 8192,
                    "detdecks": DETDECKS.get(opts["config"], "off")},
            "verification": {"method": "voting", "n": opts["n"], "tolerance_pct": 5},
            "llm": {"backend": "ollama", "url": opts["url"], "voters": [opts["model"]] * opts["n"],
                    "agents": {k: opts["model"] for k in ("spec", "scenario", "stimulus", "measure", "judge")}}}


def _api_get(path):
    return json.load(urllib.request.urlopen(API + path, timeout=60))


def _api_post(path, data):
    req = urllib.request.Request(API + path, json.dumps(data).encode())
    return json.load(urllib.request.urlopen(req, timeout=120))


# ---------------------------------------------------------------- reading a finished run
def read_run(run_dir):
    """Candidates, winner, run status from a tMAGE run folder. Pure file reading (testable with a fake folder)."""
    run_dir = Path(run_dir)
    out = {"status": None, "seconds": None, "winner": None, "flags": [], "candidates": []}
    sf = run_dir / "logs" / "status.json"
    if sf.exists():
        st = json.loads(sf.read_text())
        out["status"], out["seconds"] = st.get("state"), st.get("seconds")
        if st.get("error"):
            out["error"] = str(st["error"])[:300]
    vf = run_dir / "stages" / "05_verify.json"
    if vf.exists():
        v = json.loads(vf.read_text()).get("data", {})
        out["winner"], out["flags"] = v.get("winner"), v.get("flags", [])
    for rf in sorted((run_dir / "work").glob("cand*/result.json")) if (run_dir / "work").exists() else []:
        c = json.loads(rf.read_text())
        wd = rf.parent
        decks, meas = {}, {}
        for tid in sg.TEST_OF.values():
            for suffix in ("", "_taslak", "_agent", "_probe", "_rail", "_rail_swing"):
                f = wd / (tid + suffix + ".sp")
                if f.exists():
                    text = f.read_text(errors="replace")
                    decks[tid + suffix + ".sp"] = text[:20000]
                    meas[tid + suffix + ".sp"] = wave.meas_lines(text)
        errors = {t: x.get("errors") for t, x in (c.get("tests") or {}).items() if x.get("errors")}
        out["candidates"].append({
            "candidate": c.get("candidate"), "model": c.get("model"), "rules_passed": c.get("rules_passed"),
            "attempts": c.get("attempts"), "issues": c.get("issues", []), "test_errors": errors,
            "filled": c.get("filled", {}), "tests": c.get("tests", {}), "decks": decks, "meas_lines": meas, "dir": str(wd)})
    return out


def compare(card, cand, lab_metrics, lab_book):
    """Rows (one per metric) for one candidate. Units: gain/cmrr/psrr dB, bw/ugf Hz, PM deg, slewrate V/us, vos V, power W.
    tol and golden.json values come from the card (original sizes); the reference for pass/fail is the golden TB of the
    modified schematic (lab_metrics), with the tolerance rule of the card."""
    rows = []
    for metric in METRICS:
        if metric not in card["metrics"]:
            continue
        tid = sg.TEST_OF[metric]
        t = (cand.get("tests") or {}).get(tid)
        val = ((t or {}).get("measures") or {}).get(metric)
        if val is None and metric == "power" and t:
            val = (t.get("measures") or {}).get("zpower")
        src_raw = (t or {}).get("source")
        changed = []
        if t is None:
            src, src_label = "none", "no test"
        elif t.get("fallback"):
            src_raw = "draft_fallback"
        if t is not None:
            if src_raw is None:
                src_raw = "model" if sg.source_of(cand, tid) == "model" else "draft_filled"
            src = "model" if src_raw in ("model", "agent_plan", "agent_changed", "agent_changed_verified") else ("accepted" if src_raw == "agent_accepted" else ("reverted" if src_raw == "agent_reverted" else ("script" if src_raw == "script_shared" else "draft")))
            src_label = SOURCE_LABEL.get(src_raw, src_raw).replace("{X}", ", ".join(t.get("changed") or []) or "-")
            changed = [] if src_raw == "agent_reverted" else list(t.get("changed") or [])
        llm = sg.to_golden_unit(metric, val) if isinstance(val, (int, float)) else None
        cm = card["metrics"][metric]
        tol = cm["tol"]
        g_tb = (lab_metrics or {}).get(LAB_KEY[metric])
        tb = (lab_book or {}).get(LAB_KEY[metric])
        dev = dev_pct = ok = None
        if llm is not None and g_tb is not None:
            dev = llm - g_tb
            dev_pct = dev / abs(g_tb) * 100.0 if g_tb else None
            ok = abs(dev) <= tol["abs"] if "abs" in tol else abs(dev) <= tol["rel"] * abs(g_tb)
        rows.append({"metric": metric, "unit": cm["unit"], "llm": llm, "source": src, "source_label": src_label, "changed": changed,
                     "golden_tb": g_tb, "textbook": tb, "dev": dev, "dev_pct": dev_pct, "ok": ok, "tol": tol,
                     "golden_json": cm["golden"]})
    return rows


def deck_used(tid, test):
    """Name of the deck whose .meas values a test result carries (see engine/pipeline.py and engine/agent.py)."""
    src = (test or {}).get("source")
    if (test or {}).get("fallback") or src == "draft_fallback":
        return tid + "_taslak.sp"
    if src == "agent_default_rail":
        return tid + "_rail.sp"
    if src in ("agent_plan", "agent_default", "agent_accepted", "agent_changed", "agent_changed_verified", "agent_reverted", "script_shared"):
        return tid + "_agent.sp"
    return tid + ".sp"


def how_rows(card, cand, lab_metrics):
    """One row per metric: how the candidate's value was obtained. Pure; the comparison columns are copied from compare()."""
    out = []
    for row in compare(card, cand, lab_metrics, {}):
        metric = row["metric"]
        tid = sg.TEST_OF[metric]
        t = (cand.get("tests") or {}).get(tid) or {}
        plan = t.get("plan") or {}
        deck = deck_used(tid, t) if t else None
        book = t.get("textbook")
        if isinstance(book, list):
            book = next((x for x in book if x.get("metric") == metric), None)
        lines = (cand.get("meas_lines") or {}).get(deck)
        if lines is None:
            lines = wave.meas_lines((cand.get("decks") or {}).get(deck) or "")
        extra = [n for n in ("tran_slew_rail_swing.sp",) if deck == "tran_slew_rail.sp" and n in (cand.get("decks") or {})]
        out.append({"metric": metric, "unit": row["unit"], "test": tid, "deck": deck,
                    "deck_found": deck in (cand.get("decks") or {}), "extra_decks": extra,
                    "source": t.get("source"), "decided_by": row["source_label"], "method": plan.get("method"),
                    "params": plan.get("params", t.get("slots")), "why": plan.get("why"), "rounds": t.get("rounds"),
                    "deviation": t.get("deviation"), "checks": t.get("checks"), "session": t.get("session"), "changed": row.get("changed"), "parse_errors": t.get("parse_errors"),
                    "history": [{"round": h.get("round"), "params": h.get("params"), "problems": h.get("problems")}
                                for h in t.get("history") or []],
                    "errors": t.get("errors") or [], "textbook": book, "meas_lines": lines, "test_measures": t.get("measures"),
                    "measured": row["llm"], "golden_tb": row["golden_tb"], "dev": row["dev"], "dev_pct": row["dev_pct"],
                    "ok": row["ok"]})
    return out


def summarize(card, run, lab_metrics, lab_book):
    """Everything the page needs once the run has finished."""
    cands = []
    for c in run["candidates"]:
        rows = compare(card, c, lab_metrics, lab_book)
        c2 = {k: c[k] for k in ("candidate", "model", "rules_passed", "attempts", "issues", "test_errors", "decks", "dir")}
        c2["rows"] = rows
        c2["tests"] = c.get("tests") or {}
        c2["meas_lines"] = c.get("meas_lines") or {}
        c2["how"] = how_rows(card, c, lab_metrics)
        c2["draft_tests"] = sorted({r["metric"] for r in rows if r["source"] == "draft"})
        cands.append(c2)
    shown = next((c["candidate"] for c in cands if c["candidate"] == run["winner"]), None)
    note = ""
    if shown is None and cands:
        shown = cands[0]["candidate"]
        note = "no candidate won (%s); candidate %s is shown for diagnosis only" % ("; ".join(run["flags"]) or "no valid candidate", shown)
    return {"status": run["status"], "seconds": run["seconds"], "winner": run["winner"], "shown": shown, "note": note,
            "flags": run["flags"], "error": run.get("error"), "candidates": cands}


# ---------------------------------------------------------------- the check itself
def say(job, msg):
    with JOBS_LOCK:
        job["log"].append("%s %s" % (time.strftime("%H:%M:%S"), msg))


TERMINAL = ("done", "error", "cancelled")


def active_id():
    with JOBS_LOCK:
        return next((j["id"] for j in JOBS.values() if j["phase"] not in TERMINAL), None)


def cancel(cid):
    with JOBS_LOCK:
        job = JOBS.get(cid)
        if job and job["phase"] not in TERMINAL:
            job["cancel"].set()
        return job is not None


def stop_pipeline(run_dir):
    """Stop only the session leader launched for this exact pipeline directory."""
    sf = Path(run_dir) / "logs" / "status.json"
    st = json.loads(sf.read_text())
    if st.get("state") in ("done", "failed"):
        return
    pid = int(st["pid"])
    cmd = (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")
    expected = [os.fsencode(ROOT / "engine" / "pipeline.py"), os.fsencode(Path(run_dir).resolve())]
    if cmd[1:3] != expected or os.getpgid(pid) != pid:
        raise RuntimeError("pipeline process identity could not be verified")
    os.killpg(pid, signal.SIGTERM)
    for _ in range(50):
        if not Path("/proc/%d" % pid).exists():
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("pipeline termination not confirmed")
    st.update(state="failed", stage="cancelled", error="Cancelled by user", finished=time.strftime("%Y-%m-%d %H:%M:%S"))
    tmp = sf.with_suffix(".cancel.tmp")
    tmp.write_text(json.dumps(st))
    tmp.replace(sf)


class Cancelled(Exception):
    pass


def checkpoint(job):
    if job["cancel"].is_set():
        raise Cancelled()


def start(p_bias, dut_text, opts, workdir, lab_fn):
    """Starts a check in a background thread and returns its id. lab_fn() -> (golden-TB metrics dict, textbook dict),
    called inside the thread (it runs the lab decks on the same schematic). Only one check runs at a time."""
    with JOBS_LOCK:
        for j in JOBS.values():
            if j["phase"] not in TERMINAL:
                raise OptionError("another LLM check is still running (%s)" % j["id"])
        cid = "chk_" + time.strftime("%H%M%S")
        while cid in JOBS:
            cid += "x"
        job = {"id": cid, "phase": "icmr", "log": [], "opts": opts, "workdir": str(workdir), "run_id": None, "run_dir": None,
               "cancel": threading.Event(), "t0": time.time(), "bias": p_bias, "result": None, "error": None}
        JOBS[cid] = job
    (Path(workdir) / "dut.inc").write_text(dut_text)
    threading.Thread(target=_worker, args=(job, Path(workdir), lab_fn), daemon=True).start()
    return cid


def _worker(job, wd, lab_fn):
    try:
        opts, bias = job["opts"], job["bias"]
        say(job, "golden-method decks on this schematic ...")
        job["lab"] = lab_fn()
        checkpoint(job)
        bias_label = ("mirror IREF=%g uA" % bias["iref_ua"] if "iref_ua" in bias else "VBIAS=%g V" % bias["vbias"])
        say(job, "ICMR of the modified circuit (%s) ..." % bias_label)
        log = []
        icmr = lab_icmr(wd / "dut.inc", bias, wd, log)
        checkpoint(job)
        for l in log:
            say(job, "  cardgen: " + l)
        job["icmr"] = icmr
        if icmr is None:
            raise RuntimeError("ICMR sweep found no usable interval at " + bias_label)
        say(job, "ICMR = %.2f .. %.2f V" % tuple(icmr))
        if not (icmr[0] <= bias["vcm"] <= icmr[1]):
            say(job, "warning: lab VCM %g V is outside the ICMR" % bias["vcm"])
        card = build_card(icmr, bias, wd / "dut.inc")
        (wd / "card.json").write_text(json.dumps(card, indent=1))
        job["card"] = card
        name = "da_lab_%s" % job["id"]
        jb = make_job(card, name, opts, _api_get, _api_post)
        (wd / "job_options.json").write_text(json.dumps(opts, indent=1))
        r = _api_post("/api/jobs", jb)
        rid = Path(r["dir"]).name
        run_dir = TMAGE_RUNS / rid
        job["run_id"], job["run_dir"] = rid, str(run_dir)
        checkpoint(job)
        if not _api_post("/api/run/start", {"dir": rid}).get("ok"):
            raise RuntimeError("tMAGE server refused to start the run")
        job["phase"] = "running"
        say(job, "tMAGE run %s started (%s, %s, %s, N=%d)" % (rid, opts["model"], opts["host"], opts["config"], opts["n"]))
        sf = run_dir / "logs" / "status.json"
        t0 = time.time()
        st = {}
        while time.time() - t0 < RUN_TIMEOUT:
            time.sleep(1)
            if sf.exists():
                try:
                    st = json.loads(sf.read_text())
                except ValueError:
                    continue
                if job["cancel"].is_set() and (st.get("pid") or st.get("state") in ("done", "failed")):
                    stop_pipeline(run_dir)
                    raise Cancelled()
                if st.get("state") in ("done", "failed"):
                    break
        else:
            stop_pipeline(run_dir)
            raise RuntimeError("timeout after %d min; run stopped" % (RUN_TIMEOUT // 60))
        run = read_run(run_dir)
        res = summarize(card, run, job["lab"][0], job["lab"][1])
        res["run_dir"], res["run_id"] = str(run_dir), rid
        if "iref_ua" in bias:
            res["mirror"] = {"iref_ua": bias["iref_ua"], "vbias": bias["vbias"],
                             "baseline_sr": job["lab"][0]["voltage_sr"], "mirror_sr": job["lab"][0]["sr_pos"]}
        res["icmr"] = icmr
        res["lab_dir"] = str(wd)
        res["minutes"] = round((time.time() - job["t0"]) / 60.0, 1)
        shutil.copytree(str(run_dir), str(wd / "tmage_run"), dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.ic0", "*.st0"))
        (wd / "result.json").write_text(json.dumps(res, indent=1, default=str))
        job["result"] = res
        job["phase"] = "done"
        say(job, "finished: %s, winner=%s" % (run["status"], run["winner"]))
    except Cancelled:
        say(job, "Cancelled by user")
        job["phase"] = "cancelled"
    except Exception as e:  # noqa: BLE001
        job["error"] = "%s: %s" % (type(e).__name__, e)
        job["phase"] = "error"
        say(job, "ERROR " + job["error"])


def status(cid, since=0):
    with JOBS_LOCK:
        job = JOBS.get(cid)
        if job is None:
            return None
        own = list(job["log"])
    lines = own
    rlog = []
    if job.get("run_dir"):
        f = Path(job["run_dir"]) / "logs" / "run.log"
        if f.exists():
            rlog = ["  | " + l[11:] if len(l) > 11 else l for l in f.read_text(errors="replace").splitlines()]
    lines = own + rlog
    st = None
    if job.get("run_dir"):
        sf = Path(job["run_dir"]) / "logs" / "status.json"
        if sf.exists():
            try:
                st = json.loads(sf.read_text())
            except ValueError:
                pass
    return {"id": cid, "phase": "cancelling" if job["cancel"].is_set() and job["phase"] not in TERMINAL else job["phase"], "lines": lines[since:], "total": len(lines), "stage": (st or {}).get("stage"),
            "elapsed_s": int(time.time() - job["t0"]), "error": job["error"], "result": job["result"],
            "run_dir": job.get("run_dir"), "lab_dir": job["workdir"], "icmr": job.get("icmr")}
