"""Deterministic repairs for recurring model mistakes in DA-lab stimulus/measure replies.

Rationale (docs/38 section 4): the validator already detects these, but retries do not fix them, so runs end
with no answer or a script draft. Each repair is small, conservative and only touches what the validator
would reject anyway. Standard library only. Entry points: fix_stimulus(), fix_measure().
Returns (new_text, [notes]); notes are logged so a repaired reply is never mistaken for a clean one.
"""
import re

_NUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?[a-z]*"


def _lines(text):
    return str(text).replace("\r\n", "\n").split("\n")


def _is_element(line):
    s = line.strip()
    return bool(s) and s[0].isalpha()


def drop_print_directives(lines, notes):
    out = [x for x in lines if not re.match(r"\s*\.(print|plot|probe)\b", x, re.I)]
    if len(out) != len(lines):
        notes.append("removed .print/.plot/.probe lines")
    return out


def dedupe_cards_and_elements(lines, notes):
    """Repeated analysis cards are dropped; repeated element names get a numeric suffix."""
    out, seen_el, seen_card = [], set(), set()
    for x in lines:
        s = x.strip()
        if re.match(r"\.(op|ac|tran|dc|noise)\b", s, re.I):
            key = re.sub(r"\s+", " ", s.lower())
            if key in seen_card:
                notes.append(f"dropped repeated card '{s[:20]}'")
                continue
            seen_card.add(key)
        elif _is_element(x) and not s.startswith("."):
            name = s.split()[0].lower()
            if name in seen_el:
                k = 2
                while f"{name}_{k}" in seen_el:
                    k += 1
                x = re.sub(r"^(\s*)\S+", lambda m: f"{m.group(1)}{name}_{k}", x, count=1)
                notes.append(f"renamed duplicate element {name} -> {name}_{k}")
                name = f"{name}_{k}"
            seen_el.add(name)
        out.append(x)
    return out


def drop_parallel_dc_sources(lines, notes):
    """Two DC sources across the same node pair make a voltage-source loop: keep the first."""
    out, seen = [], set()
    for x in lines:
        m = re.match(r"\s*v\S*\s+(\S+)\s+(\S+)\s+(?:dc\s+)?" + _NUM + r"\s*$", x, re.I)
        if m:
            pair = frozenset((m.group(1).lower(), m.group(2).lower()))
            if pair in seen:
                notes.append(f"dropped parallel DC source: {x.strip()[:40]}")
                continue
            seen.add(pair)
        out.append(x)
    return out


def _instances(lines, subckt):
    rx = re.compile(r"^(\s*x\w*)\s+(.*?)\s+" + re.escape(subckt) + r"\s*$", re.I)
    return [(i, rx.match(x)) for i, x in enumerate(lines) if rx.match(x)]


def fix_vbias(lines, card, subckt, notes):
    """Give every DUT copy a dedicated DC source on its vbias pin (rewire when the node is shared or undriven)."""
    pins = [p.lower() for p in card["pins"]]
    value = (card.get("bias") or {}).get("vbias")
    if "vbias" not in pins or not isinstance(value, (int, float)):
        return lines
    bi = pins.index("vbias")
    extra, used = [], set()
    for i, m in _instances(lines, subckt):
        nodes = m.group(2).split()
        if len(nodes) != len(pins):
            continue
        node = nodes[bi]
        dedicated = any(re.match(r"\s*v\S*\s+(?:%s\s+0|0\s+%s)\s+(?:dc\s+)?(%s)\s*$" % (re.escape(node), re.escape(node), _NUM),
                                 x, re.I) for x in lines) and node.lower() not in ("0", "vcm", "cm") and node not in used
        if dedicated:
            used.add(node)
            continue
        new = f"nvb{len(extra) + 1}"
        nodes[bi] = new
        lines[i] = f"{m.group(1)} {' '.join(nodes)} {subckt}"
        extra.append(f"vbias_fix{len(extra) + 1} {new} 0 DC {value:g}")
        notes.append(f"vbias: instance {m.group(1).strip()} rewired to {new} with DC {value:g}")
    if extra:
        k = next((i for i, x in enumerate(lines) if _instances([x], subckt)), 0)
        lines[k:k] = extra
    return lines


def fix_psrr_ac(lines, notes, supply_node="vdd"):
    """PSRR copy 2: the positive supply source of the second DUT needs 'AC 1'. Patch any V source on a vdd-like
    node that has no AC at all when no source on a supply node has it."""
    sup = [i for i, x in enumerate(lines) if re.match(r"\s*v\S*\s+vdd\w*\s+(?:0|vss\w*)\s", x, re.I)]
    if not sup or any(re.search(r"\bac\b", lines[i], re.I) for i in sup):
        return lines
    i = sup[-1]  # last copy = the PSRR copy in twin decks
    lines[i] = lines[i].rstrip() + " AC 1"
    notes.append(f"PSRR: added AC 1 to '{lines[i].split()[0]}'")
    return lines


