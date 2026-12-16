"""Comment-only SPICE layout and conservative, line-linked diagnostics.

Input fragments are emitted in library, DUT, stimulus and measurement order.
Within the stimulus, section headings follow the original order of statements,
so a section can recur. Each source-map entry identifies a physical input line.
"""
import re
from dataclasses import dataclass


ANALYSES = {".ac", ".dc", ".op", ".tran", ".noise", ".tf", ".pz", ".fft", ".hb", ".hbac", ".hbnoise", ".phasenoise"}
MEASURES = {".meas", ".measure"}
MODELS = {".lib", ".inc", ".include", ".model", ".hdl"}
OUTPUT = {".print", ".probe", ".save", ".plot"}
BIAS_ROLE = {"reference", "supply_pos", "supply_neg", "bias_voltage", "bias_current"}
SUPPLY = re.compile(r"(?:vdd|vss|vcc|vee|vpos|vneg|vcm|vbias|ibias)(?:[a-z0-9_]*|$)|(?:vb|ib)_[\w.]+", re.I)
PARAM_START = re.compile(r"(?i)\s+(?:params\s*:|[^\s=]+\s*=)")
ASSIGNED = re.compile(r"(?i)(?<![\w.])([a-z_][\w.]*)\s*(?:\([^)]*\))?\s*=")
INLINE_COMMENT = re.compile(r"'[^']*'|\"[^\"]*\"|(?P<comment>(?<!\S)\$.*)")


@dataclass(frozen=True)
class RenderedDeck:
    text: str
    source_map: dict


@dataclass(frozen=True)
class _Statement:
    parts: tuple
    orphan: bool = False

    @property
    def line(self):
        return self.parts[0][0]

    @property
    def text(self):
        return " ".join(part for _, part in self.parts)

    def line_at(self, offset):
        for line, part in self.parts:
            if offset < len(part) + 1:
                return line
            offset -= len(part) + 1
        return self.parts[-1][0]


def _statements(lines, first_line=1):
    """Read logical statements while keeping the location of each continuation."""
    parts, orphan = [], False
    for line, raw in enumerate(lines, first_line):
        raw = raw.strip()
        if not raw or raw.startswith(("*", "$")):
            continue
        for item in INLINE_COMMENT.finditer(raw):
            if item.group("comment"):
                raw = raw[:item.start()].rstrip()
                break
        if raw.startswith("+") and parts:
            parts.append((line, raw[1:].strip()))
            continue
        if parts:
            yield _Statement(tuple(parts), orphan)
        orphan = raw.startswith("+")
        parts = [(line, raw)]
    if parts:
        yield _Statement(tuple(parts), orphan)


def _positionals(text):
    return PARAM_START.split(text, maxsplit=1)[0].split()


def _subcircuits(dut):
    for statement in _statements(dut.splitlines()):
        words = _positionals(statement.text)
        if len(words) >= 2 and words[0].lower() == ".subckt":
            yield words[1], words[2:]


def subcircuit_pin_order(dut, name=None):
    """Return the declared pins for the named or first visible subcircuit."""
    return next((pins for subckt, pins in _subcircuits(dut) if name is None or subckt.lower() == name.lower()), None)


def _bias_nodes(dut, tb, pin_roles):
    subcircuits = {name.lower(): pins for name, pins in _subcircuits(dut)}
    nodes = set()
    for statement in _statements(tb.splitlines()):
        words = _positionals(statement.text.lower())
        if not words or not words[0].startswith("x") or words[-1] not in subcircuits:
            continue
        for pin, node in zip(subcircuits[words[-1]], words[1:-1]):
            if node != "0" and (pin_roles.get(pin.lower()) in BIAS_ROLE or SUPPLY.fullmatch(pin)):
                nodes.add(node)
    return nodes


def _tb_section(statement, bias_nodes):
    name, *words = statement.text.lower().split()
    if name in ANALYSES or name in OUTPUT:
        return "Analyses"
    if name in MEASURES:
        return "Measurements"
    if name in MODELS:
        return "Models and libraries"
    if name.startswith((".", "+")):
        return "Testbench settings"
    if name.startswith(("v", "i")):
        if SUPPLY.fullmatch(name) or bias_nodes.intersection(words[:2]):
            return "Supplies and bias"
        return "Stimulus"
    return "DUT instances and loads"


def _one_line(value):
    return " ".join(str(value).split())


