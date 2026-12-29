"""blocks.py - block library for LLM-assisted netlist understanding (docs/71, v5.4).

analyze(netlist, subckt=None) -> {blocks, roles, topologies, coverage, ...}

Structure only: the patterns work on the flattened device/net graph of engine/topoclass.Graph; no device or net name is used to decide
(only the weak supply-name hint inside topoclass.Graph, as there). The script computes every score; the LLM (decision N1, engine/n1.py)
only labels / picks among the candidates built here.

Block kinds and their textbook source (book, section, page, figure/equation). Pages are the printed page numbers found in the local book texts
(knowledge/books_extra, never committed); "sayfa kontrol edilecek" = the page could not be confirmed.
"""
import itertools
import os
import sys
import time
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import topoclass as TC  # noqa: E402
import cardgen  # noqa: E402

CHECK = "sayfa kontrol edilecek"
# kind -> source text (page verified = found by text search of the local book; equation only where the text shows its number)
SOURCES = {
    "diff_pair": "Allen & Holberg 2e Sec. 5.2 p.182 Fig. 5.2-2 (CMOS differential amplifier, source-coupled pair); Razavi 2e Sec. 4.2 p.103 Fig. 4.7; Gray/Hurst 4e Sec. 3.5 p.220 Fig. 3.50-3.51 (page %s)" % CHECK,
    "current_mirror": "Allen & Holberg 2e Sec. 4.4 p.134 Fig. 4.4-1 (equation number %s); Razavi 2e Sec. 5.1 p.136-137 Fig. 5.5 and Eq. 5.4 (Iout = Iref (W/L)2/(W/L)1)" % CHECK,
    "cascode_mirror": "Allen & Holberg 2e Sec. 4.4 p.140 Fig. 4.4-6 (standard cascode current sink); Razavi 2e Sec. 5.2 p.140-141 Fig. 5.12, 5.14; Gray/Hurst 4e Sec. 4.2.5.2 p.266",
    "wilson_mirror": "Allen & Holberg 2e Sec. 4.4 p.140-141 Fig. 4.4-8 (Wilson current mirror); Gray/Hurst 4e Sec. 4.2.6 p.274",
    "tail_current_source": "Allen & Holberg 2e Sec. 5.2 p.182-184 Fig. 5.2-2 (current sink M5 in the source node of the pair); Razavi 2e Sec. 5.1 p.137 Fig. 5.8 (mirror biasing the tail of a differential amplifier)",
    "cascode_device": "Allen & Holberg 2e Sec. 5.3 p.200-202 Fig. 5.3-1, 5.3-3 (cascode amplifier, page of Fig. 5.3-1 %s); Razavi 2e Sec. 9.1 p.345 Fig. 9.1; Sec. 5.2 p.140 Fig. 5.12" % CHECK,
    "cs_gain_stage": "Allen & Holberg 2e Sec. 5.1 p.168 Fig. 5.1-1 (inverting CMOS amplifiers); Razavi 2e Sec. 3.1 p.48 Fig. 3.4 (common-source stage)",
    "source_follower": "Allen & Holberg 2e Sec. 5.5 p.222-223 Fig. 5.5-3, 5.5-4 (source follower output stage); Razavi 2e Sec. 3.4 p.68 Fig. 3.34",
    "miller_compensation": "Allen & Holberg 2e Sec. 6.3 p.268-270 Fig. 6.3-1, Eq. 6.3-1 (Cc of the two-stage op amp); nulling resistor Fig. 6.3-4 p.278; Razavi 2e Sec. 10.? p.427 Fig. 10.27 (Miller compensation of a two-stage op amp)",
    "folded_cascode_branch": "Razavi 2e Sec. 9.3 p.355-357 Fig. 9.13-9.15 (folded-cascode op amp); Allen & Holberg 2e Sec. 6.5 (folded-cascode op amp, page %s)" % CHECK,
    "complementary_input": "Sansen, Analog Design Essentials, ch. 11 p.301-303 (rail-to-rail input: nMOST and pMOST pairs on the same inputs)",
    "diode_load": "Allen & Holberg 2e Sec. 5.1 p.168 Fig. 5.1-1 (diode-connected load); Razavi 2e Sec. 4.4 p.124 Fig. 4.37 (differential pair with diode-connected loads)",
    "bias_network": "Allen & Holberg 2e Sec. 4.4 p.134 (current mirror from a reference current); Razavi 2e Sec. 5.1 p.137 Fig. 5.8; Sec. 6.3 p.278 bias circuit of the two-stage op amp (page %s)" % CHECK,
}
TOPOLOGY_SOURCES = {
    "5T OTA": "Allen & Holberg 2e Sec. 5.2 p.184 Fig. 5.2-5 (CMOS differential amplifier with current-mirror load)",
    "two-stage Miller": "Allen & Holberg 2e Sec. 6.3 p.268 Fig. 6.3-1; with a folded-cascode first stage: Allen & Holberg 2e Sec. 7.3 p.389 Fig. 7.3-7 (first stage = attribute first_stage); Razavi 2e Sec. 10 p.427 Fig. 10.27 (page %s)" % CHECK,
    "folded cascode": "Razavi 2e Sec. 9.3 p.356 Fig. 9.14(b), p.357 Fig. 9.15",
    "telescopic": "Razavi 2e Sec. 9.2 p.350-351 Fig. 9.8-9.9; p.356 Fig. 9.14(a)",
    "three-stage (nested Miller)": "Gray & Hurst 4e Sec. 9.4.5 p.656 (nested Miller compensation of three or more cascaded gain stages); Allen & Holberg 2e Sec. 7.2 p.384 Fig. 7.2-15; Sansen Analog Design Essentials Ch.9 (three-stage amplifier); the stage-count criterion (>= 3 gain stages) is the book's; the class name is only a label",
    "symmetrical OTA": "Sansen Analog Design Essentials Ch.7 p.215-216; Allen & Holberg 2e Sec. 7.4 p.395-396 Fig. 7.4-2 (as in engine/topo.py)",
    "unknown": "no source (abstention)",
}
LABELS = ("5T OTA", "two-stage Miller", "three-stage (nested Miller)", "folded cascode", "telescopic", "symmetrical OTA", "unknown")


