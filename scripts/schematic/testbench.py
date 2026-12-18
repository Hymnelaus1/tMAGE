"""Testbench drawings from the real deck text (work/cand0/<test>_agent.sp)."""
import re
from svg import *
from netlist import tokens, num, eng


def read_deck(path):
    ports, els, insts, ana, meas, in_sub, comments = [], {}, [], [], [], False, []
    for raw in open(path, errors="replace").read().splitlines():
        l = raw.strip()
        if not l:
            continue
        low = l.lower()
        if low.startswith(".subckt"):
            in_sub = True; ports = tokens(l)[2:]; sub = tokens(l)[1]; continue
        if low.startswith(".ends"):
            in_sub = False; continue
        if in_sub:
            continue
        if l.startswith("*"):
            comments.append(l); continue
        tk = tokens(l)
        k = tk[0][0].lower()
        if low.startswith((".ac", ".dc", ".tran", ".op")):
            ana.append(l)
        elif low.startswith(".meas"):
            meas.append(l)
        elif k == "x":
            insts.append(dict(name=tk[0], nets=tk[1:-1], sub=tk[-1]))
        elif k in "vicrl":
            els[tk[0]] = dict(name=tk[0], nodes=tk[1:3], rest=tk[3:], text=l)
    return dict(ports=ports, els=els, insts=insts, ana=ana, meas=meas, comments=comments)


def vf(x, u="V"):
    return ("%g " % x) + u


def srcval(e):
    r = [x.lower() for x in e["rest"]]
    if r and r[0] == "pulse":
        v = [num(x) for x in r[1:8]]
        return "pulse", "%g V -> %g V" % (v[0], v[1]), \
            "PULSE V1=%s V2=%s TD=%s TR=%s TF=%s PW=%s PER=%s" % tuple(eng(x, u) for x, u in zip(v, "VVsssss") ) + ("" if len(v) == 7 else "")
    dc = ac = None
    i = 0
    parts = []
    while i < len(r):
        if r[i] == "dc" and i + 1 < len(r):
            dc = num(r[i + 1]); i += 2
        elif r[i] == "ac" and i + 1 < len(r):
            ac = (num(r[i + 1]), num(r[i + 2]) if i + 2 < len(r) and num(r[i + 2]) is not None else 0); i += 3 if i + 2 < len(r) and num(r[i+2]) is not None else 2
        else:
            if dc is None and num(r[i]) is not None:
                dc = num(r[i])
            i += 1
    short = []
    if dc is not None: short.append("dc %g" % dc)
    if ac: short.append("ac %g\u2220%g" % (ac[0], ac[1]))
    return None, ", ".join(short), " ".join(e["rest"])


def hground(c, x, y):   # ground symbol pointing left; (x,y) is the connection point
    c.line([(x, y), (x - 8, y)]); c.line([(x - 8, y - 9), (x - 8, y + 9)]); c.line([(x - 12, y - 5.5), (x - 12, y + 5.5)]); c.line([(x - 16, y - 2), (x - 16, y + 2)])


def lbl(c, x, y, t, side="l"):
    c.line([(x, y), (x - 14, y)])
    c.text(x - 17, y + 4, t, 10, BLACK, "end")


