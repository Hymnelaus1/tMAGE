"""Technology records: one JSON file per technology in config/tech/<id>.json (S1 of docs/59).

Fields: id, label, simulator, vdd, vss, temp_nom, pdk, lib_lines {corner: [HSPICE line with {pdk}]}, extra_libs {corner: [line]}
(+ extra_libs_if: regex on the DUT text that switches them on), devices {role: model-name regex}, device_style (m|x), inner_element
(regex, used by S2), scale_note, mismatch (optional, used by S4).
Loading prefers config/tech/<id>.json; a technology that only exists in config/catalog.json is converted (SAED90-style lib_file/lib_section
or a ready `inc` line), so the old catalog entries keep working."""
import json
import re
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config"
TECH_DIR = CONFIG / "tech"
DEFAULT_ID = "saed90"
_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


class TechError(ValueError):
    pass


def _from_catalog(tid, catalog=None):
    if catalog is None:
        try:
            catalog = json.loads((CONFIG / "catalog.json").read_text())
        except OSError:
            return None
    t = next((x for x in catalog.get("technologies", []) if x.get("id") == tid), None)
    if not t:
        return None
    rec = {"id": tid, "label": t.get("label"), "simulator": (t.get("simulators") or ["hspice"])[0], "vdd": t.get("vdd"),
           "vss": (t.get("supply") or {}).get("vss", 0), "temp_nom": None, "pdk": t.get("pdk", ""), "lib_lines": {}, "extra_libs": {},
           "devices": t.get("devices", {}), "device_style": None, "inner_element": None, "scale_note": "", "mismatch": None}
    for c in t.get("corners") or ["TT"]:
        if t.get("lib_file") and t.get("lib_section"):
            rec["lib_lines"][c] = [".lib '{pdk}/%s' %s" % (t["lib_file"], t["lib_section"].format(corner=c.upper()))]
        elif t.get("inc"):
            rec["lib_lines"][c] = [t["inc"]]
    return rec


def load(tid, catalog=None):
    """The record of technology `tid`: config/tech/<id>.json first, else the catalog entry converted. None when unknown."""
    if not isinstance(tid, str) or not _ID_RE.match(tid) or ".." in tid:   # S3c: the id comes from the job/UI; it must name a file inside config/tech/
        return None
    f = (TECH_DIR / f"{tid}.json").resolve()
    if f.parent != TECH_DIR.resolve():
        return None
    if f.exists():
        return json.loads(f.read_text())
    return _from_catalog(tid, catalog)


def require(tid, catalog=None):
    if not tid:   # S3fix: the technology is given by the user; there is no default (DEFAULT_ID is not used)
        raise TechError("No technology (PDK) was given. Problem: the technology id comes from the user, the tool never chooses it. "
                        "Cause: the job carries no technology id. What to do: select the technology and repeat.")
    rec = load(tid, catalog)
    if rec is None:
        raise TechError(f"technology '{tid}' has no record (config/tech/{tid}.json) and no catalog entry")
    return rec


def ids():
    return sorted(p.stem for p in TECH_DIR.glob("*.json"))


def _key(lines_by_corner, corner):
    for k in lines_by_corner or {}:
        if k.upper() == str(corner).upper():
            return k
    return None


def lib_lines(rec, corner, pdk=None):
    """The model-library lines of one corner with {pdk} filled (pdk of the job/user, else the record's). [] when the corner is not defined."""
    k = _key(rec.get("lib_lines"), corner)
    if k is None:
        return []
    root = (pdk or rec.get("pdk") or "").rstrip("/")
    return [ln.replace("{pdk}", root) for ln in rec["lib_lines"][k]]


