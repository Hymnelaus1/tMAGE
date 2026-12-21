"""Amplifier topology from the netlist structure (no device names, no golden): one-stage mirror-load OTA ("5T"),
two-stage Miller OTA ("tso", Sedra/Smith 13.1) or folded cascode ("fco", Sedra/Smith 13.2).

classify(card) -> dict or None:
  type   "ota5t" | "tso" | "fco" | "tel" | "sym"
  pair   [two input devices], tail: tail device
  tso:   cc (Miller capacitance, F), out_src (output-stage current-source device), stage2 (second-stage gain device)
  fco:   fold [folding current-source devices, one per side]
Slew-rate limit (textbook) used by methods.slew_limit_problems:
  ota5t  I_tail / C_out,tot                            (Sedra 2.8.3, Razavi 5.3; Allen & Holberg 2e Eq. 5.2-36; C_out,tot measured, S0c)
  tso    min(I_tail / Cc, I_out_src / C_out,tot)       (Sedra 13.1.6; C_out,tot includes C_L and Cc)
  fco    min(I_tail, I_fold) / C_out,tot               (Sedra 13.2.5 Eq. 13.70: the smaller of the two currents)
  tel    I_tail / C_out,tot                            (telescopic cascode, one stage: the tail current is the most the output can get; same as ota5t)
  sym    B * I_tail / C_out,tot                        (symmetrical / current-mirror OTA: the mirrors deliver B times the pair current to the output;
                                                        Sansen Ch.7 p.215-216 'the circular current ... is amplified by B'; A&H 2e Sec. 7.4 p.395-396 Fig. 7.4-2
                                                        mirror pairs with ratio b. The slew form B*I_SS/C is the same KCL as I_SS/C of the 5T with the mirrored
                                                        current; no book prints it for this circuit (sayfa kontrol edilecek), validated by measurement.)
C_out,tot = HSPICE captab nodal capacitance of the follower output at mid swing (methods.cout_probe_deck / parse_cout), never C_L plus a technology constant;
if it cannot be measured the check falls back to C_L and says so.
"""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Types whose follower step is limited by their own output range (the follower has input = output): the two-stage and folded cascode (S3b) and the telescopic
# cascode, whose unity-feedback range is only one threshold minus one overdrive (Razavi, Design of Analog CMOS ICs 2e Sec. 9.2 p.351, Fig. 9.9).
WINDOW_TYPES = ("tso", "fco", "tel")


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
    devs = [dict(name=m.name, type=m.typ, d=m.d, g=m.g, s=m.s, b=m.b, w=m.w, l=m.l, nf=m.nf, m=m.m) for m in mos]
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
    spos = set(roles.get("supply_pos", []))
    pair = [d for d in devs if d["g"] in ins and d["s"] not in rails]
    if len(pair) != 2 or pair[0]["s"] != pair[1]["s"]:
        return None
    tail = [d for d in devs if d["d"] == pair[0]["s"] and d["s"] in rails]
    if len(tail) != 1:
        return None
    r = {"pair": [pair[0]["name"], pair[1]["name"]], "tail": tail[0]["name"], "pair_type": pair[0]["type"]}
    pd = {pair[0]["d"], pair[1]["d"]}
    # two-stage: a capacitor from the output to a first-stage node (directly or through a nulling resistor)
    # M-19: a PDK passive instance (XCC ... mim_2p0fF) has an X name; its element kind is in the card ("kind"), else the name's first letter decides
    kind_of = lambda p: _lo(p.get("kind") or p["name"][:1])
    caps = [p for p in pas if kind_of(p) == "c" and len(p["nodes"]) == 2]
    res = [p for p in pas if kind_of(p) == "r" and len(p["nodes"]) == 2]
    def _rneigh(node):
        """nodes one resistor away from `node`"""
        o = set()
        for rr in res:
            rn = [_lo(x) for x in rr["nodes"]]
            if node in rn:
                o.add(rn[1] if rn[0] == node else rn[0])
        return o

    for c in caps:
        n = [_lo(x) for x in c["nodes"]]
        # M-11: the compensation chain out -- Cc -- n1 may carry the nulling resistor Rz on EITHER side of Cc (C then R: n1 -- Cc -- Rz -- out,
        # R then C: n1 -- Rz -- Cc -- out; Rz at the output side is the 2AMLogic GF180 placement). Source for SR = I_tail/Cc:
        # Allen & Holberg 2e Sec. 6.3 (SR = I5/Cc); Rz in series with Cc: Sedra/Smith 13.1.
        # Both orientations: x = capacitor node on the output side (the output itself or one resistor away), y = the opposite node.
        first = None
        for x, y in ((n[0], n[1]), (n[1], n[0])):
            if x == out or out in _rneigh(x):
                first = {y} | _rneigh(y)
                break
        if first is None:
            continue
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
            if src:   # S3b: the current source carries the edge it drives (source on the positive rail: it charges = rise, else it discharges = fall)
                r["out_src_edge"] = "rise" if src[0]["s"] in spos else "fall"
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
        r.update(_out_carriers(devs, out, pair))
        r.update(_series_sources(devs, r, rails, set(roles.get("bias_voltage", []) + roles.get("bias_current", []))))
        # E17: A = fold source on the drain of the device whose gate is the positive input (on during the rising edge), B = on the other drain
        posdev = [d for d in pair if d["g"] in roles.get("input_pos", [])]
        if len(posdev) == 1 and posdev[0]["d"] in byd:
            a = posdev[0]["d"]
            b = [n for n in byd if n != a][0]
            r.update(fold_A=byd[a], fold_B=byd[b])
        return r
    sym = _symmetrical(devs, out, pair, rails)
    if sym:
        r.update(type="sym", **sym)
        r.update(_out_carriers(devs, out, pair))
        return r
    # telescopic cascode: each pair drain is the SOURCE of a device of the SAME type as the pair (the cascode, gate not an input); the output is the drain of
    # one of them (Razavi 2e Sec. 9.2 p.350-351, Fig. 9.8: the cascode stacked directly on the input pair)
    casc = {}
    for n in pd:
        c = [d for d in devs if d["s"] == n and d["type"] == pair[0]["type"] and d["g"] not in ins and d["name"] not in r["pair"]]
        if len(c) == 1:
            casc[n] = c[0]
    if len(casc) == 2 and out in {c["d"] for c in casc.values()}:
        r.update(type="tel", casc=sorted(c["name"] for c in casc.values()))
        r.update(_out_carriers(devs, out, pair))
        return r
    r["type"] = "ota5t"
    r.update(_out_carriers(devs, out, pair))
    return r


