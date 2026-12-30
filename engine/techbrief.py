"""Task 1 of docs/62: the PDK tech brief. The script turns config/tech/<id>.json plus facts read from the user's netlist into a compact brief with ids, runs the
mechanical checks c1..c8, and lets the LLM explain what the PDK means for the six tests and what looks inconsistent. The LLM chooses nothing and changes no run
parameter. Facts and checks are deterministic (byte-equal for the same inputs). Thresholds (supply 10 %, temperature 10 C) are script constants without a book
source ("kaynak yok (deneysel)"). A script check with status `error` can never be hidden: if the LLM does not mention it, the page adds it."""
import json
import re
import sys
from pathlib import Path

import tech as techmod

ROOT = Path(__file__).resolve().parent.parent
BRIEF_VERSION = 1
SUPPLY_TOL = 0.10        # c4: relative supply difference; Weste & Harris, CMOS VLSI Design 4e Sec. 7.2.1 "Supply Voltage" p.242: "typically the supply is specified at +-10% around nominal at each logic gate"
TEMP_TOL = 10.0          # c5: degrees C; proposed, kaynak yok (deneysel)
TESTS = ("ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area")
SUPPLY_NODES = re.compile(r"^(a?v?dd\w*|vcc\w*|avdd\w*|vpos\w*)$", re.I)
CHECK_FIELDS = {"c1": ["net.models", "devices"], "c2": ["device_style", "net.models"], "c3": ["net.libs", "pdk"], "c4": ["net.supply", "vdd"], "c5": ["net.temp", "temp_nom"],
                "c6": ["corners", "net.libs"], "c7": ["scale_note", "net.models"], "c8": ["net.models", "net.libs"]}
# symptom words of the lessons' `keys` for a check that is not ok (script table, docs/62 (d) retrieval; deneysel)
CHECK_SYMPTOMS = {"c1": "model/subckt inner MOSFET name", "c3": "mosfets = 0 detect_tech", "c4": "tech_warning", "c7": "model/subckt inner MOSFET name not found for the element", "c8": "detect_tech technology tech_warning"}
# Task 2 (d), deneysel, no book source: the tests a non-ok check can touch. A brief implication is allowed only for such a test.
CHECK_TESTS = {"c4": ("ac_loop", "psrr", "offset", "power_area"), "c5": ("ac_loop", "offset", "power_area"), "c6": TESTS}
CHECK_NAMES = {"c1": "model_names_in_record", "c2": "device_style", "c3": "lib_path_family", "c4": "supply_vs_record", "c5": "temp_vs_record", "c6": "corner_in_record",
               "c7": "scale_note_action", "c8": "detect_tech_evidence"}


# ---------------------------------------------------------------- netlist facts
def netlist_facts(text):
    """{"models": [...], "elements": {model: set of element letters}, "supply": [{name, dc}], "temp": float|None, "libs": [lines], "corners": [tokens]} from a SPICE text."""
    models, elems, supply, temp, libs, corners = {}, {}, [], None, [], []
    for ln in techmod._logical(text):
        t = re.sub(r"\s*=\s*", "=", ln.split("$")[0]).split()
        if not t:
            continue
        h = t[0].lower()
        if h == ".temp" and len(t) > 1:
            try:
                temp = float(t[1])
            except ValueError:
                pass
        elif h in (".lib", ".inc", ".include"):
            libs.append(ln.strip())
            if h == ".lib" and len(t) > 2:
                corners.append(t[2].strip("'\"").lower())
        elif h[0] == "m" and len(t) >= 6:
            pos = [x for x in t[1:] if "=" not in x]
            if len(pos) >= 5:
                models.setdefault(pos[4].lower(), set()).add("m")
        elif h[0] == "x":
            pos = [x for x in t[1:] if "=" not in x]
            if len(pos) >= 2:
                models.setdefault(pos[-1].lower(), set()).add("x")
        elif h[0] == "v" and len(t) >= 4 and SUPPLY_NODES.match(t[1]):
            v = [x for x in t[3:] if x.lower() != "dc"]
            try:
                supply.append({"name": t[0].lower(), "dc": float(techmod_num(v[0]))})
            except (ValueError, IndexError):
                pass
    return {"models": sorted(models), "elements": {k: sorted(v) for k, v in models.items()}, "supply": supply, "temp": temp, "libs": libs, "corners": sorted(set(corners))}


