"""cardgen: automatic "circuit card" generation for any user netlist (standard library only).

Pipeline
  1. parse the netlist (.subckt, MOSFETs, passives, internal sources, .param, .inc)
  2. adapt the model names to SAED90 (n12/p12) when the netlist uses another technology
  3. guess pin roles from names AND structure (with confidence and open questions)
  4. HSPICE: find the bias (bias_voltage sweep), sweep VCM with per-device |Vds| >= |Vdsat|
     checks, derive ICMR and VCM, verify the input polarity with an AC sign check
  5. build the card (same format as knowledge/golden90/circuits/*.json, "metrics" empty,
     extra "auto" section)

Public entry point: generate_card(netlist_path, **options) -> dict
Nothing in this module imports other tMAGE modules except the stdlib-only helpers tech.py (technology records), mospath.py (device paths
from the .op table) and sim.py (no-MOSFET check); it must not disturb a running benchmark.
Technology (S2 of docs/59): when a technology record is given (tech_rec), the netlist is taken to use THAT technology: model names are kept
(map_model is the identity), X-wrapper transistors are found by the record's `devices` regexes, and the real element path of every
transistor is read from the HSPICE .op table (mospath.py). The n12/p12 conversion remains only for the old SAED90 adapt path
(record saed90, netlist in another technology).
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import tech as techmod   # standalone (stdlib only): technology records, config/tech/<id>.json
import mospath   # standalone: element path of a DUT transistor from the .op table
import passprobe   # M-19: HSPICE-measured value of PDK passive instances
import devclass             # S3d-a: signal / bias / dummy classification
import sim as simmod     # stdlib only: the 'no MOSFET' check

SAED_LIB = "/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib"
ENV_SH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "env.sh")
DEFAULT_WORK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "cardgen")
OFF_VGS_OFFSET = 0.1   # V: a device counts as "off" when Vgs < |Vth| - 0.1 V (clearly below threshold); deneysel, no book source (R04)

# ----------------------------------------------------------------------------------------------
# numbers and expressions
# ----------------------------------------------------------------------------------------------
_SUF = {"t": 1e12, "g": 1e9, "meg": 1e6, "x": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6,
        "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
_NUM_RE = re.compile(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)([a-z]*)$", re.I)


def parse_number(tok):
    """SPICE number with engineering suffix -> float, or None."""
    if tok is None:
        return None
    m = _NUM_RE.match(tok.strip())
    if not m:
        return None
    val = float(m.group(1))
    suf = m.group(2).lower()
    if not suf:
        return val
    if suf.startswith("meg"):
        return val * 1e6
    if suf.startswith("mil"):
        return val * 25.4e-6
    if suf[0] in _SUF:
        return val * _SUF[suf[0]]
    return val


_TOK_RE = re.compile(r"(\d+\.?\d*(?:e[+-]?\d+)?[a-z]*|\.\d+(?:e[+-]?\d+)?[a-z]*)|([a-z_][\w.$]*)|(\s+)|(.)", re.I)
_FUNCS = {"sqrt": math.sqrt, "abs": abs, "min": min, "max": max, "exp": math.exp, "ln": math.log,
          "log": math.log, "log10": math.log10, "pow": pow, "sin": math.sin, "cos": math.cos,
          "tan": math.tan, "atan": math.atan, "pi": math.pi}


def eval_expr(expr, params, _stack=None):
    """Evaluate a SPICE expression with .param names; None if it cannot be resolved."""
    if expr is None:
        return None
    s = expr.strip().strip("'\"{}").strip()
    v = parse_number(s)
    if v is not None:
        return v
    _stack = _stack or []
    out = []
    for m in _TOK_RE.finditer(s):
        num, ident, ws, other = m.groups()
        if num:
            val = parse_number(num)
            if val is None:
                return None
            out.append(repr(val))
        elif ident:
            low = ident.lower()
            if low in params and low not in _stack:
                val = eval_expr(params[low], params, _stack + [low])
                if val is None:
                    return None
                out.append(repr(val))
            elif low in _FUNCS:
                out.append("_f_" + low)
            else:
                return None
        elif ws:
            out.append(" ")
        else:
            out.append("**" if other == "^" else other)
    env = {"__builtins__": {}}
    for k, f in _FUNCS.items():
        env["_f_" + k] = f
    try:
        return float(eval("".join(out), env, {}))
    except Exception:
        return None


def split_tokens(line):
    """Split on whitespace, but not inside quotes, parentheses or braces."""
    toks, cur, depth, q = [], "", 0, None
    for ch in line:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in "'\"":
            q = ch
            cur += ch
            continue
        if ch in "({":
            depth += 1
        elif ch in ")}":
            depth -= 1
        if ch.isspace() and depth <= 0:
            if cur:
                toks.append(cur)
                cur = ""
            continue
        cur += ch
    if cur:
        toks.append(cur)
    return toks


def logical_lines(text):
    """Comment-stripped, continuation-joined, lower-case lines."""
    lines = []
    for raw in text.splitlines():
        s = raw.rstrip("\r")
        st = s.strip()
        if not st or st.startswith("*"):
            continue
        s = re.sub(r"\s\$.*$", "", s)
        s = re.sub(r"\s;.*$", "", s)
        s = s.strip()
        if not s:
            continue
        if s.startswith("+") and lines:
            lines[-1] += " " + s[1:].strip()
        else:
            lines.append(s)
    out = []
    for ln in lines:
        ln = re.sub(r"\s*=\s*", "=", ln)
        head, _, rest = ln.partition(" ")
        if head.lower() in (".inc", ".include", ".lib"):
            out.append(head.lower() + " " + rest.strip())   # file paths are case-sensitive on Linux
        else:
            out.append(ln.lower())
    return out


# ----------------------------------------------------------------------------------------------
# netlist model
# ----------------------------------------------------------------------------------------------
class Elem(object):
    def __init__(self, name, kind, nodes, model=None, params=None, value=None, raw=""):
        self.name = name
        self.kind = kind
        self.nodes = nodes
        self.model = model
        self.params = params or {}
        self.value = value
        self.raw = raw


class Subckt(object):
    def __init__(self, name, pins, params):
        self.name = name
        self.pins = pins
        self.params = params
        self.elems = []
        self.lines = []


class Mos(object):
    pass


class Netlist(object):
    def __init__(self):
        self.params = {}
        self.subckts = {}
        self.order = []
        self.top_elems = []
        self.warnings = []
        self.lib_lines = []
        self.skipped_includes = []
        self.inlined_includes = []
        self.has_top_content = False


def _kv(tokens):
    d = {}
    rest = []
    for t in tokens:
        if "=" in t and not t.startswith("="):
            k, v = t.split("=", 1)
            d[k.strip()] = v.strip()
        else:
            rest.append(t)
    return d, rest


def _parse_elem(line):
    toks = split_tokens(line)
    name = toks[0]
    k = name[0]
    kv, pos = _kv(toks[1:])
    if k == "m":
        if len(pos) < 5:
            return Elem(name, k, pos, raw=line)
        return Elem(name, k, pos[:4], model=pos[4], params=kv, raw=line)
    if k in "rcl":
        val = pos[2] if len(pos) > 2 else kv.get(k) or kv.get("r") or kv.get("c") or kv.get("l")
        return Elem(name, k, pos[:2], model=(pos[3] if len(pos) > 3 else None), params=kv, value=val, raw=line)
    if k in "vi":
        return Elem(name, k, pos[:2], params=kv, value=" ".join(pos[2:]), raw=line)
    if k == "x":
        if not pos:
            return Elem(name, k, [], raw=line)
        return Elem(name, k, pos[:-1], model=pos[-1], params=kv, raw=line)
    if k == "d":
        return Elem(name, k, pos[:2], model=(pos[2] if len(pos) > 2 else None), params=kv, raw=line)
    if k == "q":
        return Elem(name, k, pos[:3], model=(pos[-1] if len(pos) > 3 else None), params=kv, raw=line)
    if k in "eg":
        return Elem(name, k, pos[:4], params=kv, value=" ".join(pos[4:]), raw=line)
    return Elem(name, k, pos[:2], params=kv, raw=line)


def parse_netlist(path, nl=None, depth=0):
    """Parse a SPICE file (and its relevant .inc files) into a Netlist."""
    if nl is None:
        nl = Netlist()
    text = open(path, errors="ignore").read()
    base = os.path.dirname(os.path.abspath(path))
    cur = None
    started = False
    stack = []   # nested .subckt definitions (xschem/magic style: a sub-subckt defined between the header and the body of its parent)
    for ln in logical_lines(text):
        toks = split_tokens(ln)
        if not toks:
            continue
        head = toks[0]
        if head.startswith("."):
            d = head
            if d == ".subckt":
                kv, pos = _kv(toks[1:])
                if cur is not None:
                    stack.append(cur)
                cur = Subckt(pos[0], pos[1:], kv)
                nl.subckts[cur.name] = cur
                nl.order.append(cur.name)
                started = True
                continue
            if d == ".ends":
                cur = stack.pop() if stack else None
                continue
            if d in (".param", ".parameter", ".params"):
                kv, _ = _kv(toks[1:])
                tgt = cur.params if cur is not None else nl.params
                tgt.update(kv)
                continue
            if d in (".inc", ".include"):
                fn = toks[1].strip("'\"") if len(toks) > 1 else ""
                _handle_include(nl, fn, base, depth)
                continue
            if d == ".lib":
                nl.lib_lines.append(ln)
                continue
            if cur is None and d in (".ac", ".dc", ".tran", ".op", ".meas", ".measure", ".option",
                                     ".options", ".temp", ".probe", ".print", ".end", ".global",
                                     ".ic", ".nodeset", ".alter", ".data", ".enddata", ".model"):
                if d not in (".end", ".option", ".options", ".temp", ".global"):
                    nl.has_top_content = True
                continue
            continue
        if not started and not head[0].isalpha():
            continue
        try:
            el = _parse_elem(ln)
        except Exception:
            nl.warnings.append("could not parse line: " + ln[:60])
            continue
        if cur is not None:
            cur.elems.append(el)
            cur.lines.append(ln)
        else:
            nl.top_elems.append(el)
            nl.has_top_content = True
    return nl


def _handle_include(nl, fn, base, depth):
    cand = fn if os.path.isabs(fn) else os.path.join(base, fn)
    low = os.path.basename(fn).lower()
    if not os.path.exists(cand):
        if re.search(r"(130|90|65|45|28|180|model|pdk|tech|lib)", low):
            nl.skipped_includes.append(fn + " (not found, treated as a model file)")
        else:
            nl.warnings.append("include file not found: " + fn)
        return
    body = open(cand, errors="ignore").read()
    if re.search(r"(?im)^\s*\.model\b", body) or low.endswith(".lib") or "130nm" in low:
        nl.skipped_includes.append(fn + " (model file)")
        return
    if depth < 3:
        nl.inlined_includes.append(fn)
        parse_netlist(cand, nl, depth + 1)


# ----------------------------------------------------------------------------------------------
# technology detection and adaptation (SAED90 n12/p12)
# ----------------------------------------------------------------------------------------------
def _own(rec):
    """True when the record is a technology other than SAED90: its netlists are taken as they are (no n12/p12 conversion)."""
    return bool(rec) and rec.get("id") != "saed90"


def classify_model(name, rec=None):
    """-> (tech, polarity) for a MOSFET model name. polarity 'n'/'p'/None.
    With a technology record other than SAED90 the record's `devices` regexes decide (tech = record id); no guessing by name."""
    if _own(rec):
        role = techmod.role_of_model(rec, name or "")
        if role:
            return rec["id"], ("n" if role.startswith("nmos") else "p" if role.startswith("pmos") else None)
        return None, None
    n = name.lower()
    if re.match(r"^[np]12(_[a-z]+)?$", n) or re.match(r"^[np]25(_[a-z]+)?$", n):
        return "saed90", n[0]
    if n in ("nfet", "pfet"):
        return "gtu130", n[0]
    if n.startswith("sky130_fd_pr__"):
        if "nfet" in n:
            return "sky130", "n"
        if "pfet" in n:
            return "sky130", "p"
    if n in ("nmos", "nch", "nmos3", "nmos4", "n", "nmosx", "nmos_1p2", "nmos1v"):
        return "generic", "n"
    if n in ("pmos", "pch", "pmos3", "pmos4", "p", "pmosx", "pmos_1p2", "pmos1v"):
        return "generic", "p"
    if re.match(r"^(nmos|nch|nfet)", n):
        return "generic", "n"
    if re.match(r"^(pmos|pch|pfet)", n):
        return "generic", "p"
    return None, None


def map_model(name, rec=None):
    """SAED90 adapt path: foreign model name -> n12/p12. Identity when the netlist uses the user's own technology (record other than SAED90)."""
    if _own(rec):
        return name
    tech, pol = classify_model(name)
    if tech == "saed90" or pol is None:
        return name
    return "n12" if pol == "n" else "p12"


def detect_tech(nl, rec=None):
    """Technology of the netlist. With a record other than SAED90: the record's id when the transistor models match its `devices`
    regexes (M elements and X wrappers), else 'unknown'. Without one (or SAED90): the old name-based detection (adapt path)."""
    techs = {}
    for s in nl.subckts.values():
        for e in s.elems:
            if _own(rec):
                if e.kind in "mx" and e.model and techmod.role_of_model(rec, e.model):
                    techs[rec["id"]] = techs.get(rec["id"], 0) + 1
                elif e.kind == "m" and e.model:
                    techs["unknown"] = techs.get("unknown", 0) + 1
                continue
            if e.kind == "m" and e.model:
                t, _ = classify_model(e.model)
                techs[t or "unknown"] = techs.get(t or "unknown", 0) + 1
    if not techs:
        return "none"
    return max(techs.items(), key=lambda kv: kv[1])[0]


def emit_dut(nl, tech, global_params_ok=True, rec=None):
    """Text of a clean DUT include: .param lines + all subckts, models mapped to n12/p12 (SAED90 adapt path) or kept (own technology)."""
    own = _own(rec)
    out = ["* tMAGE cardgen: extracted DUT (technology %s, model names kept)" % rec["id"] if own else
           "* tMAGE cardgen: extracted DUT (technology source: %s -> saed90 n12/p12)" % tech]
    for k, v in nl.params.items():
        out.append(".param %s=%s" % (k, v))
    for nm in nl.order:
        sc = nl.subckts[nm]
        head = ".subckt %s %s" % (sc.name, " ".join(sc.pins))
        if sc.params:
            head += " " + " ".join("%s=%s" % kv for kv in sc.params.items())
        out.append(head)
        for ln in sc.lines:
            toks = split_tokens(ln)
            if toks and toks[0][0] in "mx" and len(toks) > 5 and not own:
                if toks[0][0] == "x" and tech == "sky130" and "sky130_fd_pr__" in ln:
                    toks[0] = toks[0][1:]
                    ln = " ".join(toks)
                if toks[0][0] == "m":
                    toks[5] = map_model(toks[5])
                    ln = " ".join(toks)
            out.append(ln)
        out.append(".ends " + sc.name)
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------------------------
# flattening
# ----------------------------------------------------------------------------------------------
def _norm_node(n, keep):
    n = n.lower()
    if n in ("gnd", "gnd!", "0") and n not in keep:
        return "0"
    return n