def extra_lines(rec, corner, dut_text="", pdk=None):
    """Extra library lines of a corner: (1) e.g. SAED90 BJT_12, only when the DUT text matches extra_libs_if (if given);
    (2) the PDK passive-model sections (passive_lines) for the passive models the DUT instantiates."""
    out = []
    k = _key(rec.get("extra_libs"), corner)
    if k is not None and rec["extra_libs"][k]:
        rx = rec.get("extra_libs_if")
        if not (rx and not re.search(rx, dut_text or "")):
            root = (pdk or rec.get("pdk") or "").rstrip("/")
            out += [ln.replace("{pdk}", root) for ln in rec["extra_libs"][k]]
    out += [ln for ln in device_lib_lines(rec, corner, dut_text, pdk) if ln not in out]
    return out + [ln for ln in passive_lines(rec, corner, dut_text, pdk) if ln not in out]


def device_lib_lines(rec, corner, dut_text=None, pdk=None):
    """v5.7: model lines of device variants (record `device_libs`: [{rx, lines {corner: [...]}}]), only for the models the DUT instantiates
    (dut_text None: all variants, used to search the model files). A used variant without lines for the corner raises TechError."""
    rules = (rec or {}).get("device_libs") or []
    used = None if dut_text is None else device_models(dut_text)
    root = (pdk or (rec or {}).get("pdk") or "").rstrip("/")
    out = []
    for rule in rules:
        names = None if used is None else sorted(n for n in used if re.search(rule["rx"], n, re.I))
        if names == []:
            continue
        k = _key(rule.get("lines"), corner)
        if k is None:
            if names is None:
                continue
            raise TechError("Problem: the device model '%s' has no library line for corner '%s'. | Cause: device_libs in config/tech/%s.json defines only %s. | "
                            "What to do: (a) use one of these corners, (b) add the corner's model files to the record." % (names[0], corner, rec.get("id"), ", ".join(rule.get("lines") or {})))
        out += [ln.replace("{pdk}", root) for ln in rule["lines"][k] if ln.replace("{pdk}", root) not in out]
    return out


# ---- M-14: PDK passive models (capacitors, resistors) are carried into the deck, never replaced by an ideal value.
# Config (config/tech/<id>.json):  "passive_models": [{"id", "rx" (model/subckt names it covers), "defined_in": [files with {pdk} that must define the name],
#   "lines": {corner: [HSPICE lines]}  (a corner with no entry/[] needs nothing: its library line already loads the section)}],
#   "passive_hint_rx": names that look like a PDK passive; such a name that no rule covers is an error (never silently ideal).
_NUM = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?[a-z]*$", re.I)


def _logical(text):
    out = []
    for ln in (text or "").splitlines():
        s = ln.strip()
        if not s or s[0] in "*;$":
            continue
        if s[0] == "+" and out:
            out[-1] += " " + s[1:].strip()
        else:
            out.append(s)
    return out


def instantiated_models(dut_text):
    """(used, defined): model/subckt names that X, R and C elements of the text instantiate, and the names the text defines itself
    (.subckt, .model). Names are lower case. Transistors (M, and X lines of transistor subckts) are included in `used`; the caller filters by rule."""
    used, defined = set(), set()
    for ln in _logical(dut_text):
        t = re.sub(r"\s*=\s*", "=", ln).split()
        h = t[0].lower()
        if h in (".subckt", ".model") and len(t) > 1:
            defined.add(t[1].lower())
        elif h[0] == "x":
            pos = [x for x in t[1:] if "=" not in x]
            if len(pos) >= 2:
                used.add(pos[-1].lower())
        elif h[0] in "rc":
            pos = [x for x in t[1:] if "=" not in x]
            if len(pos) >= 3 and not _NUM.match(pos[2]) and pos[2][0] not in "{'\"(":
                used.add(pos[2].lower())
    return used, defined


def _problem(name, cause, rec):
    return TechError("Problem: the PDK passive model '%s' used by the circuit cannot be loaded. Cause: %s. Options: (1) add a rule for it to "
                     "passive_models in config/tech/%s.json (model regex, the PDK file that defines it, the .lib/.include lines per corner); "
                     "(2) rename the element in the netlist to the model name the PDK file defines; (3) point the technology at a PDK copy "
                     "that contains the model; (4) replace the element by an ideal R or C yourself, knowing that the PDK's parasitics and "
                     "temperature/corner dependence are then not simulated." % (name, cause, rec.get("id")))