def _wl(m):
    try:
        return float(m.w) / float(m.l) * float(m.nf or 1.0) * float(m.m or 1.0)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


class _B(object):
    """one block"""

    def __init__(self, kind, devices, score, nets=None, **extra):
        self.kind, self.devices, self.score, self.nets, self.extra = kind, sorted(devices), round(min(1.0, score), 3), nets or {}, extra

    def as_dict(self, i):
        d = {"id": "B%d" % i, "kind": self.kind, "devices": self.devices, "nets": self.nets, "score": self.score, "source": SOURCES[self.kind]}
        d.update(self.extra)
        return d


class Model(object):
    """index of the graph used by every pattern"""

    def __init__(self, G):
        self.G = G
        self.mos = G.mos
        self.byd, self.byg, self.bys = G.byd, G.byg, G.bys
        self.rail = lambda n: n in G.sup or n == "0"
        self.diode_nets = {m.d for m in self.mos if m.g == m.d}
        self.pair = None
        self.pairs = []
        self.sig = {}        # signal net -> stage level (0 = a drain of the input pair)
        self.tail_dev = []

    def is_diode(self, m):
        return m.g == m.d

    def sig_levels(self, pair):
        """levels of the signal nets: level 0 = drains of the pair; level k+1 = drains of devices whose gate is on a level-k net (mirror outputs stay on the level of the diode net)"""
        lev = {}
        for m in (pair.a, pair.b):
            if not self.rail(m.d):
                lev[m.d] = 0
        changed = True
        guard = 0
        while changed and guard < 8:
            changed = False
            guard += 1
            for m in self.mos:
                if m in (pair.a, pair.b) or self.rail(m.d) or m.d in lev or m.g not in lev:
                    continue
                if self.rail(m.g):
                    continue
                if m.g in self.diode_nets:   # mirror output: same level as the diode net
                    lev[m.d] = lev[m.g]
                else:
                    lev[m.d] = lev[m.g] + 1
                changed = True
            # cascode device: source on a signal net -> its drain is the same level
            for m in self.mos:
                if m in (pair.a, pair.b) or self.rail(m.d) or m.d in lev or m.s not in lev or self.rail(m.s):
                    continue
                if m.g in lev and m.g not in self.diode_nets:
                    continue
                lev[m.d] = lev[m.s]
                changed = True
        return lev


def _pair_score(p):
    return 0.5 + 0.2 * (not p.internal) + 0.15 * (p.pin_gates == 2) + 0.1 * bool(p.known) + 0.05 * (p.a.s == p.b.s)


def _shared_input_pairs(M, found, order):
    """M-104: several pairs on the SAME two input pins (two input stages, or the slices of one) are input pairs although each gate drives several devices.
    Accepted per (type, gate nets) when both gates are pins and every same-type device on them belongs to such a pair; supply-sourced "pairs" (current
    sources on bias pins) never qualify. One pair (the best-ranked) is returned per (type, gate nets): they are one input, not independent pairs. deneysel."""
    groups = defaultdict(list)
    for p in found:
        if p.pin_gates == 2 and p.kind != "supply_source" and not M.is_diode(p.a) and not M.is_diode(p.b):
            groups[p.a.typ, frozenset((p.a.g, p.b.g))].append(p)
    out = []
    for (typ, gates), ps in groups.items():
        mates = {d.name for p in ps for d in (p.a, p.b)}
        if all(q.name in mates for g in gates for q in M.byg[g] if q.typ == typ):
            out.append(min(ps, key=order))
    return sorted(out, key=order)


