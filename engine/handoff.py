"""Ajanlar arası veri aktarımı.

Her koşu (runs/<id>/) şu yapıyı taşır:
  job.json        kullanıcının seçimleri (değişmez)
  context.json    LLM'lere verilen standart özet (değişmez, job.json'dan üretilir)
  stages/NN_ad.json   her aşamanın çıktısı (sırayla yazılır)
  trace.jsonl     kim, ne zaman, hangi modelle yazdı
Bir ajan yalnızca context.json ile kendi "needs" listesindeki önceki aşamaların çıktısını görür.
"""
import json
import os
import re
import time
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config"
STAGES = json.loads((CONFIG / "stages.json").read_text())
ORDER = STAGES["order"]

PORT_HINTS = [(r"^(vinp|inp|ip|in\+|vin\+|in)$", "input_pos"), (r"^(vinn|inn|in_n|in-|vin-)$", "input_neg"),
              (r"^(vout|out|output|ou|vo)$", "output"), (r"^(vref)$", "reference"),
              (r"^(vdd|avdd|vcc|vd)$", "supply_pos"), (r"^(vss|gnd|avss|vs)$", "supply_neg")]


def port_hints(ports):
    out = {}
    for p in ports:
        for rx, role in PORT_HINTS:
            if re.match(rx, p, re.I):
                out[p] = role
                break
        else:
            out[p] = "unknown"
    return out


def lib_line(tech: dict, corner: str):
    if tech.get("id") == "saed90":
        return f"{tech['pdk'].rstrip('/')}/{tech['lib_file']} {tech['lib_section'].format(corner=corner.upper())}"
    if tech.get("inc"):
        return tech["inc"]
    return ""


def ground_referenced_sources(text, subckt):
    """Alt devre içinde toprağa (GND/0) bağlı gerilim kaynağı var mı? (iç bias toprağa göre ayarlıdır)"""
    found, inside = [], False
    for ln in (text or "").splitlines():
        low = ln.strip().lower()
        if low.startswith(".subckt"):
            inside = subckt is None or low.split()[1] == str(subckt).lower()
            continue
        if low.startswith(".ends"):
            inside = False
        if inside and re.match(r"v\w*\s+\S+\s+\S+", low):
            nodes = low.split()[1:3]
            if any(n in ("gnd", "0") for n in nodes):
                found.append(ln.strip()[:50])
    return found


def build_context(job: dict, catalog: dict) -> dict:
    tech = next((t for t in catalog["technologies"] if t["id"] == job["technology"]["id"]), {})
    topo = next((t for t in catalog["topologies"] if t["id"] == job.get("topology")), {})
    an_cat = {a["id"]: a for a in catalog.get("analyses", [])}
    tech_en = {"saed90": "SAED 90 nm", "sky130": "SKY130", "gtu130": "130 nm (reference kit)"}
    jt = job["technology"]
    corners = jt.get("corners") or ["TT"]
    circ = job.get("circuit") or {}
    parsed = circ.get("parsed") or {}
    sub = (parsed.get("subckts") or [{}])[0]
    ports = sub.get("ports", [])
    vdd_f = float(jt.get("vdd") or 1.2)
    gref = ground_referenced_sources(job.get("netlist_text", ""), sub.get("name"))
    supply_hint = ({"mode": "symmetric", "vpos": round(vdd_f / 2, 4), "vneg": -round(vdd_f / 2, 4), "vcm": 0.0,
                    "reason": "The subcircuit contains voltage sources referenced to ground (" + "; ".join(gref[:2]) + "): its internal bias is centred on ground, "
                              "so use symmetric supplies (positive supply = +vpos, negative supply = vneg) and an input common mode of vcm instead of VSS=0."}
                   if gref else None)
    ctx = {
        "job_id": job.get("name"), "created": job.get("created"),
        "technology": {"id": tech.get("id"), "label": tech_en.get(tech.get("id"), tech.get("label")), "simulator": jt.get("simulator"), "vdd": jt.get("vdd"),
                       "supply_mode": tech.get("supply", {}).get("mode"), "vss": tech.get("supply", {}).get("vss"),
                       "pdk": jt.get("pdk"), "corners": corners, "temps": jt.get("temps"),
                       "lib_lines": {c: lib_line({**tech, "pdk": jt.get("pdk") or tech.get("pdk", "")}, c) for c in corners},
                       "devices": tech.get("devices", {}), "notes": tech.get("notes_en") or tech.get("notes", [])},
        "circuit": {"file": circ.get("name"), "netlist_file": "circuit.sp", "subckt": sub.get("name"), "ports": ports,
                    "port_hints": port_hints(ports), "params": [p["name"] for p in parsed.get("params", [])],
                    "adapted": bool(job.get("adaptation")), "supply_hint": supply_hint},
        "topology": {"id": topo.get("id"), "label": topo.get("label_en") or topo.get("label"), "desc": topo.get("desc_en") or topo.get("desc")},
        "analyses": [{**a, "label": (an_cat.get(a["id"]) or {}).get("label_en", a.get("label")), "description": (an_cat.get(a["id"]) or {}).get("desc_en", "")}
                     for a in job.get("analyses", [])],
        "verification": job.get("verification", {"method": "voting", "n": 3, "tolerance_pct": 5}),
        "llm": job.get("llm", {}),
    }
    if job.get("golden_card"):
        ctx["circuit"]["card"] = job["golden_card"]
    if job.get("rag"):
        ctx["rag"] = job["rag"]
    return ctx


