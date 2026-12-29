"""S3d-a: which MOSFETs belong to the signal path, which to a bias chain, which are dummies (structure only, no names, no numbers).

classify(devs, roles, pair=None, passives=(), srcs=(), ports=()) -> {device: {"class": "signal" | "bias" | "dummy" | "rz_triode", "why": text}}
  devs   list of dicts name/type/d/g/s/b (cardgen card auto.devices), roles {pin: card role}, pair optional [name, name] (cardgen's pair).
  dummy  all of d, g, s on rails; or d = g = s; or d = s (no channel current); or the gate tied to the off rail
         (NMOS gate on the negative rail, PMOS gate on the positive rail). Same logic as scripts/schematic/netlist.py dummy_reason.
         Source: Razavi 2e printed p.743-744 (Sec. 19.2: dummy devices / fingers are tied off so they do not interfere).
  signal the channel network reachable from the input pair and the output pin through non-rail drain/source nodes (rails and bias pins
         do not conduct): pair, tail, mirror, load, cascodes, fold sources, second stage, output source. No book source for the closure
         (empirical); it errs towards "signal" (a device is only excluded when no channel path reaches it).
  rz_triode  a MOSFET used as the series nulling resistor of a compensation capacitor (v5.8 WP6, see nulling_resistors): triode by design, never blocks.
  bias   every other device: simulated and reported, never blocks (self-biased / wide-swing cascode bias stacks run near triode by design,
         Allen & Holberg 2e printed p.133 Fig. 4.3-7/4.3-8; page to be checked for the exact statement).
Devices are never removed from the netlist; only the checks use this."""

# One margin for the card VCM search (cardgen) and the guards (guards.py imports these): the same numbers everywhere.
MARGIN_ACTIVE = 0.050   # V: |Vds| - |Vdsat| every signal-path device needs (blocks). Method: Gray, Hurst, Lewis, Meyer 4e Ch.6 Problem 6.20 p.483 (Vds margin over overdrive); 50 mV appears in Razavi, Design of Analog CMOS ICs 2e Ch.3 Problem 3.23(a) p.96 ("Choose Vb such that M1 is 50 mV away from the triode region"); the value: deneysel.
MARGIN_WARN = 0.100     # V: warning level, Gray, Hurst, Lewis, Meyer 4e Ch.6 Problem 6.20 p.483 (|Vds| exceeds |overdrive| by at least 100 mV). Never blocks.

RAIL_NAMES = {"0", "gnd", "gnd!"}


def _lo(x):
    return str(x).lower()


def nulling_resistors(live, passives, srcs, rails, bias_pins, ins, ports):
    """{device: (capacitor name, node between them)} for MOSFETs whose channel is in SERIES with a capacitor and has no other DC path: one channel node x
    (not a rail, not a port) touches nothing but this channel (or channels in parallel with it, transmission gate), at least one capacitor to a non-rail node,
    and capacitors only (no resistor, no source, no gate or bulk). No DC current can flow, so Vds = 0 at every operating point: the device is a resistor in
    triode by construction, never an amplifying device (Allen & Holberg, CMOS Analog Circuit Design 2e Sec. 6.2: nulling resistor Rz realised by a MOS in
    triode; page to be checked). The other channel node is not a rail; the gate is not an input, not one of its own channel nodes, and if it is a port it
    is a rail or a bias pin. The structural proof rule itself is deneysel."""
    def touch(els, n):
        return [e for e in els or () if n in [_lo(y) for y in e["nodes"]]]
    out = {}
    for m in live:
        g = m["g"]
        if g in ins or g in (m["d"], m["s"]) or (g in ports and g not in rails | bias_pins):
            continue
        for x, y in ((m["d"], m["s"]), (m["s"], m["d"])):
            if x == y or x in rails or x in ports or y in rails:
                continue
            if any(q["g"] == x or q.get("b") == x or (x in (q["d"], q["s"]) and {q["d"], q["s"]} != {x, y}) for q in live):
                continue
            pas, caps = touch(passives, x), []
            for p in pas:
                if _lo(p.get("kind") or p["name"][:1]) == "c":
                    other = [_lo(n) for n in p["nodes"] if _lo(n) != x]
                    if other and other[0] not in rails:
                        caps.append(p["name"])
            if caps and all(_lo(p.get("kind") or p["name"][:1]) == "c" for p in pas) and not touch(srcs, x):
                out[m["name"]] = (caps[0], x)
                break
    return out


