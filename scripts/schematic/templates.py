"""Topology templates: ota5t / tso / fco with fixed lab positions. Roles come from engine/topo.classify."""
from svg import *
from netlist import eng

HFLIP = 524  # y' = 524 - y for PMOS-input (tail at VDD)


class Ctx:
    def __init__(s, c, A, flip, cfg):
        s.c, s.A, s.flip, s.cfg = c, A, flip, cfg
        s.placed = set(); s.notes = []
        s.by = {g["name"]: g for g in A["groups"]}
        s.pins = {p: r for p, r in A["roles"].items()}
        s.rails = A["rp"] | A["rn"]

    def Y(s, y):
        return HFLIP - y if s.flip else y

    def netname(s, n):
        return s.cfg.get("display", {}).get(n, n).replace("#", "")


def wl(g):
    r = "W/L %s/%s" % (eng(g["w"]), eng(g["l"]))
    return r


def label(ctx, g_or_list, cx, cy, side="r", dx=20, dy=-9, anchor=None):
    gs = g_or_list if isinstance(g_or_list, list) else [g_or_list]
    g = gs[0]
    n = sum(len(x["members"]) for x in gs)
    anchor = anchor or ("start" if side == "r" else "end")
    x = cx + dx if side == "r" else cx - dx
    name = g["members"][0] + ((" x%d" % n) if n > 1 else "")
    rows = [(name, BLUE, True), (g["model"].replace("sky130_fd_pr__", ""), GREY, False), (wl(g), GREY, False)]
    ex = []
    if g["nf"] != 1: ex.append("nf=%g" % g["nf"])
    if g["m"] != 1: ex.append("m=%g" % g["m"])
    if ex: rows.append((" ".join(ex), GREY, False))
    if len({x_["w"] for x_ in gs}) > 1 or len({x_["l"] for x_ in gs}) > 1:
        rows[2] = ("W/L varies, see list", GREY, False)
    for i, (t, col, b) in enumerate(rows):
        ctx.c.text(x, cy + dy + 12 * i, t, 10.5 if i else 11, col, anchor, b)
    for x_ in gs:
        ctx.placed.update(m.lower() for m in x_["members"])
    if n > 1:
        ctx.notes.append("%s = %s" % (name, " ".join(m for x_ in gs for m in x_["members"])))


def draw_dev(ctx, gs, cx, cy, sx=1, side="r", **lk):
    gs = gs if isinstance(gs, list) else [gs]
    g = gs[0]
    rails = ctx.rails
    body = None
    if g["b"] != (g["s"] if g["s"] in rails else g["s"]) and g["b"] not in rails:
        body = "tie" if g["b"] == g["s"] else "pin"
    p = mos(ctx.c, cx, cy, g["type"], sx, body)
    label(ctx, gs, cx, cy, side, **lk)
    return p


def netlabel(ctx, x, y, net, direction=-1, note=None):
    """stub with text at the end; direction -1 left, +1 right"""
    c = ctx.c
    ex = x + 16 * direction
    c.line([(x, y), (ex, y)])
    name = ctx.netname(net)
    c.text(ex + 3 * direction, y + 4, name, 10.5, BLACK, "start" if direction > 0 else "end")


def io_pin(ctx, x, y, net, direction=-1, extra=None):
    c = ctx.c
    ex = x + 28 * direction
    c.line([(x, y), (ex, y)])
    pin(c, ex, y, ctx.netname(net), "r" if direction > 0 else "l")
    if extra:
        c.text(ex + (8 if direction > 0 else -8), y + 17, extra, 9.5, GREY, "start" if direction > 0 else "end")


def rail_names(ctx, flip):
    top, bot = (ctx.cfg["vdd"], ctx.cfg["vss"])
    return top, bot


