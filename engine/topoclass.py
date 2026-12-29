#!/usr/bin/env python3
"""topoclass.py - deterministic topology-class recognizer for differential amplifiers.

classify(netlist, subckt=None) -> dict   (one value per axis + class_id, supported, confidence, evidence)

The recognizer works on the flattened device graph (nodes, drain/gate/source connections), never on
device or net names (names are used only as a weak hint to find the two supply pins).
It reuses the parser/flattener of engine/cardgen.py read-only. No LLM, standard library only.

Axes:
  input_pair   nmos | pmos | complementary | none
  load         current_mirror | diode | resistor | current_source | cascode_mirror | folded_cascode | other
  tail         transistor | cascode | resistor | none | ideal_source
  output       single_ended | fully_differential        (+ cmfb: yes | no)
  degeneration none | resistor | transistor
  stages       1 | 2 | 3+                                (+ compensation: Miller cap / nulling R)
  bias         external_voltage_pin | external_current_pin | internal_network | self_biased
  class_id     canonical label, e.g. 1s_nmos_mirror, 1s_pmos_mirror, 1s_nmos_telescopic, folded_cascode, 2s_miller
  supported    True when the golden-method test plan applies (single-ended, one input pair)

Evidence format (result["evidence"]): a dict of blocks, each block a dict with a "devices" list (device
names after flattening) plus block-specific nets:
  input_pair   {devices, gates, source_node, drains, kind: plain|degenerated_common|degenerated_bridge|supply_source}
  tail         {devices, node, kind}
  degeneration {devices, kind, node}
  load         {side_a: {...}, side_b: {...}, kind, devices}
  output       {pins, net, side}
  stages       {chain: [{device, gate, out, mode}], miller: {cap, nulling_r, from_net, to_net}}
  bias         {nets: {net: kind}, devices}
  cmfb         {sense_net, elements, ...}
  summary      list of one-line human readable strings
"""
import itertools
import os
import re
import sys
import tempfile
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import cardgen  # noqa: E402  (read-only reuse of the parser / flattener)

POS_HINT = re.compile(r"(vdd|vcc|vpos|avdd|dvdd|vdda|supply_pos)")
NEG_HINT = re.compile(r"(vss|gnd|vee|avss|vneg|vssa|supply_neg)")


def _opp(t):
    return "p" if t == "n" else "n"


def _pol(t):
    return "nmos" if t == "n" else "pmos"


class _Pair(object):
    pass