def fix_follower(lines, card, subckt, notes):
    """tran_slew: negative input to the output, positive input to the PULSE node, exact card pulse."""
    pins = [p.lower() for p in card["pins"]]
    need = ("vinn", "vinp", "vout")
    if not all(p in pins for p in need):
        return lines
    pulse = next(((i, re.match(r"(\s*v\S*\s+)(\S+)(\s+\S+\s+.*?pulse\s*\()([^)]*)(\).*)$", x, re.I))
                  for i, x in enumerate(lines) if re.search(r"\bpulse\s*\(", x, re.I)), (None, None))
    pi, pm = pulse
    # output clamps (0 V source from the output to ground) pin the follower: drop them
    outs = set()
    for _, m in _instances(lines, subckt):
        nd = m.group(2).split()
        if len(nd) == len(pins):
            outs.add(nd[pins.index("vout")].lower())
    keep = [x for x in lines if not any(re.match(r"\s*v(?!der)\S*\s+(?:%s\s+0|0\s+%s)\s+(?:dc\s+)?0(?:\.0*)?\s*$" % (o, o), x, re.I) for o in outs)]
    if len(keep) != len(lines):
        notes.append("tran_slew: removed 0 V clamp on the output")
        lines = keep
    if pm is None and card.get("slew_pulse"):
        k = next((i for i, x in enumerate(lines) if _instances([x], subckt)), 0)
        lines.insert(k, f"vin vin 0 PULSE({card['slew_pulse']})")
        notes.append("tran_slew: added missing PULSE source")
        pm = re.match(r"(\s*v\S*\s+)(\S+)(\s+\S+\s+.*?pulse\s*\()([^)]*)(\).*)$", lines[k], re.I)
    if pm and card.get("slew_pulse") and pm.group(4).split() != card["slew_pulse"].split():
        lines[pi] = f"{pm.group(1)}{pm.group(2)}{pm.group(3)}{card['slew_pulse']}{pm.group(5)}"
        notes.append("tran_slew: PULSE replaced by card.slew_pulse")
    for i, m in _instances(lines, subckt):
        nodes = m.group(2).split()
        if len(nodes) != len(pins):
            continue
        d = dict(zip(pins, range(len(pins))))
        old = list(nodes)
        nodes[d["vinn"]] = nodes[d["vout"]]
        if pm:
            nodes[d["vinp"]] = pm.group(2)
        if nodes != old:
            lines[i] = f"{m.group(1)} {' '.join(nodes)} {subckt}"
            notes.append("tran_slew: follower wiring repaired")
    return lines


def fix_stimulus(text, test_id, card, subckt):
    notes = []
    lines = _lines(text)
    lines = drop_print_directives(lines, notes)
    lines = dedupe_cards_and_elements(lines, notes)
    lines = drop_parallel_dc_sources(lines, notes)
    if card and str(card.get("id", "")).upper() == "DA90":
        lines = fix_vbias(lines, card, subckt, notes)
        if test_id == "tran_slew":
            lines = fix_follower(lines, card, subckt, notes)
            lines = _lines(fix_slew_sensor("\n".join(lines), card, subckt, notes))
    if "psrr" in str(test_id).lower():
        lines = fix_psrr_ac(lines, notes)
    return "\n".join(lines), notes


_DERIV = re.compile(r"\.meas(?:ure)?\s+tran\s+(\w+)\s+max\s+deriv(?:ative)?\s*\(\s*v\(\s*(\w+)\s*\)\s*\)", re.I)


def fix_measure(statement, test_id):
    """Rewrite 'max deriv(v(out))' to the sensor form. The stimulus must carry cder/vder; see fix_slew_sensor."""
    notes = []
    if test_id == "tran_slew" and _DERIV.search(statement):
        statement = _DERIV.sub(lambda m: f".meas tran {m.group(1)} max par('i(vder)/1e-15') from=20n to=100n", statement)
        notes.append("tran_slew: deriv() replaced by the cder/vder sensor measurement (V/s)")
    return statement, notes


def fix_slew_sensor(text, card, subckt, notes):
    """Add 'cder <vout> dsn 1e-15' / 'vder dsn 0 0' to a tran_slew deck when absent."""
    if re.search(r"(?im)^\s*vder\s", text):
        return text
    pins = [p.lower() for p in card["pins"]]
    for _, m in _instances(_lines(text), subckt):
        nodes = m.group(2).split()
        if len(nodes) == len(pins) and "vout" in pins:
            out = nodes[pins.index("vout")]
            lines = _lines(text)
            k = next((i for i, x in enumerate(lines) if re.match(r"\s*\.tran\b", x, re.I)), len(lines))
            lines[k:k] = [f"cder {out} dsn 1e-15", "vder dsn 0 0"]
            notes.append("tran_slew: added cder/vder sensor")
            return "\n".join(lines)
    return text