def draw_rails(ctx, x0, x1, ytop, ybot):
    c = ctx.c
    vdd, vss = ctx.cfg["vdd"], ctx.cfg["vss"]
    c.line([(x0, ytop), (x1, ytop)]); c.line([(x0, ybot), (x1, ybot)])
    xs = x0 + 14
    c.line([(xs, ytop), (xs, ytop - 8)]); c.line([(xs - 9, ytop - 8), (xs + 9, ytop - 8)])
    c.text(xs + 14, ytop - 6, vdd, 11, BLACK, "start", True)
    gnd(c, x0 + 14, ybot)
    c.text(x0 + 28, ybot + 14, vss, 11, BLACK, "start", True)


def other_box(ctx, y0):
    c, A = ctx.c, ctx.A
    left = [g for g in A["groups"] if not any(m.lower() in ctx.placed for m in g["members"])]
    lines = []
    for g in left:
        lines.append("%s%s  %s  %s %s  d=%s g=%s s=%s b=%s" % (g["members"][0], (" (x%d: %s)" % (len(g["members"]), " ".join(g["members"]))) if len(g["members"]) > 1 else "",
                                                          g["model"], wl(g).replace("W/L ", "W/L="), ("nf=%g" % g["nf"]) if g["nf"] != 1 else "", g["d"], g["g"], g["s"], g["b"]))
    for p in A["passives"]:
        if p["name"].lower() not in ctx.placed:
            lines.append("%s  %s  %s" % (p["name"], " - ".join(p["nodes"]), p["value"]))
    notes = ctx.notes
    dm = A["dummies"]
    dl = ""
    if dm:
        dl = "dummy / tied-off (%d): " % len(dm) + " ".join(d["orig"] for d, r in dm)
    for p, r in ctx.pins.items():
        if r == "bias_current" and not any(p in (g["d"], g["g"], g["s"]) for g in A["groups"] if any(m.lower() in ctx.placed for m in g["members"])):
            lines.append("bias input %s: current source %s from the supply into this pin (drawn in the testbench, feeds the devices listed here)" % (p, ctx.cfg.get("ibias_text", "")))
    if not (lines or notes or dl):
        return
    c.text(20, y0, "Other devices (not placed in the template)" if lines else "Notes", 10.5, BLUE, "start", True)
    y = y0 + 13
    import textwrap
    allln = ([("o", l) for l in lines] + ([("m", "merged / grouped into one symbol: " + "; ".join(notes))] if notes else []) + ([("d", dl)] if dl else []))
    for kind, l in allln:
        for w in textwrap.wrap(l, 165):
            if y > 645: break
            c.text(20, y, w, 9, GREY); y += 10.5
    c.rect(12, y0 - 13, 976, min(y, 647) - y0 + 16, dash="4 3", color="#999999", sw=1)


def title(ctx, t, sub):
    ctx.c.text(20, 22, t, 14, BLUE, "start", True)
    ctx.c.text(20, 38, sub, 10, GREY)


def bias_source(ctx, x, ytop, ynode, text):
    """vertical current source from rail (ytop) down to node at (x, ynode)"""
    c = ctx.c
    ym = (ytop + ynode) / 2 - 30
    c.line([(x, ytop), (x, ym - 21)]); vsrc_v(c, x, ym - 0, 11, "i"); c.line([(x, ym + 21), (x, ynode)])
    c.text(x + 16, ym + 4, text, 10, GREY)


def groups_for(ctx, names):
    return [ctx.by[n] for n in names if n in ctx.by]