class Graph(object):
    """Device graph of one flattened sub-circuit."""

    def __init__(self, mos, pas, srcs, pins):
        self.warnings = []
        self.mos = []
        self.mos_caps = []
        for m in mos:
            if m.typ not in ("n", "p"):
                self.warnings.append("device %s ignored (unknown model %s)" % (m.name, m.model))
                continue
            if m.d == m.s:
                self.mos_caps.append(m)
                continue
            self.mos.append(m)
        self.pins = [p.lower() for p in pins]
        self.pinset = set(self.pins)
        self.byd = defaultdict(list)
        self.byg = defaultdict(list)
        self.bys = defaultdict(list)
        for m in self.mos:
            self.byd[m.d].append(m)
            self.byg[m.g].append(m)
            self.bys[m.s].append(m)
        self.res = [p for p in pas if p["kind"] == "r" and len(p["nodes"]) == 2 and p["nodes"][0] != p["nodes"][1]]
        self.caps = [p for p in pas if p["kind"] == "c" and len(p["nodes"]) == 2 and p["nodes"][0] != p["nodes"][1]]
        self.srcs = srcs
        self.rat = defaultdict(list)
        for r in self.res:
            for n in r["nodes"]:
                self.rat[n].append(r)
        self.sup_pos = set()
        self.sup_neg = set()
        self._find_supplies()
        self.sup = self.sup_pos | self.sup_neg

    # ---- helpers
    @staticmethod
    def other(el, n):
        a, b = el["nodes"]
        return b if a == n else a

    def is_sup(self, n):
        return n in self.sup

    def weff(self, m):
        if m.w is None:
            return None
        return m.w * (m.nf or 1.0) * (m.m or 1.0)

    def by_name(self, name):
        for m in self.mos:
            if m.name == name:
                return m
        return None

    # ---- supplies
    def _find_supplies(self):
        cands = list(self.pins)
        if "0" not in cands:
            cands.append("0")

        def score(n, typ):
            return sum(1 for m in self.mos if m.typ == typ and (m.s == n or m.b == n))

        best_pos, bp = None, 0
        for n in cands:
            sc = score(n, "p") + (10 if POS_HINT.search(n) else 0)
            if score(n, "p") <= score(n, "n") and not POS_HINT.search(n):
                continue
            if sc > bp:
                best_pos, bp = n, sc
        best_neg, bn = None, 0
        for n in cands:
            if n == best_pos:
                continue
            sc = score(n, "n") + (10 if (NEG_HINT.search(n) or n == "0") else 0)
            if score(n, "n") <= score(n, "p") and not (NEG_HINT.search(n) or n == "0"):
                continue
            if sc > bn:
                best_neg, bn = n, sc
        if best_pos is not None and bp >= 2:
            self.sup_pos.add(best_pos)
        if best_neg is not None and bn >= 2:
            self.sup_neg.add(best_neg)
        # extra supplies named like supplies
        for n in cands:
            if POS_HINT.search(n) and n not in self.sup_neg:
                self.sup_pos.add(n)
            elif NEG_HINT.search(n) and n not in self.sup_pos:
                self.sup_neg.add(n)
        if "0" in cands and "0" not in self.sup_pos and not self.sup_neg:
            self.sup_neg.add("0")

    # ---- element lookups
    def res_between(self, x, y):
        return [r for r in self.rat[x] if self.other(r, x) == y]

    def mos_between(self, x, y, typ):
        return [m for m in self.mos if m.typ == typ and set((m.d, m.s)) == set((x, y))]

    def is_diode(self, m):
        return m.g == m.d

    # ---- matching test for a pair
    def matched(self, a, b):
        wa, wb = self.weff(a), self.weff(b)
        rw = None if (wa is None or wb is None) else abs(wa - wb) / max(abs(wa), abs(wb), 1e-30)
        rl = None if (a.l is None or b.l is None) else abs(a.l - b.l) / max(abs(a.l), abs(b.l), 1e-30)
        ok = (rw is None or rw < 0.15) and (rl is None or rl < 0.05)
        return ok, (rw is not None and rl is not None)

    # ---- latch (regenerative loop)
    def cross_coupled(self):
        out = []
        for a, b in itertools.combinations(self.mos, 2):
            if a.d == b.d or a.g == a.d or b.g == b.d:
                continue
            if a.g == b.d and b.g == a.d:
                out.append((a, b))
        return out

    # ---- degeneration search for a pair whose sources differ
    def _index(self):
        """v5.8 WP9: node-keyed lookup tables for degen_between (it ran once per candidate pair and scanned element lists each time: minutes on 2000+ MOS).
        Same elements, same order as the direct scans. rfirst[x] = {other node: first resistor}, rall[x, y] = resistors x-y, chan[typ, {x, y}] = MOSFETs
        with that channel, ends[typ, x] = [(far channel node, device)], endby[typ, x] = {far node: [devices]}, nb[typ, x] = all nodes one element away."""
        rfirst, rall, chan = defaultdict(dict), defaultdict(list), defaultdict(list)
        for x, els in list(self.rat.items()):
            for r in els:
                o = self.other(r, x)
                rfirst[x].setdefault(o, r)
                rall[x, o].append(r)
        ends, endby, nb = defaultdict(list), defaultdict(dict), defaultdict(set)
        for m in self.mos:
            chan[m.typ, frozenset((m.d, m.s))].append(m)
        for x in set(self.bys) | set(self.byd):
            for m in self.bys.get(x, []) + self.byd.get(x, []):
                t = m.s if m.d == x else m.d
                ends[m.typ, x].append((t, m))
                endby[m.typ, x].setdefault(t, []).append(m)
        for (typ, x), v in ends.items():
            nb[typ, x].update(t for t, _ in v)
        for typ in ("n", "p"):
            for x, v in rfirst.items():
                nb[typ, x].update(v)
        return rfirst, rall, chan, ends, endby, nb

    def degen_between(self, a, b, ix=None):
        sa, sb = a.s, b.s
        if self.is_sup(sa) or self.is_sup(sb):
            return None
        rfirst, rall, chan, ends, endby, nb = ix or self._index()
        na, n2 = nb.get((a.typ, sa), ()), nb.get((a.typ, sb), ())
        if sb not in na and (not na or na.isdisjoint(n2)):   # neither a bridge element nor a common node: nothing below can match
            return None
        pair_names = set((a.name, b.name))
        # bridge: one element directly between the two sources
        rr = rall.get((sa, sb))
        if rr:
            return {"kind": "resistor", "mode": "bridge", "node": None, "devices": [r["name"] for r in rr]}
        mm = [m for m in chan.get((a.typ, frozenset((sa, sb))), ()) if m.name not in pair_names]
        if mm:
            return {"kind": "transistor", "mode": "bridge", "node": None, "devices": [m.name for m in mm]}
        # common node: element sa-T and element sb-T of the same kind
        other_b = rfirst.get(sb, {})
        for ra in self.rat.get(sa, ()):
            t = self.other(ra, sa)
            if t not in (sa, sb) and t in other_b:
                return {"kind": "resistor", "mode": "common", "node": t, "devices": [ra["name"], other_b[t]["name"]]}
        far_b = endby.get((a.typ, sb), {})
        for t, ma in ends.get((a.typ, sa), ()):
            if ma.name in pair_names or t in (sa, sb):
                continue
            for mb in far_b.get(t, ()):
                if mb.name not in pair_names and mb is not ma:
                    return {"kind": "transistor", "mode": "common", "node": t, "devices": [ma.name, mb.name]}
        return None

    # ---- all source-coupled pair candidates
    def find_pairs(self):
        out = []
        ix = self._index()
        for a, b in itertools.combinations(self.mos, 2):
            if a.typ != b.typ or a.g == b.g or a.d == b.d:
                continue
            if a.g == b.d and b.g == a.d:
                continue
            if self.is_sup(a.g) or self.is_sup(b.g):
                continue
            ok, known = self.matched(a, b)
            if not ok:
                continue
            p = _Pair()
            p.a, p.b, p.known = a, b, known
            p.internal = bool(self.byd.get(a.g)) or bool(self.byd.get(b.g))   # .get: byd is a defaultdict, an earlier byd[net] lookup must not make a net look like a drain net
            p.degen = None
            if a.s == b.s:
                p.kind = "supply_source" if self.is_sup(a.s) else "plain"
                p.tail_nodes = [a.s]
            else:
                dg = self.degen_between(a, b, ix)
                if dg is None:
                    continue
                p.degen = dg
                p.kind = "degenerated_" + dg["mode"]
                p.tail_nodes = [dg["node"]] if dg["mode"] == "common" else [a.s, b.s]
            p.pin_gates = (a.g in self.pinset) + (b.g in self.pinset)
            out.append(p)
        return out