def techmod_num(x):
    m = re.fullmatch(r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)(meg|[fpnumkg])?", x.strip().lower().strip("'\""))
    if not m:
        raise ValueError(x)
    mul = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6, "g": 1e9, None: 1.0}[m.group(2)]
    return float(m.group(1)) * mul


def _detect(text):
    try:
        sys.path.insert(0, str(ROOT / "app"))
        import server
        return server.detect_tech(text)
    except Exception:
        return None


# ---------------------------------------------------------------- facts and checks
def build(tech_id, netlist_text=None, corner="TT", catalog=None, lessons=None):
    """-> brief dict (docs/62 (b) 'JSON in'). netlist_text None: only the record facts, net.* facts are null with their reason."""
    rec = techmod.require(tech_id, catalog)
    F = []
    def add(i, v, src, unit=None):
        f = {"id": i, "value": v, "src": src}
        if unit:
            f["unit"] = unit
        F.append(f)
    add("vdd", rec.get("vdd"), "record.vdd", "V")
    add("vss", rec.get("vss"), "record.vss", "V")
    add("temp_nom", rec.get("temp_nom"), "record.temp_nom", "C")
    add("corners", sorted(rec.get("lib_lines") or {}), "record.lib_lines keys")
    add("simulator", rec.get("simulator"), "record.simulator")
    add("devices", rec.get("devices"), "record.devices")
    add("device_style", rec.get("device_style"), "record.device_style")
    add("inner_element", rec.get("inner_element"), "record.inner_element")
    add("scale_note", rec.get("scale_note"), "record.scale_note")
    add("lib_tt", (rec.get("lib_lines") or {}).get("TT"), "record.lib_lines.TT")
    add("pdk", rec.get("pdk"), "record.pdk")
    nf = netlist_facts(netlist_text) if netlist_text else None
    why = "no netlist given" if nf is None else None
    add("net.models", None if nf is None else nf["models"], why or "netlist: M/X element models")
    add("net.supply", None if nf is None else nf["supply"], why or "netlist: voltage sources on VDD", "V")
    add("net.temp", None if nf is None else nf["temp"], why or "netlist: .temp (null when absent)", "C")
    add("net.libs", None if nf is None else nf["libs"], why or "netlist: .lib/.include lines")
    add("s4.vth_n", None, "S4 (not yet available)")
    add("s4.gmid_n", None, "S4 (not yet available)")
    fact = {f["id"]: f["value"] for f in F}
    checks = _checks(rec, fact, nf, netlist_text)
    brief = {"task": "tech_brief", "brief_version": BRIEF_VERSION, "tech_id": tech_id, "facts": F, "checks": checks, "tests": list(TESTS), "lessons": []}
    if lessons is None:
        import skills as SK
        text = " ".join(c["detail"] + " " + CHECK_SYMPTOMS.get(c["id"], "") for c in checks if c["status"] != "ok")
        brief["lessons"] = SK.retrieve(text, None, tech_id)
    else:
        brief["lessons"] = lessons
    return brief


def _pats(rec):
    out = {}
    for k, rx in (rec.get("devices") or {}).items():
        out[k] = re.compile(rx, re.I)
    for p in rec.get("passive_models") or []:
        out[p["id"]] = re.compile(p["rx"], re.I)
    return out


def _check(i, status, detail):
    return {"id": i, "name": CHECK_NAMES[i], "status": status, "detail": detail, "fields": CHECK_FIELDS[i]}