def classify(devs, roles, pair=None, passives=(), srcs=(), ports=()):
    roles = {_lo(p): r for p, r in (roles or {}).items()}
    pos = {p for p, r in roles.items() if r == "supply_pos"}
    neg = {p for p, r in roles.items() if r == "supply_neg"} | RAIL_NAMES
    rails = pos | neg
    bias_pins = {p for p, r in roles.items() if r in ("bias_voltage", "bias_current")}
    ins = {p for p, r in roles.items() if r in ("input_pos", "input_neg")}
    outs = [p for p, r in roles.items() if r == "output"]
    D = [{k: (_lo(v) if k in ("name", "d", "g", "s", "b", "type") else v) for k, v in d.items()} for d in devs]
    out = {}
    live = []
    for d in D:
        why = None
        if d["d"] in rails and d["g"] in rails and d["s"] in rails:
            why = "drain, gate and source on rails"
        elif d["d"] == d["g"] == d["s"]:
            why = "drain = gate = source"
        elif d["d"] == d["s"]:
            why = "drain = source (no channel current)"
        elif (d["type"] == "n" and d["g"] in neg) or (d["type"] == "p" and d["g"] in pos):
            why = "gate tied to the off rail"
        if why:
            out[d["name"]] = {"class": "dummy", "why": why}
        else:
            live.append(d)
    # seeds: the input pair (cardgen's pair, else gates on the input pins with a non-rail source)
    seed = [d for d in live if pair and d["name"] in {_lo(x) for x in pair}]
    if len(seed) != 2:
        seed = [d for d in live if d["g"] in ins and d["s"] not in rails]
    nodes = set()
    for d in seed:
        nodes |= {d["d"], d["s"]}
    nodes |= set(outs)
    nodes -= rails | bias_pins
    rz = nulling_resistors(live, passives, srcs, rails, bias_pins, ins, {_lo(x) for x in ports} | set(roles))
    live = [d for d in live if d["name"] not in rz]   # no DC current: it neither conducts the signal closure nor is it a bias device
    sig = set()
    changed = True
    while changed:
        changed = False
        for d in live:
            if d["name"] in sig:
                continue
            if d["d"] in nodes or d["s"] in nodes:
                sig.add(d["name"])
                nodes |= {d["d"], d["s"]} - rails - bias_pins
                changed = True
    for d in D:
        if d["name"] in rz and d["g"] not in rails | bias_pins and d["g"] in nodes:   # gate driven by the signal path: not exempt, judged as before
            del rz[d["name"]]
            live.append(d)
            sig.add(d["name"])
    for n, (cap, x) in rz.items():
        out[n] = {"class": "rz_triode", "why": "triode by design (nulling resistor): channel in series with %s at node %s, no DC current" % (cap, x)}
    for d in live:
        if d["name"] in sig:
            out[d["name"]] = {"class": "signal", "why": "channel connected to the input pair / output node"}
        else:
            out[d["name"]] = {"class": "bias", "why": "no channel path to the input pair or output node (bias chain)"}
    if not seed and not outs:   # nothing to anchor on: never exclude anything but dummies
        for n, v in out.items():
            if v["class"] == "bias":
                v["class"], v["why"] = "signal", "no pair or output known: kept as signal"
    return out


def find_stacks(devs, ports=()):
    """v5.5 (method: Gray, Hurst, Lewis, Meyer 4e, Ch.2 Problem 2.18 p.166 Fig. 2.79: series transistors of equal W = one transistor of length L1+L2; the detection rule itself is deneysel): series stacks of identical-gate MOSFETs, as layout extractions write a long-L device (one unit finger after the other).
    A chain is a run of >= 2 devices of one type with the same gate and bulk whose joining nodes touch nothing but the two channel terminals (no gate, bulk,
    other channel, port). Electrically such a chain is ONE transistor of length sum(L): only its drain-end unit has to be saturated (the pinch-off sits at
    the drain end of the long channel); the units in between are in triode by construction and are not faults. Returns [[names ...], ...] (each chain in
    the order found). devs = list of dicts name/type/d/g/s/b (ports are not known here: a node that is also a pin of the subcircuit is only an internal
    node when the caller removes it from `ports`)."""
    D = [{k: (_lo(v) if k in ("name", "d", "g", "s", "b", "type") else v) for k, v in d.items()} for d in devs]
    ports = {_lo(x) for x in ports}
    use = {}
    for d in D:
        for t in ("d", "s", "g", "b"):
            use.setdefault(d[t], []).append((d["name"], t))
    link = {}
    for n, u in use.items():
        if n not in ports and len(u) == 2 and all(t in ("d", "s") for _, t in u) and u[0][0] != u[1][0]:
            a = next(d for d in D if d["name"] == u[0][0]); b = next(d for d in D if d["name"] == u[1][0])
            if a["type"] == b["type"] and a["g"] == b["g"] and a["b"] == b["b"] and a["d"] != a["s"] and b["d"] != b["s"]:
                link.setdefault(a["name"], set()).add(b["name"]); link.setdefault(b["name"], set()).add(a["name"])
    seen, out = set(), []
    for n in sorted(link):
        if n in seen:
            continue
        comp, todo = [], [n]
        seen.add(n)
        while todo:
            x = todo.pop(); comp.append(x)
            for y in link.get(x, ()):
                if y not in seen:
                    seen.add(y); todo.append(y)
        if len(comp) >= 2:
            out.append(sorted(comp))
    return out


def signal_names(classes):
    return {n for n, v in classes.items() if v["class"] == "signal"}


def summary(classes):
    s = {"signal": [], "bias": [], "dummy": []}
    for n, v in sorted(classes.items()):
        s.setdefault(v["class"], []).append(n)
    return s