def layout_ota(ctx):
    c, A, T, cfg = ctx.c, ctx.A, ctx.A["topo"], ctx.cfg
    Y = ctx.Y
    by = ctx.by
    pair = [by[n] for n in T["pair"]]
    tail = by[T["tail"]]
    out = cfg["out"]
    ptype = pair[0]["type"]
    loads = [g for g in A["groups"] if g["type"] != ptype and any(g["d"] == p["d"] for p in pair) and g["s"] in ctx.rails]
    ldiode = {g["d"]: g for g in loads}
    # left = diode side (its drain is the gate net of the loads), right = output side
    dnode = None
    for g in loads:
        if g["g"] == g["d"]: dnode = g["d"]
    if dnode is None:
        dnode = [p["d"] for p in pair if p["d"] != out][0]
    L = [p for p in pair if p["d"] == dnode][0]; R = [p for p in pair if p is not L][0]
    xl, xr = 342, 458
    top_rail, bot_rail = Y(84), Y(440)
    ytop, ybot = (84, 440) if not ctx.flip else (84, 440)
    draw_rails(ctx, 150 if ctx.flip is None else 120, 720 if T["type"] == "tso" else 640, 84, 440)
    # pair
    yp = Y(245)
    for g, cx, sx in ((L, 330, 1), (R, 470, -1)):
        draw_dev(ctx, g, cx, yp, sx, "l", dx=40, dy=-48 if not ctx.flip else 22, anchor="end" if sx == 1 else "start") if False else None
    pl = mos(c, 330, yp, ptype, 1); pr = mos(c, 470, yp, ptype, -1)
    label(ctx, L, 330, yp, "l", dx=44, dy=-48)
    label(ctx, R, 470, yp, "r", dx=44, dy=-48)
    gp = {n: p for n, p in zip((L["g"], R["g"]), (pl, pr))}
    for g, p, d in ((L, pl, -1), (R, pr, 1)):
        io_pin(ctx, p["G"][0], p["G"][1], g["g"], -1 if d < 0 else 1, ctx.cfg.get("pin_note", {}).get(g["g"]))
    # tail
    yt = Y(360)
    tp = mos(c, 388, yt, tail["type"], 1)
    label(ctx, tail, 388, yt, "r")
    busy = Y(275)
    c.line([(pl["S"][0], pl["S"][1]), (pl["S"][0], busy), (pr["S"][0], busy), (pr["S"][0], pr["S"][1])])
    c.line([(400, busy), tp["D"]]); c.dot(400, busy)
    c.line([tp["S"], (tp["S"][0], Y(440))])
    c.text(tp["S"][0] + 8, (tp["D"][1] + busy) / 2 + 4, ctx.netname(tail["d"]), 9.5, GREY)
    # loads
    yl = Y(130)
    ll = [g for g in loads if g["d"] == L["d"]]; lr = [g for g in loads if g["d"] == R["d"]]
    if ll:
        a = mos(c, 354, yl, ll[0]["type"], -1); label(ctx, ll[0], 354, yl, "l"); c.line([a["S"], (a["S"][0], Y(84))])
        c.line([a["D"], (a["D"][0], Y(215))])
        la = a
    if lr:
        b = mos(c, 446, yl, lr[0]["type"], 1); label(ctx, lr[0], 446, yl, "r"); c.line([b["S"], (b["S"][0], Y(84))])
        c.line([b["D"], (b["D"][0], Y(215))])
        lb = b
        c.line([la["G"], lb["G"]])
        gy = la["G"][1]
        if ll[0]["g"] == dnode:
            c.line([(400, gy), (400, Y(190)), (342, Y(190))]); c.dot(400, gy); c.dot(342, Y(190))
    c.text(350 if True else 0, Y(205) + (12 if not ctx.flip else -4), "", 9)
    c.text(336, Y(176) + (0 if not ctx.flip else 8), ctx.netname(dnode), 9.5, GREY, "end")
    # output / first-stage node
    outn = R["d"]
    ynode = Y(180)
    c.line([(458, Y(215)), (458, ynode)]); c.dot(458, ynode)
    # bias reference for tail gate
    tg = tail["g"]
    ref = [g for g in A["groups"] if g is not tail and g["g"] == tg and tg in (g["d"], g["s"]) and g["type"] == tail["type"]]
    gp_ = tp["G"]
    if ref:
        rg = ref[0]
        rp_ = mos(c, 170, yt, rg["type"], -1); label(ctx, rg, 170, yt, "l")
        c.line([rp_["G"], gp_])
        xj = (rp_["G"][0] + gp_[0]) / 2
        dn = rp_["D"] if rg["d"] == tg else rp_["S"]
        c.line([dn, (dn[0], Y(318)), (xj, Y(318)), (xj, yt)]); c.dot(xj, yt); c.dot(dn[0], Y(318))
        other = rp_["S"] if rg["d"] == tg else rp_["D"]
        if other[1] != tp["S"][1]:
            pass
        c.line([other, (other[0], Y(440))]) if rg["s"] in ctx.rails else netlabel(ctx, other[0], other[1], rg["s"], -1)
        role = ctx.pins.get(tg.lower())
        if role == "bias_current":
            bias_source(ctx, dn[0], Y(84) if not ctx.flip else Y(84), Y(318), cfg.get("ibias_text", "ibias"))
            c.text(dn[0] - 8, Y(318) + (14 if not ctx.flip else -6), ctx.netname(tg), 10, BLACK, "end", True)
        else:
            c.text(dn[0] - 8, Y(318) + 14, ctx.netname(tg), 10, BLACK, "end", True)
    else:
        netlabel(ctx, gp_[0], gp_[1], tg, -1)
        if ctx.pins.get(tg.lower()) == "bias_voltage" and cfg.get("vbias_text"):
            ctx.c.text(gp_[0] - 20, gp_[1] + 15, cfg["vbias_text"], 9.5, GREY, "end")
    # CL helper
    def out_cl(xn, yn, xcl):
        c.line([(xn, yn), (xcl, yn)]); c.dot(xcl, yn)
        cap(c, xcl, yn, yn + 90)
        gnd(c, xcl, yn + 90)
        c.text(xcl + 14, yn + 48, "C_L %s" % cfg["cl"], 10.5, BLUE)
    if T["type"] == "ota5t":
        c.line([(458, ynode), (560, ynode)])
        out_cl(560, ynode, 600)
        io_pin(ctx, 600, ynode, out, 1)
        c.text(512, ynode - 6 if not ctx.flip else ynode + 14, ctx.netname(outn), 9.5, GREY)
    else:   # two-stage Miller
        s2 = by[T["stage2"]]; os_ = by.get(T["out_src"])
        c.line([(458, ynode), (540, ynode)]); c.dot(540, ynode)
        ys2 = Y(130); yo = Y(236)
        a = mos(c, 640, ys2, s2["type"], 1); label(ctx, s2, 640, ys2, "r")
        c.line([a["S"], (a["S"][0], Y(84))])
        c.line([(540, ynode), (540, a["G"][1]), a["G"]])
        yn2 = Y(206)
        o = mos(c, 640, yo, os_["type"], 1); label(ctx, os_, 640, yo, "r")
        c.line([o["S"], (o["S"][0], Y(440))])
        c.line([a["D"], (a["D"][0], yn2)])
        c.line([(540, ynode), (540, yn2)])
        c.dot(652, yn2)
        # Miller path along yn2: out - Cc - Rz - n1
        ccv = [p for p in A["passives"] if p["name"].lower().startswith("c")][0]
        rzs = [p for p in A["passives"] if p["name"].lower().startswith("r") and (ccv["nodes"][0] in p["nodes"] or ccv["nodes"][1] in p["nodes"])]
        c.line([(652, yn2), (620, yn2)])
        cap_h(c, yn2, 606, 620 - 0) if False else None
        cap_h(c, yn2, 596, 620)
        c.text(608, yn2 - 12 if not ctx.flip else yn2 + 22, "%s %s" % (ccv["name"], eng(float(ccv["value"]), "F")), 10, BLUE, "middle")
        ctx.placed.add(ccv["name"].lower())
        if rzs:
            rz = rzs[0]
            c.line([(596, yn2), (580, yn2)]); res(c, 540, 580, yn2)
            c.text(560, yn2 + (20 if not ctx.flip else -12), "%s %s" % (rz["name"], eng(float(rz["value"]), "")) , 10, BLUE, "middle")
            ctx.placed.add(rz["name"].lower())
        else:
            c.line([(596, yn2), (540, yn2)])
        out_cl(652, yn2, 760)
        io_pin(ctx, 760, yn2, out, 1)
        # bias net labels on gates
        netlabel(ctx, o["G"][0], o["G"][1], os_["g"], -1)
        c.text(650, Y(160) + (4 if not ctx.flip else 4), "", 9)
    for n in (A["topo"].get("pair") or []):
        ctx.placed.add(n)
    ctx.placed.add(tail["name"].lower())
    # ensure placed names (lowercase members)
    # pin markers for supply handled by rails