def passive_rule(rec, name):
    """M-19: the passive_models rule that covers the PDK subckt/model `name` (rule["kind"] "C" | "R" | "L", rule["terminals"] = the two
    terminal pin positions), or None. Used by cardgen.flatten to read a PDK passive instance as an element between its two terminals."""
    for rule in (rec or {}).get("passive_models") or []:
        if rule.get("kind") and re.search(rule["rx"], name or "", re.I):
            return rule
    return None


def passive_lines(rec, corner, dut_text="", pdk=None):
    """Library lines that load the PDK sections defining the passive models the DUT instantiates and does not define itself.
    Raises TechError (Problem / Cause / Options) when a passive-looking model has no rule or the PDK file does not define it."""
    rules = rec.get("passive_models") or []
    hint = rec.get("passive_hint_rx")
    if not rules and not hint:
        return []
    used, defined = instantiated_models(dut_text)
    used -= defined
    root = (pdk or rec.get("pdk") or "").rstrip("/")
    out, covered = [], set()
    for rule in rules:
        names = sorted(n for n in used if re.search(rule["rx"], n, re.I))
        if not names:
            continue
        covered.update(names)
        for n in names:
            files = [f.replace("{pdk}", root) for f in rule.get("defined_in", [])]
            hit = False
            for f in files:
                try:
                    body = open(f, errors="ignore").read()
                except OSError:
                    continue
                if re.search(r"(?im)^\s*\.(?:subckt|model)\s+%s\b" % re.escape(n), body):
                    hit = True
                    break
            if files and not hit:
                raise _problem(n, "no file of the rule '%s' defines it (looked in %s)" % (rule.get("id"), ", ".join(files) or "-"), rec)
        k = _key(rule.get("lines"), corner)
        for ln in (rule["lines"][k] if k is not None else []):
            ln = ln.replace("{pdk}", root)
            if ln not in out:
                out.append(ln)
    if hint:
        for n in sorted(used - covered):
            if re.search(hint, n, re.I):
                raise _problem(n, "the name looks like a PDK passive but no passive_models rule of technology '%s' covers it" % rec.get("id"), rec)
    return out


TEMP_RANGE = (-55.0, 150.0)   # degC; same range as engine/docconds.py RANGES["temperature"]: Weste & Harris, CMOS VLSI Design 4e Sec. 7.2.2 Table 7.1 p.243 (-55..125 C military) + AEC-Q100 Grade 0 (150 C)


def user_temp(*vals):
    """First non-empty value of `vals` as degC (float), checked against TEMP_RANGE; None when all are empty. Raises TechError with
    Problem / Cause / Options when a value is not a number or lies outside the range."""
    for v in vals:
        if v is None or str(v).strip() == "":
            continue
        try:
            t = float(v)
        except (TypeError, ValueError):
            raise TechError("Problem: the temperature '%s' is not a number. Cause: the temperature must be given in degrees C. Options: (1) enter a "
                            "number such as 27; (2) leave it empty to use the technology's nominal temperature." % v)
        if not (TEMP_RANGE[0] <= t <= TEMP_RANGE[1]):
            raise TechError("Problem: the temperature %g C is outside the accepted range %g..%g C. Cause: the models and the plausibility check are "
                            "meant for this range (same range as the document-conditions check, engine/docconds.py). Options: (1) enter a value inside "
                            "the range; (2) leave it empty to use the technology's nominal temperature." % (t, TEMP_RANGE[0], TEMP_RANGE[1]))
        return t
    return None


def context_lib_line(rec, corner, pdk=None):
    """Value of context.technology.lib_lines[corner] (a string). A single `.lib 'path' SECTION` line keeps the short historical form
    'path SECTION'; several lines are joined with newlines."""
    lines = lib_lines(rec, corner, pdk)
    if len(lines) == 1:
        m = re.match(r"(?i)^\.lib\s+['\"]([^'\"]+)['\"]\s+(\S+)\s*$", lines[0])
        if m:
            return f"{m.group(1)} {m.group(2)}"
    return "\n".join(lines)


