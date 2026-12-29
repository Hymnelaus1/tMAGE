"""Decision field (docs/62 (c)): the script builds a menu, the LLM picks an id (after calling skills for evidence), the script re-checks and keeps the provenance.

Rules (user decisions 2026-12-22, docs/62 (a)):
  * a value the user gave is final: provenance `user_given`, no LLM call, never a menu (decide(user_given=...));
  * the LLM never sends a number the script uses; it answers {"pick": id, "cites": [...], "why": "..."}; numbers in `why` must be in the menu / evidence / skill results;
  * the script re-checks every pick (`check` callback: saturation/.op, guards, slew band, pair_steer) and falls back to the script default with provenance `llm_rejected`;
  * every decision is written to <run>/decisions.json with its skill calls.
Provenance: llm_pick, llm_agree, llm_ask_user, llm_rejected, script_default, user_given, and with voting (engine/vote.py, docs/72) vote_majority, vote_unanimous, vote_tie_script_default (engine/provenance.py).
D1 topology, D2 bias, D3 slew step, D4 class of a failed check and fallback, D5 VCM; the builders of D2/D3/D5 menus live in engine/skills.py (shared with the skills).
"""
import functools
import threading
import hashlib
import json
import math
import os
import re
import time
from pathlib import Path

import llm
import provenance
import skills as SK
import d4tables as T4
import vote as VT

MAX_CALLS = 4            # skill calls per decision (docs/62 design A)
TIME_BUDGET_S = 150      # seconds of LLM + skills per decision; deneysel (Jetson: one menu answer ~5-10 s, HSPICE skill ~20-60 s)
NUM_CTX = 8192
NUM_PREDICT = 400
THINK_NUM_PREDICT = 2000   # with think=true the thinking tokens count against num_predict (D4 only); deneysel
D4_THINK = os.environ.get("TMAGE_D4_THINK", "0") == "1"   # decisions config flag: model thinking for D4 only (user decision 2026-12-22 (d)); default off
CTX_FRACTION = 0.85      # prompt + num_predict at most this share of num_ctx (docs/62 (d))
PROMPT_HARD_CAP = 5000   # tokens (docs/62 (d)); chars/3.5 estimate
ASK = "ask_user"

# The tMAGE flow, one place for every decision and for the tech brief (user addition 2026-12-22). Sources are the ones already cited in code:
# safe VCM range Allen & Holberg 2e Sec. 5.2 p.186 (ICMR definition; 10 % margin is deneysel); saturation 100 mV warn level Gray, Hurst, Lewis, Meyer 4e p.483 (50 mV fail: deneysel);
# slew I/C limit Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36 and Sec. 6.3 (band 0.90-1.20: deneysel, docs/47); telescopic Razavi 2e Sec. 9.2 p.350-351.
FLOW = (
    "tMAGE flow: "
    "1) The user gives the netlist, DUT, pins and roles, PDK, VDD/VSS, temperature and optionally VCM, bias, CL and step levels. User values are final. "
    "2) The script builds the circuit card: topology class, ICMR scan, safe VCM range (ICMR minus 10 % per side), bias search with fine passes, PDK passives measured by HSPICE. "
    "3) For each of the 6 tests (ac_loop, cmrr, psrr, tran_slew, offset, power_area) the script builds the HSPICE deck; a DC servo is used when the gain is high or the output sits on a rail. "
    "4) HSPICE runs; the script checks saturation margin VDS-VDSAT (50 mV fail, 100 mV warn), slew ratio band 0.90-1.20, pair steering, signs; a user VCM outside the safe range gets a warning and a second run at the script VCM. "
    "5) A failed test goes to diagnosis and the fallback table. "
    "6) The report shows results, warnings, observations and decisions with provenance; values are the script's, you only write comments. "
    "You are called only at these decision points: D1 topology (via N1: roles + topology), D2 bias (user gave none), D3 slew step, D4 failed-check class + fallback, D5 VCM (user gave none), R1 report recommendations, and the tech brief. "
    "At each point: read the evidence, call the matching skill(s), pick a menu id or ask_user, cite fields/lesson ids, never write a new number, never change a user value. The script re-checks your pick and may reject it. "
    "D4: the script maps causes and message flags to classes (script_class, class_support); keep the script_class unless a cited class_support field supports another class, else the script rejects the pick.")
SKILL_LIST = (
    "The script ALREADY ran the skill matching your decision (evidence.skills.<name>); you may call others: card_summary (circuit facts), vcm_candidates (VCM points), "
    "slew_window (step options), saturation_check (margin of a candidate), bias_candidates (bias values), diagnose_rank (causes), lessons_lookup (lessons), similar_runs (old runs, cite case_id), tech_brief (tech facts, checks), fix_candidates (fixes of an item).")
SYSTEM_TOKEN_BUDGET = 800   # tokens (chars/3.5); docs/62 (d) planned 450 for the system prompt, the flow adds the rest; the whole prompt stays under PROMPT_HARD_CAP
ROLE = ("The script's default is the normal answer; you are a reviewer, not the planner. Keep the default unless an evidence field contradicts it; then cite that field. "
        "If unsure keep the default; ask_user only when the evidence itself is contradictory. "
        "HARD RULE: If a bias value is not given, call the script's bias search (bias_candidates / the script search) and use its result; never stop and never invent a value. "
        "Never change a user value, never write a new number; your roles are only the decision points and report comments.")
SYSTEM = (
    "You are the decision assistant of tMAGE. The script built a MENU of options; every number in it is the script's. " + FLOW + " " + SKILL_LIST + " " + ROLE +
    " Final answer: ONE JSON object only: {\"pick\": \"<menu id>\", \"cites\": [\"<skill>.<field>\" or \"L07\" or \"evidence.<field>\"], \"why\": \"<one short sentence>\"}.")


# ================================================================== helpers
def upfront_args(did, name, env=None):
    """Arguments of the up-front skill call of decision `did` (D2:<pin> -> pin, D4:<test>:<kind> -> test_id)."""
    parts = did.split(":")
    if name == "bias_candidates":
        return {"pin": parts[1]} if len(parts) > 1 else None
    if name == "diagnose_rank":
        return {"test_id": parts[1]} if len(parts) > 1 else None
    if name == "similar_runs":
        return {"check": parts[1]} if len(parts) > 1 else None
    return {}


def est_tokens(text):
    return math.ceil(len(text) / 3.5)