def _checks(rec, fact, nf, text):
    C = []
    pats = _pats(rec)
    if nf is None:
        return [_check(i, "ok", "not evaluated: no netlist given") for i in CHECK_NAMES]
    mods = nf["models"]
    dev_mods = [m for m in mods if m not in {x.lower() for x in (re.findall(r"\.subckt\s+(\S+)", text or "", re.I))}]
    unknown = [m for m in dev_mods if not any(p.search(m) for p in pats.values())]
    # c1: every netlist model name is a record pattern name (own sub-circuits excluded)
    if not dev_mods:
        C.append(_check("c1", "warn", "no model names found in the netlist"))
    elif unknown and len(unknown) == len(dev_mods):
        C.append(_check("c1", "error", f"no netlist model name matches a record devices pattern: {', '.join(unknown)}"))
    elif unknown:
        C.append(_check("c1", "warn", f"model names not in the record patterns: {', '.join(unknown)}"))
    else:
        C.append(_check("c1", "ok", "each netlist model name matches a record devices pattern"))
    # c2: device style
    style = rec.get("device_style")
    letters = {l for m in dev_mods if any(p.search(m) for p in pats.values()) for l in nf["elements"].get(m, [])}
    if style and letters and ({"m"} == letters and style == "x" or {"x"} == letters and style == "m"):
        C.append(_check("c2", "warn", f"the record says device_style {style}, the netlist uses {'/'.join(sorted(letters))} elements for its transistors"))
    else:
        C.append(_check("c2", "ok", "device style agrees with the record or cannot be told"))
    # c3: library path family
    pdk = str(rec.get("pdk") or "")
    files = {Path(re.sub(r"[{}'\"]", "", l.split()[-2 if len(l.split()) > 2 else -1])).name for ls in (rec.get("lib_lines") or {}).values() for l in ls if l.strip()}
    files |= {Path(re.sub(r"['\"]", "", l.split()[1])).name for ls in (rec.get("lib_lines") or {}).values() for l in ls if len(l.split()) > 1}
    bad, warn = [], []
    for l in nf["libs"]:
        toks = [x.strip("'\"") for x in l.split()[1:2]]
        path = toks[0] if toks else ""
        base = Path(path).name
        if base in files:
            if pdk and not path.replace("\\", "/").startswith(pdk.rstrip("/")) and "{pdk}" not in path:
                if "shipped" in str(rec.get("scale_note") or "").lower() and "/repo/" in path:
                    bad.append(f"{base}: path is the shipped copy, not the record pdk (see scale_note)")
                else:
                    warn.append(f"{base}: path is not under the record pdk")
        else:
            bad.append(f"{base or l[:40]}: not a library file of the record")
    if bad:
        C.append(_check("c3", "error", "; ".join(bad)))
    elif warn:
        C.append(_check("c3", "warn", "; ".join(warn)))
    else:
        C.append(_check("c3", "ok", "library files agree with the record" if nf["libs"] else "no .lib/.include line in the netlist"))
    # c4: supply
    vdd = rec.get("vdd")
    sup = [s["dc"] for s in nf["supply"]]
    over = []
    if rec.get("device_limits"):   # v5.9 P3: nominal supply and limits of the device families the netlist uses
        fam = {(rec.get("vdd_by_device") or {}).get(techmod.role_of_model(rec, m), {}).get("vdd", vdd) for m in dev_mods if techmod.role_of_model(rec, m)}
        if len(fam) == 1:
            vdd = fam.pop()
        over = techmod.limit_warnings(rec, text, max(sup) if sup else None)
    if over:
        C.append(_check("c4", "warn", "; ".join(over)))
    elif sup and vdd and any(abs(s - vdd) > SUPPLY_TOL * abs(vdd) for s in sup):
        C.append(_check("c4", "warn", f"netlist supply differs from the record vdd by more than {SUPPLY_TOL:.0%} (threshold: kaynak yok, deneysel)"))
    else:
        C.append(_check("c4", "ok", "netlist supply agrees with the record" if sup else "no supply source found in the netlist"))
    # c5: temperature
    tn = rec.get("temp_nom")
    if nf["temp"] is not None and tn is not None and abs(nf["temp"] - tn) > TEMP_TOL:
        C.append(_check("c5", "warn", f"netlist .temp differs from the record temp_nom by more than {TEMP_TOL:g} C (threshold: kaynak yok, deneysel)"))
    else:
        C.append(_check("c5", "ok", "netlist temperature agrees with the record" if nf["temp"] is not None else "no .temp in the netlist"))
    # c6: corner
    rc = {w.lower() for ls in (rec.get("lib_lines") or {}).values() for l in ls for w in l.replace("'", " ").split()[-1:]}
    miss = [c for c in nf["corners"] if c not in rc]
    if C[2]["status"] == "error":
        miss = []   # another library family: the corner names say nothing then
    C.append(_check("c6", "warn", f"corner section(s) not in the record: {', '.join(miss)}") if miss else _check("c6", "ok", "corner sections agree with the record"))
    # c7: scale note action
    sn = str(rec.get("scale_note") or "")
    hit = [m for m in dev_mods if m in sn.lower() and re.search(r"renamed|must be", sn, re.I)]
    C.append(_check("c7", "warn", f"the record's scale_note says these names must be renamed and the netlist uses them: {', '.join(hit)}") if hit
             else _check("c7", "ok", "the netlist does not use names the scale_note says must be renamed"))
    # c8: detect_tech evidence
    found = _detect(text) if text else None
    C.append(_check("c8", "warn", f"the netlist's model/.lib evidence names technology '{found}', the selected technology is '{rec['id']}'") if found and found != rec["id"]
             else _check("c8", "ok", "evidence agrees with the selected technology or names none"))
    return C


