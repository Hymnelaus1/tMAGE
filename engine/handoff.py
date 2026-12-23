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

from analysis_scope import atomic_json
import tech as techmod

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
    """Library line(s) of a corner from the technology record (config/tech/<id>.json, else the catalog entry). `tech` may carry a `pdk` override."""
    rec = techmod.load(tech.get("id"))
    if rec is None:
        return ""
    return techmod.context_lib_line(rec, corner, tech.get("pdk") or None)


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
    if not (job.get("technology") or {}).get("id"):   # S3fix: no silent default technology
        raise techmod.TechError("No technology (PDK) was given. Problem: the technology id comes from the user, the tool never chooses it. "
                                "Cause: the job carries no technology id. What to do: select the technology and repeat.")
    tech = next((t for t in catalog["technologies"] if t["id"] == job["technology"]["id"]), {})
    topo = next((t for t in catalog["topologies"] if t["id"] == job.get("topology")), {})
    an_cat = {a["id"]: a for a in catalog.get("analyses", [])}
    tech_en = {"saed90": "SAED 90 nm", "sky130": "SKY130", "gtu130": "130 nm (reference kit)"}
    jt = job["technology"]
    rec = techmod.load(jt["id"], catalog) or {}
    if not tech:   # technology only in config/tech/<id>.json: take the display fields from the record
        tech = {"id": rec.get("id"), "label": rec.get("label"), "supply": {"vss": rec.get("vss")}, "devices": rec.get("devices", {}), "notes": [rec["scale_note"]] if rec.get("scale_note") else []}
    corners = jt.get("corners")
    if not corners:   # laneb: the corner is the user's pick, there is no silent TT
        raise ValueError("Problem: no corner was selected. Cause: the user selects the corner. What to do: tick at least one corner in the technology step.")
    circ = job.get("circuit") or {}
    parsed = circ.get("parsed") or {}
    subs = parsed.get("subckts") or [{}]
    want = ((job.get("pin_map") or {}).get("subckt") or "").strip()   # N6b (S3fix): the user's pin map names the DUT; the first sub-circuit is only the default
    if want:
        sub = next((x for x in subs if str(x.get("name", "")).lower() == want.lower()), None)
        if sub is None:
            raise ValueError("pin map: sub-circuit '%s' is not in the netlist (found: %s)" % (want, ", ".join(str(x.get("name")) for x in subs if x.get("name")) or "none"))
    elif len([x for x in subs if x.get("name")]) > 1:   # laneb: no guess among several sub-circuits; the user picks the DUT in the pin panel
        raise ValueError("Problem: the netlist has several subckts (%s) and no DUT was selected. Cause: the user selects the DUT, the tool does not assume the first. "
                         "What to do: select the DUT subckt in the pin panel (pin_map.subckt)." % ", ".join(str(x.get("name")) for x in subs if x.get("name")))
    elif parsed and parsed.get("subckts") == []:
        raise ValueError("Problem: the netlist has no .subckt (flat netlist). Cause: the DUT must be a subcircuit. "
                         "What to do: use 'Wrap as subckt' to select the ports and generate a wrapper, or put the netlist inside a .subckt.")
    else:
        sub = subs[0]
    ports = sub.get("ports", [])
    vdd_f = techmod.default_vdd(rec, job.get("netlist_text", ""), jt.get("vdd"))[0]
    gref = ground_referenced_sources(job.get("netlist_text", ""), sub.get("name"))
    supply_hint = ({"mode": "symmetric", "vpos": round(vdd_f / 2, 4), "vneg": -round(vdd_f / 2, 4), "vcm": 0.0,
                    "reason": "The subcircuit contains voltage sources referenced to ground (" + "; ".join(gref[:2]) + "): its internal bias is centred on ground, "
                              "so use symmetric supplies (positive supply = +vpos, negative supply = vneg) and an input common mode of vcm instead of VSS=0."}
                   if gref else None)
    ctx = {
        "job_id": job.get("name"), "created": job.get("created"),
        "technology": {"id": tech.get("id"), "label": tech_en.get(tech.get("id"), tech.get("label")), "simulator": jt.get("simulator"), "vdd": jt.get("vdd"),
                       "supply_mode": tech.get("supply", {}).get("mode"),
                       "vss": jt.get("vss") if str(jt.get("vss", "")).strip() != "" else tech.get("supply", {}).get("vss"),   # v5.2: the user's VSS (dual supply) wins; the record's vss is the default
                       "pdk": jt.get("pdk"), "corners": corners, "temps": jt.get("temps"),
                       "lib_lines": {c: lib_line({"id": jt["id"], "pdk": jt.get("pdk") or tech.get("pdk", "")}, c) for c in corners},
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
    if isinstance(job.get("specs"), dict) and job["specs"]:   # v5.3: the user's specification limits (engine/specs.py); the script compares them with the measurements
        ctx["specs"] = job["specs"]
    if job.get("sr_bench_step") is not None:   # v5.7 L2: optional second SR deck with a designer bench's small step (engine/methods.sr_bench_option)
        ctx["sr_bench_step"] = job["sr_bench_step"]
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


def validate(stage: str, data: dict, scope=None):
    if not isinstance(data, dict):
        return ["output must be a JSON object"]
    missing = [k for k in STAGES["stages"][stage]["output"] if k not in data]
    errors = ["missing field: " + k for k in missing]
    return errors or (scope.coverage(stage, data) if scope else [])


def save_stage(run_dir: Path, stage: str, data: dict, model: str = ""):
    errs = validate(stage, data)
    if errs:
        raise ValueError(f"{stage}: " + ", ".join(errs))
    atomic_json(stage_file(run_dir, stage), {"stage": stage, "model": model, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "data": data})
    with open(run_dir / "trace.jsonl", "a") as f:
        f.write(json.dumps({"stage": stage, "model": model, "at": time.strftime("%H:%M:%S")}, ensure_ascii=False) + "\n")


def build_messages(run_dir: Path, stage: str, overrides=None, *, scope=None, context=None):
    """OpenAI uyumlu mesaj listesi: ajanın rolü + context + önceki aşamaların çıktıları + beklenen çıktı biçimi."""
    spec = STAGES["stages"][stage]
    ctx = context if context is not None else json.loads((run_dir / "context.json").read_text())
    if scope:
        ctx = scope.context(ctx)
    prev = {}
    for need in spec["needs"]:
        d = overrides[need] if overrides is not None and need in overrides else load_stage(run_dir, need)
        if d is None:
            raise RuntimeError(f"Stage '{need}' must finish before '{stage}'.")
        if scope and need == "scenario":
            d = scope.scenario(d)
        elif scope and need == "stimulus":
            d = scope.entries(need, d)
        prev[need] = d
    goal = spec["goal"]
    if scope:
        goal = ("Write the standalone HSPICE testbench body, including sources, DUT instances, load and analysis commands. "
                "Use ground node 0, keep the given DUT pin order, and leave .lib, .include, .subckt, .end and .meas to the pipeline."
                if stage == "stimulus" else "Write complete .meas lines using the stimulus's actual nodes and elements.")
    system = (f"You are the '{stage}' agent of tMAGE. You work in an analog-circuit testbench generation pipeline.\n"
              f"Task: {goal}\nRules: Use only the information in the given context, do not invent anything, "
              "and write uncertainties into the open_questions/assumptions fields. Your output must be a single JSON object, with no other text.\n"
              "Expected JSON fields:\n" + json.dumps(spec["output"], ensure_ascii=False, indent=1))
    if v4_active(ctx):
        return _build_messages_v4(run_dir, stage, ctx, prev, scope)
    if (ctx.get("circuit") or {}).get("card"):   # v3 never sees the card (it holds the golden values)
        ctx = {**ctx, "circuit": {k: v for k, v in ctx["circuit"].items() if k != "card"}}
    user = {"context": ctx, "previous_stages": prev}
    if improved():
        sys_add, user_add = extras(stage, ctx, prev, scope)
        system = (system_prompt(stage, scope) or system) + sys_add
        user.update(user_add)
    if stage in ("stimulus", "spec"):
        user["circuit_netlist"] = (run_dir / "circuit.sp").read_text() if (run_dir / "circuit.sp").exists() else ""
    if scope:
        system += _scope_instruction(stage, scope)
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]


# ---------------- İyileştirilmiş mod (TMAGE_IMPROVED=1): şema + örnek + RAG + taslak ----------------
ROLES = ["input_pos", "input_neg", "output", "supply_pos", "supply_neg", "reference", "other", "unknown"]
MAX_TOKENS = {"spec": 500, "scenario": 800, "stimulus": 2000, "measure": 1500}


def system_prompt(stage, scope=None):
    """İyileştirilmiş modda ajanın sistem istemi: ortak kurallar + rol + kurallar + bilinen hatalar ve çözümleri (İngilizce)."""
    f = Path(__file__).resolve().parent.parent / "config" / "agent_prompts.json"
    P = json.loads(f.read_text())
    st = P["stages"].get(stage)
    if not st:
        return None
    rules = _scoped_rules(stage, st["rules"], scope, legacy=True) if scope else st["rules"]
    L = [P["common"], "", f"ROLE: {st['role']}", f"GOAL: {st['goal']}", "", "RULES:"] + [f"- {r}" for r in rules]
    if not scope:
        L += ["", "KNOWN ERRORS AND FIXES (observed in earlier runs; do not repeat them):"] + [f"- ERROR: {x['error']} FIX: {x['fix']}" for x in st["pitfalls"]]
    L += ["", "OUTPUT: return exactly one JSON object with these fields (the descriptions are only hints about the value format):",
          json.dumps(STAGES["stages"][stage]["output"], ensure_ascii=False)]
    return "\n".join(L)


def improved():
    return os.environ.get("TMAGE_IMPROVED") == "1"


def schema_for(stage, ctx, scope=None):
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
    test_id = {"type": "string", "enum": list(scope.test_ids)} if scope else S
    if stage == "stimulus":
        t = {"type": "object", "properties": {"test_id": test_id, "file": S, "netlist_text": S}, "required": ["test_id", "file", "netlist_text"]}
        benches = A(t)
        if scope:
            benches.update(minItems=len(scope.test_ids), maxItems=len(scope.test_ids))
        return {"type": "object", "properties": {"testbenches": benches}, "required": ["testbenches"]}
    if stage == "measure":
        e = {"type": "object", "properties": {"min": {"type": "number"}, "max": {"type": "number"}, "unit": S}, "required": ["min", "max", "unit"]}
        m = {"type": "object", "properties": {"test_id": test_id, "name": S, "statement": S, "expect": e}, "required": ["test_id", "name", "statement", "expect"]}
        return {"type": "object", "properties": {"measurements": A(m)}, "required": ["measurements"]}
    return None


def _example(stage):
    f = Path(__file__).resolve().parent.parent / "knowledge" / "ref_da.json"
    return json.loads(f.read_text()).get(stage) if f.exists() else None


def extras(stage, ctx, prev, scope=None):
    """build_messages'a eklenen iyileştirmeler: (sistem metni eki, kullanıcı alanları)."""
    sys_add, user_add = "", {}
    ex = _example(stage) if not scope else None
    if ex:
        sys_add += ("\n\nFORMAT EXAMPLE (a different diff-amp circuit; copy only the structure, never the values or names):\n" + json.dumps(ex, ensure_ascii=False))
    if stage in ("stimulus", "measure"):
        import rag
        metrics = sorted({m for a in ctx.get("analyses", []) for m in a.get("metrics", [])})
        # The old reference corpus does not index stimulus by analysis.
        user_add["reference_examples"] = rag.retrieve(ctx["topology"]["id"], metrics, k_tb=0 if scope else 1)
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


def system_prompt_v4(stage, version="v4", scope=None):
    path = CONFIG / "agent_prompts_v4.json"
    if version == "v5":
        path = CONFIG / "prompt_versions" / "v5_mirror" / "agent_prompts.json"
    P = json.loads(path.read_text())
    st = P["stages"].get(stage)
    if not st:
        return None
    rules = _scoped_rules(stage, st["rules"], scope) if scope else st["rules"]
    L = [P["common"], "", f"ROLE: {st['role']}", f"GOAL: {st['goal']}", "", "RULES:"] + [f"- {r}" for r in rules]
    L += ["", "KNOWN ERRORS:"] + [f"- {x['error']} FIX: {x['fix']}" for x in st["pitfalls"]]
    L += ["", "OUTPUT: one JSON object with these fields (descriptions are only format hints):",
          json.dumps(STAGES["stages"][stage]["output"], ensure_ascii=False)]
    if stage in FORMAT_EXAMPLE_V4 and not scope:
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


def _scope_instruction(stage, scope):
    instruction = f"\nWrite only the {scope.analysis_id} analysis. Use exactly these test IDs: {', '.join(scope.test_ids)}."
    if stage == "measure":
        instruction += " Include these metrics for each test: " + ", ".join(scope.metrics) + "."
        instruction += " Include any intermediate .meas lines in the same test as the result that uses them."
    if stage == "stimulus" and scope.analysis_id in ("cmrr", "psrr"):
        excitation = "common-mode AC excitation" if scope.analysis_id == "cmrr" else "AC excitation on its separate positive supply"
        instruction += f" Keep both DUT copies in the same testbench, one with balanced differential excitation and one with {excitation}."
    return instruction


def _scoped_rules(stage, rules, scope, legacy=False):
    selected = []
    analysis = scope.analysis_id
    for rule in rules:
        if rule.startswith(("Metric names ", "expect.min", "Allowed forms:", "Canonical AC forms:")):
            continue
        if rule.startswith("Offset:") and " Power:" in rule:
            offset, power = rule.split(" Power:", 1)
            if analysis in ("offset", "power_area"):
                selected.append(offset if analysis == "offset" else "Power:" + power)
            continue
        applies = next((ids for prefix, ids in (
            ("Open-loop AC", {"ac_loop"}), ("Gain at 10 Hz", {"ac_loop"}),
            ("CMRR", {"cmrr", "psrr"}), ("Slew", {"tran_slew"}),
            ("Offset", {"offset"}), ("Power", {"power_area"}), ("Noise", {"noise"}),
            ("AC analyses:", {"ac_loop", "cl_gain", "cmrr", "psrr"}),
            ("Closed-loop gain:", {"cl_gain", "offset", "vos_temp"}),
        ) if rule.startswith(prefix)), None)
        if applies is None or analysis in applies:
            selected.append(rule)
    if stage == "measure":
        selected.append("Use one measurement entry per reported metric. Use numeric expect.min/max with min < max and a unit string.")
        if legacy:
            selected = [r for r in selected if not r.startswith("Each testbench runs alone:")]
    return selected


def _card_view(card, scope=None):
    fields = ("subckt", "pins", "roles", "bias", "bias_how", "icmr", "slew_pulse", "notes")
    return {k: card[k] for k in fields if card.get(k) is not None
            and (k != "slew_pulse" or not scope or scope.analysis_id == "tran_slew")}


def _tests_view(ctx, scenario):
    """Scenario tests (id, analysis_id, metrics); falls back to the selected analyses."""
    an = {a["id"]: a for a in ctx.get("analyses", [])}
    tests = (scenario or {}).get("tests") or []
    if tests:
        return [{"id": t.get("id"), "analysis_id": t.get("analysis_id"), "metrics": t.get("metrics") or (an.get(t.get("analysis_id")) or {}).get("metrics", [])}
                for t in tests]
    return [{"id": a["id"], "analysis_id": a["id"], "metrics": a.get("metrics", [])} for a in ctx.get("analyses", [])]


def _build_messages_v4(run_dir, stage, ctx, prev, scope=None):
    cfg = rag_cfg(ctx)
    card = ctx["circuit"]["card"]
    system = system_prompt_v4(stage, cfg["prompt"], scope)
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
        user["circuit_card"] = _card_view(card, scope)
        if stage == "stimulus" and card.get("id") == "DA90" and isinstance((card.get("bias") or {}).get("vbias"), (float, int)):
            system += (f"\nFor this DUT put 'Vbias_source vbias 0 DC {card['bias']['vbias']:g}' in EVERY independent "
                       "testbench that uses node vbias. Vcm drives the input common mode; it cannot drive the tail bias.")
        tests = _tests_view(ctx, prev.get("scenario"))
        if str((ctx.get("rag") or {}).get("detdecks")) == "agent" and (card.get("id") == "DA90" or card.get("agent")):
            import detdecks  # these tests are planned by the agent loop, not by the stimulus/measure stages
            tests = [t for t in tests if t.get("id") not in detdecks.agent_tests(card, "agent")]
        user["tests"] = tests
        if scope:
            user["analysis"] = ctx["analyses"][0]
            user["technology"]["corner"] = (tech.get("corners") or ["TT"])[0]
            system += _scope_instruction(stage, scope)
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


def retry_hint(run_dir, stage, scope=None, context=None):
    """Extra user text for a failed attempt (conditional RAG pattern): pitfalls of the retrieved cards.
    Returns '' unless prompt v4 with rag != off. The caller appends it to the feedback message."""
    try:
        ctx = context if context is not None else json.loads((run_dir / "context.json").read_text())
        if not v4_active(ctx) or rag_cfg(ctx)["rag"] == "off" or stage not in ("stimulus", "measure"):
            return ""
        import rag90
        ids = [scope.analysis_id] if scope else [a["id"] for a in ctx.get("analyses", [])]
        pf = rag90.pitfalls_for(ctx, ids)
        return ("Known pitfalls from reference testbenches: " + " | ".join(pf[:6])) if pf else ""
    except (OSError, ValueError, ImportError):
        return ""