def init_run(run_dir: Path, job: dict, catalog: dict):
    (run_dir / "stages").mkdir(exist_ok=True)
    (run_dir / "context.json").write_text(json.dumps(build_context(job, catalog), ensure_ascii=False, indent=2))


def stage_file(run_dir: Path, stage: str) -> Path:
    return run_dir / "stages" / f"{ORDER.index(stage) + 1:02d}_{stage}.json"


def status(run_dir: Path):
    return [{"stage": s, "label": STAGES["stages"][s]["label"], "done": stage_file(run_dir, s).exists()} for s in ORDER]


def load_stage(run_dir: Path, stage: str):
    f = stage_file(run_dir, stage)
    return json.loads(f.read_text())["data"] if f.exists() else None


def validate(stage: str, data: dict):
    missing = [k for k in STAGES["stages"][stage]["output"] if k not in data]
    return ["missing field: " + k for k in missing]


def save_stage(run_dir: Path, stage: str, data: dict, model: str = ""):
    errs = validate(stage, data)
    if errs:
        raise ValueError(f"{stage}: " + ", ".join(errs))
    stage_file(run_dir, stage).write_text(json.dumps({"stage": stage, "model": model, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "data": data},
                                                     ensure_ascii=False, indent=2))
    with open(run_dir / "trace.jsonl", "a") as f:
        f.write(json.dumps({"stage": stage, "model": model, "at": time.strftime("%H:%M:%S")}, ensure_ascii=False) + "\n")


def build_messages(run_dir: Path, stage: str, overrides=None):
    """OpenAI uyumlu mesaj listesi: ajanın rolü + context + önceki aşamaların çıktıları + beklenen çıktı biçimi."""
    spec = STAGES["stages"][stage]
    ctx = json.loads((run_dir / "context.json").read_text())
    prev = {}
    for need in spec["needs"]:
        d = (overrides or {}).get(need) or load_stage(run_dir, need)
        if d is None:
            raise RuntimeError(f"Stage '{need}' must finish before '{stage}'.")
        prev[need] = d
    system = (f"You are the '{stage}' agent of tMAGE. You work in an analog-circuit testbench generation pipeline.\n"
              f"Task: {spec['goal']}\nRules: Use only the information in the given context, do not invent anything, "
              "and write uncertainties into the open_questions/assumptions fields. Your output must be a single JSON object, with no other text.\n"
              "Expected JSON fields:\n" + json.dumps(spec["output"], ensure_ascii=False, indent=1))
    if v4_active(ctx):
        return _build_messages_v4(run_dir, stage, ctx, prev)
    if (ctx.get("circuit") or {}).get("card"):   # v3 never sees the card (it holds the golden values)
        ctx = {**ctx, "circuit": {k: v for k, v in ctx["circuit"].items() if k != "card"}}
    user = {"context": ctx, "previous_stages": prev}
    if improved():
        sys_add, user_add = extras(stage, ctx, prev)
        system = (system_prompt(stage) or system) + sys_add
        user.update(user_add)
    if stage in ("stimulus", "spec"):
        user["circuit_netlist"] = (run_dir / "circuit.sp").read_text() if (run_dir / "circuit.sp").exists() else ""
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]