def lib_files(rec, corner, pdk=None):
    """Paths that the library lines of a corner point at (for hashing)."""
    out = []
    for ln in lib_lines(rec, corner, pdk) + device_lib_lines(rec, corner, None, pdk):
        m = re.match(r"(?i)^\.(?:lib|inc|include)\s+['\"]?([^'\"\s]+)", ln)
        if m:
            out.append(m.group(1))
    return out


# ---- v5.7: model cards brought by the netlist win over the record's definition of the same name (no duplicate definitions in the deck)
def _sections(body):
    """{lower-case section name: text} of a model library file (`.lib NAME` ... `.endl`)."""
    out, name, buf = {}, None, []
    for ln in body.splitlines():
        t = ln.split()
        h = t[0].lower() if t else ""
        if h == ".lib" and len(t) == 2:
            name, buf = t[1].lower(), []
        elif h == ".endl" and name is not None:
            out[name], name = "\n".join(buf), None
        elif name is not None:
            buf.append(ln)
    return out


def _lib_cards(line, base_dirs, corner):
    """v5.8 (WP8): one `.lib 'file' [section]` line of the netlist -> {model name: (file, None, section)}. Only a file in the netlist's own folders is a
    user card file (a PDK library elsewhere is left to the record). The section of the run corner is taken (TT also 'typical'); when the file has no such
    section and the corner is TT, the section the line names."""
    m = re.match(r"(?i)\.lib\s+(?:'([^']+)'|\"([^\"]+)\"|(\S+))(?:\s+(\S+))?\s*$", line)
    if not m:
        return {}
    given = m.group(1) or m.group(2) or m.group(3)
    roots = [Path(x).resolve() for x in base_dirs if str(x) not in ("", ".")]
    f = next((p for p in ((r / given).resolve() for r in roots) if p.is_file() and any(r in p.parents for r in roots)), None)
    if f is None:
        return {}
    secs = _sections(f.read_text(errors="ignore"))
    if not any(re.search(r"(?im)^\s*\.model\s+\S+\s+[np]mos\b", b) for b in secs.values()):
        return {}
    want, named = str(corner).lower(), (m.group(4) or "").lower()
    sec = next((s for s in [want] + (["typical"] if want == "tt" else []) if s in secs), named if want == "tt" and named in secs else None)
    if sec is None:
        raise TechError("Problem: the netlist's model library %s has no section for corner '%s'. | Cause: it defines the sections %s. | What to do: (a) run a "
                        "corner it defines, (b) add the section to the file." % (f.name, corner, ", ".join(sorted(secs))))
    return {n.lower().split(".")[0]: (str(f), None, sec) for n in re.findall(r"(?im)^\s*\.model\s+(\S+)\s+[np]mos\b", secs[sec])}


def user_cards(dut_text, base_dirs=(), corner="TT"):
    """MOS .model cards of the netlist: {lower-case name (bin suffix cut): (file path | None, inline card text | None)}. Sources: top-level inline
    cards (text), inline cards inside a .subckt (None, None: already in the DUT), and .include'd files without .lib sections (path).
    Top-level `.lib 'file' corner` lines of the netlist (v5.8) give (path, None, section)."""
    out, depth, card = {}, 0, None
    for ln in (dut_text or "").splitlines():
        s = ln.strip()
        if card is not None and s.startswith("+"):
            card.append(ln)
            continue
        if card is not None and (not s or s[0] == "*"):
            continue
        card = None
        low = s.lower()
        depth += low.startswith(".subckt") - low.startswith(".ends")
        m = re.match(r"(?i)\.model\s+(\S+)\s+[np]mos\b", s)
        if m:
            card = [ln]
            out[m.group(1).lower().split(".")[0]] = (None, None if depth else card)
            continue
        if not depth and low.startswith(".lib"):
            out.update(_lib_cards(s.split("$")[0].strip(), base_dirs, corner))
            continue
        m = re.match(r"(?i)\.inc(?:lude)?\s+['\"]?([^'\"\s]+)", s)
        if m:
            for d in [""] + [str(x) for x in base_dirs]:
                f = Path(d) / m.group(1) if d else Path(m.group(1))
                if (d or f.is_absolute()) and f.is_file():
                    body = f.read_text(errors="ignore")
                    if not re.search(r"(?im)^\s*\.endl\b", body):
                        for n in re.findall(r"(?im)^\s*\.model\s+(\S+)\s+[np]mos\b", body):
                            out[n.lower().split(".")[0]] = (str(f.resolve()), None)
                    break
    return {k: v if len(v) == 3 else (v[0], "\n".join(v[1]) if v[1] else None) for k, v in out.items()}