def _find_blocks(M):
    G = M.G
    blocks = []
    claimed = defaultdict(set)

    def add(b):
        blocks.append(b)
        for d in b.devices:
            claimed[d].add(b.kind)
        return b

    # ---- differential pair(s)
    def _own_gate(p):
        # an input gate drives only its pair device (or the opposite-type device of a complementary pair); a shared bias gate is not an input
        if M.is_diode(p.a) or M.is_diode(p.b):
            return False
        for g, dev in ((p.a.g, p.a), (p.b.g, p.b)):
            if any(q is not dev and q.typ == dev.typ for q in M.byg[g]):
                return False
        return True
    found = [p for p in G.find_pairs() if not p.internal]

    def _order(p):
        return (-_pair_score(p), {"plain": 0, "degenerated_common": 1, "degenerated_bridge": 1, "supply_source": 2}[p.kind])
    pairs = sorted((p for p in found if _own_gate(p)), key=_order)
    if not pairs:   # M-104 fallback, only when the rule above leaves no pair at all
        pairs = _shared_input_pairs(M, found, _order)
    M.pairs = pairs
    if pairs:
        M.pair = pairs[0]
        M.sig = M.sig_levels(M.pair)
    for k, p in enumerate(pairs):
        add(_B("diff_pair", [p.a.name, p.b.name], _pair_score(p) - (0.15 if k else 0.0), {"gates": sorted([p.a.g, p.b.g]), "source": p.a.s if p.a.s == p.b.s else None,
                                                                                         "drains": sorted([p.a.d, p.b.d])}, polarity=("nmos" if p.a.typ == "n" else "pmos")))
    # ---- complementary input: n pair and p pair on the same two gate nets (only fires then; topology scores are not changed here)
    bygates = defaultdict(list)   # v5.8 WP9: pairs indexed by their gate nets (same first match as scanning all later pairs)
    for k, p in enumerate(pairs):
        bygates[frozenset((p.a.g, p.b.g))].append((k, p))
    for k, p in enumerate(pairs):
        q = next((q for j, q in bygates[frozenset((p.a.g, p.b.g))] if j > k and q.a.typ != p.a.typ), None)
        if q:
            add(_B("complementary_input", [p.a.name, p.b.name, q.a.name, q.b.name], min(_pair_score(p), _pair_score(q)), {"gates": sorted([p.a.g, p.b.g])}))
            break
    pair_names = set()
    if M.pair:
        pair_names = {M.pair.a.name, M.pair.b.name}
    # ---- tail current source (below the common source node of the main pair)
    tails = []
    if M.pair and M.pair.kind == "plain" and not M.rail(M.pair.a.s):
        node = M.pair.a.s
        for m in M.byd[node]:
            if m.name in pair_names or m.s == node:
                continue
            if M.rail(m.s):
                tails.append((m, 0))
            else:   # tail with a cascode on top: the lower device (drain on m.s, source on a rail) is the current source
                for m2 in M.byd[m.s]:
                    if M.rail(m2.s) and m2.name not in pair_names:
                        tails.append((m2, 1))
        for r in G.rat[node]:
            o = G.other(r, node)
            if M.rail(o):
                add(_B("tail_current_source", [r["name"]], 0.5, {"node": node}, element="resistor"))
        for m, lvl in tails:
            gate_ok = (m.g not in M.sig)
            add(_B("tail_current_source", [m.name], 0.6 + 0.2 * gate_ok + 0.1 * (lvl == 0) + 0.05 * (m.g in M.diode_nets or m.g in G.pinset), {"node": node, "gate": m.g}))
            M.tail_dev.append(m)
    elif M.pair and M.pair.kind == "supply_source":
        pass
    # ---- current mirrors: simple, cascode, Wilson
    mir = []
    for D in M.mos:
        if not M.is_diode(D):
            continue
        part = [q for q in M.byg[D.g] if q is not D and q.typ == D.typ and q.d != D.g and q.s == D.s and not M.is_diode(q)]
        if part:
            ratios = []
            for q in part:
                a, b = _wl(q), _wl(D)
                ratios.append(round(a / b, 3) if a and b else None)
            sc = 0.7 + 0.1 * (len(part) <= 3) + 0.1 * M.rail(D.s)
            b = add(_B("current_mirror", [D.name] + [q.name for q in part], sc, {"gate": D.g, "outputs": sorted(q.d for q in part)}, ratios=ratios))
            mir.append((D, part, b))
    # cascode mirror: bottom mirror D1/O1, top diode D2 stacked on D1's drain, its partner O2 stacked on O1's drain
    for D1, part1, b1 in mir:
        if not M.rail(D1.s):
            continue
        for D2 in M.mos:
            if not M.is_diode(D2) or D2 is D1 or D2.typ != D1.typ or D2.s != D1.d:
                continue
            for O2 in M.byg[D2.g]:
                if O2 is D2 or O2.typ != D2.typ or M.is_diode(O2) or O2.d == D2.d:
                    continue
                for O1 in part1:
                    if O2.s == O1.d:
                        add(_B("cascode_mirror", [D1.name, D2.name, O1.name, O2.name], 0.9, {"gates": sorted([D1.g, D2.g]), "output": O2.d}))
    # Wilson: M2 diode (source on a rail), M1 same gate / non-diode, X: source on M2 drain, gate on M1 drain
    for D, part, b in mir:
        if not M.rail(D.s):
            continue
        for P in part:
            for X in M.byg[P.d]:
                if X.typ == D.typ and X.s == D.d and X is not P and X is not D and X.d != P.d:
                    add(_B("wilson_mirror", [D.name, P.name, X.name], 0.9, {"output": X.d}))
    mirror_diodes = {D.name for D, _, _ in mir}
    # ---- diode load (diode with no mirror partner, on a signal node)
    for D in M.mos:
        if M.is_diode(D) and D.name not in mirror_diodes and (D.d in M.sig) and "cascode_mirror" not in claimed[D.name]:
            add(_B("diode_load", [D.name], 0.8, {"net": D.d}))
    # ---- cascode devices
    for m in M.mos:
        if m.name in pair_names or M.rail(m.s) or M.rail(m.d) or m.g == m.d or "cascode_mirror" in claimed[m.name]:
            continue
        below = [y for y in M.byd[m.s] if y is not m]
        if not below:
            continue
        gate_sig = m.g in M.sig and m.g not in M.diode_nets
        bias_gate = (m.g not in M.sig) or (m.g in M.diode_nets and M.rail(next((q.s for q in M.mos if q.g == q.d == m.g), "")))
        # a tail with a cascode on top is reported as tail+cascode; a signal-gated stack (e.g. the input device of a second stage) is not a cascode
        if gate_sig and m.g not in M.diode_nets:
            continue
        same = any(y.typ == m.typ for y in below)
        add(_B("cascode_device", [m.name], 0.5 + 0.3 * bias_gate + 0.2 * same, {"source_net": m.s, "gate": m.g, "stacked_on": sorted(y.name for y in below)}))
    # ---- CS gain stage and source follower
    for m in M.mos:
        if m.name in pair_names or m in M.tail_dev:
            continue
        if M.rail(m.s) and not M.rail(m.d) and m.g != m.d and not M.rail(m.g):
            gl = M.sig.get(m.g)
            fb = any(c.s == m.d and c.d == m.g for c in M.mos)   # drain reaches the own gate through a cascode: mirror, not a stage
            shared = any(q is not m and q.typ == m.typ and q.s == m.s and q.d != m.d for q in M.byg[m.g])
            if gl is not None and m.g not in M.diode_nets and not fb and not shared:
                # drain must have another device or a resistor (a load)
                loaded = any(q is not m for q in M.byd[m.d]) or bool(G.rat[m.d])
                add(_B("cs_gain_stage", [m.name], 0.6 + 0.2 * loaded + 0.1 * (m.d not in M.sig or M.sig[m.d] > gl), {"gate": m.g, "out": m.d, "level": gl + 1}))
        elif M.rail(m.d) and not M.rail(m.s) and not M.rail(m.g) and m.g != m.s:
            if m.g in M.sig or m.g in G.pinset:
                loaded = bool(M.byd[m.s]) or bool(G.rat[m.s])
                add(_B("source_follower", [m.name], 0.6 + 0.3 * loaded, {"gate": m.g, "out": m.s}))
    # ---- Miller compensation: C (or R+C) across a CS stage
    cs = [b for b in blocks if b.kind == "cs_gain_stage"]
    for b in cs:
        x, y = b.nets["gate"], b.nets["out"]
        for c in G.caps:
            n = c["nodes"]
            if set(n) == {x, y}:
                add(_B("miller_compensation", [c["name"]], 0.95, {"from": x, "to": y}, element="C", stage=b.devices[0]))
                continue
            for end, other in ((n[0], n[1]), (n[1], n[0])):
                if end == y and other != x:
                    for r in G.rat[other]:
                        if G.other(r, other) == x:
                            add(_B("miller_compensation", [c["name"], r["name"]], 0.95, {"from": x, "to": y}, element="R+C", stage=b.devices[0]))
                if end == x and other != y:
                    for r in G.rat[other]:
                        if G.other(r, other) == y:
                            add(_B("miller_compensation", [c["name"], r["name"]], 0.95, {"from": x, "to": y}, element="C+R", stage=b.devices[0]))
    # ---- folded cascode branch: pair drain X also drain of an opposite-type rail source and source of a cascode
    if M.pair:
        for p in (M.pair.a, M.pair.b):
            X = p.d
            fold = [f for f in M.byd[X] if f is not p and M.rail(f.s) and f.typ != p.typ and f.g != X]
            casc = [c for c in M.bys[X] if c.typ != p.typ and c is not p and not M.rail(c.d)]
            if fold and casc:
                add(_B("folded_cascode_branch", [fold[0].name, casc[0].name], 0.9, {"node": X, "out": casc[0].d}))
    # ---- bias network: reference devices / resistors on nets that carry no signal
    bias_nets = set()
    for n, gs in M.byg.items():
        if M.rail(n) or n in M.sig or (M.pair and n in (M.pair.a.g, M.pair.b.g)):
            continue
        bias_nets.add(n)
    bdev = set()
    for D in M.mos:
        if D.d in bias_nets or (D.g in bias_nets and M.is_diode(D)):
            if "cascode_device" in claimed[D.name] and not M.is_diode(D):
                continue
            bdev.add(D.name)
    for r in G.res:
        if any(n in bias_nets for n in r["nodes"]):
            bdev.add(r["name"])
    for sc in G.srcs:
        if any(n in bias_nets for n in sc["nodes"]):
            bdev.add(sc["name"])
    if bdev:
        add(_B("bias_network", sorted(bdev), 0.5 + 0.3 * any(n in G.pinset for n in bias_nets), {"nets": sorted(bias_nets)}))
    return blocks, claimed