def flatten(nl, top, prefix="", nodemap=None, params=None, depth=0, warnings=None, rec=None):
    """Flatten the subckt `top` -> (mos list, passives, sources). Node names inside are mapped.
    rec: technology record. An X line whose sub-circuit is not defined in the netlist but matches the record's `devices` regexes is a
    wrapped transistor (Mos with .wrapper True; the MOSFET inside is found later from the .op table, mospath.py)."""
    sc = nl.subckts[top]
    params = dict(params or nl.params)
    for k, v in nl.params.items():
        params.setdefault(k, v)
    params.update(sc.params)
    keep = set(p.lower() for p in sc.pins)
    nodemap = nodemap or {}

    def mapn(n):
        n = _norm_node(n, keep if depth == 0 else set())
        if n in nodemap:
            return nodemap[n]
        if n == "0":
            return "0"
        return (prefix + n) if prefix else n

    mos, pas, srcs, insts = [], [], [], []
    for e in sc.elems:
        if e.kind == "m" and len(e.nodes) == 4:
            m = Mos()
            m.name = prefix + e.name
            m.d, m.g, m.s, m.b = [mapn(x) for x in e.nodes]
            m.model = e.model
            t, pol = classify_model(e.model or "", rec)
            m.tech = t
            m.typ = pol
            m.wrapper = False
            m.w = eval_expr(e.params.get("w"), params) if "w" in e.params else None
            m.l = eval_expr(e.params.get("l"), params) if "l" in e.params else None
            m.nf = eval_expr(e.params.get("nf"), params) if "nf" in e.params else 1.0
            m.m = eval_expr(e.params.get("m"), params) if "m" in e.params else 1.0
            m.nf = m.nf or 1.0
            m.m = m.m or 1.0
            mos.append(m)
        elif e.kind in "rcl":
            pas.append({"name": prefix + e.name, "kind": e.kind, "nodes": [mapn(x) for x in e.nodes],
                        "value": e.value, "num": eval_expr(e.value, params) if e.value else None})
        elif e.kind in "vi":
            srcs.append({"name": prefix + e.name, "kind": e.kind, "nodes": [mapn(x) for x in e.nodes],
                         "value": e.value})
        elif e.kind == "x" and rec is not None and (e.model or "").lower() not in nl.subckts and len(e.nodes) == 4 \
                and techmod.role_of_model(rec, e.model or ""):
            m = Mos()
            m.name = prefix + e.name
            m.d, m.g, m.s, m.b = [mapn(x) for x in e.nodes]
            m.model = e.model
            m.tech, m.typ = classify_model(e.model, rec)
            m.wrapper = True
            m.w = eval_expr(e.params.get("w"), params) if "w" in e.params else None
            m.l = eval_expr(e.params.get("l"), params) if "l" in e.params else None
            m.nf = eval_expr(e.params.get("nf"), params) if "nf" in e.params else 1.0
            m.m = eval_expr(e.params.get("m"), params) if "m" in e.params else 1.0
            m.nf = m.nf or 1.0
            m.m = m.m or 1.0
            mos.append(m)
        elif e.kind == "x":
            sub = (e.model or "").lower()
            if sub in nl.subckts and depth < 4:
                spins = [p.lower() for p in nl.subckts[sub].pins]
                sub_map = {}
                for p, n in zip(spins, e.nodes):
                    sub_map[p] = mapn(n)
                # inner nodes get a prefix; pins are mapped to the outer nodes
                inner_params = dict(params)
                for k, v in e.params.items():
                    ev = eval_expr(v, params)
                    inner_params[k] = repr(ev) if ev is not None else v
                m2, p2, s2, i2 = flatten(nl, sub, prefix + e.name + ".", sub_map, inner_params, depth + 1, warnings, rec)
                mos += m2
                pas += p2
                srcs += s2
                insts += i2
            elif rec is not None and sub not in nl.subckts and techmod.passive_rule(rec, sub) and \
                    max(techmod.passive_rule(rec, sub)["terminals"]) < len(e.nodes):
                # M-19: a PDK passive subckt instance (MIM cap, poly resistor ...) is an element of its kind between its two terminal pins;
                # the value is measured later by HSPICE (passprobe), the deck still instantiates the real PDK subckt.
                rule = techmod.passive_rule(rec, sub)
                t0, t1 = rule["terminals"]
                pr = {}
                for k, v in e.params.items():
                    ev = eval_expr(v, params)
                    pr[k] = repr(ev) if ev is not None else v
                pas.append({"name": prefix + e.name, "kind": rule["kind"].lower(), "nodes": [mapn(e.nodes[t0]), mapn(e.nodes[t1])],
                            "value": None, "num": None, "pdk_model": sub, "pdk_params": pr, "pdk_pins": len(e.nodes), "pdk_terminals": [t0, t1]})
            else:
                insts.append(e.name + " -> " + sub)
                if warnings is not None:
                    warnings.append("unknown sub-circuit instance %s (%s) ignored" % (e.name, sub))
        else:
            insts.append(e.name + " (" + e.kind + ")")
            if warnings is not None:
                warnings.append("element %s (type %s) is not analysed" % (e.name, e.kind))
    return mos, pas, srcs, insts


def split_shorted(mos):
    """(active, shorted): a transistor whose four terminals are on one node is removed by HSPICE ('Both nodes of element ... are connected
    together', dummy/decoupling devices): it is not in the .op table, so it cannot be probed. It is counted in the netlist but not analysed."""
    short = [m for m in mos if m.d == m.g == m.s == m.b]
    return [m for m in mos if m not in short], short


def pick_top(nl, wanted=None):
    if wanted:
        w = wanted.lower()
        if w in nl.subckts:
            return w
        raise ValueError("subckt %s not found; available: %s" % (wanted, ", ".join(nl.order)))
    if not nl.subckts:
        raise ValueError("no .subckt found in the netlist")
    used = set()
    for s in nl.subckts.values():
        for e in s.elems:
            if e.kind == "x" and e.model:
                used.add(e.model.lower())
    tops = [n for n in nl.order if n not in used]
    if len(tops) == 1:
        return tops[0]
    top_used = [e.model.lower() for e in nl.top_elems if e.kind == "x" and e.model]
    for n in tops:
        if n in top_used:
            return n
    cand = tops or nl.order

    def nm(n):
        return sum(1 for e in nl.subckts[n].elems if e.kind == "m")
    return max(cand, key=nm)


# ----------------------------------------------------------------------------------------------
# role analysis
# ----------------------------------------------------------------------------------------------
NAME_RE = {
    "supply_pos": re.compile(r"(vdd|vcc|vpos|avdd|dvdd|vddd|vdda|^vp$|supply|^vs$)"),
    "supply_neg": re.compile(r"(vss|gnd|vee|avss|vneg|vssa|vsub|^vn$)"),
    "input_pos": re.compile(r"(inp|vip|in_p|inplus|inpos|in\+|^ip$|vin\+|^vp$|^in1$|plus|noninv|^inp\d*$|vin_p)"),
    "input_neg": re.compile(r"(inn|vim|in_n|inneg|in-|^im$|vin-|^vn$|^in2$|minus|vin_n)"),
    "output": re.compile(r"(out|^vo$|^vo\d|^o$|output|^y$)"),
    "bias": re.compile(r"(bias|^vb\d*$|^ib\d*$|iref|vref|vbn|vbp|vcasc|^vcm\d*$|^vc\d*$)"),
}


def name_score(pin, role):
    p = pin.lower()
    if role == "input_pos" and re.search(r"noninv|non_inv", p):
        return 1.0
    if role == "input_neg" and re.search(r"(^|[^n])inv(?!ert)", p) and "noninv" not in p and "non_inv" not in p:
        return 0.7
    return 1.0 if NAME_RE[role].search(p) else 0.0


def _wl_key(m):
    w = (m.w or 0.0) * (1.0 if m.w is None else 1.0) * (m.m or 1.0)
    return (m.typ, w, m.l or 0.0, m.nf or 1.0)


def _similar(a, b):
    if a.typ != b.typ:
        return False
    for x, y in ((a.w, b.w), (a.l, b.l), (a.nf, b.nf), (a.m, b.m)):
        if x is None or y is None:
            continue
        if x == 0 or y == 0:
            if x != y:
                return False
            continue
        if abs(x - y) / max(abs(x), abs(y)) > 0.08:
            return False
    return True


class Analysis(object):
    pass


def analyse(mos, pas, srcs, pins):
    """Structural pin-role analysis. Returns an Analysis object."""
    A = Analysis()
    pins = [p.lower() for p in pins]
    pset = set(pins)
    A.pins = pins
    A.mos = mos
    A.roles = {}
    A.conf = {}
    A.evidence = {}
    A.questions = []
    A.pair = None
    A.pair_prior = None
    by_name = dict((m.name, m) for m in mos)

    def diode(m):
        return m.g == m.d

    # ---- supplies
    pos_sc, neg_sc = {}, {}
    for m in mos:
        for n, wgt in ((m.b, 2.0), (m.s, 1.0)):
            if n in pset:
                tgt = pos_sc if m.typ == "p" else neg_sc
                tgt[n] = tgt.get(n, 0.0) + wgt
    def choose(scores, role):
        best, bs = None, 0.0
        for p in pins:
            sc = scores.get(p, 0.0)
            tot = sc + 4.0 * name_score(p, role)
            if sc > 0 or name_score(p, role) > 0:
                if tot > bs:
                    best, bs = p, tot
        return best, bs
    sp, sps = choose(pos_sc, "supply_pos")
    sn, sns = choose(neg_sc, "supply_neg")
    if sp == sn:
        # a pin cannot be both: keep the stronger structural evidence
        if pos_sc.get(sp, 0) >= neg_sc.get(sn, 0):
            sn = None
        else:
            sp = None
    if sp:
        A.roles[sp] = "supply_pos"
        A.conf[sp] = 0.95 if (pos_sc.get(sp, 0) > 0 and name_score(sp, "supply_pos") > 0) else 0.8
        A.evidence[sp] = "source/bulk of %d PMOS" % int(pos_sc.get(sp, 0))
    if sn:
        A.roles[sn] = "supply_neg"
        A.conf[sn] = 0.95 if (neg_sc.get(sn, 0) > 0 and name_score(sn, "supply_neg") > 0) else 0.8
        A.evidence[sn] = "source/bulk of %d NMOS" % int(neg_sc.get(sn, 0))
    A.vdd_pin, A.vss_pin = sp, sn
    supply_nodes = set(x for x in (sp, sn, "0") if x)
    # extra supply-like pins (second supply domain): connect to bulks of same type
    for p in pins:
        if p in A.roles:
            continue
        if pos_sc.get(p, 0) >= 2 and name_score(p, "supply_pos") > 0:
            A.roles[p] = "supply_pos"
            A.conf[p] = 0.6
            A.questions.append("pin %s looks like a second positive supply (bulk of PMOS); tied to the same VDD" % p)
        elif neg_sc.get(p, 0) >= 2 and name_score(p, "supply_neg") > 0:
            A.roles[p] = "supply_neg"
            A.conf[p] = 0.6
            A.questions.append("pin %s looks like a second negative supply (bulk of NMOS); tied to the same VSS" % p)

    # ---- input pair: same type, same non-supply source node, different gates and drains, similar size
    groups = {}
    for m in mos:
        if m.typ is None or m.s in supply_nodes:
            continue
        groups.setdefault((m.typ, m.s), []).append(m)
    cands = []
    for (typ, s), ms in groups.items():
        for i in range(len(ms)):
            for j in range(i + 1, len(ms)):
                a, b = ms[i], ms[j]
                if a.g == b.g or a.d == b.d or not _similar(a, b):
                    continue
                if diode(a) or diode(b):
                    continue
                score = 0.0
                for g in (a.g, b.g):
                    if g in pset and g not in A.roles:
                        score += 2.0
                score += 0.5 * (name_score(a.g, "input_pos") + name_score(b.g, "input_neg") +
                                name_score(a.g, "input_neg") + name_score(b.g, "input_pos"))
                score += 0.3
                cands.append((score, a, b))
    cands.sort(key=lambda x: -x[0])
    if cands and cands[0][0] >= 2.0:
        A.pair = (cands[0][1], cands[0][2])
        if len(cands) > 1 and cands[1][0] == cands[0][0]:
            A.questions.append("several equal source-coupled pairs found; chose %s/%s" %
                               (cands[0][1].name, cands[0][2].name))

    # ---- output pin
    drain_cnt, gate_cnt, src_cnt = {}, {}, {}
    pd_cnt, nd_cnt = {}, {}
    for m in mos:
        if m.d in pset:
            if not diode(m):
                drain_cnt[m.d] = drain_cnt.get(m.d, 0) + 1
                if m.typ == "p":
                    pd_cnt[m.d] = pd_cnt.get(m.d, 0) + 1
                else:
                    nd_cnt[m.d] = nd_cnt.get(m.d, 0) + 1
        if m.g in pset:
            gate_cnt[m.g] = gate_cnt.get(m.g, 0) + 1
        if m.s in pset:
            src_cnt[m.s] = src_cnt.get(m.s, 0) + 1
    out_c = []
    in_gates = set()
    if A.pair:
        in_gates = set([A.pair[0].g, A.pair[1].g])
    for p in pins:
        if p in A.roles or p in in_gates:
            continue
        dc = drain_cnt.get(p, 0)
        if dc == 0:
            continue
        sc = 1.0 * min(dc, 3)
        if pd_cnt.get(p, 0) and nd_cnt.get(p, 0):
            sc += 1.5
        if gate_cnt.get(p, 0):
            sc -= 1.0
        sc += 4.0 * name_score(p, "output")
        out_c.append((sc, p))
    out_c.sort(key=lambda x: -x[0])
    if out_c:
        sc, p = out_c[0]
        A.roles[p] = "output"
        A.conf[p] = 0.9 if name_score(p, "output") > 0 else 0.7
        A.evidence[p] = "drain of %d non-diode MOS" % drain_cnt.get(p, 0)
        for sc2, p2 in out_c[1:]:
            if name_score(p2, "output") > 0 or sc2 >= 2.0:
                A.questions.append("pin %s is also a drain node (second output? differential output?); "
                                   "left as unknown" % p2)
    # ---- inputs
    A.out_pin = [p for p, r in A.roles.items() if r == "output"]
    A.out_pin = A.out_pin[0] if A.out_pin else None
    if A.pair:
        a, b = A.pair
        pol = structural_polarity(mos, a, b, A.out_pin, supply_nodes)
        A.pair_prior = pol  # +1: a.g is non-inverting, -1: a.g is inverting, None unknown
        na = name_score(a.g, "input_pos") - name_score(a.g, "input_neg")
        nb = name_score(b.g, "input_pos") - name_score(b.g, "input_neg")
        pos_g, neg_g, why, conf = None, None, "", 0.5
        if na > nb:
            pos_g, neg_g, why, conf = a.g, b.g, "name", 0.75
        elif nb > na:
            pos_g, neg_g, why, conf = b.g, a.g, "name", 0.75
        if pol is not None:
            sp_g, sn_g = (a.g, b.g) if pol > 0 else (b.g, a.g)
            if pos_g is None:
                pos_g, neg_g, why, conf = sp_g, sn_g, "structure", 0.7
            elif pos_g == sp_g:
                why, conf = "name+structure", 0.9
            else:
                A.questions.append("input polarity: names say %s is non-inverting but the load structure "
                                   "says %s; AC sign check decides" % (pos_g, sp_g))
                conf = 0.4
        if pos_g is None:
            pos_g, neg_g, why, conf = a.g, b.g, "first gate (arbitrary)", 0.3
            A.questions.append("input polarity could not be derived from names or structure; "
                               "decided by the AC sign check only")
        A.roles[pos_g] = "input_pos"
        A.roles[neg_g] = "input_neg"
        A.conf[pos_g] = conf
        A.conf[neg_g] = conf
        A.evidence[pos_g] = "gate of source-coupled pair %s/%s (%s)" % (a.name, b.name, why)
        A.evidence[neg_g] = A.evidence[pos_g]
        for g in (pos_g, neg_g):
            if g not in pset:
                A.questions.append("input-pair gate %s is not a pin of the sub-circuit" % g)
    else:
        # single-ended input: name based
        for p in pins:
            if p in A.roles:
                continue
            if name_score(p, "input_pos") > 0 or re.search(r"(^|_)(vin|in|vi|input)\d*$", p):
                if gate_cnt.get(p, 0):
                    A.roles[p] = "input_pos"
                    A.conf[p] = 0.45
                    A.evidence[p] = "gate pin with an input-like name (no source-coupled pair found)"
                    break
        A.questions.append("no source-coupled input pair found: not a differential OTA/amplifier; ICMR sweep "
                           "is skipped and only an operating-point check is made")
    # ---- bias and unknown pins
    for p in pins:
        if p in A.roles:
            continue
        diode_pin = any(m.g == p and m.d == p for m in mos)
        gate_only = gate_cnt.get(p, 0) > 0 and drain_cnt.get(p, 0) == 0 and src_cnt.get(p, 0) == 0
        bn = name_score(p, "bias") > 0
        if diode_pin:
            A.roles[p] = "bias_current"
            A.conf[p] = 0.9 if bn or re.search(r"(^|_)i", p) else 0.8
            A.evidence[p] = "gate and drain of a diode-connected device"
        elif gate_only:
            A.roles[p] = "bias_voltage"
            A.conf[p] = 0.85 if bn else 0.7
            A.evidence[p] = "drives only transistor gates (%d)" % gate_cnt.get(p, 0)
        else:
            A.roles[p] = "unknown"
            A.conf[p] = 0.0
            A.evidence[p] = "no structural match"
            A.questions.append("pin %s: role unresolved (not a supply, pair gate, output or pure bias)" % p)
    if not A.out_pin:
        A.questions.append("no output pin found (no pin is a non-diode drain node)")
    if not sp:
        A.questions.append("no positive supply pin found")
    if not sn:
        A.questions.append("no negative supply pin: bulks/sources assumed on ground (node 0)")
    return A


def apply_user_roles(A, mos, user_roles):
    """Replaces the name/structure guess by the pin roles the user entered ({pin: role}); the input pair is then looked up."""
    A.roles = dict((p.lower(), r) for p, r in user_roles.items())
    A.conf = dict((p, 0.99) for p in A.roles)
    A.evidence = dict((p, "entered by the user (pin map)") for p in A.roles)
    A.questions = []
    one = lambda role: next((p for p, r in A.roles.items() if r == role), None)
    A.vdd_pin, A.vss_pin, A.out_pin = one("supply_pos"), one("supply_neg"), one("output")
    A.out_neg = one("output_neg")   # v5.8 WP1: fully differential
    inp, inn = one("input_pos"), one("input_neg")
    rails = set((A.vdd_pin, A.vss_pin, "0"))
    on_p = [m for m in mos if m.g == inp and m.s not in rails]
    on_n = [m for m in mos if m.g == inn and m.s not in rails]
    A.pair = next(((a, b) for a in on_p for b in on_n if a.s == b.s and a.typ == b.typ), None)
    A.pair_prior = None
    if A.pair is None:
        raise ValueError("pin map: no differential pair has its two gates on %s and %s; check the input pins" % (inp, inn))


def structural_polarity(mos, a, b, out_pin, supply_nodes):
    """+1 if a.g is non-inverting w.r.t. out_pin, -1 if inverting, None if unknown.

    Rule for a mirror-loaded pair: the input whose device drains into the diode-connected side of the
    mirror is non-inverting (for a single stage); every further common-source stage between the other
    drain and the output inverts once more.
    """
    def is_diode_node(n):
        return any(m.g == n and m.d == n for m in mos if m is not a and m is not b)

    da, db = a.d, b.d
    if is_diode_node(da) and not is_diode_node(db):
        sign, other, driver = 1, db, a
    elif is_diode_node(db) and not is_diode_node(da):
        sign, other, driver = -1, da, a
    else:
        return None
    # BFS over gate -> drain stages from the non-diode drain node to the output
    if out_pin is None:
        return None
    seen = {other: 0}
    frontier = [other]
    steps = None
    while frontier and steps is None:
        nxt = []
        for n in frontier:
            if n == out_pin:
                steps = seen[n]
                break
            for m in mos:
                if m is a or m is b:
                    continue
                # mirror: a gate node reached through a diode-connected device does not count as a stage
                if m.g == n and m.d != n and m.d not in supply_nodes:
                    if m.d not in seen:
                        seen[m.d] = seen[n] + 1
                        nxt.append(m.d)
        frontier = nxt
    if steps is None:
        if other == out_pin:
            steps = 0
        else:
            return None
    return sign * (1 if steps % 2 == 0 else -1)