def apply_user_cards(rec, lines, dut_text="", base_dirs=(), corner="TT"):
    """-> (deck library lines, log messages, user files now included by the header). A record .include/.lib line whose file defines a model name the
    netlist's own card also defines is dropped and the netlist's card is loaded instead ("user card wins"). Unchanged when nothing overlaps."""
    cards = user_cards(dut_text, base_dirs, corner)
    if not cards:
        return lines, [], []
    keep, add, msgs, files = [], [], [], []
    for ln in lines:
        m = re.match(r"(?i)^\.(?:lib|inc|include)\s+['\"]?([^'\"\s]+)", ln)
        f = Path(m.group(1)) if m else None
        names = set()
        if f is not None and f.is_file():
            names = {n.lower().split(".")[0] for n in re.findall(r"(?im)^\s*\.(?:model|subckt)\s+(\S+)", f.read_text(errors="ignore"))}
        hit = sorted(names & set(cards))
        if not hit:
            keep.append(ln)
            continue
        if names - set(cards):
            raise TechError("Problem: the netlist's model card and the technology record define the same model(s) %s. | Cause: the record file %s also defines %s, "
                            "so it cannot be left out; loading both would define a model twice. | What to do: (a) rename the netlist's model(s), (b) remove the "
                            "netlist's card to use the record's model, (c) make a record from the card (scripts/make_card_tech.py)." %
                            (", ".join(hit), f, ", ".join(sorted(names - set(cards))[:6])))
        for n in hit:
            path, text = cards[n][:2]
            new = _card_line(cards[n])
            if new and new not in add:
                add.append(new)
            if path and path not in files:
                files.append(path)
        msgs.append("user card wins: %s from the netlist replaces the record line %s (config/tech/%s.json)" % (", ".join(hit), ln, rec.get("id")))
    for n in sorted(device_models(dut_text) & {k for k, v in cards.items() if len(v) == 3}):   # v5.8: the DUT's .lib lines are not copied into decks
        new = _card_line(cards[n])
        if new not in add:
            add.append(new)
            files.append(cards[n][0])
        msgs.append("netlist model card %s: %s (netlist .lib file, section %s for run corner %s)" % (n, Path(cards[n][0]).name, cards[n][2], corner))
    return keep + add, msgs, files


def _card_line(card):
    if len(card) == 3:
        return ".lib '%s' %s" % (card[0], card[2])
    return ".include '%s'" % card[0] if card[0] else card[1]


def deck_header(rec, corner, dut_text="", pdk=None, temp=None, user_dirs=()):
    """Header text for an assembled deck: library lines, extra libs, then .temp. Raises TechError when the corner has no library line."""
    lines = lib_lines(rec, corner, pdk)
    if not lines:
        raise TechError(f"technology '{rec.get('id')}' has no library line for corner '{corner}' (config/tech/{rec.get('id')}.json lib_lines)")
    t = temp if temp is not None else rec.get("temp_nom")
    if t is None:
        raise TechError(f"technology '{rec.get('id')}' has no nominal temperature (temp_nom)")
    lines, msgs, _ = apply_user_cards(rec, lines + extra_lines(rec, corner, dut_text, pdk), dut_text, user_dirs, corner)
    msgs += ["LIMIT WARNING: " + w for w in limit_warnings(rec, dut_text, temp=t)]   # temperature and geometry only: the supply is not known here
    return "\n".join(["* " + m for m in msgs] + lines) + "\n" + f".temp {t:g}\n"


