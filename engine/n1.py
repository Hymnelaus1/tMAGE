"""n1.py - decision N1 (netlist understanding, docs/71): the menu from the block candidates, the name check of the LLM text, the script verification of a pick.

The script (engine/blocks.py) finds blocks, role assignments and topology labels with scores. This module turns them into a menu of hypotheses
(role assignment + topology label, always with ask_user and an explicit "unknown" topology row). The LLM answers with a menu id only; it never
writes a device or net name that is not in the menu or the evidence (names_ok). A pick that differs from the script default is verified by a DC
operating point with the chosen roles (verify_pick): pair devices saturated at the script-chosen VCM, mirror devices saturated (mirror balanced),
AC sign check `confirmed` (the output responds to the input polarity as chosen). Failure -> llm_rejected -> script default (decisions.Decider).
"""
import re

import blocks as B

MAX_EVIDENCE_DEVICES = 40
ROLE_OF = {"inp": "input_pos", "inn": "input_neg", "out": "output", "vdd": "supply_pos", "vss": "supply_neg"}


def _row(rid, label, roles, topo, score, res):
    bl = [b["id"] for b in res["blocks"] if b["kind"] in _TOPO_KINDS.get(topo, ())]
    return {"id": rid, "label": label, "values": {"inp": roles["inp"], "inn": roles["inn"], "out": roles["out"], "vdd": roles["vdd"], "vss": roles["vss"],
                                                   "bias": [b["pin"] for b in roles["bias"]], "topology": topo, "score": round(score, 3), "blocks": bl}}


_TOPO_KINDS = {"5T OTA": ("diff_pair", "current_mirror", "tail_current_source"),
               "two-stage Miller": ("diff_pair", "cs_gain_stage", "miller_compensation", "current_mirror"),
               "three-stage (nested Miller)": ("diff_pair", "cs_gain_stage", "miller_compensation", "current_mirror"),
               "folded cascode": ("diff_pair", "folded_cascode_branch", "cascode_device"),
               "telescopic": ("diff_pair", "cascode_device", "cascode_mirror"),
               "symmetrical OTA": ("diff_pair", "current_mirror"), "unknown": ()}


def build_menu(res, max_rows=6):
    """rows of hypotheses; h1 = best roles + best topology = the script default. [] when no role assignment exists (no input pair)."""
    roles = res.get("roles") or []
    if not roles:
        return []
    topo = [(t["label"], t["score"]) for t in res["topologies"]]
    top_l, top_s = topo[0]
    r0 = roles[0]
    rows, seen = [], set()

    def add(rid, label, r, t, s):
        key = (r["inp"], r["inn"], r["out"], t)
        if key in seen or len(rows) >= max_rows:
            return
        seen.add(key)
        rows.append(_row(rid, label, r, t, s, res))
    add("h1", "script best: roles + topology", r0, top_l, top_s)
    second = next(((l, s) for l, s in topo[1:] if l != "unknown" and s >= 0.25), None)
    if second:
        add("h2", "same roles, second topology candidate", r0, second[0], second[1])
    sw = next((r for r in roles if r["out"] == r0["out"] and r["inp"] == r0["inn"] and r["inn"] == r0["inp"]), None)
    if sw:
        add("h3", "input polarity swapped (inp and inn exchanged)", sw, top_l, top_s)
    alt = next((r for r in roles if r["out"] != r0["out"]), None)
    if alt:
        add("h4", "alternative output pin", alt, top_l, top_s)
    if top_l != "unknown":
        add("h5", "same roles, topology unknown", r0, "unknown", dict(topo).get("unknown", 0.0))
    return rows


def default_id(rows):
    return rows[0]["id"] if rows else None


def evidence(res, rows, G=None):
    """compact evidence for the LLM: blocks (id, kind, devices, score), topology scores, a device list for small circuits. Sources only once per kind."""
    ev = {"blocks": [{"id": b["id"], "kind": b["kind"], "devices": b["devices"], "score": b["score"]} for b in res["blocks"] if b["kind"] != "bias_network" or True],
          "topology_scores": {t["label"]: t["score"] for t in res["topologies"]},
          "topology_evidence": res.get("topology_evidence"), "coverage": res.get("coverage"), "devices_total": res.get("devices"),
          "sources": {t["label"]: t["source"][:90] for t in res["topologies"][:3]}}
    if G is not None and len(G.mos) <= MAX_EVIDENCE_DEVICES:
        ev["devices"] = ["%s %s d=%s g=%s s=%s" % (m.name, m.typ, m.d, m.g, m.s) for m in G.mos]
    return ev