def _reach(M, X, out, depth=6):
    """sign of the path from a pair drain X to the output net: -1 at the pair device, a mirror hop flips it, a CS stage flips it, a cascode hop keeps it.
    Returns the set of signs reaching `out` (empty = not reachable). Source: current-flow reading of Allen & Holberg 2e Sec. 5.2 p.182-184 (the input whose
    device drains into the diode side of the mirror is non-inverting for one stage); same rule as cardgen.structural_polarity, extended with cascode hops."""
    found = set()
    seen = set()
    stack = [(X, -1, 0)]
    while stack:
        net, sg, d = stack.pop()
        if (net, sg) in seen or d > depth:
            continue
        seen.add((net, sg))
        if net == out:
            found.add(sg)
            continue
        if net in M.diode_nets:
            for q in M.byg[net]:
                if q.d != net and not M.rail(q.d):
                    stack.append((q.d, -sg, d + 1))          # mirror hop
        else:
            for q in M.byg[net]:
                if M.rail(q.s) and not M.rail(q.d) and q.d != net:
                    stack.append((q.d, -sg, d + 1))          # CS stage
        for c in M.bys[net]:
            if not M.rail(net) and not M.rail(c.d) and c.d != net and c.g != net:
                if M.pair and c.name in (M.pair.a.name, M.pair.b.name):
                    continue
                stack.append((c.d, sg, d + 1))               # cascode hop
    return found