def temp_nom(rec):
    t = (rec or {}).get("temp_nom")
    if t is None:
        raise TechError(f"technology '{(rec or {}).get('id')}' has no nominal temperature (temp_nom)")
    return float(t)


def vdd_of(rec, user=None):
    """VDD: the user's value (job) first, else the record's. No default: raises TechError when neither exists."""
    for v in (user, (rec or {}).get("vdd")):
        try:
            if v not in (None, "", 0, "0"):
                return float(v)
        except (TypeError, ValueError):
            pass
    raise TechError("Problem: VDD is not given. | Cause: the user gave no VDD and the technology record has no vdd. | What to do: (a) give VDD in the job, (b) add vdd to config/tech/<id>.json, (c) pick another technology record.")


def device_models(dut_text):
    """Lower-case model names of the M elements (5th positional token) and X elements (last positional token) of a SPICE text."""
    out = set()
    for ln in _logical(dut_text):
        t = re.sub(r"\s*=\s*", "=", ln.split("$")[0]).split()
        if not t:
            continue
        pos = [x for x in t[1:] if "=" not in x]
        if t[0][0].lower() == "m" and len(pos) >= 5:
            out.add(pos[4].lower())
        elif t[0][0].lower() == "x" and len(pos) >= 2:
            out.add(pos[-1].lower())
    return out


def check_record_devices(rec, dut_text, base_dirs=()):
    """v5.8: stop when the netlist instantiates MOS models that the chosen record's `devices` patterns do not match but another installed record's do.
    Silent when the netlist brings its own model cards, or when no record matches. The record is never switched: the user chooses it."""
    if user_cards(dut_text, base_dirs):
        return
    names = device_models(dut_text) - instantiated_models(dut_text)[1]   # not the sub-circuits / models the netlist defines itself
    others = {i: load(i) for i in ids() if i != rec.get("id")}
    known = {n: [i for i, r in others.items() if role_of_model(r, n)] for n in names}
    unknown = sorted(n for n in names if known[n] and not role_of_model(rec, n))
    if not unknown:
        return
    mos = {n for n in names if known[n] or role_of_model(rec, n)}
    fits = [i for i, r in others.items() if all(role_of_model(r, n) for n in mos)] or sorted({i for n in unknown for i in known[n]})
    raise TechError("Problem: the selected technology '%s' does not know the netlist's transistor model(s) %s. | Cause: they match the `devices` patterns of "
                    "another installed technology record, not of config/tech/%s.json; tMAGE does not switch the technology itself. | What to do: (a) use technology %s, "
                    "(b) rename the models in the netlist to ones '%s' knows, (c) bring the model cards with the netlist." %
                    (rec.get("id"), ", ".join(unknown), rec.get("id"), " or ".join(fits), rec.get("id")))


# ---- v5.9 P3: per-device limits (record `device_limits` {role: {vgs_max, l_min, ...; sources}}, each value with its source in the record)
_SI = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}


def _si(v):
    """A plain SPICE number ('28.1u', '1.u', '600.0n', '1e-6') as float; None for an expression or a parameter name."""
    m = re.match(r"(?i)^['\"{]?([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)(meg|[tgkmunpf])?['\"}]?$", str(v).strip())
    return float(m.group(1)) * _SI.get((m.group(2) or "").lower(), 1.0) if m else None


def _mos_instances(dut_text):
    """(instance name, model name, fields) of every M line and X line with a model, all levels of the text."""
    for ln in _logical(dut_text):
        t = re.sub(r"\s*=\s*", "=", ln.split("$")[0]).split()
        pos = [x for x in t[1:] if "=" not in x]
        if t[0][0].lower() == "m" and len(pos) >= 5:
            yield t[0], pos[4].lower(), t
        elif t[0][0].lower() == "x" and len(pos) >= 2:
            yield t[0], pos[-1].lower(), t