# ----------------------------------------------------------------------------------------------
# block analysis
# ----------------------------------------------------------------------------------------------
class _Ctx(object):
    pass


def _stack(G, net, typ, exclude):
    """Series stack of `typ` devices going from drain net `net` down to a supply."""
    first = [m for m in G.byd[net] if m.typ == typ and m.name not in exclude]
    if not first:
        return []
    first.sort(key=lambda m: (0 if m.g == m.d else 1, m.name))
    stack = [first[0]]
    cur = first[0]
    while not G.is_sup(cur.s):
        nxt = [m for m in G.byd[cur.s] if m.typ == typ and m.name not in exclude and m not in stack]
        if not nxt:
            break
        nxt.sort(key=lambda m: (0 if m.g == m.d else 1, m.name))
        stack.append(nxt[0])
        cur = nxt[0]
    return stack


def _side(G, X, t, exclude):
    """Analyse what hangs on a pair drain net X (pair type t)."""
    o = _opp(t)
    s = {"net": X, "fold": None, "fold_src": [], "up": [], "src_load": None, "top": X, "stack": [],
         "res": [], "nets": [X]}
    fold = [m for m in G.bys[X] if m.typ == o and m.name not in exclude and not G.is_sup(m.d)]
    ups = [m for m in G.bys[X] if m.typ == t and m.name not in exclude and m.d != X]
    top = X
    if fold:
        s["fold_src"] = [m for m in G.byd[X] if m.typ == o and m.name not in exclude]
        s["fold"] = fold[0]
        top = fold[0].d
        s["nets"].append(top)
        s["stack"] = _stack(G, top, t, exclude)
    else:
        guard = 0
        while ups and guard < 3:
            u = ups[0]
            if G.is_sup(u.d):
                s["src_load"] = u          # source-side (diode / follower) load towards the supply
                break
            s["up"].append(u)
            top = u.d
            s["nets"].append(top)
            ups = [m for m in G.bys[top] if m.typ == t and m.name not in exclude and m.d != top
                   and m not in s["up"]]
            guard += 1
        if s["src_load"] is None:
            s["stack"] = _stack(G, top, o, exclude)
    s["top"] = top
    for r in G.rat[top]:
        if G.is_sup(G.other(r, top)):
            s["res"].append(r)
    for m in s["stack"]:
        for n in (m.d, m.s):
            if n not in s["nets"]:
                s["nets"].append(n)
    return s


def _classify_load(G, sA, sB):
    """-> (kind, confidence, note)"""
    if sA["fold"] is not None or sB["fold"] is not None:
        return "folded_cascode", 1.0, "opposite-type device with source on a pair drain (folding node)"
    if sA["src_load"] is not None or sB["src_load"] is not None:
        ld = [x["src_load"] for x in (sA, sB) if x["src_load"] is not None]
        if all(m.g == m.d for m in ld):
            return "diode", 0.9, "same-type diode-connected devices between supply and pair drains"
        return "other", 0.4, "source-side load device with non-diode gate"
    if not sA["stack"] and not sB["stack"]:
        if sA["res"] or sB["res"]:
            conf = 1.0 if (sA["res"] and sB["res"]) else 0.7
            return "resistor", conf, "resistor from pair drain to supply"
        return "other", 0.3, "no load device recognised on the pair drains"
    if sA["stack"] and sB["stack"]:
        bA, bB = sA["stack"][-1], sB["stack"][-1]
        depth = max(len(sA["stack"]), len(sB["stack"]))
        if bA.g == bB.g:
            g = bA.g
            nets_in_load = set()
            for st in (sA, sB):
                for m in st["stack"]:
                    nets_in_load.add(m.d)
                nets_in_load.add(st["top"])
                nets_in_load.add(st["net"])
            ref_like = g in nets_in_load
            if depth >= 2:
                if ref_like:
                    return "cascode_mirror", 1.0, "stacked devices; base gates shared with a reference node"
                return "current_source", 0.8, "cascoded current sources on a bias gate"
            if ref_like:
                return "current_mirror", 1.0, "diode-connected device sharing its gate with the mirror device"
            return "current_source", 0.9, "load devices with a common externally driven gate"
        if all(st["stack"][0].g == st["stack"][0].d for st in (sA, sB)):
            return "diode", 1.0, "each pair drain loaded by its own diode-connected device"
        return "other", 0.4, "load devices with unrelated gates"
    # only one side has a load device
    one = sA if sA["stack"] else sB
    if one["stack"][0].g == one["stack"][0].d:
        return "diode", 0.6, "only one pair drain has a diode load"
    return "other", 0.4, "load only on one pair drain"