def short(brief):
    """tech_brief_short for the decision envelopes (docs/62 (d): about 350 tokens): tech id, vdd, vss, temp, the check ids that are not ok."""
    f = {x["id"]: x["value"] for x in brief["facts"]}
    return {"tech_id": brief["tech_id"], "vdd": f.get("vdd"), "vss": f.get("vss"), "temp_nom": f.get("temp_nom"),
            "checks_not_ok": [{"id": c["id"], "status": c["status"]} for c in brief["checks"] if c["status"] != "ok"]}


# ---------------------------------------------------------------- LLM part: schema, validation, page
REPLY_SCHEMA = {"type": "object", "properties": {
    "implications": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {"test": {"type": "string", "enum": list(TESTS)}, "statement": {"type": "string", "maxLength": 240, "description": "one short English sentence"},
                     "cites": {"type": "array", "items": {"type": "string"}}}, "required": ["test", "statement", "cites"]}},
    "inconsistencies": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {"check_id": {"type": ["string", "null"]}, "statement": {"type": "string", "maxLength": 240, "description": "one short English sentence"},
                        "cites": {"type": "array", "items": {"type": "string"}}, "severity": {"type": "string", "enum": ["error", "warn"]}}, "required": ["check_id", "statement", "cites", "severity"]}},
    "unknown": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {"what": {"type": "string"}, "needs": {"type": "string"}}, "required": ["what", "needs"]}},
    "ask_user": {"type": "array", "maxItems": 3, "items": {"type": "object", "properties": {"question": {"type": "string", "maxLength": 240, "description": "one short English question"}, "cites": {"type": "array", "items": {"type": "string"}}}, "required": ["question", "cites"]}},
    "summary": {"type": "string", "maxLength": 500, "description": "short English summary"}}, "required": ["implications", "inconsistencies", "unknown", "ask_user", "summary"]}
PDK_CHANGE = re.compile(r"\b(use|switch(?:ing)?|change|changing|move|moving)\b[^.]{0,40}\bto\b[^.]{0,20}\b(saed90|gf180|ihp|sky130|ptm130|gtu130)\b", re.I)
import decisions as _DC
import commentcheck as CC
SYSTEM = _DC.FLOW + " " + (
    "You analyse the technology brief of tMAGE, an analog-circuit verification tool. The brief has FACTS and CHECKS, each with an id. "
    "Rules: the technology and the netlist are the user's; you never change them or advise another technology. You write no number that is not in the brief and do no arithmetic. "
    "Every sentence cites fact ids or check ids that support it. Write every sentence as a short English sentence. Say which checks are not ok and why; an implication for a test is allowed only when a check that is not ok touches that test, it must cite that check id and say its cause or consequence (no plain restating of a value; a clean brief has no implications); say what is unknown (null facts) and what to ask the user. "
    "You may call the skills tech_brief (facts and checks) and lessons_lookup (past lessons). Answer ONE JSON object: "
    "{\"implications\":[{\"test\",\"statement\",\"cites\"}],\"inconsistencies\":[{\"check_id\"|null,\"statement\",\"cites\",\"severity\"}],\"unknown\":[{\"what\",\"needs\"}],\"ask_user\":[{\"question\",\"cites\"}],\"summary\"}.")