def node_limit_warnings(rec, dut_text, points, swapped=()):
    """M-146: VGS / VDS of the DUT devices at the DC points the run already has, against the record's vgs_max / vds_max (no simulation is added).
    points = [(deck name, {device: .op row})]. One text per violated limit, at the largest value. A name that stands for two models (hierarchy) is skipped.
    DC points only: transient excursions are not seen."""
    lim = (rec or {}).get("device_limits") or {}
    models = {}
    for name, model, _ in _mos_instances(dut_text):
        models.setdefault(name.lower(), set()).add(model)
    worst = {}
    swapped = {str(x).lower() for x in swapped}
    for deck, devs in points:
        for dev, row in devs.items():
            vgs, vds = row.get("vgs"), row.get("vds")
            if dev in swapped and vgs is not None and vds is not None:   # drain and source listed the wrong way round: the source is the listed drain
                vgs = vgs - vds
            for q, v in (("VGS", vgs), ("VDS", vds)):
                if v is not None and abs(v) > worst.get((dev, q), (0.0, ""))[0]:
                    worst[dev, q] = (abs(v), deck)
    out = []
    for (dev, q), (v, deck) in sorted(worst.items()):
        if len(models.get(dev, ())) != 1:
            continue
        model = next(iter(models[dev]))
        d = lim.get(role_of_model(rec, model)) or {}
        key = q.lower() + "_max"
        if d.get(key) is not None and v > d[key] * (1 + 1e-6):
            out.append("LIMIT WARNING: %s (%s): |%s| = %.3f V at the DC operating point of deck %s is above its limit %s <= %g V (%s)" % (
                dev, model, q, v, deck, q, d[key], (d.get("sources") or {}).get(key, "-")))
    return out


def limit_warnings(rec, dut_text, vdd=None, vss=0.0, temp=None):
    """Warning texts, one per violated limit of the models the netlist instantiates (all levels of the text); [] without `device_limits` or violation.
    The supply check compares VDD-VSS with the device's VGS limit: node voltages are not read, so a cascode or stacked device may stay inside it."""
    lim = (rec or {}).get("device_limits") or {}
    if not lim:
        return []
    out = []

    def add(t):
        if t not in out:
            out.append(t)
    for name, model, t in _mos_instances(dut_text):
        d = lim.get(role_of_model(rec, model))
        if not d:
            continue
        kv = {k.lower(): v for k, v in (x.split("=", 1) for x in t[1:] if "=" in x)}
        src = d.get("sources") or {}
        span = None if vdd is None else float(vdd) - float(vss or 0.0)
        if span is not None and d.get("vgs_max") is not None and span > d["vgs_max"] * (1 + 1e-6):
            add("%s: supply %g V is above its limit VGS <= %g V (%s); this line compares the supply only, not the node voltages" % (model, span, d["vgs_max"], src.get("vgs_max", "-")))
        if temp is not None and d.get("temp_min") is not None and not (d["temp_min"] <= float(temp) <= d["temp_max"]):
            add("%s: temperature %g C is outside %g..%g C (%s)" % (model, float(temp), d["temp_min"], d["temp_max"], src.get("temp_min", "-")))
        if d.get("l_min") is None:
            continue
        l, w, ng = _si(kv.get("l", "")), _si(kv.get("w", "")), _si(kv.get("ng", kv.get("nf", "1")))
        if l is None or w is None or not ng:
            add("%s (%s): W, L or ng is not a plain number, its geometry limits were not checked" % (name, model))
            continue
        if l < d["l_min"] * (1 - 1e-6) or l > d["l_max"] * (1 + 1e-6):
            add("%s (%s): L = %g um is outside %g..%g um (%s)" % (name, model, l * 1e6, d["l_min"] * 1e6, d["l_max"] * 1e6, src.get("l_min", "-")))
        elif d.get("vgs_max_lg_min") and l < d["vgs_max_lg_min"] * (1 - 1e-6) and span is not None:
            add("%s (%s): L = %g um; the %g V VGS limit is stated only for LG >= %g um (%s)" % (name, model, l * 1e6, d["vgs_max"], d["vgs_max_lg_min"] * 1e6, src.get("vgs_max", "-")))
        wf = w / ng
        if wf < d["w_min"] * (1 - 1e-6) or wf > d["w_max"] * (1 + 1e-6):
            add("%s (%s): W per finger = %g um is outside %g..%g um (%s)" % (name, model, wf * 1e6, d["w_min"] * 1e6, d["w_max"] * 1e6, src.get("w_min", "-")))
    return out