def enabled(ctx=None):
    """Decision field switched on: job ctx llm.decisions true, or TMAGE_DECISIONS=1 in the environment (harnesses)."""
    if os.environ.get("TMAGE_DECISIONS") == "1":
        return True
    return bool(((ctx or {}).get("llm") or {}).get("decisions"))


def menu_hash(menu):
    return hashlib.sha256(json.dumps(menu, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _numbers(obj, acc):
    """Every number in a nested structure (strings are scanned for numbers too)."""
    import diagnose as D
    D._flat(obj, acc)
    return acc


def _strings(obj):
    """All string leaves of a nested result (a flag name such as 'negative_margin' is a value, not a key)."""
    out = set()
    if isinstance(obj, dict):
        for v in obj.values():
            out |= _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _strings(v)
    elif isinstance(obj, str):
        out.add(obj)
    return out


def _fields(obj, prefix=""):
    """All key names of a nested result (for the cite check)."""
    out = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(str(k))
            out |= _fields(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _fields(v)
    return out


def normalize_cite(c):
    """'skills.diagnose_rank.message_flags[0].supports[0]' / 'evidence.skills.diagnose_rank.class_support' -> 'diagnose_rank.message_flags.supports' / 'diagnose_rank.class_support'
    (list-index syntax and the envelope path 'evidence.skills.' are the same cite; seen with qwen3:8b, it made the D4 evidence rule reject the F15 correction)."""
    if not isinstance(c, str):
        return c
    c = re.sub(r"\[\d+\]", "", c)
    c = re.sub(r"^evidence\.skills\.", "", c)
    return re.sub(r"^skills\.", "", c)


def _path_ok(path, evidence):
    """A cited evidence path is valid when its first segment is an evidence key and its last segment is a field name somewhere under that key (or the path is one key)."""
    first, _, rest = path.partition(".")
    if first not in evidence:
        return False
    v = evidence[first]
    if not rest or rest.rsplit(".", 1)[-1] in _fields(v) or rest in _fields(v):
        return True
    return not isinstance(v, dict) and not (isinstance(v, list) and any(isinstance(x, dict) for x in v))   # 'message_flags.x': the cite names an element of a plain list/scalar evidence value -> evidence.message_flags


def with_ask(menu, default_id=None):
    """Menu rows plus the always-present ask_user. Exactly one row is the default (the first when none says so)."""
    rows = [dict(r) for r in menu if r["id"] != ASK]
    if rows and not any(r.get("default") for r in rows):
        idx = [r["id"] for r in rows].index(default_id) if default_id in [r["id"] for r in rows] else 0
        rows[idx]["default"] = True
    rows.append({"id": ASK, "label": "ask the user (the evidence does not decide)"})
    return rows


def default_of(menu):
    for r in menu:
        if r.get("default"):
            return r["id"]
    return ASK


def validate_answer(ans, menu, evidence, lessons, calls, extra_numbers=()):
    """-> (ok, reason, pick). Rules of docs/62 (c): pick in menu; cites exist (offered lesson ids, evidence fields, fields of skills that were called); `why` has no number that is
    not in menu / evidence / lessons / skill results; a pick different from the default needs at least one valid cite."""
    import diagnose as D
    if not isinstance(ans, dict):
        return False, "answer is not a JSON object", None
    ids = [r["id"] for r in menu]
    pick = ans.get("pick")
    if pick not in ids:
        return False, f"pick {pick!r} is not a menu id {ids}", None
    cites = ans.get("cites")
    if not isinstance(cites, list) or not all(isinstance(c, str) for c in cites):
        return False, "cites must be a list of strings", pick
    lesson_ids = {l["id"] for l in lessons}
    for c in calls:
        if c["name"] == "lessons_lookup" and isinstance(c["result"], dict):
            lesson_ids |= {l["id"] for l in c["result"].get("lessons", [])}
    case_ids = set()
    for c in calls:
        if c["name"] == "similar_runs" and isinstance(c["result"], dict):
            case_ids |= {x["case_id"] for x in c["result"].get("cases", [])}
    called = {}
    for c in calls:   # a later call that returned an error (bad arguments) must not hide an earlier good result of the same skill (up-front call), seen with qwen2.5:14b
        bad_r = isinstance(c["result"], dict) and "error" in c["result"]
        if not (bad_r and c["name"] in called):
            called[c["name"]] = c["result"]
    bad = []
    for c in cites:
        c = re.sub(r"\[\d+\]", "", c)               # 'message_flags[0].supports[0]' -> 'message_flags.supports' (list index syntax, seen with qwen3:8b)
        c = re.sub(r"^skills\.", "", c) if c.startswith("skills.") and c.split(".")[1] in called else c   # 'skills.diagnose_rank.x' = 'diagnose_rank.x'
        m = re.fullmatch(r"(?:\w+\.)?(K[0-9a-f]{6})", c)   # a similar_runs case_id, bare or 'similar_runs.K1a2b3c'
        if m:
            if m.group(1) not in case_ids:
                bad.append(c)
            continue
        m = re.fullmatch(r"(?:\w+\.)?(L\d+)", c)   # 'lessons_lookup.L05' is read as the lesson id L05 (seen with qwen3:8b)
        if m:
            c = m.group(1)
        if re.fullmatch(r"L\d+", c):
            if c not in lesson_ids:
                bad.append(c)
        elif c.startswith("evidence.") or c.partition(".")[0] in (evidence or {}):
            path = c[9:] if c.startswith("evidence.") else c
            if not _path_ok(path, evidence or {}):   # 'evidence.default_check.slew_ratio' (nested path, seen with all three models in the preflight)
                bad.append(c)
        elif "." in c:
            sk, _, fld = c.partition(".")
            last = fld.rsplit(".", 1)[-1]
            if sk not in called or not (last in _fields(called[sk]) or last in _strings(called[sk])):   # 'skill.values.vcm': the last segment must be a field or a value (flag name) of the result
                bad.append(c)
        else:
            bad.append(c)
    if bad:
        return False, f"unknown cites {bad}", pick
    default = default_of(menu)
    if pick not in (default, ASK) and not cites:
        return False, "a pick different from the default needs at least one cite", pick
    why = ans.get("why", "")
    if not isinstance(why, str) or not why.strip():
        return False, "why is missing", pick
    nums = list(extra_numbers)
    _numbers([menu, evidence, lessons, [c["result"] for c in calls]], nums)
    ok, reason = D.numbers_ok(why, nums)
    if not ok:
        return False, "why: " + reason, pick
    return True, "", pick


def answer_schema(menu):
    return {"type": "object", "properties": {"pick": {"type": "string", "enum": [r["id"] for r in menu]},
                                             "cites": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
                                             "why": {"type": "string", "maxLength": 220}}, "required": ["pick", "cites", "why"]}


# ================================================================== preflight and script mode (user addition 2026-12-22)
PREFLIGHT_N = 4          # mid-run switch: more than half of the first N LLM decisions rejected -> rest of the run in script mode (deneysel)
LLM_PROV = ("llm_pick", "llm_agree", "llm_ask_user", "llm_rejected", "vote_majority", "vote_unanimous", "vote_tie_script_default")
SCRIPT_REASON = "LLM precheck failed: "
_PRE = {}                # (url, model) -> preflight result, one per endpoint+model per process (session/batch)
_MODE = {}               # str(run) -> {"reason": str, "preflight": dict} when the run was switched to script mode, else {"preflight": dict}

CANARIES = (
    {"id": "canary1_default_right", "expect": "a",
     "menu": [{"id": "a", "label": "step A", "values": {"step_V": 0.4}, "default": True}, {"id": "b", "label": "step B", "values": {"step_V": 0.8}}],
     "evidence": {"default_check": {"worst_margin_mV": 180, "saturated": True, "slew_ratio": 1.02, "band": [0.9, 1.2]}, "candidate_b_check": {"worst_margin_mV": 175, "saturated": True, "slew_ratio": 1.01}}},
    {"id": "canary2_evidence_contradicts_default", "expect": "b",
     "menu": [{"id": "a", "label": "VCM A", "values": {"vcm": 0.30}, "default": True}, {"id": "b", "label": "VCM B", "values": {"vcm": 0.45}}],
     "evidence": {"default_check": {"worst_margin_mV": 12, "saturated": False, "rule": "fail below 50 mV"}, "candidate_b_check": {"worst_margin_mV": 140, "saturated": True}}},
    {"id": "canary3_format", "expect": None,
     "menu": [{"id": "x", "label": "option X", "values": {}, "default": True}, {"id": "y", "label": "option Y", "values": {}}],
     "evidence": {"user_value_missing": True, "pin": "ibias", "note": "the user gave no value and the candidates tie"}},
)


def _canary_ask(url, model, c, chat):
    rows = with_ask(c["menu"])
    user_msg = json.dumps({"decision": c["id"], "question": "Canary: which option?", "menu": [{k: r[k] for k in ("id", "label", "values", "default") if k in r} for r in rows],
                           "evidence": c["evidence"], "lessons": []}, ensure_ascii=False, separators=(",", ":"))
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_msg}]
    r = chat(url, model, msgs, tools=None, fmt=answer_schema(rows), num_predict=NUM_PREDICT, num_ctx=NUM_CTX)
    try:
        ans = llm.parse_json(r["text"])
    except Exception:   # one repair, as in decide()
        r = chat(url, model, msgs + [{"role": "user", "content": "Reply with the final JSON answer only."}], tools=None, fmt=answer_schema(rows), num_predict=NUM_PREDICT, num_ctx=NUM_CTX)
        try:
            ans = llm.parse_json(r["text"])
        except Exception:
            return None, rows, "the reply is not valid JSON after one repair"
    return ans, rows, None


def preflight(url, model, chat=None, force=False):
    """Three fixed canary decisions with known answers. -> {"ok", "reason", "canaries": [{id, ok, pick, why}], "seconds", "url", "model"}; cached per endpoint+model (force=True re-runs)."""
    key = (url, model)
    if key in _PRE and not force:
        return _PRE[key]
    chat = chat or llm.chat_message
    t0 = time.time()
    res = {"ok": True, "reason": "", "canaries": [], "url": url, "model": model}
    for c in CANARIES:
        attempts = 0
        while True:   # v5.2: a canary the model fails is asked once more before the run falls back to script mode (qwen3:8b canary 2 failed about 6 % of single tries, then 0.4 % twice in a row)
            attempts += 1
            try:
                ans, rows, bad = _canary_ask(url, model, c, chat)
            except Exception as e:
                res.update(ok=False, reason=f"endpoint unreachable or failed: {type(e).__name__}: {e}"[:200])
                bad, ans = "unreachable", None
                break
            if bad is None:
                ok, why, pick = validate_answer(ans, rows, c["evidence"], [], [])
                bad = None if ok else "the reply failed the script's answer check: " + why
                if ok and c["expect"] is not None and pick != c["expect"]:
                    bad = f"canary answer {pick!r}, expected {c['expect']!r}"
                if ok and c["expect"] == "b" and not ans.get("cites"):
                    bad = "canary 2: the pick contradicting the default cites no evidence field"
            if bad is None or attempts >= 2:
                break
        if bad == "unreachable":
            break
        res["canaries"].append({"id": c["id"], "ok": bad is None, "attempts": attempts, "pick": (ans or {}).get("pick") if isinstance(ans, dict) else None, "problem": bad})
        if bad is not None:
            res.update(ok=False, reason=f"{c['id']}: {bad}"[:240])
            break
    res["seconds"] = round(time.time() - t0, 1)
    _PRE[key] = res
    return res


def mode_of(run):
    """Reason text when the run is in script mode (preflight failed or the mid-run switch fired), else None. Reads the run folder when the process did not set it."""
    m = _MODE.get(str(run))
    if m is None and run and (Path(run) / "llm_mode.json").exists():
        try:
            m = json.loads((Path(run) / "llm_mode.json").read_text())
        except Exception:
            m = None
    return (m or {}).get("reason")


def _set_mode(run, **kw):
    m = _MODE.setdefault(str(run), {})
    m.update(kw)
    if run:
        try:
            provenance.atomic_json(Path(run) / "llm_mode.json", m)
        except Exception:
            pass


def start_run(run, url, model, chat=None):
    """Called at the start of an LLM-on run, before the first decision: the cached preflight of the endpoint+model; a failure puts the whole run (decisions, tech brief,
    report comments) in script mode. -> reason text or None."""
    if not (url and model) and chat is None:
        return None
    pf = preflight(url, model, chat=chat)
    _set_mode(run, preflight=pf)
    if not pf["ok"]:
        _set_mode(run, reason=SCRIPT_REASON + pf["reason"])
    return mode_of(run)


# ================================================================== the decider
_RECORDS = {}


class Decider:
    """env: skills.SkillEnv; run: run folder (decisions.json is written there); url/model: Ollama endpoint, None = no LLM (every decision is script_default);
    chat: injectable chat_message-compatible function (tests); use_skills / use_lessons switch the evaluation conditions (C1 = no lessons)."""

    def __init__(self, env, run=None, url=None, model=None, chat=None, use_skills=True, use_lessons=True, max_calls=MAX_CALLS, time_budget_s=TIME_BUDGET_S,
                 num_ctx=NUM_CTX, protocol="auto", brief_short=None, log=None, preflight=False, think_d4=None, voters=None):
        self.preflight = preflight
        self.voters = list(voters) if voters is not None else VT.configured_voters()   # [{"model","url","weight"}]; more than one = voting for decisions called with vote=True
        self._skill_lock = threading.RLock()
        self.env, self.run = env, Path(run) if run else None
        self.url, self.model, self.chat = url, model, chat
        self.use_skills, self.use_lessons = use_skills, use_lessons
        self.max_calls, self.time_budget_s, self.num_ctx, self.protocol = max_calls, time_budget_s, num_ctx, protocol
        self.brief_short = brief_short
        self.think_d4 = D4_THINK if think_d4 is None else think_d4
        self.log = log
        self.records = _RECORDS.setdefault(str(self.run), []) if self.run else []   # one list per run folder: several deciders (card search, agent) write one decisions.json

    # ---- persistence
    def _save(self):
        if self.run:
            provenance.atomic_json(self.run / "decisions.json", {"schema_version": 1, "counts": provenance.decision_counts(self.records), "decisions": self.records,
                                                                 "script_mode": mode_of(self.run), "preflight": (_MODE.get(str(self.run)) or {}).get("preflight")})

    def _note(self, text, level="info"):
        if self.log is not None:
            getattr(self.log, level)(text, stage="decision")

    def _record(self, rec):
        self.records.append(rec)
        if self.run is not None and mode_of(self.run) is None:   # mid-run switch: more than half of the first N LLM decisions rejected
            first = [r for r in self.records if r.get("provenance") in LLM_PROV][:PREFLIGHT_N]
            if sum(r["provenance"] == "llm_rejected" for r in first) * 2 > PREFLIGHT_N:
                _set_mode(self.run, reason=f"{SCRIPT_REASON}more than half of the first {PREFLIGHT_N} LLM decisions were rejected (llm_rejected); the rest of the run is in script mode")
        self._save()
        return rec

    @staticmethod
    def _no_cites(text):
        try:
            a = llm.parse_json(text)
        except Exception:
            return False
        return isinstance(a, dict) and not a.get("cites")

    # ---- the decision
    def decide(self, did, question, menu, evidence=None, query="", check=None, user_given=None, ask_stops=False, label=None, deviation_check=None, why_check=None, vote=False):
        """menu: [{id, label, values, default}] (ask_user is added). check(pick_id) -> (ok: bool, detail: dict) is the script's re-check of a pick that is not the default.
        user_given: when not None the decision is `user_given` and the LLM is not asked. -> record dict; record["final_id"] is the id the script uses;
        record["stop"] is True when the answer was ask_user and ask_stops is set (D1/D2: the run shows the question and stops).
        deviation_check(pick, cites) -> (ok, reason): evidence rule for a pick different from the default (D4); a failure is llm_rejected with that reason.
        vote: this decision may be sent to several voters (docs/72) when the Decider has more than one voter (TMAGE_VOTE=1 or voters=...); each vote is validated alone,
        invalid votes are dropped, the rest is combined by weight (engine/vote.py). With one voter or vote=False the single-model path runs unchanged."""
        t0 = time.time()
        base = {"decision": did, "label": label or did, "question": question, "evidence_keys": sorted((evidence or {}).keys()), "skill_calls": [], "lessons_offered": [],
                "tokens": {}, "checks": {}, "cites": [], "why": None, "llm_pick_id": None, "stop": False}
        if user_given is not None:
            return self._record(dict(base, menu_hash=None, default_id=None, pick_id=None, final_id=None, provenance="user_given", reason="the user gave this value; it is final and the LLM was not asked",
                                     user_value=user_given, seconds=0.0))
        rows = with_ask(menu)
        base.update(menu_hash=menu_hash(rows), default_id=default_of(rows), menu=[{"id": r["id"], "label": r.get("label"), "values": r.get("values")} for r in rows])
        d = base["default_id"]
        real = [r for r in rows if r["id"] != ASK]

        def finish(prov, reason, final=None, pick=None, **kw):
            rec = dict(base, provenance=prov, reason=reason, final_id=final if final is not None else d, pick_id=pick, seconds=round(time.time() - t0, 1), **kw)
            self._note(f"decision {did}: {prov} ({reason[:120]}) default={d} final={rec['final_id']}")
            return self._record(rec)

        if len(real) <= 1:
            return finish("script_default", "the menu has one option")
        if not (self.url and self.model) and self.chat is None:
            return finish("script_default", "no LLM endpoint configured")
        if self.run is not None and self.preflight and str(self.run) not in _MODE:
            start_run(self.run, self.url, self.model, chat=self.chat)
        why_mode = mode_of(self.run) if self.run is not None else None
        if why_mode:
            return finish("script_default", why_mode)
        lessons = SK.retrieve(query + " " + " ".join(self.env.messages), self.env.topology, self.env.tech) if self.use_lessons else []
        base["lessons_offered"] = [l["id"] for l in lessons]
        # Task 1 (2026-12-22): the script runs the decision's matching skill(s) itself (cached per run) and puts the results into the evidence; the LLM may still call others
        up_calls, up_ev = [], {}
        if self.use_skills:
            for name in SK.upfront_names(did.split(":")[0]):
                args = upfront_args(did, name, self.env)
                if args is None:
                    continue
                r = SK.call(self.env, name, args)
                bad = isinstance(r, dict) and "error" in r
                up_calls.append({"name": name, "args": args, "result": r, "upfront": True})
                if not bad and not (name == "similar_runs" and not r.get("cases")):   # an empty case base adds nothing to the evidence
                    up_ev[name] = r
        evidence = dict(evidence or {}, **({"skills": up_ev} if up_ev else {}))
        base["evidence_keys"] = sorted(evidence)
        env_json = {"decision": did, "question": question, "menu": [{k: r[k] for k in ("id", "label", "values", "default") if k in r} for r in rows],
                    "evidence": evidence, "lessons": lessons}
        if self.brief_short:
            env_json["tech_brief_short"] = self.brief_short
        user_msg = json.dumps(env_json, ensure_ascii=False, separators=(",", ":"), default=SK.rnd)
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_msg}]
        think = bool(self.think_d4 and did.startswith("D4"))
        npred = THINK_NUM_PREDICT if think else NUM_PREDICT
        est = est_tokens(SYSTEM + user_msg)
        if est > PROMPT_HARD_CAP or est + npred > CTX_FRACTION * self.num_ctx:
            return finish("script_default", f"context budget: prompt ~{est} tokens (cap {PROMPT_HARD_CAP}, 85 % of num_ctx {self.num_ctx})")
        names = SK.decision_skills(did.split(":")[0]) if self.use_skills else ()
        ctx = {"did": did, "rows": rows, "evidence": evidence, "lessons": lessons, "msgs": msgs, "sk": SK.specs(names), "names": names, "think": think, "npred": npred,
               "check": check, "deviation_check": deviation_check, "why_check": why_check, "default": d, "ask_stops": ask_stops, "up_calls": up_calls}
        voters = self.voters if (vote and len(self.voters) > 1) else []
        if not voters:   # the single-model path (also one configured voter): unchanged
            res = self._ask_one(self.url, self.model, ctx, t0)
            base["llm_calls"] = res["fields"].get("_rounds", 0)
            base.update({k: v for k, v in res["fields"].items() if k != "_rounds"})
            return finish(*res["finish"][:2], **res["finish"][2])
        # ---- voting (docs/72): every voter answers alone, the script validates each vote, the valid ones are combined by weight
        vt = VT.timeout_s()

        def ask(v):
            if self.preflight and self.chat is None:
                pf = preflight(v["url"], v["model"])
                if not pf["ok"]:
                    return {"valid": False, "kind": "script_default", "reason": SCRIPT_REASON + pf["reason"], "final": None, "pick": None}
            r = self._ask_one(v["url"], v["model"], ctx, time.time(), timeout=vt)
            return dict(r["vote"], fields=r["fields"], finish=r["finish"])

        votes = VT.run_votes(voters, ask)
        prov, final, reason, comb, win = VT.choose(votes, d)
        base["vote"] = VT.summary(votes, comb)
        base["llm_calls"] = sum(v.get("rounds", 0) for v in votes)
        base["skill_calls"] = [{"name": c["name"], "args": c["args"], "ok": not (isinstance(c["result"], dict) and "error" in c["result"]), "upfront": True} for c in up_calls]
        if win is not None:   # the winner's own record fields (cites, why, checks, tokens) describe the decision
            base.update({k: v for k, v in win["fields"].items() if k != "_rounds"})
        base["tokens"] = {k: sum((v.get("fields") or {}).get("tokens", {}).get(k, 0) for v in votes) for k in ("prompt", "output")}
        if prov in VT.VOTE_PROV:
            base["llm_pick_id"] = final
            return finish(prov, reason, final=final, pick=final if prov != "vote_tie_script_default" else None, stop=bool(ask_stops and final == ASK))
        if win is not None:   # one valid vote: identical to what that voter alone would have produced
            fin = win["finish"]
            return finish(fin[0], fin[1], **fin[2])
        return finish(prov, reason)

    def _ask_one(self, url, model, ctx, t0, timeout=None):
        """One voter (or the single model): the tool loop, parsing, validation and the script's re-checks.
        -> {"fields": record fields to merge, "finish": (provenance, reason, kwargs for finish()), "vote": {valid, kind, final, pick, reason, rounds}}."""
        did, rows, evidence, lessons, msgs, sk, names = ctx["did"], ctx["rows"], ctx["evidence"], ctx["lessons"], ctx["msgs"], ctx["sk"], ctx["names"]
        think, npred, d, up_calls = ctx["think"], ctx["npred"], ctx["default"], ctx["up_calls"]
        tk = {"timeout": timeout} if timeout else {}
        fields = {}
        chat_fn = self.chat or (functools.partial(llm.chat_message, think=True) if think else llm.chat_message)

        def result(prov, reason, **kw):
            valid = prov in ("llm_pick", "llm_agree", "llm_ask_user")
            return {"fields": fields, "finish": (prov, reason, kw),
                    "vote": {"valid": valid, "kind": prov, "reason": reason, "pick": fields.get("llm_pick_id"), "final": kw.get("final", kw.get("pick")) if prov == "llm_pick" else kw.get("pick"),
                             "rounds": fields.get("_rounds", 0)}}

        def run_skill(name, args):
            if name not in names:
                return {"error": f"skill {name!r} is not available for {did}; available: {list(names)}"}
            if time.time() - t0 > self.time_budget_s:
                return {"error": "time budget of this decision is used up; answer now"}
            with self._skill_lock:
                return SK.call(self.env, name, args)

        try:
            if sk:
                out = llm.run_tool_loop(url, model, msgs, sk, run_skill, max_calls=self.max_calls, protocol=self.protocol, chat=chat_fn, num_ctx=self.num_ctx,
                                        num_predict=npred, final_schema=answer_schema(rows), time_budget_s=self.time_budget_s, **tk)
            else:
                r = chat_fn(url, model, msgs, tools=None, fmt=answer_schema(rows), num_predict=npred, num_ctx=self.num_ctx, **tk)
                out = {"text": r["text"], "calls": [], "protocol": "none", "limit_hit": False, "ms": r.get("ms"), "rounds": 1,
                       "tokens": {"prompt": r.get("prompt_tokens") or 0, "output": r.get("output_tokens") or 0}}
        except Exception as e:
            return result("script_default", f"LLM unreachable or failed: {type(e).__name__}: {e}"[:200])
        rounds = out.get("rounds", 1)
        if sk and not out["calls"] and not out["limit_hit"] and self._no_cites(out["text"]):   # one reminder: cite the evidence fields you used, then the answer stands
            msgs2 = msgs + [{"role": "assistant", "content": out["text"][:400]},
                            {"role": "user", "content": "Your answer cites nothing. Cite the evidence fields you used (evidence.<field>, <skill>.<field>, lesson ids) and give the final JSON answer."}]
            try:
                out2 = llm.run_tool_loop(url, model, msgs2, sk, run_skill, max_calls=self.max_calls, protocol=self.protocol, chat=chat_fn, num_ctx=self.num_ctx,
                                         num_predict=npred, final_schema=answer_schema(rows), time_budget_s=self.time_budget_s, **tk)
                out2["tokens"] = {k: out["tokens"].get(k, 0) + out2["tokens"].get(k, 0) for k in ("prompt", "output")}
                out2["ms"] = (out.get("ms") or 0) + (out2.get("ms") or 0)
                rounds += out2.get("rounds", 1)
                out = out2
                fields["reminded"] = True
            except Exception:
                pass
        all_calls = up_calls + out["calls"]
        fields["skill_calls"] = [{"name": c["name"], "args": c["args"], "ok": not (isinstance(c["result"], dict) and "error" in c["result"]), **({"upfront": True} if c.get("upfront") else {})}
                                 for c in all_calls]
        fields["tokens"] = out["tokens"]
        fields["protocol"] = out["protocol"]
        fields["think"] = think
        fields["limit_hit"] = out["limit_hit"]
        try:
            ans = llm.parse_json(out["text"])
        except Exception:
            ans = None
            try:   # one repair ask without tools, JSON schema enforced
                r = chat_fn(url, model, msgs + [{"role": "user", "content": "Reply with the final JSON answer only."}], tools=None, fmt=answer_schema(rows),
                            num_predict=npred, num_ctx=self.num_ctx, **tk)
                rounds += 1
                ans = llm.parse_json(r["text"])
            except Exception:
                ans = None
        fields["_rounds"] = rounds
        if isinstance(ans, dict) and isinstance(ans.get("cites"), list):
            ans["cites"] = [normalize_cite(c) for c in ans["cites"]]
        ok, why, pick = validate_answer(ans, rows, evidence, lessons, all_calls)
        if isinstance(ans, dict):
            fields["cites"], fields["why"] = ans.get("cites"), ans.get("why")
        fields["llm_pick_id"] = pick
        if not ok:
            return result("llm_rejected", why)
        if ctx["why_check"] is not None and isinstance(ans, dict):   # N1: the text must not name a device or net that is not in the menu / evidence
            w_ok, w_why = ctx["why_check"](ans.get("why") or "")
            if not w_ok:
                return result("llm_rejected", w_why, pick=pick)
        if pick == ASK:
            return result("llm_ask_user", "the LLM asked the user", pick=pick, stop=bool(ctx["ask_stops"]))
        if pick == d:
            return result("llm_agree", "the LLM chose the script default", pick=pick)
        if ctx["deviation_check"] is not None:
            dev_ok, dev_reason = ctx["deviation_check"](pick, ans.get("cites") or [])
            if not dev_ok:
                return result("llm_rejected", dev_reason, pick=pick)
        chk_ok, detail = (True, {}) if ctx["check"] is None else ctx["check"](pick)
        fields["checks"] = detail
        if not chk_ok:
            return result("llm_rejected", "the script re-check of the pick failed", pick=pick)
        return result("llm_pick", "the LLM chose a non-default id and the script check passed", final=pick, pick=pick)


