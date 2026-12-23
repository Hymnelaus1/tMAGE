"""Skills: existing script functions exposed to the local LLM as tool calls (docs/62 decision field, user decision 2026-12-22).

Every skill WRAPS a function that already exists in the engine (methods, guards, diagnose, topo, cardgen records); no physics is re-implemented here.
A skill takes ids/names only (test id, candidate id, pin name), returns a deterministic JSON dict (floats rounded to 5 significant digits) and cites its source.
The LLM never sends a number that a script then uses; it calls a skill to get evidence, then picks a menu id (engine/decisions.py).

SkillEnv carries what a skill needs: the card, the run folder, the agent (HSPICE runner, optional), saved failure messages, the user-given values.
Skills that run HSPICE (`hspice=True`) are cached per run by (name, args) and counted against the per-decision call limit by the caller (decisions.Decider).
Retrieval of lessons (docs/62 (d)): keyword score, at most 3, no embeddings; process lessons (`llm: false`) are never offered.
"""
import json
import os
import re
from pathlib import Path

import casebase as CB
import guards as G
import methods as M

ROOT = Path(__file__).resolve().parent.parent
LESSONS = ROOT / "knowledge" / "llm_memory" / "lessons.json"
MAX_LESSONS = 3
SRC_VCM = M.SAFE_VCM_SRC
SRC_SLEW_MILLER = "Allen & Holberg 2e Sec. 6.3 (SR = I5/Cc); Sansen Analog Design Essentials Ch.7 (symmetrical OTA); Razavi 2e Sec. 9.2 p.350-351 (telescopic)"
SRC_SAT = "Gray, Hurst, Lewis, Meyer 4e p.483 (100 mV warn level); 50 mV block level: deneysel (kaynak yok)"
SRC_LIMIT = "Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36 (SR = I/C); band 0.90-1.20: deneysel (docs/47)"