class TB:
    def __init__(s, c, deck, roles, notes):
        s.c, s.d, s.roles, s.drawn, s.full = c, deck, roles, set(), notes

    def source_h(s, xr, y, el, ammeter=False):
        """horizontal source whose + terminal is at (xr, y) [right]; - terminal to ground or label. returns nothing"""
        c = s.c
        kind = "i" if el["name"][0].lower() == "i" else "v"
        xc = xr - 23
        vsrc_h(c, xc, y, 11, "right", kind)
        if el["nodes"][1] in ("0", "gnd"):
            hground(c, xc - 23, y)
        else:
            lbl(c, xc - 23, y, el["nodes"][1])
        name, short, full = srcval(el)
        c.text(xc, y - 15, el["name"], 10.5, BLUE, "middle", True)
        if name == "pulse":
            c.text(xc + 12, y + 23, name + " " + short, 9.5, GREY, "end")
        else:
            c.text(xc + 12, y + 23, short, 9.5, GREY, "end")
        s.full.append("%s  %s" % (el["name"], full))
        s.drawn.add(el["name"])

    def copy(s, ox, oy, inst, first, feedback_servo=True, ammeter=False, row_order=None):
        c, d = s.c, s.d
        els = d["els"]
        pn = dict(zip([p.lower() for p in d["ports"]], inst["nets"]))
        role = {r: p for p, r in s.roles.items()}
        net = lambda r: pn.get(role[r].lower()) if r in role else None
        bx, by, w = ox + 150, oy + 50, 70
        out = net("output"); inn = net("input_neg"); inp = net("input_pos"); bias = net("bias_voltage") or net("bias_current")
        feedback = (inn == out)
        h = 170
        c.rect(bx, by, w, h)
        c.text(bx + w - 6, by + h / 2 + 4, inst["name"], 11, BLUE, "end", True)
        rows = {"input_pos": by + 30, "input_neg": by + 82, "bias": by + 134}
        if feedback:
            rows = {"input_pos": by + 30, "bias": by + 82, "input_neg": by + 134}
        pins = [("input_pos", inp, rows["input_pos"], "vinp"), ("input_neg", inn, rows["input_neg"], "vinn"), ("bias", bias, rows["bias"], "vbias")]
        labels_needed = []
        for key, n, y, txt in pins:
            if n is None:
                continue
            c.line([(bx, y), (bx - 34, y)])
            c.text(bx + 5, y + 4, txt, 9.5, GREY)
            src = [e for e in els.values() if e["nodes"][0] == n and e["name"][0].lower() in "vi"]
            if key == "input_neg" and feedback:
                continue
            if src:
                s.source_h(bx - 34, y, src[0])
                if src[0]["nodes"][1] not in ("0", "gnd"):
                    labels_needed.append(src[0]["nodes"][1])
            elif not first and key == "bias":
                pass
            if not src:
                lbl(c, bx - 34, y, n)
        # vdd (top)
        vn = net("supply_pos"); xv = bx + 42
        c.line([(xv, by), (xv, by - 8)])
        c.text(xv + 5, by + 13, "vdd", 9.5, GREY)
        vs = [e for e in els.values() if e["nodes"][0] == vn and e["name"][0].lower() == "v"]
        yv = by - 38
        if ammeter:
            c.line([(xv, by - 8), (xv, by - 8)]); 
            c.circle(xv, by - 20, 11); c.text(xv, by - 16.5, "A", 11, BLACK, "middle", True)
            c.line([(xv, by), (xv, by - 9)]); c.line([(xv, by - 31), (xv, yv)])
            c.text(xv + 16, by - 16, "i(%s)" % (vs[0]["name"] if vs else "vdd"), 10, BLUE)
        else:
            c.line([(xv, by), (xv, yv)])
        if vs:
            c.line([(xv, yv), (xv - 4 - 12, yv)]) if False else None
            c.line([(xv, yv), (bx + 18 - 0, yv)])
            s.source_h(bx + 18, yv, vs[0])
        else:
            lbl(c, xv, yv, vn)
        # vss (bottom)
        xs_ = bx + 42
        c.line([(xs_, by + h), (xs_, by + h + 8)]); gnd(c, xs_, by + h + 8)
        c.text(xs_ + 5, by + h - 5, "vss", 9.5, GREY)
        for e in els.values():
            if e["nodes"][0] == net("supply_neg") and e["nodes"][1] == "0" and e["name"] not in s.drawn:
                s.drawn.add(e["name"]); s.full.append("%s  %s (vss = 0 V reference)" % (e["name"], " ".join(e["rest"])))
        # out
        xo = bx + w + 48
        c.line([(bx + w, by + 30 if False else by + 30), (xo, by + 30)]) if False else None
        yo = by + 30 if not feedback else by + 30
        c.line([(bx + w, yo), (xo, yo)])
        c.text(bx + w - 5, yo + 4, "vout", 9.5, GREY, "end")
        c.text(xo - 22, yo - 7, out, 10, BLACK, "middle")
        cl = [e for e in els.values() if e["name"][0].lower() == "c" and out in e["nodes"]]
        c.dot(xo, yo)
        if cl:
            cap(c, xo, yo, yo + 56); gnd(c, xo, yo + 56)
            v = num(cl[0]["rest"][0])
            c.text(xo + 12, yo + 30, "%s %sF" % (cl[0]["name"], eng(v)), 10, BLUE)
            s.drawn.add(cl[0]["name"]); s.full.append("%s  %s" % (cl[0]["name"], cl[0]["rest"][0]))
        # feedback path
        if feedback:
            xf = bx - 44
            yfb = by + h + 36
            yi = rows["input_neg"]
            xfo = bx + w + 26
            c.line([(bx, yi), (xf, yi), (xf, yfb), (xfo, yfb), (xfo, yo)]); c.dot(xfo, yo)
            c.text(xf + 6, yfb + 15, "feedback: vinn = vout (unity-gain follower)", 10, GREY, "start")
        else:
            lf = [e for e in els.values() if e["name"][0].lower() == "l" and e["nodes"][0] == out and e["nodes"][1] == inn]
            cf = [e for e in els.values() if e["name"][0].lower() == "c" and inn in e["nodes"] and "0" in e["nodes"]]
            if lf:
                yi = rows["input_neg"]; yfb = by + h + 36; xf = bx - 44
                c.line([(bx, yi), (xf, yi), (xf, yfb), (xf + 40, yfb)]); res(c, xf + 40, xf + 100, yfb); c.line([(xf + 100, yfb), (xo, yfb), (xo, yo)])
                c.text(xf + 70, yfb + 20, "%s %sH (DC servo)" % (lf[0]["name"], eng(num(lf[0]["rest"][0]))), 10, BLUE, "middle")
                s.drawn.add(lf[0]["name"]); s.full.append("%s  %s" % (lf[0]["name"], lf[0]["rest"][0]))
                if cf:
                    cap(c, xf, yfb, yfb + 40) if False else None
                    c.line([(xf, yfb), (xf, yfb + 22)]); cap(c, xf, yfb + 22, yfb + 62); gnd(c, xf, yfb + 62)
                    c.text(xf + 12, yfb + 44, "%s %sF" % (cf[0]["name"], eng(num(cf[0]["rest"][0]))), 10, BLUE)
                    s.drawn.add(cf[0]["name"]); s.full.append("%s  %s" % (cf[0]["name"], cf[0]["rest"][0]))
        # standalone label-node sources (cm_x)
        for ln in set(labels_needed):
            es = [e for e in els.values() if e["nodes"][0] == ln and e["name"][0].lower() == "v"]
            if es:
                e = es[0]; x = ox + 60; y0 = by + h + 80
                lbl_xy = (x, y0)
                c.line([(x, y0), (x, y0 + 14)]); c.text(x + 6, y0 + 8, ln, 10, BLACK) if False else None
                vsrc_v(c, x, y0 + 36, 11)
                c.line([(x, y0 + 36 + 21), (x, y0 + 36 + 28)]); gnd(c, x, y0 + 64)
                c.line([(x, y0 + 57), (x, y0 + 64)])
                c.text(x, y0 - 4, ln, 10, BLACK, "middle")
                _, short, full = srcval(e)
                c.text(x + 16, y0 + 30, e["name"], 10.5, BLUE, "start", True)
                c.text(x + 16, y0 + 43, short, 9.5, GREY)
                s.full.append("%s  %s" % (e["name"], full)); s.drawn.add(e["name"])
        # supply source for biased pin if source drawn elsewhere
        return bx, by