# ---------------- İyileştirilmiş mod (TMAGE_IMPROVED=1): şema + örnek + RAG + taslak ----------------
ROLES = ["input_pos", "input_neg", "output", "supply_pos", "supply_neg", "reference", "other", "unknown"]
MAX_TOKENS = {"spec": 500, "scenario": 800, "stimulus": 2000, "measure": 1500}


def system_prompt(stage):
    """İyileştirilmiş modda ajanın sistem istemi: ortak kurallar + rol + kurallar + bilinen hatalar ve çözümleri (İngilizce)."""
    f = Path(__file__).resolve().parent.parent / "config" / "agent_prompts.json"
    P = json.loads(f.read_text())
    st = P["stages"].get(stage)
    if not st:
        return None
    L = [P["common"], "", f"ROLE: {st['role']}", f"GOAL: {st['goal']}", "", "RULES:"] + [f"- {r}" for r in st["rules"]]
    L += ["", "KNOWN ERRORS AND FIXES (observed in earlier runs; do not repeat them):"] + [f"- ERROR: {x['error']} FIX: {x['fix']}" for x in st["pitfalls"]]
    L += ["", "OUTPUT: return exactly one JSON object with these fields (the descriptions are only hints about the value format):",
          json.dumps(STAGES["stages"][stage]["output"], ensure_ascii=False)]
    return "\n".join(L)


def improved():
    return os.environ.get("TMAGE_IMPROVED") == "1"


def schema_for(stage, ctx):
    """Ollama 'format' için JSON şeması (model bu şemaya uymak zorunda)."""
    S, A = {"type": "string"}, lambda i: {"type": "array", "items": i}
    if stage == "spec":
        return {"type": "object", "properties": {"port_roles": {"type": "object", "additionalProperties": {"type": "string", "enum": ROLES}},
                                                 "circuit_summary": S, "assumptions": A(S), "open_questions": A(S)},
                "required": ["port_roles", "circuit_summary", "assumptions", "open_questions"]}
    if stage == "scenario":
        ids = [a["id"] for a in ctx.get("analyses", [])]
        t = {"type": "object", "properties": {"id": S, "analysis_id": {"type": "string", "enum": ids}, "purpose": S,
                                              "connections": {"type": "object"}, "sweep": {"type": "object"}, "metrics": A(S)},
             "required": ["id", "analysis_id", "purpose", "metrics"]}
        return {"type": "object", "properties": {"tests": A(t), "order": A(S)}, "required": ["tests", "order"]}
    if stage == "stimulus":
        t = {"type": "object", "properties": {"test_id": S, "file": S, "netlist_text": S}, "required": ["test_id", "file", "netlist_text"]}
        return {"type": "object", "properties": {"testbenches": A(t)}, "required": ["testbenches"]}
    if stage == "measure":
        e = {"type": "object", "properties": {"min": {"type": "number"}, "max": {"type": "number"}, "unit": S}, "required": ["min", "max", "unit"]}
        m = {"type": "object", "properties": {"test_id": S, "name": S, "statement": S, "expect": e}, "required": ["test_id", "name", "statement", "expect"]}
        return {"type": "object", "properties": {"measurements": A(m)}, "required": ["measurements"]}
    return None


def _example(stage):
    f = Path(__file__).resolve().parent.parent / "knowledge" / "ref_da.json"
    return json.loads(f.read_text()).get(stage) if f.exists() else None


def extras(stage, ctx, prev):
    """build_messages'a eklenen iyileştirmeler: (sistem metni eki, kullanıcı alanları)."""
    sys_add, user_add = "", {}
    ex = _example(stage)
    if ex:
        sys_add += ("\n\nFORMAT EXAMPLE (a different diff-amp circuit; copy only the structure, never the values or names):\n" + json.dumps(ex, ensure_ascii=False))
    if stage in ("stimulus", "measure"):
        import rag
        metrics = sorted({m for a in ctx.get("analyses", []) for m in a.get("metrics", [])})
        user_add["reference_examples"] = rag.retrieve(ctx["topology"]["id"], metrics)
        d = rag.drafts(ctx, prev.get("spec"), prev.get("scenario"))
        key = "draft_testbenches" if stage == "stimulus" else "draft_measurements"
        if d[key]:
            user_add[key] = d[key]
            sys_add += (f"\n\n'{key}' contains drafts prepared by a script, with syntax verified in HSPICE. Use them as the basis and change them only "
                        "if they do not fit this circuit or analysis. Add missing tests yourself.")
    return sys_add, user_add