def _wl(d):
    """W/L * nf * m of a device (the drain current scale of a mirror device), or None when W, L are not numbers."""
    try:
        return float(d["w"]) / float(d["l"]) * float(d.get("nf") or 1.0) * float(d.get("m") or 1.0)
    except (TypeError, ValueError, KeyError, ZeroDivisionError):
        return None


def _symmetrical(devs, out, pair, rails):
    """Symmetrical (current-mirror) OTA, structure only: both pair drains carry a diode-connected load of the opposite type; each diode is mirrored by one
    output-side device (same gate node, same type, source on a rail). The mirror on one side drives the output directly (drain = out); the other side drives
    a second mirror (diode of the pair's type, its mirror device on the output). B = (W/L)out-device / (W/L)diode, from W, L, nf and m of the netlist.
    Sansen Ch.7 p.215-216 (symmetrical OTA = pair + three current mirrors, current factor B; the single-ended output needs a further mirror of gain 1);
    A&H 2e Sec. 7.4 p.395-396 Fig. 7.4-2/7.4-3 (mirror pairs M3-M8, M4-M6, M9-M?). A 5T has no second device on the diode node, so it never matches.
    Returns {b_direct, b_second, diode_dir, mirror_dir, diode_ind, mirror_ind, diode_n, mirror_n} or None. b_direct: gain from the pair device whose drain is
    on the direct mirror's diode; b_second: gain of the path through the second mirror (the product of both ratios)."""
    if not out:
        return None
    pt = pair[0]["type"]
    info = {}
    for p in pair:
        n = p["d"]
        dio = [d for d in devs if d["d"] == n and d["g"] == n and d["s"] in rails and d["type"] != pt]
        mir = [d for d in devs if d["g"] == n and d["d"] != n and d["s"] in rails and d["type"] != pt]
        if len(dio) != 1 or len(mir) != 1:
            return None
        info[n] = (dio[0], mir[0])
    (n1, (d1, m1)), (n2, (d2, m2)) = info.items()
    if n1 == n2:
        return None
    direct = [k for k, v in info.items() if v[1]["d"] == out]
    if len(direct) != 1:
        return None
    nd = direct[0]
    ni = n1 if nd == n2 else n2
    dio_d, mir_d = info[nd]
    dio_i, mir_i = info[ni]
    y = mir_i["d"]
    dio_n = [d for d in devs if d["d"] == y and d["g"] == y and d["s"] in rails and d["type"] == pt]
    mir_n = [d for d in devs if d["g"] == y and d["d"] == out and d["s"] in rails and d["type"] == pt and d["name"] not in {pair[0]["name"], pair[1]["name"]}]
    if len(dio_n) != 1 or len(mir_n) != 1:
        return None
    ws = [_wl(x) for x in (dio_d, mir_d, dio_i, mir_i, dio_n[0], mir_n[0])]
    if any(w is None or w <= 0 for w in ws):
        return None
    b1, b2, bn = ws[1] / ws[0], ws[3] / ws[2], ws[5] / ws[4]
    return {"b_direct": b1, "b_second": b2 * bn, "diode_dir": dio_d["name"], "mirror_dir": mir_d["name"], "diode_ind": dio_i["name"], "mirror_ind": mir_i["name"],
            "diode_n": dio_n[0]["name"], "mirror_n": mir_n[0]["name"]}


