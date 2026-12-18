"""S3d-a: which MOSFETs belong to the signal path, which to a bias chain, which are dummies (structure only, no names, no numbers).

classify(devs, roles, pair=None) -> {device: {"class": "signal" | "bias" | "dummy", "why": text}}
  devs   list of dicts name/type/d/g/s/b (cardgen card auto.devices), roles {pin: card role}, pair optional [name, name] (cardgen's pair).
  dummy  all of d, g, s on rails; or d = g = s; or d = s (no channel current); or the gate tied to the off rail
         (NMOS gate on the negative rail, PMOS gate on the positive rail). Same logic as scripts/schematic/netlist.py dummy_reason.
         Source: Razavi 2e printed p.743-744 (Sec. 19.2: dummy devices / fingers are tied off so they do not interfere).
  signal the channel network reachable from the input pair and the output pin through non-rail drain/source nodes (rails and bias pins
         do not conduct): pair, tail, mirror, load, cascodes, fold sources, second stage, output source. No book source for the closure
         (empirical); it errs towards "signal" (a device is only excluded when no channel path reaches it).
  bias   every other device: simulated and reported, never blocks (self-biased / wide-swing cascode bias stacks run near triode by design,
         Allen & Holberg 2e printed p.133 Fig. 4.3-7/4.3-8; page to be checked for the exact statement).
Devices are never removed from the netlist; only the checks use this."""

# One margin for the card VCM search (cardgen) and the guards (guards.py imports these): the same numbers everywhere.
MARGIN_ACTIVE = 0.050   # V: |Vds| - |Vdsat| every signal-path device needs (blocks). No book source / empirical.
MARGIN_WARN = 0.100     # V: warning level, Gray, Hurst, Lewis, Meyer 4e printed p.483 (100 mV). Never blocks.

RAIL_NAMES = {"0", "gnd", "gnd!"}


def _lo(x):
    return str(x).lower()


def classify(devs, roles, pair=None):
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


def signal_names(classes):
    return {n for n, v in classes.items() if v["class"] == "signal"}


def summary(classes):
    s = {"signal": [], "bias": [], "dummy": []}
    for n, v in sorted(classes.items()):
        s[v["class"]].append(n)
    return s