def classify_topology(A, mos, pas):
    if A.pair is None:
        return "unknown", "unknown"
    a, b = A.pair
    typ = "NMOS" if a.typ == "n" else "PMOS"
    pset = set(A.pins)
    node_dev = {}
    for m in mos:
        for n in (m.d, m.g, m.s):
            node_dev.setdefault(n, []).append(m)
    # folded cascode: pair drains feed the SOURCE of a device of the opposite type
    folded = False
    for dn in (a.d, b.d):
        for m in node_dev.get(dn, []):
            if m is not a and m is not b and m.s == dn and m.typ != a.typ:
                folded = True
    # second stage: some device has its gate on a pair drain node and drain on the output
    second = False
    for dn in (a.d, b.d):
        for m in node_dev.get(dn, []):
            if m.g == dn and m.d == A.out_pin and m not in (a, b) and A.out_pin not in (a.d, b.d):
                second = True
    if not second and not folded and A.out_pin not in (a.d, b.d):
        # v5.9: a second stage behind a cascoded first stage (Razavi 2e Fig. 9.24 p.362), or behind a tiny series resistor: as topo.classify recognises it
        import topo as _T1
        t1 = _T1.classify(dict(roles=dict(A.roles), pins=list(A.pins), auto=dict(devices=[dict(name=m.name, type=m.typ, d=m.d, g=m.g, s=m.s, b=m.b, w=m.w, l=m.l, nf=m.nf, m=m.m) for m in mos],
                                                                                 passives=[dict(name=p["name"], nodes=p["nodes"], value=p["value"], kind=p["kind"], num=p.get("num")) for p in pas])))
        second = bool(t1 and t1.get("type") == "tso")
    comp_cap = any(p["kind"] == "c" and A.out_pin in p["nodes"] and
                   (p["nodes"][0] not in ("0",) and p["nodes"][1] not in ("0",)) for p in pas)
    if folded:
        return "folded_cascode_OTA", "OTA"
    if second:
        # symmetrical (current-mirror) OTA: pair drains on diode loads mirrored to the output (Sansen Ch.7 p.215-216; same structure test as the slew limit, topo._symmetrical)
        import topo as _T0
        t0 = _T0.classify(dict(roles=dict(A.roles), auto=dict(devices=[dict(name=m.name, type=m.typ, d=m.d, g=m.g, s=m.s, b=m.b, w=m.w, l=m.l, nf=m.nf, m=m.m) for m in mos],
                                                              passives=[dict(name=p["name"], nodes=p["nodes"], value=p["value"], kind=p["kind"], num=p.get("num")) for p in pas])))
        if t0 and t0.get("type") == "sym":
            return "symmetrical_OTA_%s_input" % typ, "OTA"
        return ("two_stage_OTA" + ("_miller" if comp_cap else "")), "OTA"
    out_is_pair_drain = A.out_pin in (a.d, b.d)
    if out_is_pair_drain:
        return "single_stage_OTA_%s_input" % typ, "OTA"
    # (the symmetrical OTA is labelled in the `second` branch above: its output mirror device has its gate on a pair drain)
    # telescopic cascode: output on a same-type cascode stacked on a pair drain (Razavi 2e Sec. 9.2 p.350-351, Fig. 9.8).
    import topo as _T
    tt = _T.classify(dict(roles=dict(A.roles), auto=dict(devices=[dict(name=m.name, type=m.typ, d=m.d, g=m.g, s=m.s, b=m.b, w=m.w, l=m.l, nf=m.nf, m=m.m) for m in mos],
                                                       passives=[dict(name=p["name"], nodes=p["nodes"], value=p["value"], kind=p["kind"], num=p.get("num")) for p in pas])))
    if tt and tt.get("type") == "tel":
        return "telescopic_cascode_OTA_%s_input" % typ, "OTA"
    return "OTA_%s_input" % typ, "OTA"


# ----------------------------------------------------------------------------------------------
# HSPICE helpers
# ----------------------------------------------------------------------------------------------
class SimError(Exception):
    pass


def hs_number(tok):
    """HSPICE .lis number ('1.5m', '3.2x' = 3.2e6, '0.')."""
    t = tok.strip()
    try:
        return float(t)
    except ValueError:
        pass
    m = re.match(r"^([+-]?\d*\.?\d*(?:e[+-]?\d+)?)([a-zA-Z]+)$", t)
    if not m:
        return float("nan")
    try:
        val = float(m.group(1))
    except ValueError:
        return float("nan")
    s = m.group(2).lower()
    if s == "x" or s == "meg":
        return val * 1e6
    return val * _SUF.get(s[0], 1.0)