def norm_cites(cites):
    """'facts.vdd', 'checks.c4', 'tech_brief.vdd' -> 'vdd', 'c4', 'vdd'; the bare skill name 'tech_brief' is dropped (seen with qwen3:8b, run 1 of the evaluation)."""
    if not isinstance(cites, list):
        return cites
    out = []
    for c in cites:
        if not isinstance(c, str):
            out.append(c)
            continue
        c = re.sub(r"^(?:tech_brief\.)?(?:facts|checks|lessons)\.", "", c)
        c = re.sub(r"^tech_brief\.", "", c)
        if c != "tech_brief":
            out.append(c)
    return out


def validate_reply(rep, brief):
    """docs/62 (b) checks 1-5. -> (clean reply, dropped [{part, text, reason}], added_by_script [check ids]). Items are dropped one by one."""
    import diagnose as D
    dropped = []
    ids = {f["id"] for f in brief["facts"]} | {c["id"] for c in brief["checks"]} | {l["id"] for l in brief.get("lessons", [])}
    if isinstance(rep, dict):
        for it in rep.get("unknown") or []:
            if isinstance(it, dict) and isinstance(it.get("needs"), str):
                it["needs"] = re.sub(r"^(?:tech_brief\.)?facts\.", "", it["needs"])
    nums = []
    D._flat([[f["value"] for f in brief["facts"]], [c["detail"] for c in brief["checks"]], [l["trigger"] for l in brief.get("lessons", [])]], nums)
    nums += [float(x[1:]) for x in ids if re.fullmatch(r"c\d", x)]   # check ids c1..c8 and lesson numbers are citable
    nums += [float(re.sub(r"\D", "", x)) for x in ids if re.fullmatch(r"L\d+", x)]
    checks = {c["id"]: c for c in brief["checks"]}
    out = {"implications": [], "inconsistencies": [], "unknown": [], "ask_user": [], "summary": ""}

    def ok_text(part, item, text, cites, need=1):
        if not isinstance(text, str) or not text.strip():
            dropped.append({"part": part, "text": str(text)[:80], "reason": "empty"}); return False
        if len(text) > 240 and part != "summary":
            dropped.append({"part": part, "text": text[:80], "reason": "longer than 240 characters"}); return False
        if not isinstance(cites, list) or len(cites) < need or any(c not in ids for c in cites):
            dropped.append({"part": part, "text": text[:80], "reason": f"cites missing or unknown: {cites}"}); return False
        good, why = D.numbers_ok(text, nums)
        if not good:
            dropped.append({"part": part, "text": text[:80], "reason": why}); return False
        if PDK_CHANGE.search(text):
            dropped.append({"part": part, "text": text[:80], "reason": "advises another technology (the PDK is the user's)"}); return False
        return True

    if isinstance(rep, dict):
        for part in ("implications", "inconsistencies", "ask_user"):
            for it in rep.get(part) or []:
                if isinstance(it, dict) and "cites" in it:
                    it["cites"] = norm_cites(it["cites"])
    if not isinstance(rep, dict):
        return out, [{"part": "reply", "text": str(rep)[:80], "reason": "not a JSON object"}], [c["id"] for c in brief["checks"] if c["status"] == "error"]
    for it in (rep.get("implications") or [])[:6]:
        if not (isinstance(it, dict) and it.get("test") in TESTS):
            continue
        touching = {c["id"] for c in brief["checks"] if c["status"] != "ok" and it["test"] in CHECK_TESTS.get(c["id"], TESTS)}   # Task 2 (d)
        if not touching:
            dropped.append({"part": "implication", "text": str(it.get("statement"))[:80], "reason": f"no check that is not ok touches test {it['test']}", "code": "no_nonok_check"}); continue
        if not ok_text("implication", it, it.get("statement"), it.get("cites")):
            continue
        if not (set(it["cites"]) & touching):
            dropped.append({"part": "implication", "text": str(it["statement"])[:80], "reason": f"cites none of the not-ok checks {sorted(touching)}", "code": "no_item"}); continue
        if not CC.has_cause(it["statement"]):
            dropped.append({"part": "implication", "text": str(it["statement"])[:80], "reason": CC.REASONS["restates_value"], "code": "restates_value"}); continue
        out["implications"].append({k: it[k] for k in ("test", "statement", "cites")})
    for it in (rep.get("inconsistencies") or [])[:6]:
        if not isinstance(it, dict):
            continue
        cid, cites = it.get("check_id"), it.get("cites")
        if cid is not None:
            if cid not in checks or checks[cid]["status"] == "ok":
                dropped.append({"part": "inconsistency", "text": str(it.get("statement"))[:80], "reason": f"check {cid} is unknown or its status is ok"}); continue
            if not ok_text("inconsistency", it, it.get("statement"), cites) or not (set(cites) & (set(checks[cid]["fields"]) | {cid})):
                if not any(d["text"] == str(it.get("statement"))[:80] for d in dropped):
                    dropped.append({"part": "inconsistency", "text": str(it.get("statement"))[:80], "reason": "cited fields do not include a field of the check"})
                continue
            out["inconsistencies"].append({"check_id": cid, "statement": it["statement"], "cites": cites, "severity": it.get("severity"), "label": "script check + LLM sentence"})
        else:
            if ok_text("inconsistency", it, it.get("statement"), cites, need=2):
                out["inconsistencies"].append({"check_id": None, "statement": it["statement"], "cites": cites, "severity": it.get("severity"), "label": "model remark, not a script check"})
    for it in (rep.get("unknown") or [])[:4]:
        if isinstance(it, dict) and isinstance(it.get("what"), str):
            fid = it.get("needs")
            if fid in ids and next((f["value"] for f in brief["facts"] if f["id"] == fid), 0) is None:
                out["unknown"].append({"what": it["what"][:160], "needs": fid})
            else:
                dropped.append({"part": "unknown", "text": it["what"][:80], "reason": "needs is not a null fact id"})
    for it in (rep.get("ask_user") or [])[:3]:
        if isinstance(it, dict) and ok_text("ask_user", it, it.get("question"), it.get("cites")):
            out["ask_user"].append({"question": it["question"], "cites": it["cites"]})
    sm = rep.get("summary")
    if isinstance(sm, str) and sm.strip():
        if len(re.findall(r"[.!?](?:\s|$)", sm)) <= 3 and ok_text("summary", None, sm, sorted(ids)[:1] or ["vdd"]):
            out["summary"] = sm
        else:
            dropped.append({"part": "summary", "text": sm[:80], "reason": "more than 3 sentences, or a number not in the brief"})
    named = {i["check_id"] for i in out["inconsistencies"] if i["check_id"]}
    added = [c["id"] for c in brief["checks"] if c["status"] == "error" and c["id"] not in named]
    return out, dropped, added