def universe(G):
    """every device and net name of the netlist (used by names_ok)"""
    names = {m.name for m in G.mos} | {p["name"] for p in G.res + G.caps} | set(G.pins)
    for m in G.mos:
        names |= {m.d, m.g, m.s}
    return {n for n in names if n and len(n) >= 2 and n not in G.sup and n != "0"}


def names_ok(why, allowed_text, uni):
    """-> (ok, reason): a device or net name of the netlist in `why` must also be in the menu or the evidence (allowed_text)."""
    ok_toks = set(re.findall(r"[a-z_][a-z0-9_.\[\]]*", allowed_text.lower()))
    toks = set(re.findall(r"[a-z_][a-z0-9_.\[\]]*", (why or "").lower()))
    bad = sorted(t for t in toks if t in {u.lower() for u in uni} and t not in ok_toks)
    if bad:
        return False, "why names %s which are not in the menu or the evidence" % bad
    return True, ""


def user_roles_of(row):
    """{pin: card role} of a menu row (what generate_card(user_roles=...) takes)"""
    v = row["values"]
    r = {v[k]: ROLE_OF[k] for k in ROLE_OF if v.get(k)}
    for p in v.get("bias") or []:
        r[p] = "bias_voltage"
    return r


def verify_pick(res, row, gen):
    """DC verification of a hypothesis. gen(user_roles) -> card dict of cardgen.generate_card (HSPICE); injectable for tests.
    -> (ok, detail). Checks: (a) the pair devices are saturated at the card's VCM, (b) the mirror devices are saturated, (c) the AC sign check says confirmed."""
    try:
        card = gen(user_roles_of(row))
    except Exception as e:   # cardgen raises ValueError with Problem / Cause / options text
        return False, {"error": ("%s: %s" % (type(e).__name__, e))[:300]}
    au = card.get("auto") or {}
    triode = set(au.get("triode_devices_at_vcm") or []) | set(au.get("devices_never_saturated") or [])
    pair = [d for b in res["blocks"] if b["kind"] == "diff_pair" for d in b["devices"]][:2]
    mir = {d for b in res["blocks"] if b["kind"] in ("current_mirror", "cascode_mirror", "wilson_mirror") for d in b["devices"]}
    verdict = (au.get("ac_sign_check") or {}).get("verdict")
    d = {"pair_triode": sorted(set(pair) & triode), "mirror_triode": sorted(mir & triode), "ac_sign": verdict, "vcm": (card.get("bias") or {}).get("vcm")}
    ok = not d["pair_triode"] and not d["mirror_triode"] and verdict == "confirmed"
    return ok, d


def question():
    return "What is this circuit: which pins are inp, inn, out, vdd, vss, bias and which topology? Menu rows are script hypotheses; h1 is the script's choice."


def decide(dec, res, G=None, verify=None, ask_stops=True):
    """Runs decision N1 with Decider `dec`. verify(row) -> (ok, detail) is the DC check of a non-default pick (None = structural only, used by the evaluation without HSPICE).
    -> (record, row of the final id or None)."""
    rows = build_menu(res)
    if not rows:
        rec = dec._record({"decision": "N1", "label": "N1 netlist understanding", "provenance": "script_default", "default_id": None, "pick_id": None, "final_id": None, "stop": False,
                           "menu_hash": None, "skill_calls": [], "lessons_offered": [], "tokens": {}, "checks": {}, "cites": [], "why": None, "llm_pick_id": None,
                           "reason": "no input pair found: no hypothesis to choose from", "seconds": 0.0})
        return rec, None
    ev = evidence(res, rows, G)
    uni = universe(G) if G is not None else set()
    import json
    allowed = json.dumps([rows, ev], default=str)
    byid = {r["id"]: r for r in rows}

    def chk(pick):
        r0, r1 = rows[0]["values"], byid[pick]["values"]
        if all(r0[k] == r1[k] for k in ("inp", "inn", "out", "vdd", "vss")):
            # same roles, other topology label: a DC operating point cannot confirm a label; docs/71 criterion L1 (the LLM stays out of the label decision when it
            # does not beat the script): the script's label is kept
            return False, {"reason": "label-only deviation: the roles are the script's and no DC check can confirm another topology label; script label kept"}
        if verify is None:
            return True, {"verification": "not run (no HSPICE in this context)"}
        return verify(byid[pick])

    rec = dec.decide("N1", question(), rows, ev, query="topology pin roles pair not found multi-finger dummy", check=chk, ask_stops=ask_stops, label="N1 netlist understanding",
                     why_check=lambda why: names_ok(why, allowed, uni))
    fid = rec.get("final_id")
    return rec, byid.get(fid)