def render_deck(test_id, corner, lib, dut, tb, meas, *, provenance=None, pin_order=None, pin_roles=None, title=None):
    """Add headings without moving cards or splitting continuation lines."""
    lines, source_map = [], {}
    roles = {str(pin).lower(): role for pin, role in (pin_roles or {}).items()}
    title = f"test={test_id} corner={corner}" if title is None else title
    lines.extend([f"* tMAGE {_one_line(title)}", "", "** Provenance"])
    for label, value in (provenance or {}).items():
        if value is not None:
            lines.append(f"* {_one_line(label)}: {_one_line(value)}")
    if pin_order is None:
        pin_order = subcircuit_pin_order(dut)
    if pin_order:
        pins = (f"{p} ({roles[p.lower()]})" if roles.get(p.lower()) else p for p in pin_order)
        lines.append("* DUT pin order: " + _one_line(", ".join(pins)))
    lines.append("* Units: V, A, ohm, F, H, s, Hz, W; AC magnitude in dB where specified.")

    def header(section):
        if lines[-1]:
            lines.append("")
        lines.append(f"** {section}")

    def emit(raw, fragment, number, section):
        lines.append(raw)
        source_map[len(lines)] = {"fragment": fragment, "line": number, "section": section}

    for fragment, section, body in (("library", "Models and libraries", lib), ("dut", "DUT subcircuit", dut)):
        header(section)
        for number, raw in enumerate(body.splitlines(), 1):
            emit(raw, fragment, number, section)

    tb_lines = tb.splitlines()
    bias_nodes = _bias_nodes(dut, tb, roles)
    sections = {s.line: _tb_section(s, bias_nodes) for s in _statements(tb_lines)}
    section = None
    if sections:
        sections[1] = next(iter(sections.values()))
    for number, raw in enumerate(tb_lines, 1):
        upcoming = sections.get(number, section or "Stimulus")
        if upcoming != section:
            header(upcoming)
            section = upcoming
        emit(raw, "stimulus", number, section)

    header("Measurements")
    for number, raw in enumerate(meas.splitlines(), 1):
        emit(raw, "measurements", number, "Measurements")
    lines.extend(["", ".end", ""])
    return RenderedDeck("\n".join(lines), source_map)


MEASURE_MODES = {"ac", "dc", "tran", "noise", "fft", "lstb", "hb", "hbac", "hbnoise", "phasenoise", "op"}
ATTRIBUTE = re.compile(r"(?ix)(?:\b(?:param|from|to|at|td|val)\s*|\)\s*)=\s*('([^']+)'|\"([^\"]+)\"|\{([^}]+)\}|(?![\s'\"{])[^\s]+)")
EXPR_TOKEN = re.compile(r"(?i)(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?[a-z]*|[a-z_][\w.]*|[()]|\S")
SIGNALS = {"v", "vr", "vi", "vm", "vp", "vdb", "i", "ir", "ii", "im", "ip", "idb", "p", "lx", "lstb", "onoise", "inoise"}
CONSTANTS = {"pi", "e", "echarge", "boltz", "kelvin", "temper", "temperature", "time", "freq", "frequency", "hertz", "last"}


def _measure(statement):
    words = statement.text.split(maxsplit=3)
    if len(words) >= 4 and words[1].lower() in MEASURE_MODES:
        return words[1].lower(), words[2].lower(), words[3]
    if len(words) >= 3 and words[1].lower() not in MEASURE_MODES:
        return "tran", words[1].lower(), statement.text.split(maxsplit=2)[2]
    return None


def _symbols(expression):
    """Yield bare identifiers and offsets, excluding function names and signal operands."""
    tokens = list(EXPR_TOKEN.finditer(expression))
    signals = []
    for i, match in enumerate(tokens):
        token = match[0].lower()
        following = tokens[i + 1][0] if i + 1 < len(tokens) else None
        if token == "(":
            signals.append((signals and signals[-1]) or (i > 0 and tokens[i - 1][0].lower() in SIGNALS))
        elif token == ")":
            if signals:
                signals.pop()
        elif token[0].isalpha() or token[0] == "_":
            if following != "(" and token not in CONSTANTS and not (signals and signals[-1]):
                yield token, match.start()


def _dependencies(statement, command):
    offset = len(statement.text) - len(command)
    found = set()
    for match in ATTRIBUTE.finditer(command):
        group = next((i for i in (2, 3, 4) if match.group(i) is not None), 1)
        for symbol, start in _symbols(match[group]):
            if symbol not in found:
                found.add(symbol)
                yield symbol, statement.line_at(offset + match.start(group) + start)


