"""Amplifier topology from the netlist structure (no device names, no golden): one-stage mirror-load OTA ("5T"),
two-stage Miller OTA ("tso", Sedra/Smith 13.1) or folded cascode ("fco", Sedra/Smith 13.2).

classify(card) -> dict or None:
  type   "ota5t" | "tso" | "fco"
  pair   [two input devices], tail: tail device
  tso:   cc (Miller capacitance, F), out_src (output-stage current-source device), stage2 (second-stage gain device)
  fco:   fold [folding current-source devices, one per side]
Slew-rate limit (textbook) used by methods.slew_limit_problems:
  ota5t  I_tail / C_out,tot                            (Sedra 2.8.3, Razavi 5.3; Allen & Holberg 2e Eq. 5.2-36; C_out,tot measured, S0c)
  tso    min(I_tail / Cc, I_out_src / C_out,tot)       (Sedra 13.1.6; C_out,tot includes C_L and Cc)
  fco    min(I_tail, I_fold) / C_out,tot               (Sedra 13.2.5 Eq. 13.70: the smaller of the two currents)
C_out,tot = HSPICE captab nodal capacitance of the follower output at mid swing (methods.cout_probe_deck / parse_cout), never C_L plus a technology constant;
if it cannot be measured the check falls back to C_L and says so.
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
    """HSPICE .meas param expression of the C_L-only slew limit (V/s) from measured currents i_<dev> (A); None if unknown.
    Kept in the deck as the fallback ("C_L only (parasitics not measured)"); the check uses slew_limit_ctot when C_out,tot is measured."""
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


def slew_numerators(t):
    """S0c: the current numerators of the slew limit (HSPICE .meas param expressions, A), without the capacitance. The check divides them by the
    measured total output-node capacitance C_out,tot (slew_limit_ctot). Names: sr_i_r / sr_i_f (fco, per edge), sr_i (tso output term, fco single),
    sr_lim_tail (tso tail term I_tail/Cc, V/s, unchanged). {} for a plain 5T / unknown topology (the check uses itail)."""
    if not t:
        return {}
    if t["type"] == "tso":
        out = {"sr_lim_tail": f"abs(itail)/{t['cc']:g}"}
        if t.get("out_src"):
            out["sr_i"] = f"abs(i_{t['out_src']})"
        return out
    if t["type"] == "fco":
        f = t["fold"]
        if t.get("fold_A"):
            A, B = t["fold_A"], t["fold_B"]
            return {"sr_i_r": f"(i_{B}_r-max(0,i_{A}_r-itail_r))", "sr_i_f": f"(i_{A}_f-max(0,i_{B}_f-itail_f))"}
        return {"sr_i": f"min(abs(itail),min(abs(i_{f[0]}),abs(i_{f[1]})))"}
    return {}


def slew_limit_ctot(vals, cout):
    """S0c: textbook slew limit (V/s) with the total output-node capacitance cout (F): Allen & Holberg 2e, Sec. 5.2 p.193, Eq. 5.2-36,
    'Slew rate = Iss/C', C = the capacitance from the output node to ac ground (here: HSPICE captab nodal capacitance of the follower output at
    mid swing, which already includes C_L and, for the two-stage, Cc). Returns the limit, or None when the needed currents are missing."""
    g = vals.get
    if g("sr_i_r") is not None and g("sr_i_f") is not None:   # fco per edge: ratio = min over the edges, limit = slewrate / ratio (as the deck's sr_lim)
        lr, lf = g("sr_i_r") / cout, g("sr_i_f") / cout
        if lr <= 0 or lf <= 0 or not g("sr_rise") or not g("sr_fall") or not g("slewrate"):
            return None
        return g("slewrate") / min(g("sr_rise") / lr, g("sr_fall") / lf)
    if g("sr_i") is not None:                                  # tso output term (tail term Cc-only, unchanged) / fco single numerator
        lim = g("sr_i") / cout
        return min(lim, g("sr_lim_tail")) if g("sr_lim_tail") is not None else lim
    if g("sr_lim_tail") is not None:
        return g("sr_lim_tail")
    return abs(g("itail")) / cout if g("itail") else None      # 5T: I_tail / C_out,tot


def limit_text(t):
    src = "Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36, SR = I/C with C the total output-node capacitance C_out,tot"
    if (t or {}).get("fold_A"):
        return f"fco per edge (I_foldB - max(0, I_foldA - I_tail))/C_out,tot, currents of each edge's own window (Sedra 13.2.5, E17; {src}); deck sr_lim below is the C_L-only fallback"
    return {"tso": f"min(I_tail/Cc, I_out/C_out,tot) (Sedra 13.1.6; {src}, C_out,tot includes C_L and Cc); deck sr_lim below is the C_L-only fallback min(I_tail/Cc, I_out/(C_L+Cc))",
            "fco": f"min(I_tail, I_fold)/C_out,tot (Sedra Eq. 13.70; {src}); deck sr_lim below is the C_L-only fallback"}.get(
        (t or {}).get("type"), f"I_tail/C_out,tot (Sedra 2.8.3; {src})")


if __name__ == "__main__":
    import json
    for f in sys.argv[1:]:
        print(f, classify(json.load(open(f))))