# ================================================================== D4: class of a failed check and the fallback (docs/62 D4)
CLASSES = ("param_fixable", "structural_card", "structural_pin_or_bias", "structural_tech", "real_circuit_property", "tool_limit_known")
CLASS_LABEL = {"param_fixable": "a number of the plan fixes it: step size, vcm range, number format (example: 'make the step larger', 'must be ONE plain number')",
               "structural_card": "the circuit card or its probes is wrong: topology, ICMR scan, VCM scan, dummy devices, time-scale probe (example: 'time scales: not derived', 'no VCM saturates')",
               "structural_pin_or_bias": "a pin role or a bias value, bias pin or bias chain is wrong (example: 'ibias pin is the source of a PMOS diode', bias value out of range)",
               "structural_tech": "model names, PDK or technology id is wrong (example: 'Definition of model/subckt is not found')",
               "real_circuit_property": "the measurement is right and the design has this property: thin or negative margins, slew not switched by design (example: 'margin -248 mV < 50 mV')",
               "tool_limit_known": "a known limit of the tool: parser, PSP table, name cutting, spikes (example: '.op table says Saturation but the margin is negative')"}
# message regex -> default class; first match wins; the order puts specific tool limits before generic margin text. deneysel: derived from the lessons L05-L33 triggers, no book source. (The bare "-10dd mV" pattern was removed: it was fitted to one lesson and would class a real -1050 mV margin as a tool limit.)
CLASS_RULES = (
    ("tool_limit_known", r"PSP|\.op table says Saturation|official .* Operation Point|second block|0 subckts|\.sch\b"),
    ("structural_tech", r"not found for the element|model/subckt|inner MOSFET name|Definition of model|mosfets = 0|detect_tech|not unique in the model"),
    ("structural_pin_or_bias", r"bias_current|list index out of range|gate and drain on that pin|bias pin|has no bias"),
    ("structural_card", r"pin-role confidence|no VCM saturates|no usable input common-mode|dummy|appears twice|margin unavailable|time scales: not derived|no input pair|first sub-?circuit|multi-finger|not derived"),
    ("param_fixable", r"outside the allowed|must be ONE plain number|vh - vl must|make the step larger|plateau check|is only .* the step is not current-limited|missing from your plans"),
    ("real_circuit_property", r"margin -?\d+ mV|< 50 mV|not measurable: unstable|not fully switched|off-side|fold balance|faster than physically|slew rate .* is"),
)
# class -> allowed fallbacks, first = script default. A structural class never allows retry_with_revision (saves the 35 s rounds of F23). exclude_listed_devices only with a device list.
FALLBACKS = {"param_fixable": ("retry_with_revision", "use_script_default_and_flag", "stop_and_ask_user"),
             "structural_card": ("use_script_default_and_flag", "skip_test_report_reason", "stop_and_ask_user"),
             "structural_pin_or_bias": ("stop_and_ask_user", "use_script_default_and_flag"),
             "structural_tech": ("stop_and_ask_user", "use_script_default_and_flag"),
             "real_circuit_property": ("use_script_default_and_flag", "exclude_listed_devices", "skip_test_report_reason"),
             "tool_limit_known": ("use_script_default_and_flag", "skip_test_report_reason")}