def diagnose_deck(deck, *, deck_path=None):
    """Check a complete deck and return diagnostics with 1-based rendered lines.

    Library contents are outside this check. In opaque include/library scopes,
    an unresolved non-rejection symbol can be an externally defined parameter.
    """
    source_map = deck.source_map if isinstance(deck, RenderedDeck) else {}
    lines = (deck.text if isinstance(deck, RenderedDeck) else deck).splitlines()
    statements = list(_statements(lines[1:], first_line=2))  # first physical line is the SPICE title
    diagnostics = []

    def report(code, line, message, severity="error"):
        diagnostics.append({"code": code, "severity": severity, "message": message,
                            "deck": str(deck_path) if deck_path is not None else None,
                            "line": line, "source": source_map.get(line)})

    parameters, definitions, instances = set(), {}, []
    elements, measures, analyses = {}, {}, set()
    measure_entries = []
    subcircuits, ended, data = [], False, False
    external, conditional, alter = False, 0, 0
    for statement in statements:
        name, *words = statement.text.lower().split()
        line = statement.line
        if ended:
            report("SPICE_AFTER_END", line, "SPICE statement appears after .end.")
            continue
        if statement.orphan:
            report("SPICE_ORPHAN_CONTINUATION", line, "Continuation has no preceding SPICE statement.")
            continue
        if name == ".end":
            ended = True
            for extra, _ in statement.parts[1:]:
                report("SPICE_AFTER_END", extra, "Continuation appears after .end.")
        elif name == ".data":
            data = True
            parameters.update(words[1:])
        elif name == ".enddata":
            data = False
        elif data:
            continue
        elif name == ".subckt":
            _, *fields = _positionals(statement.text.lower())
            if not fields:
                report("SPICE_SUBCKT_NAME", line, ".subckt requires a name.")
                continue
            subcircuits.append((fields[0], line))
            definitions[fields[0]] = len(fields) - 1
        elif name == ".ends":
            if not subcircuits:
                report("SPICE_UNMATCHED_ENDS", line, ".ends has no preceding .subckt.")
            else:
                subckt, _ = subcircuits.pop()
                if words and words[0] != subckt:
                    report("SPICE_ENDS_NAME", line, f".ends names '{words[0]}', but the open subcircuit is '{subckt}'.")
        elif name in {".if", ".endif"}:
            conditional = max(0, conditional + (1 if name == ".if" else -1))
        elif name == ".alter":
            alter += 1
        elif name in {".inc", ".include", ".lib"}:
            external = True
        elif name == ".param" and not subcircuits:
            parameters.update(ASSIGNED.findall(statement.text.lower()))
        elif name in ANALYSES and not subcircuits:
            analyses.add((alter, name[1:]))
        elif name in MEASURES and not subcircuits:
            parsed = _measure(statement)
            if parsed is None:
                report("SPICE_MEASURE_SYNTAX", line, ".measure requires a result name and a measurement expression.")
                continue
            mode, result, command = parsed
            key = (alter, mode, result)
            if key in measures and not conditional:
                report("SPICE_DUPLICATE_MEASURE", line, f"Measurement '{result}' for {mode.upper()} was already defined at line {measures[key]}.")
            measures.setdefault(key, line)
            measure_entries.append((alter, mode, result, command, statement, conditional))
        elif not name.startswith(".") and not conditional and words and name[0].isalpha():
            key = (alter, tuple(subcircuits), name)
            if key in elements:
                report("SPICE_DUPLICATE_ELEMENT", line, f"Element '{name}' was already defined in this scope at line {elements[key]}.")
            elements.setdefault(key, line)
            if name.startswith("x") and not subcircuits:
                instances.append(statement)

    for subckt, line in subcircuits:
        report("SPICE_UNCLOSED_SUBCKT", line, f"Subcircuit '{subckt}' has no matching .ends.")
    if not ended:
        report("SPICE_MISSING_END", len(lines) or 1, "Deck is missing the final .end.")

    for statement in instances:
        instance, *fields = _positionals(statement.text.lower())
        if fields and fields[-1] in definitions:
            expected, actual = definitions[fields[-1]], len(fields) - 1
            if expected != actual:
                report("SPICE_INSTANCE_PIN_COUNT", statement.line,
                       f"Instance '{instance}' connects {actual} pins to '{fields[-1]}', which declares {expected}.")

    for block, mode, result, command, statement, in_conditional in measure_entries:
        if in_conditional:
            continue
        if mode in {"ac", "dc", "tran"} and (block, mode) not in analyses and (0, mode) not in analyses:
            report("SPICE_MISSING_ANALYSIS", statement.line, f"Measurement '{result}' requires a .{mode} analysis.", "warning")
        for symbol, line in _dependencies(statement, command):
            if symbol in parameters:
                continue
            earlier = measures.get((block, mode, symbol), measures.get((0, mode, symbol)))
            if earlier is None:
                severity = "warning" if external and not result.startswith(("cmrr", "psrr")) else "error"
                report("SPICE_UNDEFINED_MEASURE_DEPENDENCY", line,
                       f"Measurement '{result}' uses '{symbol}' without a prior {mode.upper()} measurement or a visible .param definition.", severity)
            elif earlier >= statement.line:
                report("SPICE_MEASURE_ORDER", line, f"Measurement '{result}' uses '{symbol}' before its definition at line {earlier}.")
    return sorted(diagnostics, key=lambda d: (d["line"], d["code"]))