def page_md(brief, clean=None, dropped=None, added=None, provenance="script"):
    """Markdown page for the report. Script facts and checks are always shown; accepted LLM sentences are labelled; script warnings are never hidden."""
    L = [f"## Technology brief ({brief['tech_id']}) — source: {provenance}", "", "| check | status | detail |", "|---|---|---|"]
    for c in brief["checks"]:
        L.append(f"| {c['id']} {c['name']} | {c['status']} | {c['detail']} |")
    if clean:
        L += ["", "**LLM comments (written by the model, checked by the script):**", ""]
        for it in clean["implications"]:
            L.append(f"- [{it['test']}] {it['statement']} ({', '.join(it['cites'])})")
        for it in clean["inconsistencies"]:
            L.append(f"- [{it['severity']}, {it['label']}] {it['statement']} ({', '.join(it['cites'])})")
        for it in clean["unknown"]:
            L.append(f"- unknown: {it['what']} (needed: {it['needs']})")
        for it in clean["ask_user"]:
            L.append(f"- question to the user: {it['question']}")
        if clean["summary"]:
            L += ["", clean["summary"]]
    for cid in added or []:
        c = next(x for x in brief["checks"] if x["id"] == cid)
        L.append(f"- [script warning, not named by the model] {c['id']} {c['name']}: {c['detail']}")
    if dropped:
        by = {}
        for x in dropped:
            k = x.get("code")
            by[CC.REASONS.get(k, "other check rule") if k else "other check rule"] = by.get(CC.REASONS.get(k, "other check rule") if k else "other check rule", 0) + 1
        L += ["", f"_Model sentences dropped by the check: {len(dropped)} (" + "; ".join(f"{k}: {v}" for k, v in sorted(by.items())) + ")_"]
    return "\n".join(L) + "\n"