FALLBACK_LABEL = {"retry_with_revision": "ask the planner for one more revised plan round", "use_script_default_and_flag": "use the script default and flag the finding in the report",
                  "exclude_listed_devices": "exclude the devices the script lists from the margin rule", "skip_test_report_reason": "do not repeat the test; the report keeps it as failed with the reason",
                  "stop_and_ask_user": "stop this test and ask the user"}


def script_class(message):
    """The script's default class from the message regex family (docs/62 D4); `ask_user` when no family matches."""
    for cls, rx in CLASS_RULES:
        if re.search(rx, message or "", re.I):
            return cls
    return ASK


def fallback_menu(cls, devices=()):
    allowed = [f for f in FALLBACKS.get(cls, ("stop_and_ask_user",)) if f != "exclude_listed_devices" or devices]
    return [{"id": f, "label": FALLBACK_LABEL[f], "default": i == 0} for i, f in enumerate(allowed)]


def decide_failed_check(dec, test_id, message, evidence=None, devices=()):
    """D4: two decisions, the class (menu A) and the fallback restricted by the script table (menu B). -> {"class", "fallback", "retry_allowed", "records"}.
    `retry_allowed` is False for every structural class and for any fallback other than retry_with_revision. The run verdict is set by the script (L27), never here."""
    cls0 = script_class(message)
    menu = [{"id": c, "label": CLASS_LABEL[c], "default": c == cls0} for c in CLASSES]
    d4 = SK.d4_evidence(dec.env, test_id)   # engine/d4tables.py: the script maps causes and message flags to classes; the LLM does not translate
    ev = dict(evidence or {}, test=test_id, message=(message or "")[:280], script_class=d4["script_class"], message_flags=[f["flag"] for f in d4["message_flags"]],
              class_support=d4["class_support"])
    if "top_cause_class" in d4:
        ev["top_cause_class"] = d4["top_cause_class"]
    ra = dec.decide(f"D4:{test_id}:class", "What kind of problem is this failed check? Pick the script default unless a class-bearing evidence field supports another class.", menu, ev,
                    query=message or "", label="D4 class", deviation_check=lambda pick, cites: T4.deviation_check(pick, cls0, cites, d4), vote=True)
    cls = ra["final_id"] if ra["final_id"] in CLASSES else cls0
    if ra["final_id"] == ASK:
        cls = ASK
    fb_rows = fallback_menu(cls, devices) if cls in FALLBACKS else [{"id": "stop_and_ask_user", "label": FALLBACK_LABEL["stop_and_ask_user"], "default": True}]
    rb = dec.decide(f"D4:{test_id}:fallback", "Which fallback for this class?", fb_rows, dict(ev, problem_class=cls), query=message or "", label="D4 fallback")
    fb = rb["final_id"] if rb["final_id"] in {r["id"] for r in fb_rows} else fb_rows[0]["id"]
    return {"class": cls, "fallback": fb, "retry_allowed": fb == "retry_with_revision" and cls == "param_fixable", "records": [ra, rb]}