def _roles(M, blocks):
    G = M.G
    out_c = []
    if not M.pair:
        return [], {}
    ports = set(G.pinset)
    flat = len(ports) == 0
    pgates = {M.pair.a.g, M.pair.b.g}
    maxlev = max(M.sig.values()) if M.sig else 0
    for n, lev in M.sig.items():
        if n in pgates or M.rail(n):
            continue
        if not flat and n not in ports:
            continue
        if n in M.diode_nets and not any(not M.is_diode(m) and m.d == n for m in M.mos):
            continue
        s = 0.5 + 0.4 * (lev == maxlev)
        if not any(m.g == n for m in M.mos) is False:
            s -= 0.0
        out_c.append((s, n, lev))
    # non-signal ports that are plain drains: weak candidates
    for n in sorted(ports):
        if n in M.sig or M.rail(n) or n in pgates:
            continue
        if any((not M.is_diode(m)) and m.d == n for m in M.mos) and not any(m.g == n for m in M.mos):
            out_c.append((0.2, n, -1))
    out_c.sort(key=lambda t: (-t[0], -t[2], t[1]))
    # tie at the top between several equally good outputs at the same level (fully differential)
    top = [o for o in out_c if o[0] == (out_c[0][0] if out_c else None)]
    diff_out = len(top) >= 2 and (len(top) == 2)
    roles = []
    a, b = M.pair.a, M.pair.b
    sup_pos = sorted(n for n in G.sup_pos if n in ports) or sorted(G.sup_pos)
    sup_neg = sorted(n for n in G.sup_neg if n in ports) or sorted(G.sup_neg)
    for k, (os_, onet, lev) in enumerate(out_c[:3]):
        sa, sb = _reach(M, a.d, onet), _reach(M, b.d, onet)
        # sign +1 = the gate is non-inverting
        if sa == {1} and sb != {1}:
            plus, conf = a, 0.9
        elif sb == {1} and sa != {1}:
            plus, conf = b, 0.9
        elif sa == {-1} and sb != {-1}:
            plus, conf = b, 0.8
        elif sb == {-1} and sa != {-1}:
            plus, conf = a, 0.8
        else:
            plus, conf = (a, 0.5)
        minus = b if plus is a else a
        base = _pair_score(M.pair) * os_
        for sw, (p_, m_) in enumerate(((plus, minus), (minus, plus))):
            sc = base * (conf if sw == 0 else (1 - conf))
            if conf == 0.5 and sw == 1:
                sc = base * 0.5
            bias = []
            for n in sorted(ports):
                if n in (p_.g, m_.g, onet) or n in G.sup:
                    continue
                if cardgen.current_pin_diodes(M.mos, G.res, n, G.sup):   # diode on the pin, behind a resistor or behind a pass / enable device
                    bias.append({"pin": n, "kind": "bias_current"})
                elif M.byg[n] and not M.byd[n] and not M.bys[n]:
                    bias.append({"pin": n, "kind": "bias_voltage"})
                else:
                    bias.append({"pin": n, "kind": "unknown"})
            roles.append({"inp": p_.g, "inn": m_.g, "out": onet, "vdd": sup_pos[0] if sup_pos else None, "vss": sup_neg[0] if sup_neg else ("0" if "0" in G.sup or not sup_neg else None),
                          "bias": bias, "score": round(sc, 3), "swapped": bool(sw), "polarity_known": conf != 0.5,
                          "evidence": "pair %s/%s, output level %s, path signs %s/%s" % (a.name, b.name, lev, sorted(sa), sorted(sb))})
    roles.sort(key=lambda r: (-r["score"], r["swapped"], r["inp"]))
    return roles, {"differential_output": diff_out, "outputs": [(o[1], o[2]) for o in out_c[:3]]}