def _tail(G, pair, excl):
    t = pair.a.typ
    nodes = pair.tail_nodes
    T = nodes[0]
    info = {"node": T if len(nodes) == 1 else nodes[:], "devices": [], "kind": "none", "gate_nets": [], "conf": 1.0,
            "note": ""}
    if G.is_sup(T):
        info["note"] = "pair sources/degeneration go directly to the supply"
        return info
    skip = set(excl)
    if pair.degen:
        skip |= set(pair.degen["devices"])
    devs = [m for m in G.byd[T] if m.typ == t and m.name not in skip]
    if devs:
        devs.sort(key=lambda m: m.name)
        mt = devs[0]
        info["devices"] = [m.name for m in devs]
        info["gate_nets"] = sorted(set(m.g for m in devs))
        if G.is_sup(mt.s):
            info["kind"] = "transistor"
            return info
        below = [m for m in G.byd[mt.s] if m.typ == t and m.name not in skip and m is not mt]
        if below:
            chain = [mt, below[0]]
            while not G.is_sup(chain[-1].s):
                nx = [m for m in G.byd[chain[-1].s] if m.typ == t and m not in chain and m.name not in skip]
                if not nx:
                    break
                chain.append(nx[0])
            info["kind"] = "cascode"
            info["devices"] = [m.name for m in chain]
            info["gate_nets"] = sorted(set(m.g for m in chain))
            return info
        if any(G.is_sup(G.other(r, mt.s)) for r in G.rat[mt.s]):
            info["kind"] = "transistor"
            info["note"] = "tail transistor with its own source resistor"
            return info
        info["kind"] = "transistor"
        info["conf"] = 0.6
        info["note"] = "tail transistor source is not tied to a supply"
        return info
    rs = [r for r in G.rat[T] if G.is_sup(G.other(r, T))]
    if rs:
        info["kind"] = "resistor"
        info["devices"] = [r["name"] for r in rs]
        return info
    for sc in G.srcs:
        if sc["kind"] == "i" and T in sc["nodes"]:
            info["kind"] = "ideal_source"
            info["devices"] = [sc["name"]]
            return info
    if T in G.pinset:
        info["note"] = "tail node is a pin (externally supplied tail current)"
        info["conf"] = 0.6
    else:
        info["note"] = "no tail element found"
        info["conf"] = 0.5
    return info


def _find_outputs(G, in_gates, exclude_nets):
    cands = []
    for n in G.pins:
        if G.is_sup(n) or n in in_gates or n in exclude_nets:
            continue
        ds = G.byd[n]
        if not ds:
            continue
        # a pure bias reference node: every drain device is diode connected and nothing else
        if all(m.g == m.d for m in ds) and not G.bys[n]:
            continue
        cands.append(n)
    return cands


def _miller(G, cur_nets, out_nets):
    """Capacitor from a stage input net (optionally through one resistor) to a stage output net."""
    cur, outs = set(cur_nets), set(out_nets)

    def reach(n, S):
        if n in S:
            return n, None
        for r in G.rat[n]:
            o = G.other(r, n)
            if o in S:
                return o, r
        return None, None

    for c in G.caps:
        a, b = c["nodes"]
        for x, y in ((a, b), (b, a)):
            ux, rx = reach(x, cur)
            vy, ry = reach(y, outs)
            if ux is not None and vy is not None:
                return {"cap": c["name"], "nulling_r": (rx or ry or {}).get("name") if (rx or ry) else None,
                        "from_net": ux, "to_net": vy}
    return None


def _cmfb(G, outs, pair_devs):
    """Common-mode feedback detection for a fully differential amplifier."""
    outs = list(outs)
    if len(outs) < 2:
        return None
    ev = {}
    # (a) passive sense net: resistor / capacitor links from >= 2 output nets to a common node
    link = defaultdict(set)
    elems = defaultdict(list)
    for el in G.res + G.caps:
        a, b = el["nodes"]
        for x, y in ((a, b), (b, a)):
            if x in outs and y not in outs and not G.is_sup(y):
                link[y].add(x)
                elems[y].append(el["name"])
    for n, s in link.items():
        if len(s) >= 2:
            drives = [m.name for m in G.byg[n]]
            if drives:
                return {"kind": "passive_sense", "sense_net": n, "elements": elems[n], "drives": drives}
            return {"kind": "passive_sense_unused", "sense_net": n, "elements": elems[n], "drives": []}
    # (b) active sense: matched pair with the gates on two output nets
    for a, b in itertools.combinations(G.mos, 2):
        if a.typ == b.typ and a.g != b.g and a.g in outs and b.g in outs and a.name not in pair_devs:
            return {"kind": "active_sense", "sense_net": None, "elements": [a.name, b.name], "drives": []}
    return ev or None