def sym_b(t):
    """B of a symmetrical OTA classify() result: the smaller of the two paths' current gains (the limit of the slower edge), or None."""
    if not t or t.get("type") != "sym":
        return None
    return min(t["b_direct"], t["b_second"])


def _series_sources(devs, r, rails, bias_pins):
    """S3b: for each edge the device in series below/above the carrier (its drain on the carrier's source node, its own source on a rail, the carrier excluded).
    If its gate is a bias pin of the circuit (card role bias_voltage / bias_current) its current is fixed by the bias, so it is the capacity of that edge when the
    opposite branch cuts off (LPCAS fall: sink XM4, gate on the bias pin, 1x the mirrored reference, while the tail is 10x). A gate on an internal node (mirror
    diode, steered fold) gives no fixed capacity: src_fixed_<edge> False and the edge is limited by the fold balance only. Returns src_rise/src_fall names
    (or None) and src_fixed_rise/src_fixed_fall."""
    out = {}
    byname = {d["name"]: d for d in devs}
    for e in ("rise", "fall"):
        c = byname.get(r.get("carrier_" + e) or "")
        ser = [d for d in devs if c and d["d"] == c["s"] and d["s"] in rails and d["name"] != c["name"]]
        d0 = ser[0] if len(ser) == 1 else None
        out["src_" + e] = d0["name"] if d0 else None
        out["src_fixed_" + e] = bool(d0 and d0["g"] in bias_pins)
    return out


def _out_carriers(devs, out, pair):
    """S3b: the output-node devices that carry each edge's current (structure only, no names): the device whose drain is the output and whose type is
    OPPOSITE to the input pair brings charge from the positive rail side when the opposite branch cuts off (rise); one of the pair's own type takes it to
    the negative rail side (fall). For a PMOS pair the roles swap. For a 5T the fall carrier is the pair device on the output node and the rise carrier
    the mirror output device. Ambiguous (not exactly one device per edge) -> the edge has no carrier (None) and the limit is not bounded by it."""
    if not out or not pair:
        return {}
    pt = pair[0]["type"]
    pdrain = [d for d in devs if d["d"] == out and d["name"] not in (pair[0]["name"], pair[1]["name"]) and d["type"] != pt]
    same = [d for d in devs if d["d"] == out and d["type"] == pt]
    opp_edge = "rise" if "p" not in str(pt).lower()[:1] else "fall"   # NMOS pair: opposite type (PMOS) carries the rise
    car = {"rise": None, "fall": None}
    car[opp_edge] = pdrain[0]["name"] if len(pdrain) == 1 else None
    same_edge = "fall" if opp_edge == "rise" else "rise"
    car[same_edge] = same[0]["name"] if len(same) == 1 else None
    return {"carrier_rise": car["rise"], "carrier_fall": car["fall"]}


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
    if t["type"] == "sym" and sym_b(t):
        return f"{sym_b(t):g}*abs(itail)/{cl:g}"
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
    if t["type"] == "sym" and sym_b(t):
        return {"sr_i": f"{sym_b(t):g}*abs(itail)"}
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