def llm_brief(brief, url, model, chat=None, env=None, use_skills=True, max_calls=2, num_ctx=8192):
    """Runs Task 1: the LLM reads the brief (and may call tech_brief / lessons_lookup), the script validates. -> {"clean", "dropped", "added", "provenance", "calls", "ms", "tokens"}.
    Any failure leaves the page with script facts and checks only (provenance script)."""
    import llm
    import skills as SK
    from decisions import est_tokens
    env = env or SK.SkillEnv(card={}, brief=brief, tech=brief["tech_id"])
    env.brief = brief
    user = json.dumps(dict({k: brief[k] for k in ("task", "tech_id", "facts", "checks", "tests", "lessons")}, language="English: write every statement, question and the summary as short English sentences"),
                      ensure_ascii=False, separators=(",", ":"))
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    if est_tokens(SYSTEM + user) + 1500 > 0.85 * num_ctx:
        return {"clean": None, "dropped": [], "added": [c["id"] for c in brief["checks"] if c["status"] == "error"], "provenance": "script", "reason": "context budget", "calls": [], "ms": 0, "tokens": {}}
    try:
        if use_skills:
            out = llm.run_tool_loop(url, model, msgs, SK.specs(SK.DECISION_SKILLS["TECH"]), lambda n, a: SK.call(env, n, a), max_calls=max_calls, chat=chat, num_ctx=num_ctx,
                                    num_predict=1500, final_schema=REPLY_SCHEMA)
        else:
            r = (chat or llm.chat_message)(url, model, msgs, tools=None, fmt=REPLY_SCHEMA, num_predict=1500, num_ctx=num_ctx)
            out = {"text": r["text"], "calls": [], "ms": r.get("ms"), "tokens": {"prompt": r.get("prompt_tokens"), "output": r.get("output_tokens")}}
        try:
            rep = llm.parse_json(out["text"])
        except Exception:   # a cut or broken reply: one repair ask without tools, JSON schema enforced
            r = (chat or llm.chat_message)(url, model, msgs + [{"role": "user", "content": "Reply with the final JSON answer only, short."}], tools=None, fmt=REPLY_SCHEMA, num_predict=1500, num_ctx=num_ctx)
            rep = llm.parse_json(r["text"])
    except Exception as e:
        return {"clean": None, "dropped": [], "added": [c["id"] for c in brief["checks"] if c["status"] == "error"], "provenance": "script", "reason": f"{type(e).__name__}: {e}"[:160],
                "calls": [], "ms": 0, "tokens": {}}
    clean, dropped, added = validate_reply(rep, brief)
    return {"clean": clean, "dropped": dropped, "added": added, "provenance": "llm", "calls": [{"name": c["name"], "args": c["args"]} for c in out["calls"]], "ms": out.get("ms"), "tokens": out.get("tokens")}