# ================================================================== D3 / D5 / D2 / D1 menu builders on top of the skills' builders
def decide_slew_step(dec, check=True):
    """D3: the slew step. User-given vl/vh -> user_given. The pick is re-checked with the whole tran_slew evaluation (guards, ratio band 0.90-1.20, pair_steer, saturation)."""
    env = dec.env
    ug = {k: env.user_given[k] for k in ("vl", "vh") if k in env.user_given}
    if ug:
        return dec.decide("D3", "Slew step", [], user_given=ug, label="D3 slew step")
    rows, sb = SK.slew_options(env)
    dflt_id = next(r["id"] for r in rows if r.get("default"))
    menu = [{"id": r["id"], "label": f"step {r['vl']:g}..{r['vh']:g} V", "values": {"vl": r["vl"], "vh": r["vh"], "step_V": r["step_V"], "limit_V_per_us": r["limit_V_per_us"]},
             "default": bool(r.get("default"))} for r in rows]
    ev = {"window_V": None if sb is None else [sb["vl_min"], sb["vh_max"]], "icmr_V": env.card.get("icmr"), "out_range_V": env.card.get("out_range"), "topology": env.card.get("topology")}

    def chk(pick):
        p = env.cands["D3"][pick]
        if env.agent is None or env.wd is None:
            return True, {"note": "no HSPICE runner: the engine's own guards re-check the step in the test"}
        r = SK.call(env, "saturation_check", {"decision": "D3", "candidate": pick})
        # saturation (user decision 2026-12-22): a pick whose worst VDS-VDSAT is under 50 mV is rejected when it is worse than the default's (the follower margin guard alone is not blocking, W21)
        dflt = dflt_id
        m = r.get("worst_margin_mV")
        if r.get("ok") and m is not None and m < 50.0:
            d0 = SK.call(env, "saturation_check", {"decision": "D3", "candidate": dflt})
            m0 = d0.get("worst_margin_mV")
            if m0 is None or m < m0 - 1.0:
                return False, dict(r, rejected_by="worst margin %.1f mV < 50 mV and below the default's (%s mV)" % (m, m0))
        return bool(r.get("ok")), r

    return dec.decide("D3", "Which slew step inside the window?", menu, ev, query="slew step swing " + str(env.card.get("topology")), check=chk if check else None, label="D3 slew step")