def run_hspice(work, tag, deck, timeout=240, check_mos=True):
    os.makedirs(work, exist_ok=True)
    fn = os.path.join(work, tag + ".sp")
    open(fn, "w").write(deck)
    cmd = "source %s >/dev/null 2>&1; cd %s && hspice -i %s.sp -o %s > %s.out 2>&1" % (ENV_SH, work, tag, tag, tag)
    lis = os.path.join(work, tag + ".lis")
    out = os.path.join(work, tag + ".out")
    for attempt in range(len(simmod.RETRY_PAUSES) + 1):
        try:
            p = subprocess.run(["bash", "-c", cmd], timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            simmod.record_failure(work, tag, "TIMEOUT (%s s)" % timeout)
            raise SimError("hspice timeout in " + tag)
        otxt = open(out, errors="ignore").read() if os.path.exists(out) else ""
        rc = getattr(p, "returncode", 0)
        lic = simmod.license_failure(rc, otxt, open(lis, errors="ignore").read() if os.path.exists(lis) else "")
        if not lic:
            break
        for ext in (".lis", ".ma0", ".out"):
            if os.path.exists(os.path.join(work, tag + ext)):
                os.remove(os.path.join(work, tag + ext))
        if attempt == len(simmod.RETRY_PAUSES):
            raise simmod.license_stop(tag, lic, attempt + 1)
        simmod.notify("HSPICE license failure in '%s', retry %d of %d after %s s: %s" % (tag, attempt + 1, len(simmod.RETRY_PAUSES), simmod.RETRY_PAUSES[attempt], lic[:160]))
        simmod._sleep(simmod.RETRY_PAUSES[attempt])
    if rc == 127 and not os.path.exists(lis):
        simmod.record_failure(work, tag, "command not found (check env.sh / installation)")
    if "license" in otxt.lower() and "fail" in otxt.lower() and not os.path.exists(lis):
        raise SimError("HSPICE license not available (VPN?)")
    if not os.path.exists(lis):
        raise SimError("HSPICE produced no listing for " + tag)
    txt = open(lis, errors="ignore").read()
    nm = no_mosfet(txt, deck) if check_mos else ""   # check_mos=False: M-19 passive probe decks have no transistor by design
    if nm:
        raise SimError(nm)
    return txt


def no_mosfet(lis_text, deck, device_rx=None):
    """Same check as sim.no_mosfet_problem (S1), here for cardgen's own runs: '# mosfets = 0' in the listing while the deck, or a file it
    includes, has transistors -> the message (models probably not in HSPICE format); '' when fine. The deck only has an .inc line for the DUT,
    so the included files are read too."""
    counts = [int(x) for x in simmod._MOS_COUNT.findall(lis_text or "")]
    if not counts or max(counts) != 0:
        return ""
    text = deck
    for m in re.finditer(r"(?im)^\s*\.(?:inc|include)\s+['\"]?([^'\"\s]+)", deck):
        try:
            text += "\n" + open(m.group(1), errors="ignore").read()
        except OSError:
            pass
    if not simmod.deck_has_transistors(text, device_rx):
        return ""
    return ("no MOSFET: the HSPICE output shows '# mosfets = 0' although the netlist instantiates transistors, so every result would come from "
            "leakage paths, not from the circuit. The model files probably are not in HSPICE format (e.g. models written for ngspice/OSDI): "
            "use an HSPICE-converted copy of the PDK and set it in the technology record (config/tech/<id>.json).")


def parse_dc_prints(lis):
    """Parse '.print dc' tables -> (sweep list, {(header, name): [values]})."""
    sweep = []
    cols = {}
    lines = lis.splitlines()
    i = 0
    first_block = True
    seen_sweep = False
    while i < len(lines):
        ln = lines[i]
        if re.match(r"^\s*volt\s+\S", ln) or re.match(r"^\s*(temp|time|freq)\s+\S", ln):
            hdr = ln.split()[1:]
            names = lines[i + 1].split() if i + 1 < len(lines) else []
            if len(names) != len(hdr):
                i += 1
                continue
            keys = list(zip(hdr, names))
            j = i + 2
            rows = []
            while j < len(lines) and lines[j].strip() and lines[j].strip() != "y":
                parts = lines[j].split()
                if len(parts) == len(keys) + 1:
                    rows.append([hs_number(x) for x in parts])
                else:
                    break
                j += 1
            if rows:
                sw = [r[0] for r in rows]
                if not seen_sweep:
                    sweep = sw
                    seen_sweep = True
                    first_block = False
                if len(sw) == len(sweep):
                    for k, key in enumerate(keys):
                        if key not in cols:
                            cols[key] = [r[k + 1] for r in rows]
            i = j
        else:
            i += 1
    return sweep, cols


def parse_meas_file(path):
    toks = []
    for l in open(path, errors="ignore"):
        if l.startswith("$") or l.startswith(".TITLE"):
            continue
        toks += l.split()
    names, vals = [], []
    for t in toks:
        try:
            vals.append(float(t))
        except ValueError:
            if t == "failed":
                vals.append(float("nan"))
            else:
                names.append(t.lower())
    return dict(zip(names, vals))


# ----------------------------------------------------------------------------------------------
# deck construction
# ----------------------------------------------------------------------------------------------
class Setup(object):
    """Everything needed to build a bench around the DUT."""
    pass


def _dnode(pin, vss):
    if pin in ("0", "gnd", "gnd!"):
        return "0" if abs(vss) < 1e-12 else "cg_neg"
    return pin


def build_deck(S, body, analysis_lines, title="cardgen"):
    """S: Setup, body: dict with vcm (float or None for sweep), extra lines."""
    L = ["* " + title, ".option nomod nopage post=0 measdgt=7", ".temp %g" % S.temp,
         *S.lib_lines, ".inc '%s'" % S.dut_inc]
    vss_pin = S.vss_pin
    if S.vdd_pin:
        L.append("vcg_p %s 0 %s" % (_dnode(S.vdd_pin, S.vss), S.vdd))
    if vss_pin:
        nd = _dnode(vss_pin, S.vss)
        if nd != "0":
            L.append("vcg_n %s 0 %s" % (nd, S.vss))
    for p in S.extra_pos:
        L.append("vcg_p_%s %s 0 %s" % (p, p, S.vdd))
    for p in S.extra_neg:
        L.append("vcg_n_%s %s 0 %s" % (p, p, S.vss))
    for p, v in S.vbias.items():
        L.append("vcg_b_%s %s 0 %s" % (p, p, fmt(v)))
    for p, (direction, val) in S.ibias.items():
        if direction == "sink":
            L.append("icg_b_%s %s %s %s" % (p, p, _dnode(vss_pin, S.vss) if vss_pin else "0", fmt(val)))
        else:
            L.append("icg_b_%s %s %s %s" % (p, S.vdd_pin or "0", p, fmt(val)))
    for p in S.unknown:
        L.append("vcg_u_%s %s 0 %s" % (p, p, fmt(0.5 * (S.vdd + S.vss))))
    L += body
    inst = "xdut " + " ".join(_dnode(p, S.vss) for p in S.pins) + " " + S.subckt
    L.append(inst)
    if S.out_pin and S.cl:
        L.append("ccg_l %s 0 %s" % (S.out_pin, fmt(S.cl)))
        if getattr(S, "out_neg", None):
            L.append("ccg_ln %s 0 %s" % (S.out_neg, fmt(S.cl)))
    L += analysis_lines
    L.append(".end")
    return "\n".join(L) + "\n"


def fmt(v):
    return "%.6g" % v


def probe_lines(devs, paths=None):
    """.print lines for vds (lx3), vdsat (lv10), vgs (lx2), vth (lv9), id (lx4) of each device.
    paths: {device: path below xdut} from the .op table (mospath), e.g. xm2 -> xm2.m0; a device without an entry is a bare M (xdut.<dev>)."""
    items = []
    for d in devs:
        for fn in ("lx3", "lv10", "lx2", "lv9", "lx4"):
            items.append("%s(%s)" % (fn, mospath.full(paths or {}, d)))
    out = []
    for i in range(0, len(items), 8):
        out.append(".print dc " + " ".join(items[i:i + 8]))
    return out


def sweep_body(S, vref, track=False, servo=False, gain="1e4"):
    """Held-output open-loop bench: vinp swept, vinn driven by a high-gain VCVS that holds vout = vref.
    track=True: the VCVS compares the output with the swept input node itself (output held at vcm)."""
    b = []
    lo, hi = S.vss - 0.3, S.vdd + 0.3
    b.append("vcg_sw %s 0 %s" % (S.pos_pin, fmt(0.5 * (S.vdd + S.vss))))
    if getattr(S, "out_neg", None):
        # v5.8 WP1: fully differential. The inverting input holds the DIFFERENTIAL output at 0 (vinn = gain*(out - outn), negative feedback); the output common
        # mode is left to the circuit's own CMFB / bias (no test-bench CMFB). Holding one output at vref would force 2*(vref - Vocm) across the outputs.
        b.append("ecg_fb %s 0 %s %s %s max=%s min=%s" % (S.neg_pin, S.out_pin, S.out_neg, gain, fmt(hi), fmt(lo)))
        return b
    if servo:
        # S3d-a (B): the DC servo of the tests (L from the output to the inverting input, a DC short; A&H 2e p.311): the output settles at its own
        # operating point, so a systematic offset (A&H 2e p.312 Fig. 6.6-4) does not move the sweep to a wrong VCM
        b.append("lcg_sv %s %s 1g" % (S.out_pin, S.neg_pin))
        return b
    b.append("vcg_ref cg_ref 0 %s" % fmt(vref))
    if track:
        # deneysel (no book source) gain 1e3 (not 1e4): the unity-tracking loop does not converge in the DC sweep of some folded cascodes at 1e4
        b.append("ecg_fb %s 0 %s %s 1e3 max=%s min=%s" % (S.neg_pin, S.out_pin, S.pos_pin, fmt(hi), fmt(lo)))
    else:
        b.append("ecg_fb %s 0 %s cg_ref %s max=%s min=%s" % (S.neg_pin, S.out_pin, gain, fmt(hi), fmt(lo)))
    return b


def eval_sweep(S, mos_by_name, devs, sweep, cols):
    """Per sweep point: list of failing devices and min margin (|Vds|-|Vdsat|, smaller is worse)."""
    res = []
    n = len(sweep)
    check = getattr(S, "check", None)   # set of signal-path device names (None: every device counts, the old rule)
    fp = dict((d, mospath.full(getattr(S, "mos_paths", None) or {}, d)) for d in devs)
    # S3d-a: a netlist that lists drain and source the wrong way round (layout extractions such as magic) reads Vds < 0 over the whole sweep; the
    # device then works in reverse mode (source = the listed drain): Vds' = -Vds, Vgs' = Vgd = Vgs - Vds. Only devices with Vds < 0 at >= 90 % of
    # the points are treated so; a normally oriented device never is (this keeps every SAED90 card as it was).
    swapped = set()
    for d in devs:
        v_ = cols.get(("lx3", fp[d]))
        if v_ and n and sum(1 for x in v_[:n] if x < 0) >= 0.9 * n:
            swapped.add(d)
    S.swapped = sorted(swapped)
    stacks = [[m for m in st if m in devs] for st in (getattr(S, "stacks", None) or [])]
    stack_of = {m: i for i, st in enumerate(stacks) for m in st}
    for k in range(n):
        fails = []
        fails_m = []   # S3d-b: signal devices under the active guard margin (or off): the same 50 mV the guards use
        other_fails = []
        worst = 1e9
        wdev = None
        info = {}
        for d in devs:
            try:
                vds = cols[("lx3", fp[d])][k]
                vdsat = cols[("lv10", fp[d])][k]
                vgs = cols[("lx2", fp[d])][k]
                vth = cols[("lv9", fp[d])][k]
                idd = cols[("lx4", fp[d])][k]
            except KeyError:
                continue
            # HSPICE lx values are polarity-normalised (PMOS Vds/Vgs are reported positive)
            if d in swapped:
                vgs, vds = vgs - vds, -vds
            margin = vds - abs(vdsat)
            off = vgs < (abs(vth) - OFF_VGS_OFFSET)
            info[d] = dict(vds=vds, vdsat=vdsat, vgs=vgs, vth=vth, id=idd, margin=margin, off=off)
            if d in stack_of:   # v5.5: judged below as one device per series stack (devclass.find_stacks)
                continue
            if check is not None and d not in check:   # S3d-a: bias-chain and dummy devices are probed and reported, never counted
                if margin < 0 or off or math.isnan(margin):
                    other_fails.append(d)
                continue
            if margin < 0 or off or math.isnan(margin):
                fails.append(d)
            if margin < devclass.MARGIN_ACTIVE or off or math.isnan(margin):
                fails_m.append(d)
            if not math.isnan(margin) and margin < worst:
                worst, wdev = margin, d
        for st in stacks:   # v5.5 (method: Gray, Hurst, Lewis, Meyer 4e Problem 2.18 p.166 Fig. 2.79, series = one transistor of length L1+L2): a series stack of one-gate units is one long transistor; its drain-end unit (largest Vds) must be saturated, its source-end unit (smallest Vds, full Vgs) must be on
            mem = [m for m in st if m in info]
            if len(mem) < 2:
                continue
            rep = max(mem, key=lambda m: info[m]["vds"])
            src = min(mem, key=lambda m: info[m]["vds"])
            margin = info[rep]["margin"]
            off = info[src]["off"]
            if check is not None and not any(m in check for m in mem):
                if margin < 0 or off or math.isnan(margin):
                    other_fails.append(rep)
                continue
            if margin < 0 or off or math.isnan(margin):
                fails.append(rep)
            if margin < devclass.MARGIN_ACTIVE or off or math.isnan(margin):
                fails_m.append(rep)
            if not math.isnan(margin) and margin < worst:
                worst, wdev = margin, rep
        res.append(dict(v=sweep[k], fails=fails, fails_m=fails_m, worst=worst, wdev=wdev, info=info, other_fails=other_fails))
    return res


def complementary_groups(mos, pair, rails):
    """Two device-name sets (input pair + the devices with their drain on its source node(s)) when the input gates also drive an opposite-type pair; else None."""
    if not pair:
        return None
    a, b = pair
    def side(t, g):
        return [m for m in mos if m.typ == t and m.g == g and m.s not in rails]
    other = "p" if a.typ == "n" else "n"
    opp = [(x, y) for x in side(other, a.g) for y in side(other, b.g) if x.s == y.s and x.d != y.d]
    if not opp:
        return None
    out = []
    for devs in ([a, b], list(opp[0])):
        nodes = {m.s for m in devs}
        out.append({m.name for m in devs} | {m.name for m in mos if m.d in nodes and m.typ == devs[0].typ and m.d != m.s})
    return out


def either_pair_range(res, groups):
    """Longest VCM run where all signal devices below the active margin belong to ONE pair group, i.e. the other group is fully saturated (deneysel:
    rail-to-rail input, Sansen ADE ch. 11 p.301-303; loads that turn off with a pair still count, so the range is a lower bound). None when no VCM qualifies."""
    rows = [dict(v=r["v"], worst=float("nan"), bad=not any(set(r["fails_m"]) <= g for g in groups)) for r in res]
    if all(r["bad"] for r in rows):   # M-132: no such VCM (find_icmr's fewest-failures fallback needs device lists, not flags)
        return None
    ic = find_icmr(rows, "bad")
    return [round(ic["lo"], 2), round(ic["hi"], 2)] if ic and ic.get("ok") else None


def sweep_cut(res, hi, step=0.01):
    """M-141: the last converged VCM when a sweep stopped before its end (the DC sweep did not converge there), else None. Such a sweep is not a complete one."""
    return res[-1]["v"] if res and res[-1]["v"] < hi - 1.5 * step else None


def _servo_record(servo_res, vdd):
    """What the DC servo sweep (or its tracking fallback) showed: range, whether it is fully saturated, and whether it was cut (M-141)."""
    res, ic, how = servo_res
    cut = sweep_cut(res, vdd)
    return dict(how=how, ok=bool(ic["ok"]), lo=round(ic["lo"], 3), hi=round(ic["hi"], 3), cut_at_V=None if cut is None else round(cut, 3),
                range_ends_at_cut=cut is not None and ic["j"] == len(res) - 1)


def find_icmr(res, key="fails", thr=0.0):
    """Longest contiguous run with no failing device. Returns dict(lo, hi, run) or best-effort run."""
    n = len(res)
    best = None
    i = 0
    while i < n:
        if not res[i][key]:
            j = i
            while j + 1 < n and not res[j + 1][key]:
                j += 1
            if best is None or (j - i) > (best[1] - best[0]):
                best = (i, j)
            i = j + 1
        else:
            i += 1
    if best is not None:
        i, j = best
        lo = res[i]["v"]
        hi = res[j]["v"]
        # interpolate the margin zero-crossing at both edges
        if i > 0 and res[i]["worst"] != res[i - 1]["worst"]:
            a, b = res[i - 1], res[i]
            if not math.isnan(a["worst"]) and a["worst"] < thr:
                t = (thr - a["worst"]) / (b["worst"] - a["worst"])
                lo = a["v"] + t * (b["v"] - a["v"])
        if j < n - 1:
            a, b = res[j], res[j + 1]
            if not math.isnan(b["worst"]) and b["worst"] < thr and a["worst"] != b["worst"]:
                t = (a["worst"] - thr) / (a["worst"] - b["worst"])
                hi = a["v"] + t * (b["v"] - a["v"])
        return dict(ok=True, lo=lo, hi=hi, i=i, j=j, nfail=0)
    # no fully saturated point: take the run with the fewest failing devices
    mn = min(len(r[key]) for r in res)
    best = None
    i = 0
    while i < n:
        if len(res[i][key]) == mn:
            j = i
            while j + 1 < n and len(res[j + 1][key]) == mn:
                j += 1
            if best is None or (j - i) > (best[1] - best[0]):
                best = (i, j)
            i = j + 1
        else:
            i += 1
    i, j = best
    return dict(ok=False, lo=res[i]["v"], hi=res[j]["v"], i=i, j=j, nfail=mn)


def _mv_record(how, best, vcm, sweep):
    """Card record of the margin-aware VCM pick (auto.margin_vcm) and, when no VCM gives every signal device the active margin, the open-question text."""
    act = round(devclass.MARGIN_ACTIVE * 1e3)
    rec = dict(active_margin_mV=act, how=how, sweep=sweep, vcm=vcm, best_worst_margin_mV=None if best is None else round(best[0] * 1e3, 1),
               best_vcm=None if best is None else best[1], label="50 mV: no source / empirical; same value as the test guard (guards.MARGIN_MIN)")
    if how == "none" and best is not None:
        rec["question"] = "no VCM gives every signal device >= %d mV; best is %.0f mV at VCM %.2f V (card VCM %.2f V keeps the middle of the saturated range)" % (
            act, best[0] * 1e3, best[1], vcm)
    return rec


def margin_vcm(res, vcm_old):
    """S3d-b: the card VCM with the guard's margin. Returns (vcm, how, best): how is "kept" (every signal device already has >= MARGIN_ACTIVE at vcm_old),
    "moved" (middle of the longest sweep run where every signal device has >= MARGIN_ACTIVE) or "none" (no such point; vcm_old kept). best = (worst margin V,
    sweep V) of the point with the largest worst-signal margin (used in the open question)."""
    key = [r for r in res if not math.isnan(r["worst"]) and r["worst"] < 1e8]
    best = max(((r["worst"], r["v"]) for r in key), default=None)
    k = min(range(len(res)), key=lambda q: abs(res[q]["v"] - vcm_old))
    if not res[k]["fails_m"]:
        return vcm_old, "kept", best
    sm = find_icmr(res, "fails_m", devclass.MARGIN_ACTIVE)
    if sm["ok"]:
        return round(0.5 * (sm["lo"] + sm["hi"]), 2), "moved", best
    return vcm_old, "none", best


# ----------------------------------------------------------------------------------------------
# simulation steps
# ----------------------------------------------------------------------------------------------
RETRY_START_FRACS = (0.01, 0.05, 0.1)   # deneysel: restart points of a VCM sweep whose first value does not converge, as fractions of the supply span (smallest offset first)


def run_vcm_sweep(S, tag, devs, mos_by_name, step, track=False, servo=False):
    vref = getattr(S, "vref", None)
    if vref is None:
        vref = 0.5 * (S.vdd + S.vss)
    lo, hi = S.vss, S.vdd

    def _try(gain, start, why=""):
        body = sweep_body(S, vref, track=track, servo=servo, gain=gain)
        an = [".dc vcg_sw %s %s %s" % (fmt(start), fmt(hi), fmt(step))] + probe_lines(devs, getattr(S, "mos_paths", None))
        title = "cardgen vcm sweep " + tag + why
        lis_ = run_hspice(S.work, tag, build_deck(S, body, an, title))
        sw_, cols_ = parse_dc_prints(lis_)
        return lis_, sw_, cols_

    lis, sweep, cols = _try("1e4", lo)
    # v5.5/v5.6 (deneysel): a sweep whose first value (the VSS rail) does not converge is restarted a little inside the rails; HSPICE User Guide X-2025.06-SP2 Ch.10
    # p.285 recommends offsetting a non-converging DC sweep slightly. The offset starts at 1 % of the supply span and steps up (5 %, 10 %) only when needed, so
    # as little of the low end as possible is lost; the range below the start is NOT examined, and the note and the card say so (never presented as complete)
    # (rodovalho lpopamp, gf180: "no convergence in dc sweep curves at 0.0000" although the circuit converges from 0.5 V up).
    # v5.6 (deneysel): a three-stage amplifier in the held-output loop (1e4 VCVS) can fail at every start value (unseen2 dev, Peng_TCFC, Sau_CFCC: the
    # same deck converges with the gain at 1e2 or with the DC servo); the held-output gain is then lowered (1e3, 1e2: precedent of the 1e3 in sweep_body track mode)
    # before the sweep is given up. The output is then held to vref within (offset / gain), still a held-output sweep. A non-converged sweep is never an ICMR result.
    if not sweep and re.search(r"no convergence in dc sweep", lis) and hi - lo > 1.0:
        starts = [round(lo + f * (hi - lo), 2) for f in RETRY_START_FRACS]
        gains = ("1e4",) if (servo or track) else ("1e4", "1e3", "1e2")
        done = False
        for g in gains:
            for st in ((starts) if g == "1e4" else ([lo] + starts)):
                lis, sweep, cols = _try(g, st, " (start %s V)" % fmt(st) if g == "1e4" else " (start %s V, gain %s)" % (fmt(st), g))
                if sweep:
                    if st != lo:
                        S.sweep_start_v = st
                        S.sweep_start_note = ("VCM sweep %s: no DC convergence at %s V, sweep started at %s V; the input range below %s V is not examined"
                                              % (tag, fmt(lo), fmt(st), fmt(st)))
                    if g != "1e4":
                        S.sweep_gain_note = "VCM sweep %s: no DC convergence with the held-output gain 1e4, gain %s used" % (tag, g)
                    done = True
                    break
            if done:
                break
    if not sweep:
        err = [l for l in lis.splitlines() if "error" in l.lower()][:2]
        raise SimError("no sweep data in %s: %s" % (tag, " | ".join(err)))
    res = eval_sweep(S, mos_by_name, devs, sweep, cols)
    return res


RAIL_STOP = {"0", "gnd", "gnd!", "vdd", "vss"}   # R67: the net names the reference-current walk never crosses even when no card role is known (fallback; the card's supply pins are added)


def role_rails(roles):
    """R67: the rail nets of a card = its supply_pos / supply_neg pins (devclass.classify does the same) plus the ground names."""
    return {str(p).lower() for p, r in (roles or {}).items() if r in ("supply_pos", "supply_neg")} | RAIL_STOP


def static_levels(mos, pas, rails):
    """v5.9.1: {net: 0 | 1} for nets whose DC level is fixed by the structure: the output of a static CMOS inverter (one NMOS + one PMOS, common gate, common drain,
    sources on the two rails, nothing else on that drain: no other channel, no resistor) whose input is one of its own rails or another such net.
    With the input on a rail one transistor has Vgs = 0 (off) and the other the full supply (on), so the output sits on the other rail. deneysel (static CMOS logic)."""
    full = [m for m in mos if all(hasattr(m, a) for a in ("d", "g", "s", "b"))]
    on = {}
    for m in full:
        for n in (m.d, m.s):
            on.setdefault(n, []).append(m)
    loaded = {n.lower() for p in (pas or []) if str(p.get("kind", "")).lower().startswith("r") for n in p.get("nodes", [])[:2]}
    invs = []
    for y, ms in on.items():
        if len(ms) == 2 and y not in rails and y not in loaded and {m.typ for m in ms} == {"n", "p"}:
            n, p = sorted(ms, key=lambda m: m.typ)
            if n.d == y and p.d == y and n.g == p.g and n.s in rails and p.s in rails and n.s != p.s:
                invs.append((y, n.g, n.s, p.s))
    levels, grew = {}, True
    while grew:
        grew = False
        for y, x, low, high in invs:
            v = 0 if x == low else 1 if x == high else levels.get(x)
            if y not in levels and v is not None:
                levels[y] = 1 - v
                grew = True
    return levels


def current_pin_diodes(mos, pas, pin, rails=None):
    """Diode-connected MOSFETs (gate = drain) that a bias_current pin feeds: directly on the pin, or behind series resistor(s) pin -> R -> ... -> diode
    (the reference current flows through the resistor into the diode; empirical rule, M-22, unseen T1/T4). The walk follows resistors only, never through a rail or ground.
    R67: `rails` = the card's supply pins (role_rails(card roles) or the block finder's supply nets), so vdda / avdd / vpwr stop the walk too; default RAIL_STOP names.
    v5.4: it also follows a series PASS device (enable switch): a MOSFET with one channel terminal on the walked node whose gate is an enable net (a net that only
    drives gates) or is tied to its own bulk (a supply); the current goes through its channel to the other terminal (rajinthan_ttsky_opamp: Iref -> XM9(gate EN) -> VGref diode).
    v5.9 P5: a diode connected THROUGH a resistor also counts: gate and drain are different nodes but both lie on the pin's walk (R between gate and drain, the level shift
    of the low-voltage cascode mirror, Razavi 2e Sec. 5.2 Fig. 5.16(a) p.142). A resistor from the gate to a node that is not this transistor's drain does not count.
    v5.9.1: only when the walk above finds NO diode (so a circuit accepted before is never changed): it is repeated with pass devices whose gate is not a gate-only net but a
    constant logic level that turns them ON (static_levels: an enable switch driven by inverters from a tied enable input). A switch held OFF is not followed."""
    pin = pin.lower()
    rails = {str(r).lower() for r in rails} | RAIL_STOP if rails else RAIL_STOP
    res = [[n.lower() for n in p["nodes"][:2]] for p in (pas or []) if str(p.get("kind", "")).lower().startswith("r") and len(p.get("nodes", [])) >= 2]
    full = [m for m in mos if all(hasattr(m, a) for a in ("d", "g", "s", "b"))]
    channel = {n for m in full for n in (m.d, m.s)}
    passdev = [m for m in full if m.g != m.d and m.g != m.s and m.d != m.s and (m.g not in channel or m.g == m.b)]   # enable / supply-tied gate
    found = _diodes_on_walk(mos, pin, res, passdev, rails)
    if found:
        return found
    levels = static_levels(mos, pas, rails)
    held_on = [m for m in full if m.d != m.s and m.g not in (m.d, m.s) and levels.get(m.g) == (1 if m.typ == "n" else 0)]
    return _diodes_on_walk(mos, pin, res, passdev + held_on, rails) if held_on else found


def _diodes_on_walk(mos, pin, res, passdev, rails):
    nodes, todo = {pin}, [pin]
    while todo:
        n = todo.pop()
        for a, b in res:
            for u, v in ((a, b), (b, a)):
                if u == n and v not in nodes and v not in rails:
                    nodes.add(v)
                    todo.append(v)
        for m in passdev:
            for u, v in ((m.d, m.s), (m.s, m.d)):
                if u == n and v not in nodes and v not in rails and v != m.b:
                    nodes.add(v)
                    todo.append(v)
    return [m for m in mos if m.g in nodes and getattr(m, "d", None) in nodes and (m.g == m.d or getattr(m, "s", None) not in (m.d, m.g))]


N1_DECIDER = None     # decision N1 (docs/71): set by autocard.build when the decision field is on and the user gave no pin map; callable(ctx) -> {"roles", "label", "record"} or None
VCM_FROM_TB = None    # v5.8: set by autocard.build when the job has designer_tb / spec and no VCM from the user; callable(input_pos_pin, ports, subckt) -> volts or None
VCM_ASKER = None      # v5.7: set by autocard.build only in an interactive CLI run; callable(script_vcm, icmr, label) -> the designer VCM in volts, or None (Enter)
BIAS_DECIDER = None   # decision field D2: set by autocard.build only when the decision field is on; callable(pin, rows) -> chosen value or None


def bias_candidates(lo, hi, step):
    n = int(round((hi - lo) / step))
    return [round(lo + i * step, 4) for i in range(n + 1)]


def search_bias(S, A, devs, mos_by_name, log, fixed=None):
    """Pick values for bias_voltage pins (coordinate search). Returns dict pin -> value. Pins in `fixed` keep the user's value."""
    fixed = fixed or {}
    S.vbias.update(fixed)
    pins_v = [p for p in S.pins if A.roles.get(p) == "bias_voltage" and p not in fixed]
    if not pins_v:
        return dict(S.vbias)
    for p in pins_v:
        S.vbias[p] = round(0.5 * (S.vdd + S.vss), 3)
    drivers = {}
    for p in pins_v:
        drivers[p] = [m for m in A.mos if m.g == p]
    step = 0.05 if len(pins_v) == 1 else 0.1
    for p in pins_v:
        grid = bias_candidates(S.vss + 0.1, S.vdd - 0.1, step)
        table = []
        for v in grid:
            S.vbias[p] = v
            try:
                res = run_vcm_sweep(S, "bias_%s_%s" % (re.sub(r"\W", "_", p), int(round(v * 1000))), devs,
                                    mos_by_name, 0.05)
            except SimError as e:
                log.append("bias sweep %s=%s failed: %s" % (p, v, e))
                continue
            ic = find_icmr(res)
            mid = 0.5 * (ic["lo"] + ic["hi"])
            k = min(range(len(res)), key=lambda q: abs(res[q]["v"] - mid))
            vovs = []
            for m in drivers[p]:
                inf = res[k]["info"].get(m.name)
                if inf:
                    vovs.append(inf["vgs"] - abs(inf["vth"]))
            vov = min(vovs) if vovs else None
            table.append(dict(v=v, ok=ic["ok"], nfail=ic["nfail"], width=ic["hi"] - ic["lo"], vov=vov))
        if not table:
            S.vbias[p] = round(0.5 * (S.vdd + S.vss), 3)
            log.append("bias search for %s failed completely; using mid-supply" % p)
            continue
        good = [t for t in table if t["ok"]]
        pool = good if good else sorted(table, key=lambda t: (t["nfail"], -t["width"]))[:3]
        sel = [t for t in pool if t["vov"] is not None and 0.08 <= t["vov"] <= 0.3]
        if sel:
            pool = sel
        wmax = max(t["width"] for t in pool)
        near = [t for t in pool if t["width"] >= wmax - 0.04]
        near.sort(key=lambda t: abs((t["vov"] if t["vov"] is not None else 0.12) - 0.12))
        if BIAS_DECIDER is not None:   # decision field D2 (engine/decisions.py): the LLM may pick among the script's own top rows; None = keep the script pick
            v = BIAS_DECIDER(p, [{"value": t["v"], "unit": "V", "ok": t["ok"], "nfail": t["nfail"], "width": t["width"], "vov": t["vov"]} for t in near[:3]])
            near = sorted(near, key=lambda t: abs(t["v"] - v) > 1e-9) if v is not None else near
        S.vbias[p] = near[0]["v"]
        log.append("bias_voltage %s: scanned %d values, chose %.3f V (ICMR width %.2f V, bias-device Vov %s)" % (
            p, len(table), near[0]["v"], near[0]["width"],
            "n/a" if near[0]["vov"] is None else "%.0f mV" % (near[0]["vov"] * 1000)))
    _fine_bias_pass(S, pins_v, devs, mos_by_name, log)
    return dict(S.vbias)


FINE_STEP = 0.02     # V: fine second pass of the bias search; empirical (the 0.1 V grid left saed90 T4 with a device in triode, the good point lies 20-80 mV away)
FINE_SPAN = 0.1      # V: the fine pass looks one coarse step either side of the coarse pick; empirical


def _best_margin(res):
    """Largest, over the VCM sweep, of the worst signal-device margin (V): how far from triode the circuit can be put by choosing VCM."""
    key = [r["worst"] for r in res if not math.isnan(r["worst"]) and r["worst"] < 1e8]
    return max(key) if key else None


def _best_margin_why(res):
    """M-26: why a coarse point was rejected: (margin V, VCM V, worst device) of the VCM row with the largest worst signal-device margin, or None."""
    try:
        rows = [r for r in res if not math.isnan(r["worst"]) and r["worst"] < 1e8]
        if not rows:
            return None
        r = max(rows, key=lambda q: q["worst"])
        return (r["worst"], r["v"], r.get("wdev"))
    except (TypeError, KeyError):   # the reason text is information only: never let it break the search
        return None


def _why_text(why):
    """M-26: English reason text of a rejected coarse point (script facts only)."""
    if not why:
        return "no signal device had a valid margin at the coarse point"
    m, v, d = why
    if m < 0:
        return "%s linear (margin %.0f mV) at best VCM %.2f V" % (d or "a signal device", m * 1e3, v)
    return "%s margin %.0f mV (< %.0f mV) at best VCM %.2f V" % (d or "a signal device", m * 1e3, devclass.MARGIN_ACTIVE * 1e3, v)


def _record_bias_move(S, pin, kind, coarse, final, by, why):
    """M-26: a bias value that a fine pass moved away from the coarse pick is recorded in S.bias_moves (-> card['bias_moves'])."""
    if coarse is None or final is None or coarse == 0 or abs(final - coarse) <= 1e-9 * abs(coarse):
        return
    if not hasattr(S, "bias_moves"):
        S.bias_moves = []
    S.bias_moves.append(dict(pin=pin, kind=kind, coarse=coarse, final=final, factor=final / coarse, moved_by=by, reason=_why_text(why)))


def _fine_bias_pass(S, pins_v, devs, mos_by_name, log):
    """M-22: fine second pass (FINE_STEP, label "empirical"). Runs ONLY when the coarse pick leaves a signal device below the active margin
    (devclass.MARGIN_ACTIVE, 50 mV: no VCM gives every signal device that margin); then each bias pin in turn is moved on a FINE_STEP grid within
    +-FINE_SPAN of its coarse value to the point with the largest worst signal-device margin; the result is kept only when that margin is >= 0 (no device in triode). A circuit that already passes is never touched."""
    why0 = {}

    def score(tag):
        try:
            res = run_vcm_sweep(S, tag, devs, mos_by_name, 0.05)
            if tag == "biasfine_base":
                why0["w"] = _best_margin_why(res)
            return _best_margin(res)
        except SimError as e:
            log.append("fine bias sweep %s failed: %s" % (tag, e))
            return None
    base = score("biasfine_base")
    if base is None or base >= devclass.MARGIN_ACTIVE:
        return
    log.append("bias fine pass (empirical, %d mV steps): the coarse pick leaves a signal device at %.0f mV (< %.0f mV)" % (
        round(FINE_STEP * 1e3), base * 1e3, devclass.MARGIN_ACTIVE * 1e3))
    start = dict((p, S.vbias[p]) for p in pins_v)
    for p in pins_v:
        v0 = S.vbias[p]
        lo, hi = max(S.vss + 0.1, v0 - FINE_SPAN), min(S.vdd - 0.1, v0 + FINE_SPAN)
        bestv, bests = v0, base
        for v in bias_candidates(lo, hi, FINE_STEP):
            if abs(v - v0) < 1e-6:
                continue
            S.vbias[p] = v
            sc = score("biasfine_%s_%d" % (re.sub(r"\W", "_", p), int(round(v * 1000))))
            if sc is not None and sc > bests + 1e-4:
                bestv, bests = v, sc
        S.vbias[p] = bestv
        base = bests
        log.append("bias_voltage %s (fine pass, empirical): %.3f V, worst signal margin %.0f mV" % (p, bestv, bests * 1e3))
    if base < 0:   # the fine pass only counts when it takes every signal device out of triode (margin >= 0); a circuit that stays in triode keeps the coarse pick (e.g. DAX90, pin-swapped on purpose)
        S.vbias.update(start)
        log.append("bias fine pass (empirical): no point leaves every signal device saturated (best %.0f mV); coarse pick kept" % (base * 1e3))
    else:
        for p in pins_v:
            _record_bias_move(S, p, "voltage", start[p], S.vbias[p], "fine voltage pass", why0.get("w"))


IBIAS_GRID = (5e-6, 10e-6, 20e-6, 40e-6, 80e-6, 160e-6, 320e-6)   # first scan: octave steps; deneysel (no book value; a mirror reference of a 1-2 V CMOS amplifier)
IBIAS_MIN, IBIAS_MAX = 0.1e-6, 1e-3   # R65: the grid grows by one octave at a time while the pick sits on its edge, within these absolute limits (deneysel: nA-level micropower .. 1 mA)


def search_ibias(S, A, devs, mos_by_name, log):
    """Pick the bias current of bias_current pins when the user gave none: same rule as search_bias
    (all devices saturated somewhere, widest input range, diode-device overdrive near 0.12 V).
    M-22: with several current pins the pins interact (cascode bias vs mirror bias), so a second round re-scans each pin with the others at their
    first-round values when a chosen row had a device outside saturation (empirical); a single pin is scanned once, as before."""
    def scan(p):
        direction = S.ibias[p][0]
        diode = current_pin_diodes(A.mos, getattr(A, "pas", None), p, role_rails(A.roles))
        table = []

        def measure(i):
            S.ibias[p] = (direction, i)
            try:
                res = run_vcm_sweep(S, "ibias_%s_%d" % (re.sub(r"\W", "_", p), int(round(i * 1e9))), devs, mos_by_name, 0.05)
            except SimError as e:
                log.append("ibias sweep %s=%g failed: %s" % (p, i, e))
                return
            ic = find_icmr(res)
            mid = 0.5 * (ic["lo"] + ic["hi"])
            k = min(range(len(res)), key=lambda q: abs(res[q]["v"] - mid))
            vovs = [res[k]["info"][m.name]["vgs"] - abs(res[k]["info"][m.name]["vth"]) for m in diode if res[k]["info"].get(m.name)]
            table.append(dict(i=i, ok=ic["ok"], nfail=ic["nfail"], width=ic["hi"] - ic["lo"], vov=min(vovs) if vovs else None))

        def choose():
            good = [t for t in table if t["ok"]]
            pool = good if good else sorted(table, key=lambda t: (t["nfail"], -t["width"]))[:3]
            sel = [t for t in pool if t["vov"] is not None and 0.08 <= abs(t["vov"]) <= 0.3]
            pool = sel or pool
            wmax = max(t["width"] for t in pool)
            near = [t for t in pool if t["width"] >= wmax - 0.04]
            near.sort(key=lambda t: abs(abs(t["vov"] if t["vov"] is not None else 0.12) - 0.12))
            return near
        for i in IBIAS_GRID:
            measure(i)
        while table:   # R65: the pick on the edge of the scanned range -> one more octave in that direction (absolute limits IBIAS_MIN..IBIAS_MAX)
            lo_i, hi_i, best = min(t["i"] for t in table), max(t["i"] for t in table), choose()[0]["i"]
            if best <= lo_i * 1.0001 and lo_i / 2 >= IBIAS_MIN * 0.999:
                measure(lo_i / 2)
                log.append("bias_current %s: the pick is at the low edge of the grid, scanning %g uA (R65)" % (p, lo_i / 2 * 1e6))
            elif best >= hi_i * 0.9999 and hi_i * 2 <= IBIAS_MAX * 1.001:
                measure(hi_i * 2)
                log.append("bias_current %s: the pick is at the high edge of the grid, scanning %g uA (R65)" % (p, hi_i * 2 * 1e6))
            else:
                break
            if len(table) and min(t["i"] for t in table) == lo_i and max(t["i"] for t in table) == hi_i:
                break   # the extra point failed to simulate: stop
        if not table:
            S.ibias[p] = (direction, 20e-6)
            log.append("ibias search for %s failed completely; using 20 uA" % p)
            return True
        near = choose()
        if BIAS_DECIDER is not None:   # decision field D2, see search_bias
            v = BIAS_DECIDER(p, [{"value": t["i"] * 1e6, "unit": "uA", "ok": t["ok"], "nfail": t["nfail"], "width": t["width"], "vov": t["vov"]} for t in near[:3]])
            near = sorted(near, key=lambda t: abs(t["i"] * 1e6 - v) > 1e-9 * max(1.0, abs(v))) if v is not None else near
        S.ibias[p] = (direction, near[0]["i"])
        log.append("bias_current %s: scanned %d values, chose %g uA (ICMR width %.2f V, diode Vov %s)" % (
            p, len(table), near[0]["i"] * 1e6, near[0]["width"], "n/a" if near[0]["vov"] is None else "%.0f mV" % (near[0]["vov"] * 1000)))
        return bool(near[0]["ok"])
    pins = list(S.ibias)
    oks = [scan(p) for p in pins]
    if len(pins) > 1 and not all(oks):
        log.append("ibias: second round over %d current pins (empirical)" % len(pins))
        for p in pins:
            scan(p)
    _fine_ibias_pass(S, pins, devs, mos_by_name, log)


FINE_I_RATIO = 2.0 ** 0.25   # fine current grid ratio between neighbours, 4 steps per octave; empirical (the 2x coarse grid IBIAS_GRID left saed90 T4 with m9 in triode at ibn = ibp = 20 uA, design 10 uA)
FINE_I_OCTAVE = 1            # the fine pass looks one octave (x0.5 .. x2) either side of the coarse pick; empirical, same reason


def _fine_ibias_pass(S, pins, devs, mos_by_name, log):
    """T4 fix (M-24): fine second pass for current pins, the counterpart of _fine_bias_pass (label "empirical"; no book value). Runs ONLY when the coarse pick leaves a
    signal device below the active margin (devclass.MARGIN_ACTIVE, 50 mV: no VCM gives every signal device that margin). Each pin gets a geometric grid
    FINE_I_RATIO^k around its coarse value (k = -4..4 = x0.5 .. x2); pins that interact (a mirror and a cascode bias, saed90 T4 ibn / ibp) are searched jointly (all
    grid combinations, at most two pins; with more pins one pin after the other). The move is kept only when every signal device ends up saturated (worst margin >= 0)
    with a better worst margin than the coarse pick; otherwise the coarse pick is restored. A circuit that already passes is never touched."""
    why0 = {}

    def score(tag):
        # the margin as the tests see it: output at its own operating point (DC servo sweep, as the VCM search for folded cascode / two stage / telescopic uses).
        # The fixed-output sweep of the coarse scan holds the output at mid-supply: with unequal ibn / ibp it rates points the closed loop cannot reach (edge sky130 T4).
        for kw in (dict(servo=True), {}):
            try:
                res = run_vcm_sweep(S, tag, devs, mos_by_name, 0.05, **kw)
                if tag == "ibiasfine_base":
                    why0["w"] = _best_margin_why(res)
                return _best_margin(res)
            except SimError as e:
                log.append("fine ibias sweep %s%s failed: %s" % (tag, " (servo)" if kw else "", e))
        return None
    if not pins:
        return
    base = score("ibiasfine_base")
    if base is None or base >= devclass.MARGIN_ACTIVE:
        return
    log.append("ibias fine pass (empirical, %d steps per octave): the coarse pick leaves a signal device at %.0f mV (< %.0f mV)" % (
        round(math.log(2) / math.log(FINE_I_RATIO)), base * 1e3, devclass.MARGIN_ACTIVE * 1e3))
    start = dict(S.ibias)
    ks = range(-FINE_I_OCTAVE * 4, FINE_I_OCTAVE * 4 + 1)
    tag = lambda vals: "ibiasfine_" + "_".join("%s%d" % (re.sub(r"\W", "_", p), int(round(v * 1e8))) for p, v in vals)
    best_i, best_s = {p: start[p][1] for p in pins}, base

    def apply(vals):
        for p, v in vals:
            S.ibias[p] = (start[p][0], v)
    if len(pins) <= 2:   # joint grid: coupled pins move together
        import itertools
        for combo in itertools.product(ks, repeat=len(pins)):
            if not any(combo):
                continue
            vals = [(p, start[p][1] * FINE_I_RATIO ** k) for p, k in zip(pins, combo)]
            apply(vals)
            sc = score(tag(vals))
            if sc is not None and sc > best_s + 1e-4:
                best_i, best_s = dict(vals), sc
    else:   # coordinate search for more than two pins
        for p in pins:
            for k in ks:
                if k == 0:
                    continue
                vals = [(q, best_i[q]) for q in pins]
                vals = [(q, start[q][1] * FINE_I_RATIO ** k) if q == p else (q, v) for q, v in vals]
                apply(vals)
                sc = score(tag(vals))
                if sc is not None and sc > best_s + 1e-4:
                    best_i, best_s = dict(vals), sc
    if best_s >= 0 and best_s > base + 1e-4:
        for p in pins:
            S.ibias[p] = (start[p][0], best_i[p])
            _record_bias_move(S, p, "current", start[p][1], best_i[p], "fine current pass", why0.get("w"))
        log.append("ibias fine pass (empirical): %s, worst signal margin %.0f mV (coarse pick %.0f mV)" % (
            ", ".join("%s %g uA" % (p, best_i[p] * 1e6) for p in pins), best_s * 1e3, base * 1e3))
    else:   # no point takes every signal device out of triode: the coarse pick is kept (same rule as _fine_bias_pass)
        S.ibias.update(start)
        log.append("ibias fine pass (empirical): no point leaves every signal device saturated with a better margin (best %.0f mV, coarse %.0f mV); coarse pick kept" % (best_s * 1e3, base * 1e3))


def cm_sense(mos, pas, text, outp, outn):
    """v5.8 WP1, information only (deneysel): does anything in the netlist sense the common mode of the two outputs? "gates" = both outputs reach a MOS gate
    directly or through resistors; "behavioural source" = an E/G line reads two node voltages; None = not found (the common mode is then set by the bias only)."""
    res = [p["nodes"] for p in pas if str(p.get("kind") or p["name"][:1]).lower() == "r" and len(p["nodes"]) == 2]
    gates = {m.g for m in mos}
    def reached(n):
        seen = {n}
        for _ in range(3):
            seen |= {x for r in res for x in r if set(r) & seen}
        return bool(seen & gates)
    if reached(outp) and reached(outn):
        return "gates"
    if re.search(r"(?im)^\s*[eg]\w*\s.*\bv\(\w+\)\s*\+\s*v\(\w+\)", text):
        return "behavioural source"
    return None


def natural_vout(S, vcm, tag):
    """Open-loop output with both inputs at vcm (no feedback). Returns volts or None."""
    body = ["vcg_sw %s 0 %s" % (S.pos_pin, fmt(vcm)), "vcg_sn %s 0 %s" % (S.neg_pin, fmt(vcm))]
    an = [".dc vcg_sw %s %s 0.1" % (fmt(vcm), fmt(vcm)), ".print dc v(%s)" % S.out_pin]
    lis = run_hspice(S.work, tag, build_deck(S, body, an, "cardgen natural vout"))
    sweep, cols = parse_dc_prints(lis)
    for k, v in cols.items():
        if k[0] == "voltage" and v:
            return v[0]
    return None


def servo_lines(S, src, srv, vcm, target=None):
    """DC servo from `src` to the inverting node `srv` (L = C = 1 G, A&H 2e Sec. 6.6 Fig. 6.6-2 p.311). target (v5.8 WP3, M-92): a source in series
    with the servo holds the DC output at `target` while the input stays at vcm (offset voltage that keeps the output inside the supply limits:
    A&H 2e Sec. 6.6 pp.310-311, Fig. 6.6-1)."""
    b = []
    if target is not None:
        b.append("vcg_ofs cg_ofs %s %s" % (src, fmt(vcm - target)))
        src = "cg_ofs"
    return b + ["lcg_fb %s %s 1g" % (src, srv), "ccg_fb %s 0 1g" % srv]


def dc_point(S, vcm, tag, mos_by_name, devs, inv=None, target=None):
    """v5.8 WP3: one DC point with the non-inverting input at vcm. inv=None: plain open loop (both inputs at vcm); else the servo closes to pin
    `inv` and holds the output at `target`. Returns (output volts, {signal device below devclass.MARGIN_ACTIVE or off: margin mV}) or (None, None)."""
    drv = S.neg_pin if inv == S.pos_pin else S.pos_pin   # the input the servo does not close to
    body = ["vcg_sw %s 0 %s" % (drv, fmt(vcm))]
    if inv is None:
        body.append("vcg_sn %s 0 %s" % (S.neg_pin, fmt(vcm)))
    else:
        body += servo_lines(S, S.out_pin, inv, vcm, target)
    an = [".dc vcg_sw %s %s 0.1" % (fmt(vcm), fmt(vcm)), ".print dc v(%s)" % S.out_pin] + probe_lines(devs, getattr(S, "mos_paths", None))
    sweep, cols = parse_dc_prints(run_hspice(S.work, tag, build_deck(S, body, an, "cardgen DC point " + tag)))
    vout = next((v[0] for k, v in cols.items() if k[0] == "voltage" and v), None)
    if vout is None or not sweep:
        return None, None
    swapped = getattr(S, "swapped", None)   # eval_sweep records it; a one-point table must not replace the VCM sweep's record
    r = eval_sweep(S, mos_by_name, devs, sweep, cols)[0]
    S.swapped = swapped
    if not r["info"]:
        return vout, None
    return vout, dict((d, round(r["info"][d]["margin"] * 1e3, 1)) for d in r["fails_m"])


def plain_point(S, vcm, mos_by_name, devs, inv, log):
    """v5.8 WP3 (M-94): does the plain open-loop DC output point itself spoil the measurement? True when (a) it puts a signal device below the active
    saturation margin that is above it with the DC output held at vcm (and the held point takes no other device below it), or (b) it lies outside the
    measured output swing (extras.build_swing: inverting gain -1, A&H 2e Sec. 6.6 p.315 Fig. 6.6-11). Rule: deneysel. Returns the record or None."""
    import extras as EX
    try:
        vp, bad = dc_point(S, vcm, "plainpt", mos_by_name, devs)
        if vp is None:
            return None
        rec, why = dict(vcm=vcm, vout_plain=round(vp, 4)), []
        if bad:
            vs, bad_s = dc_point(S, vcm, "servopt", mos_by_name, devs, inv=inv)
            if vs is not None and abs(vs - vcm) < 0.01 and bad_s is not None and not set(bad_s) - set(bad):
                new = dict((d, m) for d, m in bad.items() if d not in bad_s)
                if new:
                    rec["not_saturated"] = new
                    why.append("the plain DC output %.3f V leaves %s below %.0f mV saturation margin (saturated with the output held at %.3f V)" % (
                        vp, ", ".join("%s (%.0f mV)" % kv for kv in sorted(new.items())), devclass.MARGIN_ACTIVE * 1e3, vcm))
        span = S.vdd - S.vss
        body = ["vcg_vcm cg_vcm 0 %s" % fmt(vcm), "vcg_sp %s 0 %s" % (S.pos_pin if inv == S.neg_pin else S.neg_pin, fmt(vcm)),
                "vcg_sw cg_in 0 %s" % fmt(vcm), "rcg_in cg_in %s %s" % (inv, fmt(EX.SWING_R)), "rcg_f %s %s %s" % (S.out_pin, inv, fmt(EX.SWING_R))]
        an = [".dc vcg_sw %s %s %s" % (fmt(vcm - span), fmt(vcm + span), fmt(2 * span / EX.SWING_N)), ".print dc v(%s)" % S.out_pin]
        lis = run_hspice(S.work, "plainswing", build_deck(S, body, an, "cardgen output swing"))
        rows = EX._read_table(lis, "volt", 2)
        sw = EX.swing_from_rows(rows, S.vss, S.vdd) if rows else {"why": "no table"}
        if not sw.get("why"):
            rec["swing"] = [round(sw["out_lo"], 4), round(sw["out_hi"], 4)]
            if not sw["out_lo"] <= vp <= sw["out_hi"]:
                why.append("the plain DC output %.3f V is outside the measured output swing %.3f..%.3f V" % (vp, sw["out_lo"], sw["out_hi"]))
    except SimError as e:
        log.append("plain DC point check failed: %s" % e)
        return None
    if not why:
        return None
    rec["why"] = "; ".join(why)
    return rec


def sign_ladder(S, vcm, chk, mos_by_name, devs, log):
    """v5.8 WP3 (M-92): the servo check at VCM was inconclusive; try the output held at mid-supply and at the natural (plain) output, the input
    staying at vcm (A&H 2e Sec. 6.6 pp.310-311). Among the targets that give a verdict: fewest signal devices out of saturation, then highest gain
    (deneysel). Returns (check dict, target or None)."""
    mid = 0.5 * (S.vdd + S.vss)
    try:
        nat = natural_vout(S, vcm, "natural_sc")
    except SimError:
        nat = None
    tried, found = [vcm], []
    rec = [dict(target=round(vcm, 4), name="VCM", a=list(chk["A"]), b=list(chk["B"]), verdict=chk["verdict"])]
    for name, t, tag in (("mid-supply", mid, "acsign_mid"), ("natural output", nat, "acsign_nat")):
        if t is None or any(abs(t - x) < 2e-3 for x in tried):
            continue
        tried.append(t)
        try:
            c = ac_sign_check(S, vcm, tag, target=t)
            r = dict(target=round(t, 4), name=name, a=list(c["A"]), b=list(c["B"]), verdict=c["verdict"])
            rec.append(r)
            if c["verdict"] not in ("confirmed", "flip"):
                continue
            inv = S.neg_pin if c["verdict"] == "confirmed" else S.pos_pin
            _, bad = dc_point(S, vcm, tag + "pt", mos_by_name, devs, inv=inv, target=t)
            r["not_saturated"] = bad
            gain = c["A" if c["verdict"] == "confirmed" else "B"][0]
            found.append(((len(bad) if bad is not None else 1e9, -gain), c, round(t, 4)))
        except SimError as e:
            log.append("sign check at %s %.3f V failed: %s" % (name, t, e))
    if not found:
        chk["ladder"] = rec
        return chk, None
    _, c, t = min(found, key=lambda x: x[0])
    c["ladder"] = rec
    c["target"] = t
    log.append("AC sign check inconclusive with the output at VCM; accepted with the DC output held at %.3f V (every open-loop deck uses this point)" % t)
    return c, t


def ac_sign_check(S, vcm, tag, target=None):
    """Servo AC check. Returns dict with gains/phases of both assignments and the verdict."""
    out = {}
    for label, drv, srv in (("A", S.pos_pin, S.neg_pin), ("B", S.neg_pin, S.pos_pin)):
        out_n = getattr(S, "out_neg", None)
        src = S.out_pin
        body = ["vcg_ac %s 0 dc %s ac 1" % (drv, fmt(vcm))]
        if out_n:   # v5.8 WP1: the servo senses the differential output (sign chosen for negative feedback of each assignment)
            src = "cg_fbs"
            body.append("ecg_fbs cg_fbs 0 vol='%s%s(v(%s)-v(%s))'" % (fmt(vcm), "+" if label == "A" else "-", S.out_pin, out_n))
        body += servo_lines(S, src, srv, vcm, target)
        sig = "%s,%s" % (S.out_pin, out_n) if out_n else S.out_pin
        an = [".ac dec 1 1 10", ".meas ac cg_g find vdb(%s) at=1" % sig,
              ".meas ac cg_p find vp(%s) at=1" % sig]
        deck = build_deck(S, body, an, "cardgen ac sign " + label)
        run_hspice(S.work, tag + label, deck)
        vals = {}
        for ext in ("ma0", "ms0", "mt0"):
            fn = os.path.join(S.work, "%s%s.%s" % (tag, label, ext))
            if os.path.exists(fn):
                vals.update(parse_meas_file(fn))
        out[label] = (vals.get("cg_g", float("nan")), vals.get("cg_p", float("nan")))
    ga, pa = out["A"]
    gb, pb = out["B"]

    def valid(g, p):
        return (not math.isnan(g)) and (not math.isnan(p)) and g > 0 and abs(p) < 90
    va, vb = valid(ga, pa), valid(gb, pb)
    if va and not vb:
        verdict = "confirmed"
    elif vb and not va:
        verdict = "flip"
    elif va and vb:
        verdict = "flip" if gb > ga + 6 else ("confirmed" if ga > gb + 6 else "ambiguous")
    else:
        verdict = "inconclusive"
    return dict(A=out["A"], B=out["B"], verdict=verdict)


# ----------------------------------------------------------------------------------------------
# main entry
# ----------------------------------------------------------------------------------------------
def _slug(s):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s)