def G_cross(M):
    return bool(M.G.cross_coupled())


def _topologies(M, blocks, info):
    by = defaultdict(list)
    for b in blocks:
        by[b.kind].append(b)
    sc = {k: 0.0 for k in LABELS}
    if not M.pair:
        sc["unknown"] = 1.0
        return {k: round(v, 3) for k, v in sc.items()}, {}
    ps = max(b.score for b in by["diff_pair"])
    pt = M.pair.a.typ
    pd = {M.pair.a.d, M.pair.b.d}
    tail = max([b.score for b in by["tail_current_source"]] or [0.0])
    # load: mirrors with the diode on a pair drain (directly or through a cascode mirror), diode loads
    dmir = [b for b in by["current_mirror"] if b.nets["gate"] in pd]
    cmir = [b for b in by["cascode_mirror"]]
    both = [n for n in pd if any(b.nets["gate"] == n for b in by["current_mirror"])]
    cs1 = [b for b in by["cs_gain_stage"] if b.nets["gate"] in pd or M.sig.get(b.nets["gate"], 9) == 0]
    cs_any = [b for b in by["cs_gain_stage"] if b.nets["gate"] in M.sig and M.sig[b.nets["gate"]] <= 1 and b.nets["gate"] not in M.diode_nets]
    mil = by["miller_compensation"]
    fold = by["folded_cascode_branch"]
    tel = [b for b in by["cascode_device"] if b.nets["source_net"] in pd and any(M.G.by_name(y).typ == pt for y in b.nets["stacked_on"] if M.G.by_name(y)) and
           M.G.by_name(b.devices[0]).typ == pt]
    sym = len(both) == 2
    fd = info.get("differential_output")
    ext_cs = bool(cs_any)
    mir_load = bool(dmir or cmir)
    # 5T: pair + mirror on the pair drains, output on a pair drain, nothing after
    out_on_pair = bool(info.get("outputs")) and info["outputs"][0][0] in pd
    s5 = 0.3 * ps + 0.4 * (mir_load and not sym) + 0.15 * tail + 0.15 * out_on_pair
    # the load must be the plain two-transistor mirror (A&H 2e Sec. 5.2 p.184 Fig. 5.2-5): a cascode device stacked on a mirror device (improved Wilson / cascoded load) is not
    ldev = {d for b in dmir for d in b.devices}
    plain_load = not any(set(c.nets["stacked_on"]) & ldev for c in by["cascode_device"])
    if ext_cs or fold or len(tel) >= 2 or sym or not dmir or not plain_load:
        s5 *= 0.2
    sc["5T OTA"] = s5
    s2 = 0.35 * ps + 0.3 * (1.0 if cs_any else 0.0) + 0.2 * (1.0 if mil else 0.0) + 0.1 * (mir_load or sym) + 0.05 * tail
    if not cs_any:
        s2 = 0.0
    if sym:
        s2 *= 0.6
    # third gain level: a CS stage whose gate is on the output level of the second stage (Gray/Hurst 4e Sec. 9.4.5 p.656: three or more cascaded gain stages)
    three = any(b.nets.get("level", 0) >= 2 for b in by["cs_gain_stage"] if b.nets["gate"] not in M.diode_nets)
    s3 = (0.35 * ps + 0.3 + 0.2 * (1.0 if mil else 0.0) + 0.1 * (mir_load or sym) + 0.05 * tail) if three else 0.0
    if three:
        s2 *= 0.2
    sc["three-stage (nested Miller)"] = s3
    sc["two-stage Miller"] = s2
    sf = 0.2 * ps + 0.5 * (len(fold) >= 2) + 0.1 * (len(fold) == 1) + 0.15 * bool(fold) + 0.1 * (tail > 0) + 0.05 * (mir_load or bool(by["current_mirror"]))
    # a folded-cascode first stage followed by a gain stage is the first stage of a multi-stage amplifier (A&H 2e Sec. 7.3 p.389 Fig. 7.3-7), not a single-stage folded cascode
    if fold and ext_cs:
        sf *= 0.3
    sc["folded cascode"] = sf
    st = 0.2 * ps + 0.45 * (len(tel) >= 2) + 0.1 * (len(tel) == 1) + 0.2 * bool(cmir or mir_load or by["current_mirror"]) + 0.1 * (tail > 0) + 0.05 * (out_on_pair or bool(tel))
    if fold or ext_cs or not tel:
        st *= 0.3
    sc["telescopic"] = st
    ss = 0.2 * ps + 0.5 * sym + 0.2 * (len(by["current_mirror"]) >= 3) + 0.1 * (tail > 0)
    if not sym:
        ss = 0.0
    sc["symmetrical OTA"] = ss
    if fd:
        for k in LABELS[:-1]:
            sc[k] *= 0.4
    if M.pair.kind != "plain":   # degenerated pair: the plain labels would hide the degeneration
        for k in LABELS[:-1]:
            sc[k] *= 0.5
    if G_cross(M):
        for k in LABELS[:-1]:
            sc[k] = 0.0
    if len(M.pairs) > 1:   # more than one independent pair (complementary input stage): none of the plain labels
        for k in LABELS[:-1]:
            sc[k] *= 0.5
    top = max(sc[k] for k in LABELS[:-1])
    sc["unknown"] = max(0.0, 1.0 - top)
    sc = {k: round(min(1.0, v), 3) for k, v in sc.items()}
    ev = {"mirror_on_pair_drain": mir_load, "second_stage_cs": ext_cs, "miller": bool(mil), "fold_branches": len(fold), "telescopic_cascodes": len(tel),
          "mirrors_on_both_pair_drains": sym, "differential_output": bool(fd), "pairs": len(M.pairs), "third_stage": three, "plain_mirror_load": plain_load,
          "first_stage": "folded cascode" if fold else ("telescopic" if len(tel) >= 2 else "simple")}
    return sc, ev