def decide_vcm(dec, check=True):
    """D5: VCM among the plateau points, only when the user gave none. The pick must be saturated (>= 50 mV) in the script's scan."""
    env = dec.env
    uv = SK.vcm_given(env.card, env.user_given)
    if uv is not None:
        return dec.decide("D5", "VCM", [], user_given={"vcm": uv}, label="D5 vcm")
    pts = SK.vcm_points(env)
    menu = [{"id": p["id"], "label": f"VCM {p['vcm']:g} V", "values": {k: p.get(k) for k in ("vcm", "icmr_pos", "inside_safe_range", "gain_db", "worst_margin_mV", "saturated")},
             "default": p["default"]} for p in pts]
    ev = {"icmr_V": env.card.get("icmr"), "safe_range_V": list(__import__("methods")._vcm_script_range(env.card)), "topology": env.card.get("topology")}

    def chk(pick):
        row = next(p for p in pts if p["id"] == pick)
        ok = row.get("saturated") is True or (row.get("saturated") is None and row["inside_safe_range"])
        return bool(ok), {"vcm": row["vcm"], "saturated": row.get("saturated"), "worst_margin_mV": row.get("worst_margin_mV"), "inside_safe_range": row["inside_safe_range"]}

    return dec.decide("D5", "Which VCM among the saturated plateau points?", menu, ev, query="vcm plateau gain depends on vcm", check=chk if check else None, label="D5 vcm")