def default_id(path, subckt):
    stem = os.path.splitext(os.path.basename(path))[0]
    if stem.lower() in ("dut", "circuit", "netlist", "top", "main"):
        stem = os.path.basename(os.path.dirname(os.path.abspath(path))) or subckt
    return _slug(stem)


def discover_paths(S, A, mos, rec, corner, pdk, log):
    """One .op run of the DUT (inputs at mid-supply, bias pins as they are): read the real element path of every wrapped transistor from the
    HSPICE .op table (mospath.mos_path). Stops with ValueError when a device cannot be resolved: a wrong path would give empty prints."""
    body = []
    mid = 0.5 * (S.vdd + S.vss)
    for p in S.pins:
        if A.roles.get(p) in ("input_pos", "input_neg"):
            body.append("vcg_in_%s %s 0 %s" % (p, p, fmt(mid)))
    deck = build_deck(S, body, [".op"], "cardgen device paths (.op table)")
    try:
        lis = run_hspice(S.work, "devpaths", deck)
    except SimError as e:
        raise ValueError("device paths: the .op run failed: %s" % e)
    tab = mospath.table(lis)
    devs = [m.name for m in mos]
    models = dict((m.name, m.model) for m in mos if getattr(m, "wrapper", False))
    paths, errs = mospath.resolve([d for d in devs if d in models], tab, rec, models, pdk, corner)
    bare = [m.name for m in mos if not getattr(m, "wrapper", False)]
    if bare:
        bp, be = mospath.resolve(bare, tab, rec, None, pdk, corner)
        errs += be
        paths.update(bp)
    if errs or len(paths) != len(devs):
        # N6c (S3fix): the simulator's own error (for example 'Definition of model/subckt "nfet_03v3" is not found') is the cause; show it before the table message
        hs = [l.strip() for l in lis.splitlines() if "**error**" in l.lower()][:2]
        if hs:
            errs = ["HSPICE error in the .op run: " + " ; ".join(hs) + " (HSPICE could not elaborate the DUT, so the .op table cannot be read; fix this first)"] + errs
        raise ValueError("device paths could not be read from the .op table (%d of %d devices): %s" % (len(paths), len(devs), " | ".join(errs[:3]) or
                                                                                                  "devices missing in the table"))
    log.append("device paths from the .op table: %d devices, e.g. %s -> xdut.%s" % (len(paths), devs[0], paths[devs[0]]))
    return paths