def _bias_kind(G, net, signal_nets):
    if net in signal_nets:
        return "self_biased"
    if G.is_sup(net):
        return "internal_network"
    if net in G.pinset:
        for m in G.byd[net]:
            if m.g == net:
                return "external_current_pin"
        # reference through a cascode: drain device whose stack base has gate == net
        return "external_voltage_pin"
    return "internal_network"


# ----------------------------------------------------------------------------------------------
# main entry
# ----------------------------------------------------------------------------------------------
def _fmt_dev(names):
    return ",".join(names)


def classify_graph(G, name=""):
    res = {"subckt": name, "pins": list(G.pins), "is_da": False, "class_id": "not_da",
           "input_pair": "none", "load": None, "tail": None, "output": None, "cmfb": "no",
           "degeneration": "none", "stages": None, "compensation": None, "bias": None,
           "supported": False, "unsupported_reason": None, "confidence": 0.0, "axis_confidence": {},
           "evidence": {}, "warnings": list(G.warnings)}
    ev = res["evidence"]
    summary = []
    ev["summary"] = summary
    if not G.mos:
        res["unsupported_reason"] = "no MOSFET found"
        return res

    # ---- latch / regenerative loop
    cc = G.cross_coupled()
    pairs = G.find_pairs()
    inp = [p for p in pairs if not p.internal]
    if cc:
        res["class_id"] = "latch_comparator"
        res["unsupported_reason"] = "cross-coupled (regenerative) devices: comparator / latch, not a linear differential amplifier"
        res["confidence"] = 0.9
        ev["latch"] = {"devices": sorted(set(x.name for pr in cc for x in pr)),
                       "pairs": [[a.name, b.name] for a, b in cc]}
        if inp:
            ev["input_pair"] = {"devices": [inp[0].a.name, inp[0].b.name], "gates": [inp[0].a.g, inp[0].b.g],
                                "source_node": inp[0].a.s}
        summary.append("latch: cross-coupled %s" % "; ".join("%s/%s" % (a.name, b.name) for a, b in cc))
        return res
    if not inp:
        res["class_id"] = "not_da"
        res["unsupported_reason"] = "no source-coupled input pair with undriven (input) gates found"
        res["confidence"] = 0.85
        summary.append("no input pair")
        return res

    # ---- choose the input pair
    def rank(p):
        return ({"plain": 0, "degenerated_common": 1, "degenerated_bridge": 1, "supply_source": 2}[p.kind],
                -p.pin_gates, p.a.name)
    inp.sort(key=rank)
    P = inp[0]
    t = P.a.typ
    gates = set((P.a.g, P.b.g))
    comp = [p for p in inp[1:] if p.a.typ != t and set((p.a.g, p.b.g)) == gates]
    others = [p for p in inp[1:] if p not in comp and set((p.a.g, p.b.g)) != gates
              and p.a.name not in (P.a.name, P.b.name) and p.b.name not in (P.a.name, P.b.name)]
    # a second same-type pair with different gates is only counted as "another input pair" when
    # it is not just the mirror image of the chosen pair
    others = [p for p in others if p.kind != "supply_source"]
    conf = {}
    excl = set((P.a.name, P.b.name))
    if comp:
        excl |= set((comp[0].a.name, comp[0].b.name))
    pair_dev_names = set(excl)

    res["input_pair"] = "complementary" if comp else _pol(t)
    ev["input_pair"] = {"devices": [P.a.name, P.b.name], "gates": [P.a.g, P.b.g],
                        "source_node": (P.tail_nodes[0] if len(P.tail_nodes) == 1 else P.tail_nodes),
                        "drains": [P.a.d, P.b.d], "kind": P.kind}
    if comp:
        ev["input_pair"]["complementary_devices"] = [comp[0].a.name, comp[0].b.name]
        # complementary input (only added for such circuits): an n pair and a p pair on the same two gate nets; at least one of them conducts near each rail
        # (rail-to-rail input, Sansen, Analog Design Essentials, ch. 11 p.301-303)
        res["complementary_input"] = dict(("%smos" % q.a.typ, {"devices": [q.a.name, q.b.name], "source_nodes": sorted(set((q.a.s, q.b.s)))}) for q in (P, comp[0]))
    if others:
        ev["input_pair"]["other_pairs"] = [[p.a.name, p.b.name] for p in others]
    summary.append("input_pair %s: %s/%s gates %s,%s source %s" % (
        res["input_pair"], P.a.name, P.b.name, P.a.g, P.b.g, ev["input_pair"]["source_node"]))
    conf["input_pair"] = 1.0
    if not P.known:
        conf["input_pair"] -= 0.05
    if P.pin_gates < 2:
        conf["input_pair"] -= 0.15
    if P.kind == "supply_source":
        conf["input_pair"] -= 0.3

    # ---- degeneration
    if P.degen:
        res["degeneration"] = P.degen["kind"]
        ev["degeneration"] = {"devices": P.degen["devices"], "kind": P.degen["kind"], "node": P.degen["node"],
                              "mode": P.degen["mode"]}
        summary.append("degeneration %s: %s" % (P.degen["kind"], _fmt_dev(P.degen["devices"])))
        excl |= set(P.degen["devices"])
    conf["degeneration"] = 1.0

    # ---- tail
    tail = _tail(G, P, pair_dev_names)
    res["tail"] = tail["kind"]
    ev["tail"] = {"devices": tail["devices"], "node": tail["node"], "kind": tail["kind"], "note": tail["note"]}
    summary.append("tail %s: %s on %s" % (tail["kind"], _fmt_dev(tail["devices"]) or "-", tail["node"]))
    conf["tail"] = tail["conf"]
    tail_names = set(tail["devices"])

    # ---- sides, load
    ex_set = set(excl) | set(tail_names)
    sA = _side(G, P.a.d, t, ex_set)
    sB = _side(G, P.b.d, t, ex_set)
    lkind, lconf, lnote = _classify_load(G, sA, sB)
    res["load"] = lkind
    conf["load"] = lconf

    def side_ev(s):
        d = {"net": s["net"], "top": s["top"], "stack": [m.name for m in s["stack"]],
             "up_cascode": [m.name for m in s["up"]], "fold_device": s["fold"].name if s["fold"] else None,
             "fold_sources": [m.name for m in s["fold_src"]], "resistors": [r["name"] for r in s["res"]]}
        if s["src_load"] is not None:
            d["source_side_load"] = s["src_load"].name
        return d
    ev["load"] = {"kind": lkind, "note": lnote, "side_a": side_ev(sA), "side_b": side_ev(sB)}
    ldevs = []
    for s in (sA, sB):
        ldevs += [m.name for m in s["stack"]] + [m.name for m in s["up"]] + [r["name"] for r in s["res"]]
        ldevs += [m.name for m in s["fold_src"] if m.name not in ldevs]
        if s["fold"]:
            ldevs.append(s["fold"].name)
        if s["src_load"] is not None:
            ldevs.append(s["src_load"].name)
    ev["load"]["devices"] = ldevs
    summary.append("load %s: %s (%s)" % (lkind, _fmt_dev(ldevs), lnote))
    has_up = bool(sA["up"] or sB["up"])
    res["input_cascode"] = "yes" if has_up else "no"

    claimed = set(excl) | tail_names
    for s in (sA, sB):
        claimed |= set(m.name for m in s["stack"])
        claimed |= set(m.name for m in s["up"])
        claimed |= set(m.name for m in s["fold_src"])
        if s["fold"]:
            claimed.add(s["fold"].name)
        if s["src_load"] is not None:
            claimed.add(s["src_load"].name)
    f_nets = set(sA["nets"]) | set(sB["nets"])

    # ---- outputs
    in_gates = set((P.a.g, P.b.g))
    if comp:
        in_gates |= set((comp[0].a.g, comp[0].b.g))
    outs = _find_outputs(G, in_gates, set())
    # ---- stages
    first_nets = set(sA["nets"]) | set(sB["nets"])
    chain = []
    cur = set(first_nets)
    claimed_st = set(claimed)
    f_all = set(f_nets)
    level = 0
    stage_outs_by_level = []
    for _ in range(3):
        found = []
        for m in G.mos:
            if m.name in claimed_st or m.g not in cur or G.is_sup(m.g):
                continue
            if not G.is_sup(m.d) and m.d not in f_all:
                found.append((m, m.d, "cs"))
            elif G.is_sup(m.d) and not G.is_sup(m.s) and m.s not in f_all:
                found.append((m, m.s, "follower"))
        if not found:
            break
        level += 1
        louts = set()
        for m, o, mode in found:
            chain.append({"device": m.name, "gate": m.g, "out": o, "mode": mode, "level": level + 1})
            claimed_st.add(m.name)
            louts.add(o)
        stage_outs_by_level.append((set(cur), louts))
        cur = louts
        f_all |= louts
    nst = 1 + level
    res["stages"] = "1" if nst == 1 else ("2" if nst == 2 else "3+")
    ev["stages"] = {"chain": chain, "count": nst}
    conf["stages"] = 1.0
    miller = None
    for (ins, outs_l) in stage_outs_by_level:
        miller = _miller(G, ins, outs_l)
        if miller:
            break
    if miller:
        res["compensation"] = dict(miller)
        ev["stages"]["miller"] = miller
    summary.append("stages %s%s" % (res["stages"], (" Miller %s%s" % (miller["cap"], (" +nulling R " + miller["nulling_r"]) if miller["nulling_r"] else "")) if miller else ""))

    # ---- output
    if len(outs) >= 2:
        res["output"] = "fully_differential"
    else:
        res["output"] = "single_ended"
    out_net = outs[0] if len(outs) == 1 else None
    if not outs:
        # no output pin: guess the first-stage / last-stage high-impedance net
        guess = stage_outs_by_level[-1][1] if stage_outs_by_level else set([sA["top"], sB["top"]])
        outs_guess = sorted(guess)
        out_net = outs_guess[0] if outs_guess else None
        conf["output"] = 0.6
        res["warnings"].append("no output pin recognised; output guessed")
    else:
        conf["output"] = 1.0
    last_outs = stage_outs_by_level[-1][1] if stage_outs_by_level else set([sA["top"], sB["top"]])
    side = None
    if out_net == sA["top"] or out_net == sA["net"]:
        side = "a"
    elif out_net == sB["top"] or out_net == sB["net"]:
        side = "b"
    ev["output"] = {"pins": outs, "net": out_net, "side": side}
    if out_net is not None and out_net not in last_outs and res["output"] == "single_ended" and outs:
        res["warnings"].append("output pin %s is not on the last detected stage" % out_net)
        conf["output"] = 0.7
    summary.append("output %s: %s" % (res["output"], ",".join(outs) if outs else out_net))

    # ---- CMFB
    if res["output"] == "fully_differential":
        cm = _cmfb(G, outs, pair_dev_names)
        if cm:
            res["cmfb"] = "yes"
            ev["cmfb"] = cm
            summary.append("cmfb yes (%s on net %s)" % (cm["kind"], cm["sense_net"]))
        else:
            ev["cmfb"] = {"note": "no common-mode sense network found"}
            summary.append("cmfb no")
    conf["cmfb"] = 1.0

    # ---- bias
    signal = set(in_gates) | set(outs) | f_all
    for c in chain:
        signal.add(c["out"])
    bias_nets = {}
    bias_devs = []

    def add_bias(m, role):
        bias_nets[m.g] = _bias_kind(G, m.g, signal)
        bias_devs.append("%s(%s)" % (m.name, role))
    for nm in tail["devices"]:
        m = G.by_name(nm)
        if m is not None:
            add_bias(m, "tail")
    for s in (sA, sB):
        for m in s["up"]:
            add_bias(m, "input_cascode")
        for m in s["fold_src"]:
            add_bias(m, "fold_source")
        if s["fold"]:
            add_bias(s["fold"], "fold_cascode")
        ldn = set()
        for s2 in (sA, sB):
            ldn |= set(x.d for x in s2["stack"]) | set([s2["top"], s2["net"]])
        for m in s["stack"]:
            if m.g in ldn or m.g == m.d:
                continue
            if lkind == "current_mirror":
                continue
            add_bias(m, "load_bias")
    if P.degen and P.degen["kind"] == "transistor":
        for nm in P.degen["devices"]:
            m = G.by_name(nm)
            if m is not None:
                add_bias(m, "degeneration")
    for c in chain:
        so = c["out"]
        for m in G.byd[so]:
            if m.name not in claimed_st and m.g not in signal:
                add_bias(m, "stage_load")
    kinds = set(bias_nets.values())
    if "external_current_pin" in kinds:
        bk = "external_current_pin"
    elif "external_voltage_pin" in kinds:
        bk = "external_voltage_pin"
    elif "internal_network" in kinds:
        bk = "internal_network"
    else:
        bk = "self_biased"
    res["bias"] = bk
    ev["bias"] = {"nets": bias_nets, "devices": bias_devs}
    # internal sources inside the sub-circuit are part of the internal network
    int_src = [sc["name"] for sc in G.srcs if any(n in bias_nets for n in sc["nodes"])]
    if int_src:
        ev["bias"]["internal_sources"] = int_src
    summary.append("bias %s: %s" % (bk, ", ".join("%s=%s" % (k, v) for k, v in sorted(bias_nets.items())) or "-"))
    conf["bias"] = 1.0

    # ---- DA decision, class id, supported
    res["is_da"] = True
    pol = res["input_pair"]
    lmap = {"current_mirror": "mirror", "diode": "diode", "resistor": "resistor", "current_source": "isource",
            "cascode_mirror": "cascode_mirror", "other": "other"}
    suffix = ""
    if res["degeneration"] != "none":
        suffix = "_degen"
    if res["output"] == "fully_differential":
        cid = "fd_%s%s" % (pol, "_cmfb" if res["cmfb"] == "yes" else "")
    elif pol == "complementary":
        cid = "%ss_complementary" % (1 if nst == 1 else nst)
    elif nst >= 2:
        kind2 = "miller" if miller else "plain"
        cid = "%ss_%s" % (nst if nst < 3 else 3, kind2)
    elif lkind == "folded_cascode":
        cid = "folded_cascode" + ("_pmos" if pol == "pmos" else "")
    elif has_up:
        cid = "1s_%s_telescopic" % ("nmos" if pol == "nmos" else "pmos")
    else:
        cid = "1s_%s_%s" % ("nmos" if pol == "nmos" else "pmos", lmap.get(lkind, "other"))
    res["class_id"] = cid + suffix

    reason = None
    if res["output"] == "fully_differential":
        reason = "fully differential output (%s CMFB): golden single-ended test plan does not apply" % (
            "with" if res["cmfb"] == "yes" else "no")
    elif comp:
        reason = "complementary (rail-to-rail) input stage: two input pairs"
    elif others:
        reason = "more than one independent input pair"
    res["supported"] = reason is None
    res["unsupported_reason"] = reason
    res["axis_confidence"] = dict((k, round(max(0.0, min(1.0, v)), 2)) for k, v in conf.items())
    res["confidence"] = round(min(res["axis_confidence"].values()), 2)
    if lkind == "other":
        res["warnings"].append("load not recognised (%s)" % lnote)
    return res