def slew_edges(t, vals, cout):
    """S3b: per-edge slew limit (V/s) and ratio, each edge against its own limit, or None when the needed numbers are missing.
    Source: Allen & Holberg 2e Sec. 6.6 p.317 (slew rate = slope of the output waveform during the rise or fall) and Example 6.6-1 p.319-321 (the negative
    slew is limited by the current LEFT to discharge C_L: 95 uA output-stage current minus the 20 uA taken by Cc = 70 uA, 'positive slew: M6 can provide whatever
    current is needed'); KCL at the output node. Per topology (t = classify(card)), vals from the deck and the mid-swing .op probe (agent.measure_cout):
      ota5t  rise: mirror output device (drain on the output, opposite type to the pair) delivers the mirrored tail current, fall: the pair device on the
             output takes the whole tail current: both edges I_tail/C_out,tot (Sedra 2.8.3, Allen 2e Eq. 5.2-36, Gray 4e Sec. 9.6.4 p.687 'maximum output current
             equals the tail current'); the carriers are fed by the tail, so their DC current (I_tail/2) is not a bound.
      tso    the edge driven by the output current source (out_src_edge: source on the positive rail = rise): min(I_tail/Cc, I_out/C_out,tot) with I_out = DC
             current of that source; the other edge is driven by the second-stage device (it can supply whatever current is needed, A&H 2e Example 6.6-1) and is
             limited by I_tail/Cc (A&H 2e Sec. 6.3 p.270 Eq. 6.3-1; Gray 4e Eq. 9.127 / 9.133). Razavi, Design of Analog CMOS ICs 2e Sec. 10.6 p.434, Example 10.8
             p.435: the edge is limited by I_D3/C_C when I1 < I_SS and by (I1 - I_SS)/C_L when the output device turns off; A&H Example 6.6-1: (95 - 20) uA / C_L.
             Equivalence of this form: the current through Cc is Cc*SR, so SR = (I_out - Cc*SR)/C_L solves to SR = I_out/(C_L + Cc); C_out,tot from captab already
             holds C_L + Cc (+ parasitics), hence I_out/C_out,tot is the same quantity with Cc inside the capacitance instead of subtracted from the current.
      fco    normal case (fold currents >= tail): max output current = I_tail (Gray 4e Sec. 9.6.4 ~p.687; Razavi 2e p.395 Fig. 9.75: SR = I_SS/C_L when
             I_P >= I_SS; Sedra Eq. 13.70 'smaller of the currents'), expressed per
             edge by the fold balance (E17, sr_i_r / sr_i_f). Carriers: the output-node cascode of the edge (rise: opposite type to the pair, fall: pair type; the
             other branch cuts off). Bound added: when the series device of that carrier has its gate on a bias pin (current fixed by the bias, topo _series_sources),
             the carrier cannot deliver more than that DC current: limit_edge = min(E17 current, I_series DC)/C_out,tot. EXTENSION, no textbook formula: when
             I_SS > I_P Razavi 2e p.395 says M3 turns off and V_X falls, but gives no slope; the per-edge KCL limit (A&H 2e Example 6.6-1 method) is tMAGE's own."""
    g = vals.get
    if not cout or not g("sr_rise") or not g("sr_fall"):
        return None
    ty = (t or {}).get("type") or "ota5t"
    car = {"rise": g("car_i_rise"), "fall": g("car_i_fall")}
    lim, binds, carrier = {}, {}, {"rise": (t or {}).get("carrier_rise"), "fall": (t or {}).get("carrier_fall")}
    if ty == "tso":
        tail = g("sr_lim_tail")
        if tail is None:
            return None
        lim, binds = {"rise": tail, "fall": tail}, {"rise": "I_tail/Cc", "fall": "I_tail/Cc"}
        e = (t or {}).get("out_src_edge")
        i_out = car.get(e) if e else None
        if e and i_out is None and g("sr_i") is not None:
            i_out = g("sr_i")
        if e and i_out:
            carrier[e] = (t or {}).get("out_src")
            if i_out / cout < tail:
                lim[e], binds[e] = i_out / cout, "I_out_src/C_out,tot"
    elif ty == "fco":
        if g("sr_i_r") is not None and g("sr_i_f") is not None:
            num = {"rise": g("sr_i_r"), "fall": g("sr_i_f")}
        elif g("sr_i") is not None:
            num = {"rise": g("sr_i"), "fall": g("sr_i")}
        else:
            return None
        for e in ("rise", "fall"):
            lim[e], binds[e] = num[e] / cout, "fold balance (E17)"
            if car[e] is not None and car[e] / cout < lim[e]:
                lim[e], binds[e] = car[e] / cout, "bias-fixed series source DC current/C_out,tot"
    elif ty == "sym":
        # symmetrical OTA: with the pair fully switched the whole tail current goes through one pair device, into its diode, and the mirror(s) deliver B times that
        # to the output: direct mirror (opposite type to the pair, sources current for an NMOS pair = rise) b_direct, the path through the second mirror b_second
        # (Sansen Ch.7 p.215-216, A&H 2e Sec. 7.4 p.395-396 Fig. 7.4-2; KCL, same as I_SS/C of Eq. 5.2-36 with the mirrored current)
        if not g("itail") or not t.get("b_direct"):
            return None
        pn = str((t or {}).get("pair_type") or "n")
        e_dir = "rise" if not pn.startswith("p") else "fall"
        e_oth = "fall" if e_dir == "rise" else "rise"
        it = abs(g("itail"))
        lim = {e_dir: t["b_direct"] * it / cout, e_oth: t["b_second"] * it / cout}
        binds = {e_dir: "B*I_tail/C_out,tot (B=%.3g)" % t["b_direct"], e_oth: "B*I_tail/C_out,tot (B=%.3g)" % t["b_second"]}
    else:
        if not g("itail"):
            return None
        lim = {"rise": abs(g("itail")) / cout, "fall": abs(g("itail")) / cout}
        binds = {"rise": "I_tail/C_out,tot", "fall": "I_tail/C_out,tot"}
    if any(v is None or v <= 0 for v in lim.values()):
        return None
    out = {e: {"sr": g("sr_" + e), "limit": lim[e], "ratio": g("sr_" + e) / lim[e], "binds": binds[e], "carrier": carrier[e], "sr_avg": g("sr_avg" if e == "rise" else "sr_avg_f")}
           for e in ("rise", "fall")}
    return out