# ---------------- Modular RAG / prompt v4 (only when ctx["rag"]["prompt"] == "v4" and a golden card exists) ----------------
RAG_DEFAULTS = {"prompt": "v3", "rag": "off", "loo": True, "drafts": True, "num_ctx": 8192}


def rag_cfg(ctx):
    """Merged RAG switches: defaults overridden by ctx['rag'] (never read from the environment)."""
    cfg = dict(RAG_DEFAULTS)
    cfg.update({k: v for k, v in (ctx.get("rag") or {}).items() if v is not None})
    return cfg


def v4_active(ctx):
    return rag_cfg(ctx)["prompt"] in ("v4", "v5") and bool((ctx.get("circuit") or {}).get("card"))


def system_prompt_v4(stage, version="v4"):
    path = CONFIG / "agent_prompts_v4.json"
    if version == "v5":
        path = CONFIG / "prompt_versions" / "v5_mirror" / "agent_prompts.json"
    P = json.loads(path.read_text())
    st = P["stages"].get(stage)
    if not st:
        return None
    L = [P["common"], "", f"ROLE: {st['role']}", f"GOAL: {st['goal']}", "", "RULES:"] + [f"- {r}" for r in st["rules"]]
    L += ["", "KNOWN ERRORS:"] + [f"- {x['error']} FIX: {x['fix']}" for x in st["pitfalls"]]
    L += ["", "OUTPUT: one JSON object with these fields (descriptions are only format hints):",
          json.dumps(STAGES["stages"][stage]["output"], ensure_ascii=False)]
    if stage in FORMAT_EXAMPLE_V4:
        L += ["", "FORMAT EXAMPLE (an unrelated made-up circuit 'demo_amp' with pins inp inn out vdd vss; copy only the JSON shape and the "
                  "netlist line style - element lines start with the element letter, never with a dot):", FORMAT_EXAMPLE_V4[stage]]
    return "\n".join(L)


# Shape-only examples for prompt v4 (no golden circuit, no golden values). The earlier FORMAT EXAMPLE came from the retired 130 nm DA.
FORMAT_EXAMPLE_V4 = {
    "stimulus": json.dumps({"testbenches": [
        {"test_id": "ac_loop", "file": "ac_loop.sp", "netlist_text": "vdd vdd 0 1.2\nvss vss 0 0\nvcm cm 0 0.7\nvinp inp cm dc 0 ac 0.5\nvinn inn cm dc 0 ac -0.5\n"
                                                                    "x1 inp inn out vdd vss demo_amp\ncl out 0 1p\n.op\n.ac dec 20 1 1g"},
        {"test_id": "power_area", "file": "power_area.sp", "netlist_text": "vdd vdd 0 1.2\nvss vss 0 0\nvin inp 0 0.7\nx1 inp out out vdd vss demo_amp\n"
                                                                          "cl out 0 1p\n.op\n.dc vin 0.7 0.7 0.1"}]}, separators=(",", ":")),
    "measure": json.dumps({"measurements": [
        {"test_id": "ac_loop", "name": "gain", "statement": ".meas ac gain find vdb(out) at=10", "expect": {"min": 20, "max": 90, "unit": "dB"}},
        {"test_id": "ac_loop", "name": "ugf", "statement": ".meas ac ugf when vdb(out)=0 cross=1", "expect": {"min": 1e6, "max": 1e9, "unit": "Hz"}},
        {"test_id": "power_area", "name": "power", "statement": ".meas dc power find par('-1.2*i(vdd)') at=0.7", "expect": {"min": 1e-6, "max": 1e-2, "unit": "W"}}]},
        separators=(",", ":")),
}
# v4 prompts are small, so the reply may be longer; the pipeline caps it to what still fits in num_ctx.
MAX_TOKENS_V4 = {"stimulus": 3500, "measure": 2500}


def _card_view(card):
    return {k: card.get(k) for k in ("subckt", "pins", "roles", "bias", "bias_how", "icmr", "slew_pulse", "notes") if card.get(k) is not None}