def analyze_graph(G, name=""):
    t0 = time.time()
    M = Model(G)
    res = {"subckt": name, "devices": len(G.mos), "pins": list(G.pins), "blocks": [], "roles": [], "topologies": [], "coverage": 0.0, "warnings": list(G.warnings)}
    blocks, claimed = _find_blocks(M)
    roles, info = _roles(M, blocks)
    sc, ev = _topologies(M, blocks, info)
    res["blocks"] = [b.as_dict(i + 1) for i, b in enumerate(sorted(blocks, key=lambda b: (b.kind, b.devices)))]
    res["roles"] = roles
    res["topologies"] = [{"label": k, "score": v, "source": TOPOLOGY_SOURCES[k]} for k, v in sorted(sc.items(), key=lambda kv: (-kv[1], kv[0]))]
    res["topology_evidence"] = ev
    names = {m.name for m in G.mos}
    res["coverage"] = round(len([n for n in names if n in claimed]) / float(len(names)), 3) if names else 0.0
    res["seconds"] = round(time.time() - t0, 3)
    return res


def structural_supplies(G):
    """Supply nets from the device terminals only (no names): the positive supply is the net with the most PMOS sources/bulks, the negative one the net with the most
    NMOS sources/bulks (node 0 competes like any pin). Replaces the name-hinted choice of topoclass.Graph, which always prefers node 0 for the negative side."""
    cnt = {}
    for m in G.mos:
        for n in (m.s, m.b):
            if n:
                c = cnt.setdefault(n, [0, 0])
                c[0 if m.typ == "p" else 1] += 1
    cands = set(G.pins) | {"0"}
    pos = sorted(((c[0], n) for n, c in cnt.items() if n in cands and c[0] > c[1]), reverse=True)
    neg = sorted(((c[1], n) for n, c in cnt.items() if n in cands and c[1] > c[0]), reverse=True)
    sp = {pos[0][1]} if pos and pos[0][0] >= 2 else set()
    sn = {neg[0][1]} if neg and neg[0][0] >= 2 else set()
    if not sp and sn:   # resistor loads only: the positive supply is the port that touches resistors and no transistor terminal at all
        mosnets = {n for m in G.mos for n in (m.d, m.g, m.s, m.b)}
        rc = [n for n in G.pins if n not in sn and n not in mosnets and G.rat.get(n)]
        if len(rc) == 1:
            sp = {rc[0]}
    return sp, sn


