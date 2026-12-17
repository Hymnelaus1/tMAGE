"""Amplifier topology from the netlist structure (no device names, no golden): one-stage mirror-load OTA ("5T"),
two-stage Miller OTA ("tso", Sedra/Smith 13.1) or folded cascode ("fco", Sedra/Smith 13.2).

classify(card) -> dict or None:
  type   "ota5t" | "tso" | "fco"
  pair   [two input devices], tail: tail device
  tso:   cc (Miller capacitance, F), out_src (output-stage current-source device), stage2 (second-stage gain device)
  fco:   fold [folding current-source devices, one per side]
Slew-rate limit (textbook) used by methods.slew_limit_problems:
  ota5t  I_tail / C_L                                  (Sedra 2.8.3, Razavi 5.3)
  tso    min(I_tail / Cc, I_out_src / (C_L + Cc))      (Sedra 13.1.6)
  fco    min(I_tail, I_fold) / C_L                     (Sedra 13.2.5 Eq. 13.70: the smaller of the two currents)
"""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _netlist(card):
    """(devices, passives) as plain dicts: from the card's auto list, else by parsing the card's DUT file."""
    a = card.get("auto") or {}
    if a.get("devices"):
        return a["devices"], a.get("passives") or []
    f = card.get("dut_file")
    if not f:
        return [], []
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import cardgen as G
    path = Path(f) if Path(f).is_absolute() else ROOT / f
    nl = G.parse_netlist(str(path))
    top = G.pick_top(nl, card.get("subckt"))
    mos, pas = G.flatten(nl, top)[:2]
    devs = [dict(name=m.name, type=m.typ, d=m.d, g=m.g, s=m.s, b=m.b) for m in mos]
    return devs, [dict(name=p["name"], nodes=p["nodes"], value=p["value"]) for p in pas]


def _lo(x):
    return str(x).lower()


def classify(card):
    try:
        devs, pas = _netlist(card)
    except Exception:
        return None
    if not devs:
        return None
    devs = [{k: (_lo(v) if k in ("name", "d", "g", "s", "b", "type") else v) for k, v in d.items()} for d in devs]
    roles = {}
    for p, r in (card.get("roles") or {}).items():
        roles.setdefault(r, []).append(_lo(p))
    ins = set(roles.get("input_pos", []) + roles.get("input_neg", []))
    rails = set(roles.get("supply_pos", []) + roles.get("supply_neg", []) + ["0", "gnd"])
    out = (roles.get("output") or [None])[0]
    pair = [d for d in devs if d["g"] in ins and d["s"] not in rails]
    if len(pair) != 2 or pair[0]["s"] != pair[1]["s"]:
        return None
    tail = [d for d in devs if d["d"] == pair[0]["s"] and d["s"] in rails]
    if len(tail) != 1:
        return None
    r = {"pair": [pair[0]["name"], pair[1]["name"]], "tail": tail[0]["name"]}
    pd = {pair[0]["d"], pair[1]["d"]}
    # two-stage: a capacitor from the output to a first-stage node (directly or through a nulling resistor)
    caps = [p for p in pas if p["name"].lower().startswith("c") and len(p["nodes"]) == 2]
    res = [p for p in pas if p["name"].lower().startswith("r") and len(p["nodes"]) == 2]
    for c in caps:
        n = [_lo(x) for x in c["nodes"]]
        if out not in n:
            continue
        other = n[1] if n[0] == out else n[0]
        first = {other}
        for rr in res:   # Rz in series: nz -- Rz -- n1
            rn = [_lo(x) for x in rr["nodes"]]
            if other in rn:
                first.add(rn[1] if rn[0] == other else rn[0])
        st2 = [d for d in devs if d["d"] == out and d["g"] in (first & pd) and d["s"] in rails]
        if st2:
            src = [d for d in devs if d["d"] == out and d is not st2[0] and d["s"] in rails]
            try:
                cc = float(c["value"])
            except (TypeError, ValueError):
                import cardgen as G
                cc = G.parse_number(str(c["value"]))
            if not cc:
                continue
            r.update(type="tso", cc=cc, stage2=st2[0]["name"], out_src=src[0]["name"] if src else None)
            return r
    # folded cascode: each pair drain is also the drain of an opposite-type rail current source and the source of a cascode
    fold, byd = [], {}
    for n in pd:
        src = [d for d in devs if d["d"] == n and d["s"] in rails and d["type"] != pair[0]["type"]]
        casc = [d for d in devs if d["s"] == n and d["type"] != pair[0]["type"]]
        if src and casc:
            fold.append(src[0]["name"])
            byd[n] = src[0]["name"]
    if len(fold) == 2:
        r.update(type="fco", fold=sorted(fold))
        # E17: A = fold source on the drain of the device whose gate is the positive input (on during the rising edge), B = on the other drain
        posdev = [d for d in pair if d["g"] in roles.get("input_pos", [])]
        if len(posdev) == 1 and posdev[0]["d"] in byd:
            a = posdev[0]["d"]
            b = [n for n in byd if n != a][0]
            r.update(fold_A=byd[a], fold_B=byd[b])
        return r
    r["type"] = "ota5t"
    return r


def slew_limit_expr(t, cl):
    """HSPICE .meas param expression of the textbook slew limit (V/s) from measured currents i_<dev> (A); None if unknown."""
    if not t:
        return None
    if t["type"] == "tso":
        e = f"abs(itail)/{t['cc']:g}"
        if t.get("out_src"):
            e = f"min({e},abs(i_{t['out_src']})/({cl:g}+{t['cc']:g}))"
        return e
    if t["type"] == "fco":
        f = t["fold"]
        if t.get("fold_A"):   # per edge (E17): own-window currents; see fco_edge_limits
            return None
        return f"min(abs(itail),min(abs(i_{f[0]}),abs(i_{f[1]})))/{cl:g}"
    return f"abs(itail)/{cl:g}"


def fco_edge_limits(t, cl):
    """E17 per-edge fco limit (HSPICE param expressions, V/s), or None. Rise: the vinp device takes the tail current; fold A (on its drain)
    gives it first, the rest must come from B-side, so the output charges with I_foldB - max(0, I_foldA - I_tail) (Sedra 13.2.5 current balance).
    Fall mirrors it. Every current is the average inside THAT edge's own 20-80 % window (i_<dev>_r / _f, itail_r / _f)."""
    if not t or t.get("type") != "fco" or not t.get("fold_A"):
        return None
    A, B = t["fold_A"], t["fold_B"]
    return (f"(i_{B}_r-max(0,i_{A}_r-itail_r))/{cl:g}", f"(i_{A}_f-max(0,i_{B}_f-itail_f))/{cl:g}")


def limit_text(t):
    if (t or {}).get("fold_A"):
        return "fco per edge (I_foldB - max(0, I_foldA - I_tail))/C_L, currents of each edge's own window (Sedra 13.2.5, E17)"
    return {"tso": "min(I_tail/Cc, I_out/(C_L+Cc)) (Sedra 13.1.6)", "fco": "min(I_tail, I_fold)/C_L (Sedra Eq. 13.70)"}.get(
        (t or {}).get("type"), "I_tail/C_L (Sedra 2.8.3)")


if __name__ == "__main__":
    import json
    for f in sys.argv[1:]:
        print(f, classify(json.load(open(f))))