def limit_text(t):
    src = "Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36, SR = I/C with C the total output-node capacitance C_out,tot"
    if (t or {}).get("fold_A"):
        return f"fco per edge (I_foldB - max(0, I_foldA - I_tail))/C_out,tot, currents of each edge's own window (Sedra 13.2.5, E17; {src}; per edge also bounded by the output carrier DC current, slew_edges); deck sr_lim below is the C_L-only fallback"
    if (t or {}).get("type") == "sym" and sym_b(t):
        return f"B*I_tail/C_out,tot with B = {sym_b(t):.3g} (symmetrical OTA, Sansen Ch.7 p.215-216; {src})"
    return {"tso": f"min(I_tail/Cc, I_out/C_out,tot) (Sedra 13.1.6; {src}, C_out,tot includes C_L and Cc); deck sr_lim below is the C_L-only fallback min(I_tail/Cc, I_out/(C_L+Cc))",
            "fco": f"min(I_tail, I_fold)/C_out,tot (Sedra Eq. 13.70; {src}); deck sr_lim below is the C_L-only fallback"}.get(
        (t or {}).get("type"), f"I_tail/C_out,tot (Sedra 2.8.3; {src})")


if __name__ == "__main__":
    import json
    for f in sys.argv[1:]:
        print(f, classify(json.load(open(f))))
