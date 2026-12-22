"""Laneb: input checks and the wrapper for a flat (no .subckt) netlist. No guessing: the user gives the port nets.

check_spice(text, name)  -> Turkish error text when the upload is not a SPICE netlist (xschem .sch / .sym ...), else None
is_flat(text)            -> True when the text has elements but no .subckt
top_nets(text)           -> sorted net names of the top level (ground '0' excluded: it is global in SPICE)
wrap_flat(text, name, ports) -> {"ok", "text", "subckt", "ports", "dropped", "kept_sources", "error"}; the original text is never changed
"""
import re

SCHEM_MSG = "a netlist is required; export a SPICE netlist from the schematic (xschem: Netlist)"
_ELEM = re.compile(r"^[A-Za-z][\w$.#:\[\]<>/\-]*\s+\S+")
_NAME = re.compile(r"^[A-Za-z_][\w$]*$")
_DROP_DOT = {".ac", ".dc", ".tran", ".noise", ".op", ".tf", ".pz", ".print", ".plot", ".probe", ".meas", ".measure", ".save", ".alter",
             ".ic", ".nodeset", ".end", ".sens", ".four", ".disto", ".graph", ".data", ".enddata", ".lprint", ".pp"}
_GROUND = {"0", "gnd", "gnd!", "vss!"}


def _join(text):
    lines = []
    for raw in (text or "").splitlines():
        if raw.startswith("+") and lines:
            lines[-1] += " " + raw[1:].strip()
        else:
            lines.append(raw.rstrip())
    return lines


_MINTOK = {"m": 6, "r": 4, "c": 4, "l": 4, "v": 4, "i": 4, "d": 4, "x": 3, "q": 5, "j": 5, "e": 6, "g": 6, "f": 5, "h": 5, "b": 3, "k": 4}


def _elem_ok(s):
    t = s.split()
    return bool(t) and bool(_ELEM.match(s)) and t[0][0].lower() in _MINTOK and len(t) >= _MINTOK[t[0][0].lower()]


def check_spice(text, name=""):
    """None when it looks like a SPICE netlist; else the Turkish message (schematic-only input)."""
    n = (name or "").lower()
    head = (text or "").lstrip()[:400]
    if n.endswith((".sch", ".sym", ".asc", ".kicad_sch")) or re.match(r"^v\s*\{\s*xschem", head):
        return SCHEM_MSG
    ok = False
    for ln in _join(text):
        s = ln.strip()
        if not s or s.startswith(("*", ";", "$")):
            continue
        if s.startswith(".") or _elem_ok(s):
            ok = True
            break
    if not ok:
        return SCHEM_MSG
    return None


def _toplevel(text):
    """Lines outside any .subckt ... .ends (continuations joined), comments and blanks dropped."""
    out, depth = [], 0
    for ln in _join(text):
        s = ln.strip()
        low = s.lower()
        if not s or s[0] in "*;":
            continue
        if low.startswith(".subckt"):
            depth += 1
            continue
        if low.startswith(".ends"):
            depth = max(0, depth - 1)
            continue
        if depth == 0:
            out.append(s)
    return out


def _nodes(s):
    """Node tokens of one element line (by the first letter)."""
    t = [x for x in s.split()]
    c = t[0][0].lower()
    body = t[1:]
    if c == "x":
        body = [x for x in body if "=" not in x]
        return body[:-1]
    if c in "meg":
        return body[:4]
    if c in "qj":
        return body[:3]
    if c in "rclvidfhbk":
        return body[:2]
    return []


def has_subckt(text):
    return any(l.strip().lower().startswith(".subckt") for l in _join(text))


def is_flat(text):
    if has_subckt(text):
        return False
    return any(not l.startswith(".") and _elem_ok(l) for l in _toplevel(text))


def top_nets(text):
    nets = set()
    for s in _toplevel(text):
        if s.startswith(".") or not _elem_ok(s):
            continue
        for n in _nodes(s):
            if n.lower() not in _GROUND:
                nets.add(n)
    return sorted(nets, key=str.lower)


def wrap_flat(text, name, ports):
    err = lambda m: {"ok": False, "error": m}
    if has_subckt(text):
        return err("Problem: the netlist already contains a .subckt. Cause: wrapping is only for flat netlists. What to do: choose the DUT from the list.")
    name = (name or "").strip()
    if not _NAME.match(name):
        return err("Problem: the wrapper subckt name is missing or invalid. Cause: the name comes from the user, the tool does not invent it. What to do: type a name that starts with a letter (e.g. dut).")
    ports = [str(p).strip() for p in (ports or []) if str(p).strip()]
    if not ports:
        return err("Problem: no port nets were selected. Cause: in a flat netlist only the user knows which nets are circuit ports. "
                   "What to do: select the ports from the top-level nets or fill in the pin mapping.")
    nets = top_nets(text)
    low = {n.lower(): n for n in nets}
    bad = [p for p in ports if p.lower() not in low]
    if bad:
        return err("Problem: the net(s) given as ports are not in the netlist: " + ", ".join(bad[:5]) + ". Cause: a typo, or ground ('0') may have been selected. What to do: choose from the list.")
    if len({p.lower() for p in ports}) != len(ports):
        return err("Problem: the same net was selected as a port twice. What to do: select each net once.")
    pset = {p.lower() for p in ports}
    head, body, dropped, kept_src = [], [], [], []
    for s in _toplevel(text):
        low_s = s.lower()
        if s.startswith("."):
            if low_s.split()[0] in _DROP_DOT:
                dropped.append(s[:80])
            else:
                head.append(s)       # .lib .inc .param .model .option .global .temp stay at the top level
            continue
        if not _elem_ok(s):
            continue
        if s[0].lower() in "vi":
            if any(n.lower() in pset for n in _nodes(s)):
                dropped.append(s[:80])    # a source on a port net would fight the testbench that drives the port
                continue
            kept_src.append(s[:80])
        body.append(s)
    pad = ["* tMAGE: the flat netlist was wrapped (the original file was not changed); ports chosen by the user: " + " ".join(ports)]
    out = pad + head + [".subckt %s %s" % (name, " ".join(ports))] + body + [".ends %s" % name, ""]
    return {"ok": True, "text": "\n".join(out), "subckt": name, "ports": ports, "dropped": dropped, "kept_sources": kept_src, "error": None}