def layout_fco(ctx):
    c, A, T, cfg = ctx.c, ctx.A, ctx.A["topo"], ctx.cfg
    Y, by = ctx.Y, ctx.by
    G = A["groups"]
    pair = [by[n] for n in T["pair"]]; tail = by[T["tail"]]
    ptype = pair[0]["type"]
    out = cfg["out"].lower()
    rails = ctx.rails
    chan = lambda g: {g["d"], g["s"]}
    fold = {}
    for n in (p["d"] for p in pair):
        f = [g for g in G if g["type"] != ptype and g["d"] == n and g["s"] in rails]
        fold[n] = f[0] if f else None
    cascP, cascN, sink = {}, {}, {}
    taken = set(g["name"] for g in fold.values() if g) | {tail["name"]} | {p["name"] for p in pair}
    for n in fold:
        cp = [g for g in G if g["type"] != ptype and n in chan(g) and g["name"] not in taken and g["s"] not in rails]
        cascP[n] = cp
        taken |= {g["name"] for g in cp}
    def other(g, n): return (chan(g) - {n}).pop() if len(chan(g)) == 2 else None
    nodeB = {n: (other(cascP[n][0], n) if cascP[n] else n) for n in fold}
    for n in fold:
        m = nodeB[n]
        cn = [g for g in G if g["type"] == ptype and m in chan(g) and g["name"] not in taken and not (chan(g) & rails) and g["g"] not in (pair[0]["g"], pair[1]["g"])]
        cascN[n] = cn; taken |= {g["name"] for g in cn}
    nodeC = {n: (other(cascN[n][0], nodeB[n]) if cascN[n] else nodeB[n]) for n in fold}
    nodeCs = {n: {other(g, nodeB[n]) for g in cascN[n]} or {nodeB[n]} for n in fold}
    for n in fold:
        sk = [g for g in G if g["type"] == ptype and (chan(g) & nodeCs[n]) and (chan(g) & rails) and g["name"] not in taken and g["name"] != tail["name"]]
        # also catch sink devices wired in the other fold group (parallel branches)
        sink[n] = sk; taken |= {g["name"] for g in sk}
    Ln = [n for n in fold if nodeB[n] != out][0]; Rn = [n for n in fold if n != Ln][0]
    Lp = [p for p in pair if p["d"] == Ln][0]; Rp = [p for p in pair if p is not Lp][0]
    draw_rails(ctx, 60, 940, 80, 404)
    cols = {Ln: (150, 1), Rn: (850, -1)}
    ys = [Y(126), Y(202), Y(278), Y(354)]
    nodey = [Y(164), Y(240), Y(316)]
    names = [fold, cascP, cascN, sink]
    xs = {}
    for n, (cx, sx) in cols.items():
        sd = "r" if sx == 1 else "l"
        xs[n] = cx + 12 * sx
        for lvl in range(4):
            e = fold[n] if lvl == 0 else None
            gs = [fold[n]] if (lvl == 0 and fold[n]) else ([] if lvl == 0 else names[lvl][n])
            if lvl == 0:
                gs = [fold[n]] if fold[n] else []
            if not gs:
                continue
            p = mos(c, cx, ys[lvl], gs[0]["type"], sx)
            label(ctx, gs, cx, ys[lvl], sd, dx=20)
            gate = gs[0]["g"]
            # tie to local node if gate is on this column's node
            nd = {nodeB[n]: nodey[1], nodeC[n]: nodey[2], n: nodey[0]}
            if gate in nd and lvl > 0:
                yy = nd[gate]
                gx = p["G"][0] + (-14 * sx)
                c.line([p["G"], (gx, p["G"][1]), (gx, yy), (xs[n], yy)]); c.dot(xs[n], yy)
            else:
                netlabel(ctx, p["G"][0], p["G"][1], gate, -sx)
        c.line([(xs[n], Y(80)), (xs[n], Y(96))]) if True else None
        top = Y(80) if True else 0
        # vertical connection of the column
        c.line([(xs[n], Y(80)), (xs[n], Y(404))], reg=True) if False else None
    # column wires: connect pins between levels (and rails)
    for n, (cx, sx) in cols.items():
        x = xs[n]
        pts = [Y(80)]
        # segments between pins
        segs = [(80, 96), (156, 172), (232, 248), (308, 324), (384, 404)]
        for a, b in segs:
            c.line([(x, Y(a)), (x, Y(b))])
        # missing devices -> continuous wire
        for lvl, (a, b) in enumerate([(96, 156), (172, 232), (248, 308), (324, 384)]):
            gs = [fold[n]] if lvl == 0 else names[lvl][n]
            if lvl == 0: gs = [fold[n]] if fold[n] else []
            if not gs:
                c.line([(x, Y(a)), (x, Y(b))])
    # pair
    ypair = Y(245)
    pl = mos(c, 420, ypair, ptype, 1); pr = mos(c, 580, ypair, ptype, -1)
    label(ctx, Lp, 420, ypair, "l", dx=44, dy=-48)
    label(ctx, Rp, 580, ypair, "r", dx=44, dy=-48)
    io_pin(ctx, pl["G"][0], pl["G"][1], Lp["g"], -1); io_pin(ctx, pr["G"][0], pr["G"][1], Rp["g"], 1)
    for p, n in ((pl, Ln), (pr, Rn)):
        c.line([p["D"], (p["D"][0], nodey[0]), (xs[n], nodey[0])]); c.dot(xs[n], nodey[0])
    busy = Y(275)
    c.line([pl["S"], (pl["S"][0], busy), (pr["S"][0], busy), pr["S"]])
    tp = mos(c, 488, Y(360), tail["type"], 1); label(ctx, tail, 488, Y(360), "r")
    c.line([(500, busy), tp["D"]]); c.dot(500, busy); c.line([tp["S"], (500, Y(404))])
    # tail ref
    tg = tail["g"]
    ref = [g for g in G if g is not tail and g["g"] == tg and tg in (g["d"], g["s"]) and g["type"] == tail["type"]]
    if ref:
        rg = ref[0]
        rp_ = mos(c, 388, Y(360), rg["type"], -1); label(ctx, rg, 388, Y(360), "l")
        c.line([rp_["G"], tp["G"]]); xj = (rp_["G"][0] + tp["G"][0]) / 2
        dn = rp_["D"] if rg["d"] == tg else rp_["S"]
        c.line([dn, (dn[0], Y(318)), (xj, Y(318)), (xj, Y(360))]); c.dot(xj, Y(360)); c.dot(dn[0], Y(318))
        oth = rp_["S"] if rg["d"] == tg else rp_["D"]
        c.line([oth, (oth[0], Y(404))]) if rg["s"] in rails else netlabel(ctx, oth[0], oth[1], rg["s"], -1)
        c.text(dn[0] - 8, Y(318) + (14 if not ctx.flip else -6), ctx.netname(tg), 9.5, GREY, "end")
    else:
        netlabel(ctx, tp["G"][0], tp["G"][1], tg, -1)
    # output
    xo = xs[Rn]
    yout = nodey[0] if nodeB[Rn] == Rn else (nodey[1] if nodeB[Rn] == out else nodey[2])
    yout = nodey[1] if nodeB[Rn] == out else (nodey[2] if nodeC[Rn] == out else nodey[0])
    c.line([(xo, yout), (962, yout)]); c.dot(xo, yout)
    pin(c, 962, yout, "", "r")
    c.text(956, yout - 8, ctx.netname(cfg["out"]), 11, BLACK, "end", True)
    cap(c, 962, yout + 3.5, yout + 63); gnd(c, 962, yout + 63)
    c.text(992, yout + 90, "C_L %s" % cfg["cl"], 10.5, BLUE, "end")
    # ibias current source on tail ref (cfg handled by bias pin role)
    for n in (T["pair"] + [T["tail"]]):
        ctx.placed.add(n)