_INC_RE = re.compile(r"^\s*\.inc(?:lude)?\s+['\"]?([^'\"\s]+)", re.I | re.M)


def _parse_with_includes(path, depth=0):
    """cardgen.parse_netlist lower-cases include paths, so mixed-case file names are not found on a
    case-sensitive file system. Re-resolve those includes here with the original spelling."""
    nl = cardgen.parse_netlist(path)
    queue = [(os.path.abspath(path), 0)]
    seen = set()
    while queue:
        cur, d = queue.pop(0)
        if cur in seen or d > 3:
            continue
        seen.add(cur)
        try:
            text = open(cur, errors="ignore").read()
        except OSError:
            continue
        base = os.path.dirname(cur)
        for fn in _INC_RE.findall(text):
            warn = "include file not found: " + fn.lower()
            cand = fn if os.path.isabs(fn) else os.path.join(base, fn)
            if warn in nl.warnings and os.path.exists(cand):
                nl.warnings.remove(warn)
                body = open(cand, errors="ignore").read()
                if re.search(r"(?im)^\s*\.model\b", body) or cand.lower().endswith(".lib"):
                    continue
                cardgen.parse_netlist(cand, nl, 1)
                queue.append((os.path.abspath(cand), d + 1))
            elif os.path.exists(cand):
                queue.append((os.path.abspath(cand), d + 1))
    return nl