def default_vdd(rec, dut_text=None, user=None):
    """-> (vdd, source text) of _default_vdd; violated device limits (limit_warnings) are appended to the source text, which the report's input table shows."""
    vdd, source = _default_vdd(rec, dut_text, user)
    warns = limit_warnings(rec, dut_text or "", vdd, (rec or {}).get("vss") or 0.0)
    return vdd, source + "".join(" | LIMIT WARNING: " + w for w in warns)


def _default_vdd(rec, dut_text=None, user=None):
    """R1 (refined): -> (vdd, source text). The user's VDD wins. Else the nominal VDD of the device family the netlist's transistors use (record `vdd_by_device`,
    keyed by device role; models found with the record's regexes); one family -> its VDD; two families with different VDD -> stop (Problem / Cause / options),
    never a guess; no family known -> the record's `vdd` (fallback only). Source text: 'PDK default: <model> → <V> V (config/tech/<id>.json)'."""
    rid = (rec or {}).get("id", "?")
    for v in (user,):
        try:
            if v not in (None, "", 0, "0"):
                return float(v), "user"
        except (TypeError, ValueError):
            pass
    by = (rec or {}).get("vdd_by_device") or {}
    found = {}
    for m in sorted(device_models(dut_text or "")):
        role = role_of_model(rec, m)
        if role in by:
            found.setdefault(float(by[role]["vdd"]), []).append(m)
    if found and (rec or {}).get("vdd_by_device_rest") and rec.get("vdd") is not None:   # v5.7: families without an entry run at the record's vdd
        for m in sorted(device_models(dut_text or "")):
            role = role_of_model(rec, m)
            if role and role not in by:
                found.setdefault(float(rec["vdd"]), []).append(m)
    if len(found) > 1:
        raise TechError("Problem: the netlist uses transistor families with different nominal VDD (%s). | Cause: the technology record config/tech/%s.json lists %s; one run has one supply and "
                        "tMAGE does not guess. | What to do: (a) give VDD in the job, (b) keep one device family in the DUT, (c) split the circuit by supply domain." %
                        ("; ".join("%g V: %s" % (v, ", ".join(ms)) for v, ms in sorted(found.items())), rid, ", ".join(sorted(by))))
    if found:
        (v, ms), = found.items()
        return v, "PDK default: %s → %g V (config/tech/%s.json)" % (ms[0], v, rid)
    return vdd_of(rec, None), "PDK default (config/tech/%s.json; device family unknown, the record's vdd)" % rid


def vss_of(rec, user=None):
    """R1: VSS: the user's value first (0 is a valid value), else the record's `vss`. No hidden default: raises TechError when neither exists."""
    for v in (user, (rec or {}).get("vss")):
        try:
            if v not in (None, ""):
                return float(v)
        except (TypeError, ValueError):
            pass
    raise TechError("Problem: VSS is not given. | Cause: the user gave no VSS and the technology record has no vss. | What to do: (a) give VSS in the job (0 for a grounded rail), (b) add vss to config/tech/<id>.json, (c) pick another technology record.")


def supply_source(rec, user, key="vdd"):
    """R1: report wording of where a supply value came from."""
    given = user not in (None, "") and not (key == "vdd" and user in (0, "0"))
    return "user" if given else "PDK default (config/tech/%s.json)" % (rec or {}).get("id", "?")


def role_of_model(rec, model):
    """Role (nmos, pmos, nmos_lvt, ...) of a model name by the record's regexes, else None."""
    for role, rx in (rec.get("devices") or {}).items():
        try:
            if re.search(rx, model, re.I):
                return role
        except re.error:
            continue
    return None