def generate_card(netlist, subckt=None, vdd=None, vss=0.0, cl=1e-12, ibias=20e-6, card_id=None,
                  work=None, out_dir=None, simulate=True, temp=None, verbose=False, user_roles=None, vbias_user=None,
                  tech_rec=None, corner="TT", pdk=None, vcm_user=None):
    """ibias=None: search the bias current (search_ibias); a number is the user's value and is kept.
    vbias_user: {pin or '*': volts} entered by the user; those pins are not searched.
    tech_rec: technology record (engine/tech.py; default: saed90). The library lines come from it for `corner` (and `pdk` if given);
    vdd and temp default to the record's vdd and temp_nom (no built-in 1.2 V / 25 C)."""
    rec = tech_rec or techmod.require("saed90")
    lib_lines = techmod.lib_lines(rec, corner, pdk)
    if not lib_lines:
        raise ValueError("technology '%s' has no library line for corner '%s' (config/tech/%s.json lib_lines)" % (rec.get("id"), corner, rec.get("id")))
    try:
        vdd = techmod.vdd_of(rec, vdd)
    except techmod.TechError as e:
        raise ValueError(str(e))
    try:   # M-12: the user's temperature (-55..150 C) goes to the .temp line; none given -> the record's temp_nom
        ut = techmod.user_temp(temp)
    except techmod.TechError as e:
        raise ValueError(str(e))
    temp_source = "user" if ut is not None else "temp_nom"
    temp = ut if ut is not None else rec.get("temp_nom")
    if temp is None:
        raise ValueError("technology '%s' has no nominal temperature (temp_nom)" % rec.get("id"))
    log = []
    nlpath = os.path.abspath(netlist)
    try:   # M-14: PDK passive models (MIM cap, poly resistor ...) that the DUT instantiates are loaded, not dropped
        dtext = open(nlpath, errors="ignore").read()
        lib_lines = lib_lines + [ln for ln in techmod.device_lib_lines(rec, corner, dtext, pdk) if ln not in lib_lines]   # v5.7: lvt / 5 V variants
        lib_lines = lib_lines + [ln for ln in techmod.passive_lines(rec, corner, dtext, pdk) if ln not in lib_lines]
        dirs = [os.path.dirname(nlpath)]
        job = os.path.join(dirs[0], "job.json")   # a run folder: relative includes are next to the user's original netlist
        if os.path.isfile(job):
            dirs.append(os.path.dirname((json.load(open(job)).get("circuit") or {}).get("path") or ""))
        lib_lines, card_msgs, _ = techmod.apply_user_cards(rec, lib_lines, dtext, [d for d in dirs if d], corner)
        log.extend(card_msgs)
    except techmod.TechError as e:
        raise ValueError(str(e))
    nl = parse_netlist(nlpath)
    top = pick_top(nl, subckt)
    sc = nl.subckts[top]
    tech = detect_tech(nl, rec)
    own = _own(rec)
    cid = card_id or default_id(nlpath, top)
    work = work or os.path.join(DEFAULT_WORK, cid)
    os.makedirs(work, exist_ok=True)
    warn = list(nl.warnings)
    mos, pas, srcs, insts = flatten(nl, top, warnings=warn, rec=rec)
    pdk_pas = [p for p in pas if p.get("pdk_model")]
    pcache = {}
    for p in pdk_pas:   # M-19: PDK passive instances get their value from an HSPICE probe (engine/passprobe.py), cached per distinct (model, parameters)
        try:
            p["num"] = passprobe.measure(rec, corner, pdk, temp, p, work, pcache, run_hspice)
        except passprobe.PassiveProbeError as e:
            raise ValueError(str(e))
        p["value"] = repr(p["num"])
        log.append("passive " + passprobe.describe(p, p["num"]))
    mos, shorted = split_shorted(mos)
    if shorted:
        warn.append("%d transistor(s) have all four terminals on one node (%s): HSPICE removes them, they are not analysed" % (
            len(shorted), ", ".join(m.name for m in shorted[:6]) + (" ..." if len(shorted) > 6 else "")))
    if not mos:
        raise ValueError("no MOSFET found in subckt %s" % top)
    adapt = []
    if own:
        names = sorted(set(m.model for m in mos if m.model))
        adapt.append("technology %s (from the technology record): model names %s kept, no conversion; W/L as in the netlist" % (
            rec["id"], ", ".join(names) if names else "-"))
        if tech != rec["id"]:
            warn.append("the transistor models of the netlist do not match the record's `devices` (config/tech/%s.json): found %s" % (rec["id"], tech))
    elif tech == "saed90":
        adapt.append("technology SAED90 (n12/p12): no adaptation needed")
    elif tech in ("gtu130", "sky130", "generic"):
        names = sorted(set(m.model for m in mos if m.model))
        adapt.append("technology %s detected: models %s mapped to SAED90 n12/p12 (same mapping as "
                     "app/server.py adapt_netlist, reimplemented read-only); W/L are NOT rescaled" % (
                         tech, ", ".join(names)))
    else:
        adapt.append("technology unknown (%s): model names kept, SAED90 library may not resolve them" % tech)
    for s in nl.skipped_includes:
        adapt.append("model include skipped: " + s)
    for s in nl.inlined_includes:
        adapt.append("param/sub-circuit include inlined: " + s)
    unres = [m.name for m in mos if m.w is None or m.l is None]
    if unres:
        warn.append("W/L unresolved (missing .param?) for: " + ", ".join(unres[:8]))

    A = analyse(mos, pas, srcs, sc.pins)
    A.pas = pas
    if user_roles:
        apply_user_roles(A, mos, user_roles)
    topology, family = classify_topology(A, mos, pas)
    n1_rec = None
    if N1_DECIDER is not None and not user_roles and simulate:   # N1: only for roles the script guessed; the user's pin map is final
        _gk = dict(subckt=subckt, vdd=vdd, vss=vss, cl=cl, ibias=ibias, out_dir=out_dir, temp=temp, tech_rec=rec, corner=corner, pdk=pdk, vcm_user=vcm_user, vbias_user=vbias_user)
        _cnt = [0]

        def _gen(roles):
            _cnt[0] += 1
            return generate_card(netlist, card_id="N1V%d" % _cnt[0], work=os.path.join(work, "n1_verify%d" % _cnt[0]), user_roles=roles, simulate=True, **_gk)
        try:
            n1r = N1_DECIDER(dict(mos=mos, pas=pas, srcs=srcs, pins=sc.pins, subckt=top, gen=_gen))
        except Exception as e:   # N1 never stops the card build
            n1r = None
            warn.append("N1 netlist understanding failed: %s: %s" % (type(e).__name__, e))
        if n1r:
            n1_rec = dict(n1r["record"], label=n1r.get("label"))
            if n1r.get("roles"):
                apply_user_roles(A, mos, n1r["roles"])
                topology, family = classify_topology(A, mos, pas)
                n1_rec["roles_applied"] = n1r["roles"]
    if VCM_FROM_TB is not None and vcm_user is None:   # v5.8: the VCM stated in the designer's testbench/spec is handled exactly like a given VCM
        vcm_user = VCM_FROM_TB(next((p for p, r in A.roles.items() if r == "input_pos"), None), sc.pins, top)
    # S3d-a: signal path / bias chain / dummy (engine/devclass.py). Every device stays in the netlist and is probed; only the saturation checks use the signal set.
    classes = devclass.classify([dict(name=m.name, type=m.typ, d=m.d, g=m.g, s=m.s, b=m.b) for m in mos], A.roles,
                                [m.name for m in A.pair] if A.pair else None, passives=pas, srcs=srcs, ports=sc.pins)
    warn_rz = ["%s: %s; its saturation margin is not checked" % (n, c["why"]) for n, c in classes.items() if c["class"] == "rz_triode"]   # v5.8 WP6

    # DUT file: use the source file when it is already a clean SAED90 DUT, else write an extracted copy
    clean = (tech == "saed90" and not nl.has_top_content and not nl.inlined_includes and not nl.top_elems)
    if out_dir is None:
        out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge", "cards_auto")
    os.makedirs(out_dir, exist_ok=True)
    if clean:
        dut_inc = nlpath
        dut_file_rel = nlpath
    else:
        dut_inc = os.path.join(out_dir, cid + ".dut.inc")
        open(dut_inc, "w").write(emit_dut(nl, tech, rec=rec))
        dut_file_rel = dut_inc
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    def rel(p):
        return os.path.relpath(p, root) if p.startswith(root + os.sep) else p

    S = Setup()
    S.lib_lines, S.temp = lib_lines, temp
    S.work = work
    S.dut_inc = dut_inc
    S.subckt = top
    S.pins = [p.lower() for p in sc.pins]
    S.vdd, S.vss, S.cl = vdd, vss, cl
    S.vdd_pin, S.vss_pin = A.vdd_pin, A.vss_pin
    S.extra_pos = [p for p in S.pins if A.roles.get(p) == "supply_pos" and p != A.vdd_pin]
    S.extra_neg = [p for p in S.pins if A.roles.get(p) == "supply_neg" and p != A.vss_pin]
    S.vbias, S.ibias = {}, {}
    S.unknown = [p for p in S.pins if A.roles.get(p) == "unknown"]
    S.out_pin = A.out_pin
    S.out_neg = getattr(A, "out_neg", None)
    pos = [p for p, r in A.roles.items() if r == "input_pos"]
    neg = [p for p, r in A.roles.items() if r == "input_neg"]
    S.check = devclass.signal_names(classes) or None
    S.stacks = devclass.find_stacks([dict(name=m.name, type=m.typ, d=m.d, g=m.g, s=m.s, b=m.b) for m in mos], ports=sc.pins)   # v5.5
    S.pos_pin = pos[0] if (pos and neg) else None
    S.neg_pin = neg[0] if (pos and neg) else None
    # bias_current pins: direction from the diode device type
    for p in S.pins:
        if A.roles.get(p) == "bias_current":
            diodes = current_pin_diodes(mos, pas, p, role_rails(A.roles))   # M-22: directly on the pin or behind a series resistor
            if not diodes:   # N2 (S3fix): raised as ValueError, autocard.generate turns it into a CardError (user-facing text)
                touch = sorted(m.name for m in mos if p in (m.g, m.d, m.s))
                raise ValueError(
                    "Problem: pin '%s' is marked bias_current, but no MOSFET inside the circuit has its gate and drain on that pin (no diode-connected "
                    "device sets the current direction). | Cause: the card search drives a bias current only into the gate/drain node of a diode-connected "
                    "transistor; here the pin reaches only %s (for example the source of a diode, fed by a current source outside the circuit), and a "
                    "source-side current pin is not supported. | What to do: (a) put the current source inside the circuit and remove the pin, or (b) mark the "
                    "pin as a bias voltage (bias_voltage) and give its value in the pin panel." % (p, ", ".join(touch) or "no MOSFET terminal"))
            dev = diodes[0]
            S.ibias[p] = ("sink" if dev.typ == "p" else "source", ibias if ibias else 20e-6)
    bias_source = {}
    for p in S.ibias:
        bias_source[p] = "user" if ibias else "search"
    vb_fixed = {}
    for p in S.pins:
        if A.roles.get(p) == "bias_voltage" and vbias_user:
            v = vbias_user.get(p, vbias_user.get("*"))
            if v is not None:
                vb_fixed[p] = float(v)
                bias_source[p] = "user"

    mos_by_name = dict((m.name, m) for m in mos)
    devs = [m.name for m in mos]
    S.mos_paths = {}
    if any(getattr(m, "wrapper", False) for m in mos) and simulate:
        # wrapped transistors (X line, MOSFET one level lower): the real element path comes from the .op table of the DUT itself
        S.mos_paths = discover_paths(S, A, mos, rec, corner, pdk, log)
    result = dict(icmr=None, vcm=None, triode=[], polarity="not checked", fails_edges={})
    can_sweep = simulate and S.pos_pin and S.out_pin and A.vdd_pin
    ic = None
    res_fine = None
    vcm_track = None
    vcm_track_how = None
    vcm_track_res = None
    vov_in = None
    track_note = None
    fixed_note = None
    servo_res = None
    if can_sweep:
        try:
            if any(A.roles.get(p) == "bias_voltage" and p not in vb_fixed for p in S.pins):
                search_bias(S, A, devs, mos_by_name, log, fixed=vb_fixed)
                for p in S.vbias:
                    bias_source.setdefault(p, "search")
            elif vb_fixed:
                S.vbias.update(vb_fixed)
                log.append("bias_voltage from the user: %s" % vb_fixed)
            if not ibias and S.ibias:
                search_ibias(S, A, devs, mos_by_name, log)
            res_fine = run_vcm_sweep(S, "icmr_fine", devs, mos_by_name, 0.01)
            ic = find_icmr(res_fine)
            # single-stage mirror-loaded pair: the output sits at the balanced (diode-node) voltage, not at
            # mid-supply; hold it there so that the output-side devices are judged at their natural point
            if A.pair and not S.out_neg and S.out_pin in (A.pair[0].d, A.pair[1].d) and ic["ok"]:
                try:
                    v0 = round(0.5 * (ic["lo"] + ic["hi"]), 2)
                    S.neg_pin_bak = S.neg_pin
                    vn = natural_vout(S, v0, "natural")
                    span = S.vdd - S.vss
                    if vn is not None and S.vss + 0.2 * span < vn < S.vss + 0.8 * span:
                        S.vref = round(vn, 3)
                        log.append("output hold point set to the balanced open-loop output %.3f V" % S.vref)
                        res_fine = run_vcm_sweep(S, "icmr_nat", devs, mos_by_name, 0.01)
                        ic = find_icmr(res_fine)
                except SimError as e:
                    log.append("natural-output refinement failed: %s" % e)
            # The tests hold the output at its own operating point, so vcm is chosen from a sweep in which the output follows (DC servo) whenever the output
            # is not on a drain of the input pair. M-141: chosen by this structure, not by the topology label, and also when the fixed-output sweep was cut.
            fixed_cut = sweep_cut(res_fine, S.vdd)
            unidentified = topology.startswith("OTA_")   # v5.9: a label that is not identified is only measured with a DC servo sweep (autocard.general_path_reasons)
            if A.pair and (S.out_pin not in (A.pair[0].d, A.pair[1].d) or fixed_cut is not None or unidentified):
                # S3d-a (B): the DC servo sweep first (as the tests do), the old VCVS tracking sweep only when the servo sweep cannot be simulated
                _order = (("icmr_servo", dict(servo=True), "DC servo"), ("icmr_track", dict(track=True), "VCVS tracking"))
                if os.environ.get("TMAGE_VCM_SEARCH") == "vcvs":   # measurement switch for the S3d-a report (A alone): the old tracking sweep only
                    _order = _order[1:]
                for t_tag, t_kw, t_lbl in _order:
                    try:
                        res_trk = run_vcm_sweep(S, t_tag, devs, mos_by_name, 0.01, **t_kw)
                        ic_t = find_icmr(res_trk)
                        trk_cut = sweep_cut(res_trk, S.vdd)
                        if fixed_cut is not None and trk_cut is None:   # the complete sweep replaces the cut one altogether
                            fixed_note = "the fixed-output VCM sweep stopped at %.2f V (no DC convergence); it is not used, the range is from the %s sweep" % (fixed_cut, t_lbl)
                            res_fine, ic, fixed_cut = res_trk, ic_t, None
                        if ic_t["ok"]:
                            vcm_track_res = res_trk
                            vcm_track_how = t_lbl
                            vcm_track = dict(lo=round(ic_t["lo"], 2), hi=round(ic_t["hi"], 2),
                                             vcm=round(0.5 * (ic_t["lo"] + ic_t["hi"]), 2))
                            servo_res = (res_trk, ic_t, t_lbl)
                            break
                        servo_res = (res_trk, ic_t, t_lbl)
                        log.append("vcm sweep with %s (output at its own operating point): no fully saturated point (best case %d "
                                   "device(s) outside saturation); VCM kept from the fixed-output sweep" % (t_lbl, ic_t["nfail"]))
                        break
                    except SimError as e:
                        log.append("vcm sweep with %s failed: %s" % (t_lbl, e))
        except SimError as e:
            log.append("simulation failed: %s" % e)
            can_sweep = False
    # ---- VCM, ICMR, triode list
    notes = []
    for _n in (getattr(S, "sweep_start_note", None), getattr(S, "sweep_gain_note", None), fixed_note):
        if _n:
            notes.append(_n)
    open_q = list(A.questions)
    vcm = None
    icmr = None
    triode = []
    vcm_src = "fixed-output sweep (output held at mid-supply)"
    vcm_check = None
    margin_vcm_rec = None
    if ic is not None:
        lo, hi = ic["lo"], ic["hi"]
        vcm = round(0.5 * (lo + hi), 2)
        if ic["ok"] and vcm_track is None:   # S3d-b: the same margin as the guards (fixed-output sweep decides the VCM here)
            vcm, mv_how, mv_best = margin_vcm(res_fine, vcm)
            margin_vcm_rec = _mv_record(mv_how, mv_best, vcm, "fixed-output sweep")
        vcm_fixed = vcm
        hold = getattr(S, "vref", None) or 0.5 * (vdd + vss)
        k = min(range(len(res_fine)), key=lambda q: abs(res_fine[q]["v"] - vcm))
        triode = list(res_fine[k]["fails"])
        pt_info = res_fine[k]["info"]
        icmr = [round(lo, 2), round(hi, 2)]
        if not ic["ok"] and vcm_track is None and vcm_user is None:
            def _by(dv):   # v5.2: by how much (|Vds| - |Vdsat|, mV) each device misses saturation at this VCM; no parentheses (diagnose.py parses "(n: devices)")
                m_ = (pt_info.get(dv) or {}).get("margin")
                return dv if m_ is None or m_ != m_ else "%s at %.0f mV margin" % (dv, m_ * 1e3)
            open_q.append("no VCM saturates all signal-path MOSFETs (output held at %.2f V); VCM %.2f V has the fewest "
                          "non-saturated devices (%d: %s)" % (hold, vcm, ic["nfail"], ", ".join(_by(d_) for d_ in triode) or "-"))
        # which devices end the range at both edges
        i, j = ic["i"], ic["j"]
        below = res_fine[i - 1]["fails"] if i > 0 else []
        above = res_fine[j + 1]["fails"] if j + 1 < len(res_fine) else []
        result["fails_edges"] = dict(below=below, above=above)
        # devices that never saturate
        never = [d for d in devs if all(d in r["fails"] for r in res_fine)]
        result["never"] = never
        if ic["ok"]:
            if vcm_track is not None:
                notes.append("ICMR %.2f-%.2f V from a 10 mV VCM sweep with every MOSFET checked by |Vds| >= |Vdsat| "
                             "(output held at %.2f V)." % (icmr[0], icmr[1], hold))
            else:
                notes.append("ICMR %.2f-%.2f V from a 10 mV VCM sweep with every MOSFET checked by |Vds| >= |Vdsat| "
                             "(output held at %.2f V); VCM %.2f V is the midpoint." % (icmr[0], icmr[1],
                                                                                   hold, vcm_fixed))
        elif vcm_track is None:
            notes.append("No VCM puts all MOSFETs in saturation (10 mV sweep, |Vds| >= |Vdsat|, output held at "
                         "%.2f V): best case %d device(s) outside saturation%s; VCM %.2f V is the middle of that "
                         "range." % (hold, ic["nfail"],
                                     (" (" + ", ".join(triode) + ")") if triode else "", vcm))
        if vcm_track is not None:
            vcm = vcm_track["vcm"]
            vcm, mv_how, mv_best = margin_vcm(vcm_track_res, vcm)   # S3d-b: the same margin as the guards
            margin_vcm_rec = _mv_record(mv_how, mv_best, vcm, vcm_track_how)
            kt = min(range(len(vcm_track_res)), key=lambda q: abs(vcm_track_res[q]["v"] - vcm))
            triode = list(vcm_track_res[kt]["fails"])
            pt_info = vcm_track_res[kt]["info"]
            # slew step rule (E16): overdrive of the input pair at the card vcm, from the same tracking sweep point (tso/fco only)
            if A.pair:
                _inf = vcm_track_res[kt]["info"]
                _vd = {}
                for _m in A.pair:
                    _i = _inf.get(_m.name)
                    if _i:
                        _vd[_m.name] = dict(vgs=_i["vgs"], vth=_i["vth"], vov=abs(_i["vgs"]) - abs(_i["vth"]), vdsat=abs(_i["vdsat"]))
                if len(_vd) == 2:
                    vov_in = dict(vov_in=sum(d["vov"] for d in _vd.values()) / 2, vdsat_in=sum(d["vdsat"] for d in _vd.values()) / 2,
                                  vov_in_vcm=vcm_track_res[kt]["v"], vov_in_devices=_vd)
            notes.append("VCM %.2f V comes from the %s sweep (output at its own operating point, as in the open-loop tests): "
                         "all signal-path MOSFETs saturated for VCM %.2f-%.2f V, VCM is the middle of that range." % (
                             vcm, vcm_track_how, vcm_track["lo"], vcm_track["hi"]))
            vcm_src = vcm_track_how + " sweep"
            if not (icmr[0] - 1e-9 <= vcm <= icmr[1] + 1e-9):
                # the fixed-output range does not contain the servo VCM (systematic offset): the range of the servo sweep is the input range
                notes.append("ICMR %.2f-%.2f V of the fixed-output sweep does not contain VCM %.2f V; the %s range %.2f-%.2f V is used." % (
                    icmr[0], icmr[1], vcm, vcm_track_how, vcm_track["lo"], vcm_track["hi"]))
                icmr = [vcm_track["lo"], vcm_track["hi"]]
        if never and ic["ok"] is False:
            notes.append("Devices outside saturation at every VCM: %s (bias/sizing problem, not an input-range "
                         "effect)." % ", ".join(never))
        elif ic["ok"] and (below or above):
            parts = []
            if below and icmr[0] > vss + 0.015:
                parts.append("below %.2f V %s leave saturation" % (icmr[0], ", ".join(below)))
            if above and icmr[1] < vdd - 0.015:
                parts.append("above %.2f V %s leave saturation" % (icmr[1], ", ".join(above)))
            if parts:
                notes.append("; ".join(parts) + ".")
    elif can_sweep is False and simulate:
        open_q.append("HSPICE sweep could not be run: " + "; ".join(log[-2:]))
    # v5.7: script_icmr_mid = the unmoved ICMR midpoint only; script_icmr_adjusted = chosen from the tracking sweep or moved by the margin rule
    script_vcm_label = "script_icmr_adjusted" if vcm_track is not None or (margin_vcm_rec or {}).get("how") == "moved" else "script_icmr_mid"
    if VCM_ASKER is not None and ic is not None and vcm is not None and vcm_user is None and not str(card_id or "").startswith("N1V"):
        # v5.7: the script picked the VCM (vcm_source script_icmr_*); ask the designer once. An answer is handled exactly like a given VCM (R3, runs/v57/vcm_study)
        vcm_user = VCM_ASKER(vcm, icmr, script_vcm_label)
        if vcm_user is not None:
            open_q[:] = [q for q in open_q if "no VCM saturates" not in q]
    if margin_vcm_rec and margin_vcm_rec.get("question") and vcm_user is None:   # S3d-b: information, never refuses the card (reject_reasons matches other texts)
        open_q.append(margin_vcm_rec["question"])
        notes.append("Active signal-device margin: " + margin_vcm_rec["question"] + ".")
    elif margin_vcm_rec and margin_vcm_rec.get("how") == "moved":
        notes.append("VCM %.2f V moved to the middle of the range where every signal device has >= %d mV (the guard's margin; best worst-device margin %.0f mV)." % (
            vcm, margin_vcm_rec["active_margin_mV"], margin_vcm_rec["best_worst_margin_mV"]))
    # ---- S3d-a (B): a VCM given by the user is used as given (provenance "user") and still checked
    if ic is not None and vcm_user is not None:
        src_res = vcm_track_res if vcm_track_res is not None else res_fine
        kq = min(range(len(src_res)), key=lambda q: abs(src_res[q]["v"] - vcm_user))
        vcm_check = dict(vcm=vcm_user, nearest_sweep_point=src_res[kq]["v"], sweep=vcm_track_how or "fixed-output sweep",
                         signal_devices_not_saturated=list(src_res[kq]["fails"]), inside_icmr=bool(icmr[0] - 1e-9 <= vcm_user <= icmr[1] + 1e-9),
                         vcm_from_search=vcm)
        pt_info = src_res[kq]["info"]
        triode = list(src_res[kq]["fails"])
        vcm, vcm_src = vcm_user, "user"
        if vcm_check["signal_devices_not_saturated"]:
            warn.append("user VCM %.3f V: signal-path device(s) not saturated at the nearest sweep point (%s): %s" % (
                vcm_user, "%.2f V" % vcm_check["nearest_sweep_point"], ", ".join(vcm_check["signal_devices_not_saturated"])))
        if not vcm_check["inside_icmr"]:
            warn.append("user VCM %.3f V is outside the input range found by the sweep %s" % (vcm_user, icmr))
    # ---- M-141: the sweep that gives the range / VCM was cut and nothing complete replaced it: the range is only what was examined, and it is said so
    cut_rec = None
    if ic is not None:
        _res, _ic, _how = (vcm_track_res, servo_res[1], vcm_track_how + " sweep") if vcm_track_res is not None else (res_fine, ic, "fixed-output sweep")
        _cut = sweep_cut(_res, S.vdd)
        if _cut is not None:
            cut_rec = dict(sweep=_how, converged_to_V=round(_cut, 3), range_ends_at_cut=bool(_ic["j"] == len(_res) - 1))
            cut_note = ("VCM sweep incomplete (%s: no DC convergence above %.2f V): the input range above that is not examined%s." % (
                _how, _cut, "; the reported range ends at this point and may be larger" if cut_rec["range_ends_at_cut"] else ""))
            warn.append(cut_note)
    # ---- S3d-a: margins of every device at the card VCM, by class (signal devices decide, bias/dummy are information)
    dev_report, margin_counts = {}, {}
    if ic is not None:
        for n, c in classes.items():
            i_ = pt_info.get(n) or {}
            mg = i_.get("margin")
            dev_report[n] = dict(cls=c["class"], why=c["why"], margin_mV=None if mg is None or mg != mg else round(mg * 1e3, 1),
                                 off=bool(i_.get("off")))
        for cls in ("signal", "bias", "dummy") + (("rz_triode",) if warn_rz else ()):
            ms = [(n, v["margin_mV"]) for n, v in dev_report.items() if v["cls"] == cls and v["margin_mV"] is not None]
            margin_counts[cls] = dict(devices=sum(1 for v in dev_report.values() if v["cls"] == cls),
                                      below_0mV=sorted(n for n, m in ms if m < 0), below_50mV=sorted(n for n, m in ms if m < 50),
                                      below_100mV=sorted(n for n, m in ms if m < 100))
    # ---- complementary input pair only: record the range where EITHER pair is fully saturated; icmr / vcm above are not changed (information)
    comp_rec = None
    grp = complementary_groups(mos, A.pair, {A.vdd_pin, A.vss_pin, "0"}) if ic is not None else None
    if grp:
        comp_rec = dict(groups=[sorted(g) for g in grp], icmr_all_pairs=icmr,
                        icmr_either_pair=either_pair_range(vcm_track_res if vcm_track_res is not None else res_fine, grp),
                        label="deneysel; rail-to-rail input principle: Sansen, Analog Design Essentials, ch. 11 p.301-303")
    # ---- AC polarity check
    out_target, plain_rec = None, None
    if can_sweep and vcm is not None and S.neg_pin:
        try:
            S.out_pin = A.out_pin
            chk = ac_sign_check(S, vcm, "acsign")
            if chk["verdict"] == "inconclusive" and not S.out_neg:   # v5.8 WP3: only then is anything changed
                chk, out_target = sign_ladder(S, vcm, chk, mos_by_name, devs, log)
            result["polarity"] = chk
            if user_roles and chk["verdict"] == "flip":  # the user's mapping is never swapped silently
                open_q.append("AC sign check contradicts the pin mapping: the pin entered as non-inverting behaves as inverting "
                              "(A: %.1f dB/%.0f deg, B: %.1f dB/%.0f deg)" % (chk["A"][0], chk["A"][1], chk["B"][0], chk["B"][1]))
            elif chk["verdict"] == "flip":
                S.pos_pin, S.neg_pin = S.neg_pin, S.pos_pin
                A.roles[S.pos_pin] = "input_pos"
                A.roles[S.neg_pin] = "input_neg"
                A.conf[S.pos_pin] = A.conf[S.neg_pin] = 0.95
                A.evidence[S.pos_pin] = A.evidence[S.neg_pin] = "AC sign check (servo): " + "flipped from prior"
                log.append("AC sign check flipped the input polarity")
            elif chk["verdict"] == "confirmed":
                A.conf[S.pos_pin] = A.conf[S.neg_pin] = 0.97
                A.evidence[S.pos_pin] = A.evidence[S.neg_pin] = "AC sign check (servo) confirms: " + \
                    A.evidence.get(S.pos_pin, "")
            else:
                open_q.append("AC sign check %s (A: %.1f dB/%.0f deg, B: %.1f dB/%.0f deg): input polarity is "
                              "a name/structure guess" % (chk["verdict"], chk["A"][0], chk["A"][1],
                                                          chk["B"][0], chk["B"][1]))
                if chk.get("ladder"):   # v5.8 WP3
                    open_q[-1] += ("; DC output held at %s: no usable gain at any of these points. This does not show that the inputs are swapped: "
                                   "check the bias point and the output range" % ", ".join("%.3f V (%s)" % (r["target"], r["name"]) for r in chk["ladder"]))
        except SimError as e:
            open_q.append("AC polarity check failed: %s" % e)

    chk_ = result.get("polarity")
    if can_sweep and vcm is not None and S.neg_pin and not S.out_neg and out_target is None and isinstance(chk_, dict) and (chk_["verdict"] == "confirmed" or (chk_["verdict"] == "flip" and not user_roles)):
        plain_rec = plain_point(S, vcm, mos_by_name, devs, S.neg_pin, log)   # pins are already in the confirmed orientation
    fd_rec = None
    if can_sweep and vcm is not None and S.out_neg:   # v5.8 WP1: output common mode with the differential output held at 0
        fd_rec = dict(second_output=S.out_neg, sense=cm_sense(mos, pas, open(nlpath, errors="ignore").read(), S.out_pin, S.out_neg), vocm=None, cm_at_rail=False)
        try:
            body = sweep_body(S, None)
            an = [".dc vcg_sw %s %s 0.1" % (fmt(vcm), fmt(vcm)), ".print dc v(%s) v(%s)" % (S.out_pin, S.out_neg)]
            _, cols = parse_dc_prints(run_hspice(S.work, "fd_cm", build_deck(S, body, an, "cardgen FD output common mode")))
            v = [c[0] for k, c in cols.items() if k[0] == "voltage" and c]
            if len(v) == 2:
                fd_rec.update(vocm=round(0.5 * (v[0] + v[1]), 4), vod=round(v[0] - v[1], 4))
                f_ = (fd_rec["vocm"] - vss) / (vdd - vss)
                fd_rec["cm_at_rail"] = not 0.1 <= f_ <= 0.9   # same "at a rail" constant as methods.RAIL_LO/HI (empirical)
        except SimError as e:
            log.append("FD common-mode probe failed: %s" % e)
    # ---- card fields
    pins = S.pins
    roles = dict((p, A.roles.get(p, "unknown")) for p in pins)
    bias = dict(vdd=vdd, vss=vss, vcm=vcm, vbias=None, ibias=None, cl=cl, temp=temp)
    if out_target is not None:
        bias["out_target"] = out_target
    if len(S.vbias) == 1:
        bias["vbias"] = list(S.vbias.values())[0]
    elif S.vbias:
        bias["vbias"] = dict(S.vbias)
    if len(S.ibias) == 1:
        bias["ibias"] = list(S.ibias.values())[0][1]
    elif S.ibias:
        bias["ibias"] = dict((p, v[1]) for p, v in S.ibias.items())
    how = []
    sup = []
    if A.vdd_pin:
        sup.append("'vdd %s 0 %s'" % (A.vdd_pin, fmt(vdd)))
    if A.vss_pin:
        sup.append("'vss %s 0 %s'" % (A.vss_pin, fmt(vss)))
    if sup:
        how.append("Supplies: " + ", ".join(sup) + ".")
    for p, v in S.vbias.items():
        how.append("Ideal DC source on the bias pin: '%s %s 0 %s'." % (
            "vb" if len(S.vbias) == 1 else "vb_" + p, p, fmt(v)))
    for p, (d, v) in S.ibias.items():
        ibn = "ib" if len(S.ibias) == 1 else "ib_" + p
        if d == "sink":
            how.append("Ideal %s current source sinking from pin %s to %s: '%s %s %s %s' (one source per DUT "
                       "copy)." % (_eng(v), p, A.vss_pin or "0", ibn, p, A.vss_pin or "0", _eng(v)))
        else:
            how.append("Ideal %s current source feeding pin %s from %s: '%s %s %s %s' (one source per DUT "
                       "copy)." % (_eng(v), p, A.vdd_pin or "vdd", ibn, A.vdd_pin or "vdd", p, _eng(v)))
    if not S.vbias and not S.ibias:
        internal = [s["name"] for s in srcs]
        if internal:
            how.append("No external bias pin: bias comes from sources/resistors inside the subckt (%s)." %
                       ", ".join(internal))
        else:
            how.append("No external bias pin: the circuit is self-biased by its own devices/resistors.")
    if S.pos_pin and vcm is not None:
        how.append("Input common mode %s V: 'vin %s 0 dc %s'; for open-loop AC tests hold the inverting input "
                   "with a DC servo ('lfb %s %s 1g', 'cfb %s 0 1g') and drive %s only." % (
                       fmt(vcm), S.pos_pin, fmt(vcm), S.out_pin, S.neg_pin, S.neg_pin, S.pos_pin))
    if out_target is not None:
        how.append("The output cannot reach the input common mode: the servo holds the DC output at %s V through a series source "
                   "('vofs ofs %s dc %s')." % (fmt(out_target), S.out_pin, fmt(vcm - out_target)))
    if S.out_pin and cl:
        how.append("Load: 'cl %s 0 %s'." % (S.out_pin, _eng(cl)))
    how.append("Instance: 'xdut %s %s'." % (" ".join(pins), top))
    if not clean:
        how.append("Use the extracted DUT file (%s models, .param lines included)." % (rec["id"] if own else "SAED90"))

    # facts (max 4)
    facts = []
    if A.pair:
        a, b = A.pair
        pt = "NMOS" if a.typ == "n" else "PMOS"
        t = "%s-input source-coupled pair (%s, %s)" % (pt, a.name, b.name)
        if S.pos_pin:
            t += "; %s is non-inverting, %s inverting" % (S.pos_pin, S.neg_pin)
        facts.append(t + ". Topology guess: %s." % topology)
    facts += notes
    if ic is not None and not ic["ok"] and False:
        pass
    sources_int = [s for s in srcs]
    if sources_int:
        facts.append("On-chip sources inside the subckt: " +
                     ", ".join("%s (%s)" % (s["name"], s["value"]) for s in sources_int[:4]) + ".")
    if own:
        facts.append("Source netlist uses the models of technology %s (kept as they are, W/L unchanged)." % rec["id"])
    elif tech not in ("saed90",):
        facts.append("Source netlist is %s: models mapped to SAED90 n12/p12 and the original W/L kept, so the "
                     "sizing was designed for another technology." % tech)
    pin_order = "Pin order is %s." % " ".join(pins)
    if len(facts) < 4:
        facts.append(pin_order)
    facts = facts[:4] + warn_rz + ([cut_note] if cut_rec else [])   # v5.8 WP6 / M-141: always stated

    # confidence
    confs = [A.conf.get(p, 0.0) for p in pins]
    overall = round(min(confs) if confs else 0.0, 2)
    # S3d-a: the pin-role confidence is the pin roles only; saturation of the signal path is reported in auto.bias_saturation (and refuses the card through open_questions)
    card = dict(
        id=cid, topology="auto:" + topology, family=family, subckt=top,
        dut_file=rel(dut_file_rel), pins=pins, roles=roles, bias=bias, bias_source=bias_source,
        **(dict(bias_current_dirs=dict((p, d) for p, (d, v) in S.ibias.items())) if len(S.ibias) > 1 or any(not any(m.g == p and m.d == p for m in mos) for p in S.ibias) else {}),   # only when the single direct-diode rule is not enough (keeps the old cards identical)
        bias_how=" ".join(how), icmr=icmr, notes=facts, metrics={},
        **(dict(bias_moves=list(S.bias_moves)) if getattr(S, "bias_moves", None) else {}),   # M-26: only when a fine pass moved a bias (keeps the old cards identical)
        **(dict(mos_paths=dict((d, p) for d, p in S.mos_paths.items() if p != d)) if S.mos_paths else {}),
        auto=dict(
            confidence=dict(overall=overall, pins=dict((p, round(A.conf.get(p, 0.0), 2)) for p in pins)),
            evidence=dict((p, A.evidence.get(p, "")) for p in pins),
            open_questions=open_q,
            triode_devices_at_vcm=triode,
            source_netlist=nlpath,
            **(dict(n1=n1_rec) if n1_rec else {}),
            technology=tech,
            adaptation=adapt,
            mos_count=len(mos),
            **(dict(shorted_devices=[m.name for m in shorted]) if shorted else {}),
            **(dict(wrapper_devices=sum(1 for m in mos if getattr(m, "wrapper", False))) if S.mos_paths else {}),
            devices=[dict(name=m.name, type=m.typ, model=m.model, w=m.w, l=m.l, nf=m.nf, m=m.m,
                          d=m.d, g=m.g, s=m.s, b=m.b) for m in mos],
            passives=[dict(name=p["name"], nodes=p["nodes"], value=p["value"], kind=p["kind"],
                           **(dict(num=p["num"]) if p.get("num") is not None and parse_number(str(p["value"])) is None else {}),   # M-140: value written as a parameter
                           **(dict(pdk_model=p["pdk_model"], measured_by="HSPICE", text=passprobe.describe(p, p["num"])) if p.get("pdk_model") else {})) for p in pas],
            internal_sources=[dict(name=s["name"], nodes=s["nodes"], value=s["value"]) for s in srcs],
            ac_sign_check=(None if isinstance(result["polarity"], str) else
                           dict(verdict=result["polarity"]["verdict"],
                                a_db_deg=list(result["polarity"]["A"]), b_db_deg=list(result["polarity"]["B"]),
                                **dict((k, result["polarity"][k]) for k in ("target", "ladder") if k in result["polarity"]))),
            **(dict(plain_point=plain_rec) if plain_rec else {}),
            devices_never_saturated=result.get("never", []),
            devices_swapped_drain_source=list(getattr(S, "swapped", []) or []),
            vcm_source=vcm_src, **(dict(fd=fd_rec) if fd_rec else {}), **(dict(vcm_check=vcm_check) if vcm_check else {}), **(dict(margin_vcm=margin_vcm_rec) if margin_vcm_rec else {}),
            **(dict(complementary_input=comp_rec) if comp_rec else {}),
            **(dict(sweep_incomplete=cut_rec) if cut_rec else {}),   # M-141
            **(dict(servo=_servo_record(servo_res, S.vdd)) if topology.startswith("OTA_") and servo_res else {}),   # v5.9 general path
            device_classes=dict((n, c["class"]) for n, c in classes.items()),
            icmr_not_examined_below=getattr(S, "sweep_start_v", None),   # v5.6: sweep restarted at this VCM; nothing below it was examined
            stacks=getattr(S, "stacks", None) or [],   # v5.5: series stacks, judged as one device (devclass.find_stacks)
            device_class_reasons=dict((n, c["why"]) for n, c in classes.items() if c["class"] != "signal"),
            bias_saturation=dict(signal_ok=(ic is not None and ic["ok"]), margin_counts=margin_counts, devices=dev_report,
                                 rule="saturation margin applies to signal-path devices only; bias-chain and dummy devices are information"),
            **(dict(vcm_track_range=[vcm_track["lo"], vcm_track["hi"]]) if vcm_track is not None else {}),
            **(vov_in or {}),
            sweep=dict(output_held_at=(getattr(S, "vref", None) or 0.5 * (vdd + vss)), step_v=0.01,
                       criterion="all MOSFETs: sign(Vds)*Vds >= |Vdsat| and Vgs above Vth - 0.1 V"),
            warnings=warn, log=log),
    )
    if vcm is not None:   # v5.7: who chose the VCM: user_given | testbench (set by autocard) | script_icmr_mid | script_icmr_adjusted (R0, deneysel); auto.vcm_source keeps the detail
        card["vcm_source"] = "user_given" if vcm_user is not None else script_vcm_label
    if temp_source == "user":   # M-12: only a user temperature is recorded (shown in report.md); absent = the record's temp_nom, the card stays as before
        card["temp_source"] = "user"
    return card


def _eng(v):
    if v is None:
        return "?"
    for suf, sc in (("", 1.0), ("m", 1e-3), ("u", 1e-6), ("n", 1e-9), ("p", 1e-12), ("f", 1e-15)):
        if abs(v) >= sc * 0.999 or suf == "f":
            x = v / sc
            s = ("%.4g" % x)
            return s + suf
    return str(v)


def write_card(card, path):
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w") as f:
        json.dump(card, f, indent=1)
        f.write("\n")
    return path