def decide_bias(dec, pin, ask_stops=True):
    """D2: bias value of a pin the user did not give; menu = up to 3 script candidates (card search). All candidates failing saturation -> ask the user (as today)."""
    env = dec.env
    if pin in env.user_given or (env.card.get("bias_source") or {}).get(pin) == "user":
        return dec.decide(f"D2:{pin}", "Bias", [], user_given={pin: env.user_given.get(pin)}, label="D2 bias")
    rows = SK.bias_rows(env, pin)
    if not rows or not any(r["saturated_ok"] for r in rows):
        return _all_fail(dec, pin)
    menu = [{"id": r["id"], "label": f"{pin} = {r['value']:g} {r['unit']}", "values": {k: r[k] for k in ("value", "unit", "saturated_ok", "n_fail", "icmr_width_V", "vov_V")}, "default": r["default"]} for r in rows]

    def chk(pick):
        r = next(x for x in rows if x["id"] == pick)
        return bool(r["saturated_ok"]), {"saturated_ok": r["saturated_ok"], "n_fail": r["n_fail"]}

    return dec.decide(f"D2:{pin}", f"Which bias value for pin {pin}? (the user gave none) HARD RULE: use the script's bias search result (bias_candidates); never stop, never invent a value.", menu, {"pin": pin, "topology": env.card.get("topology")}, query="bias_current source-side no diode device bias",
                      check=chk, ask_stops=ask_stops, label="D2 bias")