def _tests_view(ctx, scenario):
    """Scenario tests (id, analysis_id, metrics); falls back to the selected analyses."""
    an = {a["id"]: a for a in ctx.get("analyses", [])}
    tests = (scenario or {}).get("tests") or []
    if tests:
        return [{"id": t.get("id"), "analysis_id": t.get("analysis_id"), "metrics": t.get("metrics") or (an.get(t.get("analysis_id")) or {}).get("metrics", [])}
                for t in tests]
    return [{"id": a["id"], "analysis_id": a["id"], "metrics": a.get("metrics", [])} for a in ctx.get("analyses", [])]


def _build_messages_v4(run_dir, stage, ctx, prev):
    cfg = rag_cfg(ctx)
    card = ctx["circuit"]["card"]
    system = system_prompt_v4(stage, cfg["prompt"])
    if system is None:
        system = (f"You are the '{stage}' agent of tMAGE. Task: {STAGES['stages'][stage]['goal']}\nOutput: one JSON object.\n"
                  + json.dumps(STAGES["stages"][stage]["output"], ensure_ascii=False))
    tech = ctx.get("technology") or {}
    user = {"technology": {"label": tech.get("label"), "vdd": tech.get("vdd")}}
    if stage == "spec":
        user["circuit"] = {"ports": ctx["circuit"].get("ports"), "port_hints": ctx["circuit"].get("port_hints")}
        user["circuit_card"] = _card_view(card)
    elif stage == "scenario":
        user["analyses"] = [{"id": a["id"], "metrics": a.get("metrics", [])} for a in ctx.get("analyses", [])]
    else:
        user["circuit_card"] = _card_view(card)
        if stage == "stimulus" and card.get("id") == "DA90" and isinstance(card["bias"].get("vbias"), (float, int)):
            system += (f"\nFor this DUT put 'Vbias_source vbias 0 DC {card['bias']['vbias']:g}' in EVERY independent "
                       "testbench that uses node vbias. Vcm drives the input common mode; it cannot drive the tail bias.")
        tests = _tests_view(ctx, prev.get("scenario"))
        if str((ctx.get("rag") or {}).get("detdecks")) in ("agent", "sessions") and (card.get("id") == "DA90" or card.get("agent")):
            import detdecks  # these tests are planned by the agent loop, not by the stimulus/measure stages
            tests = [t for t in tests if t.get("id") not in detdecks.agent_tests(card, "agent")]
        user["tests"] = tests
        if stage == "measure":
            user["testbenches"] = [{"test_id": t.get("test_id"), "netlist_text": t.get("netlist_text")}
                                   for t in (prev.get("stimulus") or {}).get("testbenches", [])]
        if stage in ("stimulus", "measure") and card.get("id") == "DA90" and str((ctx.get("rag") or {}).get("detdecks")) == "recipes":
            import detdecks
            rec = detdecks.recipes(card, ctx["circuit"]["subckt"], [t.get("id") for t in tests], stage)
            if rec:
                user["recipes"] = rec
                system += "\n\n" + detdecks.RECIPE_NOTE
        if cfg["rag"] != "off" and stage in ("stimulus", "measure"):
            import rag90
            ids = []
            for t in tests:
                if t.get("analysis_id") and t["analysis_id"] not in ids:
                    ids.append(t["analysis_id"])
            r = rag90.retrieve(ctx, stage, ids)
            if r:
                user["retrieved"] = r
        if cfg["drafts"] and stage in ("stimulus", "measure"):
            import rag
            d = rag.drafts(ctx, prev.get("spec"), prev.get("scenario"))
            key = "draft_testbenches" if stage == "stimulus" else "draft_measurements"
            if d.get(key):
                user[key] = d[key]
                system += f"\n\n'{key}' holds script drafts (syntax checked in HSPICE). Use them as a basis only if they fit this circuit."
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(user, ensure_ascii=False, separators=(",", ":"))}]


def retry_hint(run_dir, stage):
    """Extra user text for a failed attempt (conditional RAG pattern): pitfalls of the retrieved cards.
    Returns '' unless prompt v4 with rag != off. The caller appends it to the feedback message."""
    try:
        ctx = json.loads((run_dir / "context.json").read_text())
        if not v4_active(ctx) or rag_cfg(ctx)["rag"] == "off" or stage not in ("stimulus", "measure"):
            return ""
        import rag90
        ids = [a["id"] for a in ctx.get("analyses", [])]
        pf = rag90.pitfalls_for(ctx, ids)
        return ("Known pitfalls from reference testbenches: " + " | ".join(pf[:6])) if pf else ""
    except (OSError, ValueError, ImportError):
        return ""