def rnd(x, n=5):
    """Floats to n significant digits so that a skill result is byte-stable."""
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, float):
        return float(f"{x:.{n}g}")
    if isinstance(x, dict):
        return {k: rnd(v, n) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [rnd(v, n) for v in x]
    return x


# ================================================================== lessons (docs/62 (d))
def load_lessons(path=None):
    """Lessons the LLM may be offered: the ones with keys and without `llm: false` (process lessons such as L16 stay out)."""
    return [l for l in json.loads(Path(path or LESSONS).read_text()) if l.get("keys") and l.get("llm", True)]


def retrieve(text, topology=None, tech=None, lessons=None, n=MAX_LESSONS):
    """Score = 3 per key found in `text` (case-insensitive substring) + 2 when applies_to has the topology or 'all' + 1 when tech has the tech id or any/all.
    A lesson with no key hit is never offered. Top n, tie: higher id first (newer). -> compact lessons [{id, trigger, action, source}]. docs/62 (d)."""
    t = (text or "").lower()
    topo = str(topology or "").lower().replace("auto:", "")
    scored = []
    for l in lessons if lessons is not None else load_lessons():
        hits = sum(1 for k in l["keys"] if k.lower() in t)
        if not hits:
            continue
        ap = [str(a).lower() for a in l.get("applies_to") or []]
        tt = [str(a).lower() for a in l.get("tech") or []]
        s = 3 * hits + (2 if ("all" in ap or any(a and a in topo for a in ap) or _topo_alias(topo) in ap) else 0) + (1 if (tech and (str(tech).lower() in tt or "any" in tt or "all" in tt)) else 0)
        scored.append((s, l["id"], l))
    scored.sort(key=lambda x: (-x[0], [-ord(c) for c in x[1]]))
    return [{"id": l["id"], "trigger": l["trigger"][:170], "action": l["action"][:210], "source": str(l.get("source", ""))[:90]} for _, _, l in scored[:n]]


def _topo_alias(topo):
    for k, v in (("two_stage", "tso"), ("folded", "fco"), ("telescopic", "tel"), ("symmetrical", "sym"), ("single_stage", "da")):
        if k in topo:
            return v
    return topo


# ================================================================== environment
class SkillEnv:
    """card: the circuit card dict; run: run folder (Path) or None; wd: HSPICE work dir; agent: engine.agent.Agent or None (no HSPICE skills then);
    messages: saved failure/warning texts (D4, lessons); tech: tech id; user_given: {name: value} the user gave (vl, vh, vcm, bias pins, temp...);
    bias_tables: {pin: [candidate rows]} recorded by the card search; diag_ctx: diagnose ctx or None; techbrief: brief dict or None."""

    def __init__(self, card=None, run=None, wd=None, agent=None, messages=None, tech=None, user_given=None, bias_tables=None, diag_ctx=None, brief=None, rec_menu=None):
        self.card = card or {}
        self.run = Path(run) if run else None
        self.wd = Path(wd) if wd else None
        self.agent = agent
        self.messages = list(messages or [])
        self.tech = tech or (self.card.get("auto") or {}).get("technology")
        self.user_given = dict(user_given or {})
        self.bias_tables = bias_tables or {}
        self.diag_ctx = diag_ctx
        self.brief = brief
        self.rec_menu = rec_menu   # engine/recommend.py build_menu result (decision R1)
        self.cache = {}          # (skill, args json) -> result; HSPICE results are cached per run
        self.cands = {}          # decision -> {candidate id: params}, filled by the menu builders and the skills
        self.log = []            # every skill call of the run: {"name","args","cached","hspice"}

    @property
    def topology(self):
        return self.card.get("topology")


# ================================================================== menu builders (shared by the skills and by engine/decisions.py)
def vcm_given(card, user_given=None):
    """The user's VCM, else None: card.auto.vcm_source == "user" (methods.user_vcm) or an explicit user_given entry."""
    if user_given and user_given.get("vcm") is not None:
        return float(user_given["vcm"])
    return M.user_vcm(card)


def vcm_points(env):
    """D5 menu rows: the 5 plateau-probe points around the script's VCM (guards.probe_points, clipped to the saturated tracking range), each with its place in the
    ICMR and whether it lies inside the safe range (VCM_MARGIN). With an agent the HSPICE scan adds gain and saturation margin per point (cached)."""
    card = env.card
    base = float(M.suggestions(card)["vcm"])
    lo, hi = card.get("icmr") or (None, None)
    slo, shi = M._vcm_script_range(card)
    pts = []
    for k, v in enumerate(G.probe_points(base, card)):
        row = {"id": f"p{k + 1}", "vcm": v, "default": abs(v - round(base, 4)) < 1e-9,
               "icmr_pos": None if lo is None or hi is None or hi == lo else round((v - lo) / (hi - lo), 3), "inside_safe_range": slo - 1e-9 <= v <= shi + 1e-9}
        pts.append(row)
    if env.agent is not None and env.wd is not None:
        key = ("vcm_scan", round(base, 4))
        if key not in env.cache:
            env.cache[key] = env.agent.vcm_scan(env.wd, base)
        scan = {round(r["vcm"], 4): r for r in env.cache[key]}
        for row in pts:
            r = scan.get(round(row["vcm"], 4))
            if r:
                row.update(gain_db=r.get("gain"), worst_margin_mV=r.get("margin_mV"), saturated=r.get("saturated"))
    env.cands["D5"] = {r["id"]: {"vcm": r["vcm"]} for r in pts}
    return pts


def slew_options(env):
    """D3 menu rows: up to 3 script-computed steps inside the window (+ the script default when it equals none of them).
    full = the window edges; small = vcm +- h with h = 3.54*max(Vov_in, 0.075 V) (methods.slew_bounds, tso) or the smallest legal step; mid = halfway between small and full.
    Each row: vl, vh, step, predicted limit I_tail/C_out,tot when the time scales are known. Window = methods.slew_bounds (None for DA: only the default exists)."""
    card = env.card
    s = M.suggestions(card)
    dflt = (round(s["vl"], 3), round(s["vh"], 3))
    sb = M.slew_bounds(card)
    rows = []
    if sb is not None:
        vcm, lo, hi = sb["vcm"], sb["vl_min"], sb["vh_max"]
        ms = M.min_step(card)
        h_small = sb["h"] if sb.get("h") else ms / 2
        small = (round(max(lo, vcm - h_small), 3), round(min(hi, vcm + h_small), 3))
        full = (round(lo, 3), round(hi, 3))
        mid = (round(0.5 * (small[0] + full[0]), 3), round(0.5 * (small[1] + full[1]), 3))
        for i, (nm, st) in enumerate((("full", full), ("mid", mid), ("small", small))):
            if st[1] - st[0] >= ms - 1e-9:
                rows.append({"id": nm, "vl": st[0], "vh": st[1]})
    lim = None
    if env.agent is not None and env.wd is not None:
        try:
            ts = env.agent.scales(env.wd, 0.5 * (dflt[0] + dflt[1]))
            if ts and ts.get("c_out") and ts.get("i_tail"):
                lim = abs(ts["i_tail"]) / ts["c_out"] / 1e6
        except Exception:
            lim = None
    out, seen = [], {}
    for r in rows:
        key = (r["vl"], r["vh"])
        if key in seen:
            continue
        seen[key] = r
        out.append(r)
    dflt_row = seen.get(dflt)
    if dflt_row is None:
        dflt_row = {"id": "default", "vl": dflt[0], "vh": dflt[1]}
        out.insert(0, dflt_row)
    dflt_row["default"] = True
    for r in out:
        r["step_V"] = round(r["vh"] - r["vl"], 3)
        r["limit_V_per_us"] = None if lim is None else rnd(lim)   # I_tail/C_out,tot of the follower at mid step; same for every option (the step changes the edge window, not the limit)
    env.cands["D3"] = {r["id"]: {"vl": r["vl"], "vh": r["vh"]} for r in out}
    return out, sb


# ================================================================== skills
def _card_summary(env, a):
    c, b = env.card, env.card.get("bias") or {}
    au = c.get("auto") or {}
    bs = c.get("bias_source") or {}
    bias = []
    for p, r in (c.get("roles") or {}).items():
        if r == "bias_current":
            v = M.ibias_of(c, p)
            bias.append({"pin": p, "kind": "current", "value_uA": None if not isinstance(v, (int, float)) else v * 1e6,
                         "origin": "user" if (bs.get(p) == "user" or p in env.user_given) else "script"})
        elif r == "bias_voltage":
            v = M._bias_v(c, p)
            bias.append({"pin": p, "kind": "voltage", "value_V": v, "origin": "user" if (bs.get(p) == "user" or p in env.user_given) else "script"})
    uv = vcm_given(c, env.user_given)
    return {"topology": c.get("topology"), "type": M._topo_type(c), "subckt": c.get("subckt"), "tech": env.tech,
            "pins_roles": {p: (c.get("roles") or {}).get(p) for p in c.get("pins", [])},
            "icmr_V": c.get("icmr"), "out_range_V": c.get("out_range"), "vdd": b.get("vdd"), "cl_F": b.get("cl"),
            "vcm": {"value_V": b.get("vcm"), "origin": "user" if uv is not None else "script", "source": au.get("vcm_source")},
            "bias": bias, "confidence": (au.get("confidence") or {}).get("overall"), "source": "circuit card (cardgen/autocard)"}


def _vcm_candidates(env, a):
    uv = vcm_given(env.card, env.user_given)
    if uv is not None:
        return {"user_given": True, "vcm_V": uv, "note": "the user gave this VCM; it is final, there is no menu", "source": SRC_VCM}
    pts = vcm_points(env)
    slo, shi = M._vcm_script_range(env.card)
    return {"points": pts, "safe_range_V": [slo, shi], "margin_rule": f"VCM_MARGIN = {M.VCM_MARGIN} of the ICMR width on each side", "source": SRC_VCM,
            "note": "gain_db / worst_margin_mV / saturated are measured by HSPICE ac_loop at each point when available; saturated means every signal device has at least 50 mV (VDS-VDSAT)"}


def _slew_window(env, a):
    ug = {k: env.user_given[k] for k in ("vl", "vh") if k in env.user_given}
    if ug:
        return {"user_given": True, "step": ug, "note": "the user gave the step levels; final, there is no menu", "source": "user"}
    rows, sb = slew_options(env)
    win = None if sb is None else {"vl_min": sb["vl_min"], "vh_max": sb["vh_max"], "mode": sb["mode"], "half_step_h_V": sb.get("h"), "vov_in_V": sb.get("vov")}
    return {"window": win, "type": M._topo_type(env.card), "options": rows, "source": SRC_SLEW_MILLER + "; " + (sb or {}).get("src", "no window rule for this topology (DA keeps the ICMR step)"),
            "note": "limit_V_per_us = I_tail/C_out,tot from the .op time-scale probe; the measured slew rate must land in 0.90-1.20 of the per-edge limit (" + SRC_LIMIT + ")"}


def _saturation_check(env, a):
    dec, cid = a.get("decision"), a.get("candidate")
    params = (env.cands.get(dec) or {}).get(cid)
    if params is None:
        return {"error": f"candidate {cid!r} of decision {dec!r} is not on the menu; call the candidate skill first", "known": sorted((env.cands.get(dec) or {}))}
    if env.agent is None or env.wd is None:
        return {"error": "no HSPICE runner in this context; the script will run the check itself on your pick"}
    if dec == "D5":
        r = {x["vcm"]: x for x in env.agent.vcm_scan(env.wd, float(M.suggestions(env.card)["vcm"]))}.get(round(params["vcm"], 4))
        if r is None:
            r = env.agent.vcm_scan(env.wd, params["vcm"])[0]
        m = r.get("margin_mV")
        return {"decision": dec, "candidate": cid, "vcm_V": params["vcm"], "gain_db": r.get("gain"), "worst_margin_mV": m,
                "status": "unknown" if m is None else ("fail" if m < G.MARGIN_MIN * 1e3 else ("warn" if m < G.MARGIN_GRAY * 1e3 else "ok")),
                "rule": "fail below 50 mV, warn below 100 mV of VDS-VDSAT", "source": SRC_SAT}
    if dec == "D3":
        r = env.agent.step_check(env.wd, params["vl"], params["vh"])
        r.update(decision=dec, candidate=cid, rule="fail below 50 mV, warn below 100 mV; slew ratio band 0.90-1.20; pair_steer at most STEER_MAX", source=SRC_SAT + "; " + SRC_LIMIT)
        return r
    return {"error": f"saturation_check supports D3 and D5, not {dec!r}"}


def _bias_candidates(env, a):
    pin = a.get("pin")
    roles = env.card.get("roles") or {}
    if pin not in roles or roles[pin] not in ("bias_voltage", "bias_current"):
        return {"error": f"{pin!r} is not a bias pin of this circuit", "bias_pins": [p for p, r in roles.items() if r in ("bias_voltage", "bias_current")]}
    if pin in env.user_given or (env.card.get("bias_source") or {}).get(pin) == "user":
        return {"user_given": True, "pin": pin, "note": "the user gave this bias value; it is final, there is no menu"}
    rows = bias_rows(env, pin)
    return {"pin": pin, "candidates": rows, "source": "cardgen.search_bias / search_ibias and the fine passes (empirical, deneysel: no book value); saturation per candidate from the VCM sweep",
            "note": "ok = every signal device saturated at some VCM; width = ICMR width at that value; vov = bias-device Vov"}


def bias_rows(env, pin):
    """D2 menu rows for a bias pin the user did not give: up to 3 script candidates from the card search table (best first; row 1 = what the script picked)."""
    tab = [dict(r) for r in env.bias_tables.get(pin, [])]
    rows = []
    for k, r in enumerate(tab[:3]):
        rows.append({"id": f"b{k + 1}", "value": r["value"], "unit": r.get("unit", "V"), "saturated_ok": bool(r.get("ok")), "n_fail": r.get("nfail"),
                     "icmr_width_V": r.get("width"), "vov_V": r.get("vov"), "default": k == 0})
    env.cands["D2:" + str(pin)] = {r["id"]: {"value": r["value"]} for r in rows}
    return rows


def d4_evidence(env, tid):
    """D4 evidence the script computes (engine/d4tables.py): regex default class, message flags, top cause and its class, supported classes. Same dict for the skill and the D4 envelope."""
    import decisions as DC
    import d4tables as T
    msg = " | ".join(env.messages)
    ranking = []
    ctx = env.diag_ctx
    if ctx is not None:
        import diagnose as D
        blocks = [b for b in D.build_menus(ctx) if tid in b["tests"] or (tid in (None, "run") and "run" in b["tests"])]
        if blocks:
            ranking = list(blocks[0]["ranking"][:4])
    return T.evidence(msg, DC.script_class(msg), ranking)


def _diagnose_rank(env, a):
    tid = a.get("test_id")
    ctx = env.diag_ctx
    ev = d4_evidence(env, tid)
    note = "class_by_cause and message_flags are the script's mapping to the D4 classes; script_class is the regex default; class_support lists the classes that have script evidence. Do not translate causes yourself."
    if ctx is None:
        return dict(ev, test_id=tid, blocks=[], note="no run data for a cause ranking in this context; the message flags and the regex default class are all the script has. " + note)
    import diagnose as D
    import d4tables as T
    blocks = [b for b in D.build_menus(ctx) if tid in b["tests"] or (tid in (None, "run") and "run" in b["tests"])]
    if not blocks:
        return dict(ev, test_id=tid, blocks=[], note="the script found no failure group for this test. " + note)
    out = []
    for b in blocks[:2]:
        by = {c["id"]: c for c in b["menu"]}
        out.append({"group": b["group"], "kind": b["kind"], "tests": b["tests"],
                    "ranking": [{"cause": cid, "class": T.CAUSE_CLASS.get(cid), "title": by[cid].get("title"), "eligible": by[cid]["eligible"],
                                 "evidence": {k: v for k, v in by[cid]["evidence"].items() if k != "first_error"}, "source": by[cid].get("source")} for cid in b["ranking"][:4]]})
    return dict(ev, test_id=tid, blocks=out, source="engine/diagnose.py script ranking; cause -> class table engine/d4tables.py (deneysel)", note=note)


def _lessons_lookup(env, a):
    text = " ".join(env.messages) + " " + str(a.get("symptom") or "") + " " + str(a.get("decision") or "")
    got = retrieve(text, env.topology, env.tech)
    return {"lessons": got, "note": "keyword retrieval by the script, at most 3; cite the lesson ids you use", "source": "knowledge/llm_memory/lessons.json"}


def similar_runs_result(env, check, cause=None, topology=None, pdk=None):
    """Old runs most like this situation (engine/casebase.py): top 3 by the script's structured match score, never the current circuit, never holdout rows when TMAGE_HOLDOUT=1.
    -> {"cases": [{"case_id", "score", "line"}], "note", "source"}. Also the entry point of the R1 recommendations (same result, same hold-out). Switch: TMAGE_SIMRUNS=0 -> cases = []."""
    src = "knowledge/llm_memory/cases.jsonl (built from old runs by engine/casebase.py; old runs are history, not facts about this circuit)"
    if not CB.enabled():
        return {"cases": [], "note": "similar_runs is switched off (TMAGE_SIMRUNS=0)", "source": src}
    cur_id, cur_sha = CB.identity(env.run)
    if cause is None and env.diag_ctx is not None and check:
        try:
            cause = (d4_evidence(env, check).get("class_by_cause") or [{}])[0].get("cause")
        except Exception:
            cause = None
    got = CB.query(topology or env.topology, pdk or env.tech, check, cause, cur_id=cur_id, cur_sha=cur_sha)
    return {"cases": [{"case_id": r["case_id"], "score": sc, "line": CB.line(sc, r)} for sc, r in got],
            "note": "script-ranked by exact matches (topology, pdk, check, cause); cite the case_id you use in cites; an old case is advice, not proof, and does not change a user value or a menu", "source": src}


def _similar_runs(env, a):
    return similar_runs_result(env, a.get("check"), a.get("cause"), a.get("topology"), a.get("pdk"))


def _tech_brief(env, a):
    if env.brief is None:
        return {"error": "no tech brief was built for this run"}
    return {"facts": [{k: f[k] for k in ("id", "value", "unit") if k in f} for f in env.brief["facts"]], "checks": [{k: c[k] for k in ("id", "name", "status", "detail")} for c in env.brief["checks"]],
            "source": "engine/techbrief.py (config/tech record + netlist facts)"}


def _fix_candidates(env, a):
    import recommend as R
    if env.rec_menu is None:
        return {"error": "no recommendation menu was built for this run"}
    return R.fix_candidates(env.rec_menu, a.get("item_id"))


SKILLS = {}


def _reg(name, description, parameters, fn, hspice=False):
    SKILLS[name] = {"name": name, "description": description, "parameters": {"type": "object", "properties": parameters, "required": [k for k, v in parameters.items() if not v.get("optional")],
                    "additionalProperties": False}, "fn": fn, "hspice": hspice}


_reg("card_summary", "Facts of the circuit card: topology, pin roles, input common-mode range (ICMR), output range, VDD, load, bias values and whether each one came from the user or from the script search, and the card's confidence. "
     "Use it first when you need to know what the circuit is. Rule: pins and values the user gave are final. Source: the card built by cardgen/autocard from the user's netlist and pin map. "
     "Assumes the card is right; breaks when confidence is low (then say ask_user).", {}, _card_summary)
_reg("vcm_candidates", "Common-mode input voltage (VCM) menu for D5: the script's 5 probe points around its VCM, each with the place in the ICMR, whether it lies in the safe range, and with HSPICE the open-loop gain and the worst "
     "saturation margin (VDS-VDSAT) of the signal devices. Safe range = ICMR shrunk by 10 % per side (Allen & Holberg 2e Sec. 5.2 p.186; the 10 % is deneysel). Call it before you pick a VCM id. "
     "If the user gave a VCM the result says user_given and there is nothing to pick. Breaks when the gain differs by less than the 3 dB plateau tolerance (then the default is as good).", {}, _vcm_candidates, hspice=True)
_reg("slew_window", "Step menu for D3: the legal window of the slew-test step (input range, output range and rails), and up to 3 script-computed steps full / mid / small inside it, with the step size and the predicted current "
     "limit I_tail/C_out,tot. Rule: a follower's input equals its output, so both levels stay inside the window; the step must be large enough to switch the input pair fully (pair_steer) so that the slew rate sits in "
     "0.90-1.20 of the limit. Sources: Allen & Holberg 2e Sec. 6.3 (Miller OTA, SR = I5/Cc), Sansen Ch.7 (symmetrical OTA), Razavi 2e Sec. 9.2 p.350-351 (telescopic). Call it before you pick a step id.", {}, _slew_window, hspice=True)
_reg("saturation_check", "Runs the script's .op check at ONE menu candidate and returns, per signal device, VDS-VDSAT: fail below 50 mV, warn below 100 mV (Gray, Hurst, Lewis, Meyer 4e p.483 for the 100 mV level; 50 mV is "
     "deneysel). For a slew step it also returns the slew ratio per edge, pair_steer and the guard problems. Call it for the candidate you intend to pick; a failing candidate will be rejected by the script anyway.",
     {"decision": {"type": "string", "enum": ["D3", "D5"]}, "candidate": {"type": "string", "description": "menu candidate id such as p2, full, mid, small"}}, _saturation_check, hspice=True)
_reg("bias_candidates", "For a bias pin the USER DID NOT GIVE: up to 3 candidate values from the script's bias search (coarse scan plus fine pass), each with saturation result, ICMR width and bias-device Vov. "
     "Value ranges are empirical (deneysel). If the user gave the pin, the result says user_given and nothing is to be chosen. Pick an id from the candidates only; if no candidate has saturated_ok, answer ask_user.",
     {"pin": {"type": "string", "description": "bias pin name from card_summary"}}, _bias_candidates)
_reg("diagnose_rank", "The script's ranked causes for a failed or warned test, each with the evidence numbers the script computed (margins, ratios, ranges) and a source. Use it to decide the CLASS of a failure. "
     "Each cause comes with its D4 class from the script's table, plus the regex default class (script_class) and whether they agree. Do not translate causes into classes yourself; cite class_support / class_by_cause / message_flags fields to deviate from the default.", {"test_id": {"type": "string"}}, _diagnose_rank)
_reg("lessons_lookup", "Past lessons of this project that match the situation (keyword retrieval by the script, at most 3, with trigger, action and source). Cite lesson ids you use. "
     "Lessons are advice from earlier runs, not facts about this circuit.", {"symptom": {"type": "string", "optional": True, "description": "a phrase copied from the message, optional"},
                                                                         "decision": {"type": "string", "optional": True}}, _lessons_lookup)
_reg("similar_runs", "Old runs with the same kind of failed check on a similar circuit (script-ranked, at most 3, one line each with a case_id; none of the current circuit). "
     "Cite the case_id you use.", {"check": {"type": "string", "description": "test id (tran_slew) or group (sat, slew, rail, hspice)"}, "topology": {"type": "string", "optional": True},
                                  "pdk": {"type": "string", "optional": True}, "cause": {"type": "string", "optional": True, "description": "cause id from diagnose_rank"}}, _similar_runs)
_reg("tech_brief", "The technology facts of the run (config/tech record values and netlist facts, each with an id) and the script checks c1-c8 with status ok/warn/error. Cite fact and check ids. "
     "A fact that is null is unknown; do not fill it. The checks use proposed thresholds with no book source (supply 10 %, temperature 10 C).", {}, _tech_brief)

_reg("fix_candidates", "Fix candidates of ONE open report item (G# diagnosis, W# warning, S1 stop): each fix has an id, text, optional choice ids and a source (book/section/page or empirical). "
     "Use it to pick recommendations; fix ids and choice ids you answer must come from this result.", {"item_id": {"type": "string", "description": "open item id such as G1, W2"}}, _fix_candidates)

_ALL = ("card_summary", "vcm_candidates", "slew_window", "saturation_check", "bias_candidates", "diagnose_rank", "lessons_lookup", "similar_runs", "tech_brief", "fix_candidates")
DECISION_SKILLS = {"D1": ("card_summary", "lessons_lookup", "tech_brief"), "D2": ("card_summary", "bias_candidates", "lessons_lookup"),
                   "D3": ("card_summary", "slew_window", "saturation_check", "lessons_lookup"), "D4": ("diagnose_rank", "lessons_lookup", "similar_runs", "tech_brief"),
                   "D5": ("card_summary", "vcm_candidates", "saturation_check", "lessons_lookup"), "TECH": ("tech_brief", "lessons_lookup"), "R1": ("fix_candidates", "lessons_lookup", "similar_runs")}


# Task 1: the skill(s) the script runs itself before the LLM call of each decision (same call the LLM would make); results go to evidence.skills
UPFRONT = {"D1": ("card_summary",), "D2": ("bias_candidates",), "D3": ("slew_window",), "D4": ("diagnose_rank", "similar_runs"), "D5": ("vcm_candidates",)}


def _sim_ok(did):
    """similar_runs is used when TMAGE_SIMRUNS is not 0. D4 additionally needs TMAGE_SIMRUNS_D4=1 (default off): the v5.1 evaluation (docs/69) measured D4 worse with it
    (9/12 in all 3 repeats, rejected 1-2, against 10/12 and 0 without it), so the case base serves the R1 recommendations only unless the switch is set."""
    if not CB.enabled():
        return False
    return did != "D4" or os.environ.get("TMAGE_SIMRUNS_D4") == "1"


def upfront_names(did):
    """Up-front skills of a decision; similar_runs drops out when TMAGE_SIMRUNS=0, and for D4 unless TMAGE_SIMRUNS_D4=1."""
    return tuple(n for n in UPFRONT.get(did, ()) if n != "similar_runs" or _sim_ok(did))


def decision_skills(did):
    return tuple(n for n in DECISION_SKILLS.get(did, ()) if n != "similar_runs" or _sim_ok(did))


def specs(names):
    return [{k: SKILLS[n][k] for k in ("name", "description", "parameters")} for n in names]


def check_args(name, args):
    """Argument check against the skill's schema: unknown keys, missing required ones, enum and type. -> error text or None."""
    sch = SKILLS[name]["parameters"]
    props = sch["properties"]
    if not isinstance(args, dict):
        return "arguments must be an object"
    for k in args:
        if k not in props:
            return f"unknown argument {k!r}; allowed: {sorted(props)}"
    for k in sch["required"]:
        if k not in args:
            return f"missing argument {k!r}"
    for k, v in args.items():
        if props[k].get("type") == "string" and not isinstance(v, str):
            return f"argument {k!r} must be a string id, not a number"
        if "enum" in props[k] and v not in props[k]["enum"]:
            return f"argument {k!r} must be one of {props[k]['enum']}"
    return None


def call(env, name, args=None):
    """Runs a skill. Unknown name or bad arguments give an error result (never an exception). HSPICE results are cached per run. The call is logged in env.log."""
    args = args or {}
    if name not in SKILLS:
        return {"error": f"unknown skill {name!r}", "skills": sorted(SKILLS)}
    ignored = []
    if isinstance(args, dict):   # qwen3:8b copies evidence keys into the arguments (seen in the SAED90 run): unknown keys are dropped and named, not an error
        ignored = sorted(k for k in args if k not in SKILLS[name]["parameters"]["properties"])
        args = {k: v for k, v in args.items() if k not in ignored}
    bad = check_args(name, args)
    if bad:
        return {"error": bad}
    key = (name, json.dumps(args, sort_keys=True))
    cached = key in env.cache
    if not cached:
        try:
            env.cache[key] = rnd(SKILLS[name]["fn"](env, args))
        except Exception as e:
            env.cache[key] = {"error": f"{type(e).__name__}: {e}"[:300]}
    env.log.append({"name": name, "args": args, "cached": cached, "hspice": SKILLS[name]["hspice"]})
    res = env.cache[key]
    return dict(res, ignored_arguments=ignored) if ignored and isinstance(res, dict) else res


SYSTEM_SKILLS_TEXT = {n: SKILLS[n]["description"].split(". ")[0] + "." for n in _ALL}