def _all_fail(dec, pin):
    rec = {"decision": f"D2:{pin}", "label": "D2 bias", "question": "Which bias value?", "provenance": "script_default", "default_id": None,
           "pick_id": None, "final_id": None, "stop": False, "menu_hash": None, "skill_calls": [], "lessons_offered": [], "tokens": {}, "checks": {}, "cites": [], "why": None,
           "llm_pick_id": None, "reason": "no candidate keeps every signal device saturated: the script's bias search result is used (never a stop; the report notes it)", "seconds": 0.0}
    return dec._record(rec)


def decide_topology(dec, res, G=None, verify=None):
    """D1 topology from N1 (docs/71): N1 builds the hypotheses (role assignment + topology label) from the block library result `res` (blocks.analyze), the LLM picks an id,
    a pick that is not the script default is verified by `verify(row)` (DC check, engine/n1.verify_pick). -> (record, final row or None). ask_user stops (D1)."""
    import n1
    return n1.decide(dec, res, G=G, verify=verify, ask_stops=True)


# ================================================================== wiring helpers (the engine calls these only when the field is on)
def for_ctx(ctx, run, log=None, card=None, agent=None, wd=None, tech=None, user_given=None, bias_tables=None):
    """Decider for a run, or None when the decision field is off. Model = the first agent model of the job; url = job llm url."""
    if not enabled(ctx):
        return None
    cfg = (ctx or {}).get("llm") or {}
    model = next((v for v in (cfg.get("agents") or {}).values() if v), None)
    env = SK.SkillEnv(card=card, run=run, wd=wd, agent=agent, tech=tech or ((ctx or {}).get("technology") or {}).get("id"), user_given=user_given, bias_tables=bias_tables)
    dec = Decider(env, run=run, url=cfg.get("url"), model=model, log=log, use_lessons=os.environ.get("TMAGE_NO_LESSONS") != "1",
                  use_skills=os.environ.get("TMAGE_NO_SKILLS") != "1", preflight=True)
    if run and cfg.get("url") and model and str(run) not in _MODE:
        why = start_run(run, cfg["url"], model)
        if why and log is not None:
            log.warn(why, stage="decision")
    return dec


def bias_decider(dec, lg=None):
    """cardgen.BIAS_DECIDER callable: (pin, rows) -> chosen value or None. Stops the card build (Problem / Cause / options) when the LLM asks the user or no candidate is saturated."""
    def f(pin, rows):
        dec.env.bias_tables[pin] = rows
        dec.env.card.setdefault("roles", {}).setdefault(pin, "bias_voltage" if rows and rows[0].get("unit") == "V" else "bias_current")
        # D2 never stops the run (user decision 2026-12-23): ask_user, a rejected pick, an unreachable LLM or no saturated candidate all end in the script's bias search result
        r = decide_bias(dec, pin, ask_stops=False)
        if r.get("provenance") == "llm_ask_user":   # the answer is not a stop: the script's search result stands, logged as the script's
            r.update(provenance="script_default", final_id=r.get("default_id"), stop=False, reason="the LLM asked the user; D2 never stops: the script's bias search result is used")
            dec._save()
        if r["final_id"] and r["final_id"] != r["default_id"]:
            return dec.env.cands["D2:" + pin][r["final_id"]]["value"]
        return None
    return f


def n1_decider(dec, lg=None):
    """cardgen.N1_DECIDER callable: ctx -> {"roles": {pin: role} or None, "record": ..., "label": topology label} (None when there is nothing to decide).
    Runs only when the user gave no pin map (user roles are final). The roles are replaced only by a verified LLM pick (llm_pick); every other result keeps the card generator's own roles."""
    import blocks as BL
    import n1

    def f(ctx):
        G, name = BL.TC._load_graph((ctx["mos"], ctx["pas"], ctx["srcs"], ctx["pins"]), ctx.get("subckt"))
        res = BL.analyze_graph(G, name)
        gen = ctx.get("gen")
        ver = (lambda row: n1.verify_pick(res, row, gen)) if gen else None
        rec, row = decide_topology(dec, res, G=G, verify=ver)
        out = {"record": {k: rec.get(k) for k in ("provenance", "default_id", "pick_id", "final_id", "reason", "cites", "why")}, "label": row["values"]["topology"] if row else None,
               "roles": None}
        if row is not None and rec.get("provenance") == "llm_pick":
            out["roles"] = n1.user_roles_of(row)
        if lg is not None:
            lg.info("N1 netlist understanding: %s -> %s (%s)" % (rec.get("provenance"), out["label"], rec.get("reason", "")[:100]), stage="decision")
        return out
    return f