def _model_candidates(netlist):
    """model names used by transistor-like instance lines (m... or x... with w=/l= parameters) of the netlist text (path or text); {} when it cannot be read"""
    import re
    try:
        text = open(netlist, errors="ignore").read() if isinstance(netlist, str) and "\n" not in netlist and os.path.exists(netlist) else (netlist if isinstance(netlist, str) else "")
    except OSError:
        return {}
    out = {}
    for ln in text.splitlines():
        t = ln.split()
        if len(t) < 6 or t[0][0].lower() not in "mx" or not re.search(r"(?i)\bw\s*=", ln):
            continue
        i = next((k for k, x in enumerate(t) if "=" in x), len(t))
        if i >= 2:
            out[t[i - 1]] = out.get(t[i - 1], 0) + 1
    return out


def _no_mosfet_error(netlist, subckt):
    """no MOSFET found with any technology record: Problem / Cause / options instead of a silent empty circuit (docs/71 5.3 item 4)"""
    import tech as techmod
    mods = _model_candidates(netlist)
    if not mods:
        return   # no transistor-like line at all: not a model-name problem, keep the empty result
    ids = sorted(p.stem for p in techmod.TECH_DIR.glob("*.json"))
    raise ValueError("Problem: no MOSFET recognised in %s; device model(s) %s are not in any technology record (%s).\n"
                     "Cause: the technology record lists device models as name patterns (config/tech/<id>.json, key devices); none of these model names matches, so every instance is read as an unknown element.\n"
                     "Options: (1) add an alias or pattern for the model to the record of your PDK; (2) give a model map (model name -> nmos/pmos) with the netlist; "
                     "(3) rename the models in the netlist to the names the record lists; (4) pass the technology record of the right PDK explicitly if the circuit belongs to a different PDK."
                     % (subckt or "the netlist", ", ".join("%s (x%d)" % kv for kv in sorted(mods.items())[:6]), ", ".join(ids)))


def load_graph(netlist, subckt=None, rec=None):
    """Graph of the netlist. rec = technology record of the user's PDK (engine/tech.py) so that model names of sky130 / gf180 / ptm130 are classified as n/p;
    without it the SAED90 name rules apply and, when no MOSFET is found, every technology record of config/tech is tried (the one that gives the most MOSFETs wins)."""
    G, name = TC._load_graph(netlist, subckt, rec)
    if rec is None and not G.mos:
        import tech as techmod
        best = (0, G, name)
        for tid in sorted(p.stem for p in techmod.TECH_DIR.glob("*.json")):
            try:
                g2, n2 = TC._load_graph(netlist, subckt, techmod.require(tid))
            except Exception:
                continue
            if len(g2.mos) > best[0]:
                best = (len(g2.mos), g2, n2)
        if best[0] == 0:
            # format fix (docs/71 3.4, external test): a threshold-voltage variant of a listed model (sky130 nfet_01v8_lvt / _hvt) is the same device kind
            for tid in sorted(p.stem for p in techmod.TECH_DIR.glob("*.json")):
                try:
                    r0 = techmod.require(tid)
                    r2 = dict(r0)
                    r2["devices"] = {k: (rx[:-1] + "(_lvt|_hvt|_ulvt)?$" if isinstance(rx, str) and rx.endswith("$") else rx) for k, rx in (r0.get("devices") or {}).items()}
                    g2, n2 = TC._load_graph(netlist, subckt, r2)
                except Exception:
                    continue
                if len(g2.mos) > best[0]:
                    best = (len(g2.mos), g2, n2)
        G, name = best[1], best[2]
        if not G.mos:
            _no_mosfet_error(netlist, subckt)
    sp, sn = structural_supplies(G)
    if sp or sn:
        G.sup_pos = sp or G.sup_pos
        G.sup_neg = sn or G.sup_neg
        G.sup = G.sup_pos | G.sup_neg
    return G, name


def analyze(netlist, subckt=None, rec=None):
    """netlist: path | SPICE text | (mos, pas, srcs, pins) | cardgen.Netlist (same inputs as topoclass.classify)."""
    G, name = load_graph(netlist, subckt, rec)
    return analyze_graph(G, name)


def best_topology(res):
    return res["topologies"][0]["label"] if res.get("topologies") else "unknown"


if __name__ == "__main__":
    import json
    for f in sys.argv[1:]:
        r = analyze(f)
        print(f, best_topology(r), r["topologies"][:3], r["roles"][:1], "coverage", r["coverage"])
        if os.environ.get("BLOCKS_V"):
            print(json.dumps(r["blocks"], indent=1)[:4000])