def draw_testbench(c, deckfile, roles, name, test, extra_title=""):
    d = read_deck(deckfile)
    notes = []
    tb = TB(c, d, roles, notes)
    c.text(20, 22, "%s : %s testbench" % (name, test), 14, BLUE, "start", True)
    c.text(20, 38, "drawn from the deck %s (transistor-level circuit: circuit.svg)" % ("/".join(str(deckfile).split("/")[-4:])), 10, GREY)
    n = len(d["insts"])
    c.text(20, 52, "DUT instance(s): " + ", ".join("%s = %s" % (i["name"], i["sub"]) for i in d["insts"]), 10, GREY)
    cw = 330 if n > 1 else 0
    for i, inst in enumerate(d["insts"]):
        ox = 30 + i * 310 if n > 1 else 150
        oy = 70
        tb.copy(ox, oy, inst, i == 0, ammeter=(test == "power_area"))
        if n > 1:
            cap_ = {"xd": "differential drive (AC 1 V diff.)", "xc": "common-mode drive", "xs": "supply drive (AC on vdd)"}.get(inst["name"].lower(), "")
            c.text(ox + 150, oy + 262, cap_, 10.5, BLACK, "start", True)
    undrawn = [e for e in d["els"] if e not in tb.drawn]
    y = 560
    c.rect(12, y - 14, 976, 88, dash="4 3", color="#999999", sw=1)
    c.text(20, y, "Deck values", 10.5, BLUE, "start", True)
    import textwrap
    y += 12
    lines = ["; ".join(notes)] if notes else []
    for ln in textwrap.wrap("  |  ".join(notes), 190)[:3]:
        c.text(20, y, ln, 9, GREY); y += 10.5
    for a in d["ana"]:
        c.text(20, y, "analysis: " + a, 9, BLACK); y += 10.5
    ms = [m.split()[2] if len(m.split()) > 2 else m for m in d["meas"]]
    for ln in textwrap.wrap("measurements (.meas): " + " ".join(ms), 190)[:2]:
        c.text(20, y, ln, 9, GREY); y += 10.5
    if undrawn:
        c.text(20, y, "deck elements not drawn: " + " ".join(undrawn), 9, "#a00000")
    return undrawn