def _load_graph(netlist, subckt=None, rec=None):
    """netlist: path | SPICE text | (mos, pas, srcs, pins) tuple | cardgen.Netlist -> (Graph, name)."""
    if isinstance(netlist, tuple) and len(netlist) == 4:
        mos, pas, srcs, pins = netlist
        return Graph(mos, pas, srcs, pins), (subckt or "")
    tmp = None
    nl = None
    if isinstance(netlist, cardgen.Netlist):
        nl = netlist
    else:
        path = netlist
        if "\n" in netlist or not os.path.exists(netlist):
            fd, tmp = tempfile.mkstemp(suffix=".sp", prefix="topoclass_")
            os.write(fd, netlist.encode("utf-8"))
            os.close(fd)
            path = tmp
        try:
            nl = _parse_with_includes(path)
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    if nl.subckts:
        top = cardgen.pick_top(nl, subckt)
        sc = nl.subckts[top]
        mos, pas, srcs, insts = cardgen.flatten(nl, top, rec=rec)
        pins = sc.pins
        name = top
    else:
        sc = cardgen.Subckt("__top__", [], {})
        sc.elems = list(nl.top_elems)
        nl.subckts["__top__"] = sc
        mos, pas, srcs, insts = cardgen.flatten(nl, "__top__", rec=rec)
        nets = set()
        for m in mos:
            nets.update((m.d, m.g, m.s))
        pins = sorted(nets)
        name = "__top__"
    G = Graph(mos, pas, srcs, pins)
    G.warnings.extend(nl.warnings[:5])
    return G, name


def classify(netlist, subckt=None):
    """Classify a differential-amplifier netlist (path, text, parsed tuple or cardgen.Netlist)."""
    G, name = _load_graph(netlist, subckt)
    return classify_graph(G, name)


def format_result(r):
    lines = []
    lines.append("subckt        : %s" % r["subckt"])
    lines.append("class_id      : %s" % r["class_id"])
    lines.append("is_da         : %s" % r["is_da"])
    lines.append("supported     : %s%s" % (r["supported"], "" if r["supported"] else "  (%s)" % r["unsupported_reason"]))
    if r["is_da"]:
        for k in ("input_pair", "load", "tail", "output", "cmfb", "degeneration", "stages", "bias"):
            lines.append("%-14s: %s" % (k, r[k]))
        if r.get("input_cascode"):
            lines.append("input_cascode : %s" % r["input_cascode"])
        if r.get("compensation"):
            lines.append("compensation  : %s" % r["compensation"])
    lines.append("confidence    : %s  %s" % (r["confidence"], r["axis_confidence"]))
    lines.append("evidence:")
    for s in r["evidence"].get("summary", []):
        lines.append("  - " + s)
    for w in r["warnings"]:
        lines.append("  WARNING: " + w)
    return "\n".join(lines)
