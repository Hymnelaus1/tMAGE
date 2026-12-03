"""Waveforms for the DA lab (helper of app/da_lab.py).

Re-simulates a COPY of an existing deck with extra .print lines and parses the printed tables of the .lis, so that the
page can draw what the .meas lines measured. The original run directory is only read. Nothing here changes a measured
value or a pass/fail decision. The printed signals are derived from the deck itself (.meas lines and sources), never
from fixed node names. Standard library only, Python 3.9 compatible.
"""
import ast
import hashlib
import math
import re
import shutil
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import sim  # noqa: E402  (read-only use: parse_measure_file)

ANALYSES = ("ac", "dc", "tran")
PER_LINE = 4                     # signals per .print line
MAX_POINTS = 800
OPTION_LINE = ".option ingold=2 numdgt=7 measdgt=7 post=0"   # output format only: ASCII tables, full digits
SIG_RE = re.compile(r"par\('[^']*'\)|\b(?:vdb|vp|vm|vr|vi|v|i)\([^()']*\)")
NUM_RE = re.compile(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(meg|mil|[tgxkmunpfa])?[a-z]*$", re.I)
SUFFIX = {"t": 1e12, "g": 1e9, "x": 1e6, "meg": 1e6, "k": 1e3, "mil": 25.4e-6, "m": 1e-3, "u": 1e-6, "n": 1e-9,
          "p": 1e-12, "f": 1e-15, "a": 1e-18}
CACHE = OrderedDict()
CACHE_LOCK = threading.Lock()
CACHE_MAX = 40


# ---------------------------------------------------------------- paths
def safe_dir(path, roots):
    """Resolved existing directory strictly below one of `roots`, else ValueError."""
    if not isinstance(path, str) or not path or "\0" in path:
        raise ValueError("a directory path is required")
    p = Path(path).resolve()
    for r in roots:
        r = Path(r).resolve()
        try:
            rel = p.relative_to(r)
        except ValueError:
            continue
        if rel.parts:
            if not p.is_dir():
                raise ValueError("directory no longer exists: %s" % p)
            return p
    raise ValueError("path is outside the allowed run directories")


# ---------------------------------------------------------------- reading a deck
def number(tok):
    """SPICE number (SI suffix allowed) or None."""
    m = NUM_RE.match(str(tok).strip())
    if not m:
        return None
    v = float(m.group(1)) * (SUFFIX[m.group(2).lower()] if m.group(2) else 1.0)
    return v if math.isfinite(v) else None


def logical_lines(text):
    """Deck lines with '+' continuations joined."""
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("+") and out:
            out[-1] += " " + s[1:].strip()
        else:
            out.append(s)
    return out


def meas_lines(text):
    return [ln for ln in logical_lines(text) if re.match(r"(?i)\.meas(ure)?\s", ln)]


def parse_meas(line):
    """{'analysis', 'name', 'rest'} of one .meas line (lower case), or None."""
    m = re.match(r"\.meas(?:ure)?\s+(ac|dc|tran)\s+(\S+)\s+(.*)$", line.strip().lower())
    if not m:
        return None
    return {"analysis": m.group(1), "name": m.group(2), "rest": m.group(3).strip()}


def elements(text):
    """Top-level element lines (outside .subckt) as lower-case token lists."""
    out, depth = [], 0
    for ln in logical_lines(text)[1:]:
        low = ln.lower()
        if low.startswith(".subckt"):
            depth += 1
        elif low.startswith(".ends"):
            depth = max(depth - 1, 0)
        elif depth == 0 and low and low[0] not in ".*$":
            out.append(low.split())
    return out


def nodes_of(signal):
    return [(f, n.strip()) for f, n in re.findall(r"\b(vdb|vp|vm|v|i)\(([^()']*)\)", signal)]


def uniq(seq):
    return list(OrderedDict.fromkeys(seq))


def deriv_sensor(text, current):
    """For a current signal i(vx): (output node behind the sensor capacitor, capacitance) or (None, None)."""
    m = re.match(r"i\((.+)\)$", current)
    if not m:
        return None, None
    els = elements(text)
    src = next((t for t in els if t[0] == m.group(1) and len(t) >= 3), None)
    if src is None:
        return None, None
    n = src[1] if src[1] not in ("0", "gnd") else src[2]
    for t in els:
        if t[0].startswith("c") and len(t) >= 4 and n in t[1:3]:
            return (t[2] if t[1] == n else t[1]), number(t[3])
    return None, None


def probe_signals(deck_text):
    """{analysis: [signals]} to print, taken from the .meas lines and the sources of the deck."""
    parsed = [x for x in (parse_meas(ln) for ln in meas_lines(deck_text)) if x]
    out = OrderedDict()
    # AC: magnitude (dB) and phase of every measured node
    rest = " ".join(x["rest"] for x in parsed if x["analysis"] == "ac")
    found = [(f, n) for s in SIG_RE.findall(rest) for f, n in nodes_of(s)]
    nodes = uniq([n for f, n in found if f == "vdb"]) or uniq([n for f, n in found if f == "vm" and "," not in n])
    nodes = uniq(nodes + [n for f, n in found if f == "vp"])
    if nodes:
        out["ac"] = [s for n in nodes for s in ("vdb(%s)" % n, "vp(%s)" % n)]
    # DC: the measured voltages / currents / expressions
    volts, amps, pars = [], [], []
    for x in parsed:
        if x["analysis"] != "dc" or x["rest"].startswith("param"):
            continue
        for s in SIG_RE.findall(x["rest"]):
            if s.startswith("par("):
                pars.append(s)
            volts += ["v(%s)" % n for f, n in nodes_of(s) if f == "v"]
            if s.startswith("i("):
                amps.append(s)
    if volts or amps or pars:
        out["dc"] = uniq(volts + amps + pars)
    # TRAN: output node(s), pulse source node(s), derivative sensor current
    trest = [x["rest"] for x in parsed if x["analysis"] == "tran" and not x["rest"].startswith("param")]
    sigs = [s for r in trest for s in SIG_RE.findall(r)]
    volts = ["v(%s)" % n for s in sigs for f, n in nodes_of(s) if f == "v"]
    amps = uniq(["i(%s)" % n for s in sigs for f, n in nodes_of(s) if f == "i"])
    for a in amps:
        node, _ = deriv_sensor(deck_text, a)
        if node:
            volts.append("v(%s)" % node)
    pulses = ["v(%s)" % t[1] for t in elements(deck_text) if t[0].startswith("v") and len(t) > 3 and any(k.startswith("pulse") for k in t[3:])]
    has_tran = any(ln.lower().startswith(".tran") for ln in logical_lines(deck_text))
    if has_tran and (volts or amps or pulses):
        out["tran"] = uniq(volts + pulses + amps)
    return out


def wave_deck(text):
    """The same deck with its own .print/.plot/.probe and 'post' option removed, ASCII print options and our .print lines.
    Nothing else changes, so the .meas results of the re-run equal the original ones."""
    signals = probe_signals(text)
    keep, dropping = [], False
    for ln in text.splitlines():
        s = ln.strip().lower()
        if dropping and s.startswith("+"):
            continue
        dropping = False
        if re.match(r"\.(print|plot|probe)\b", s):
            dropping = True
            continue
        if re.match(r"\.options?\b", s):
            cut = re.sub(r"(?i)\s+post(\s*=\s*\S+)?(?=\s|$)", "", ln)
            if cut != ln:
                if re.match(r"(?i)^\s*\.options?\s*$", cut):
                    continue
                ln = cut
        keep.append(ln)
    prints = [".print %s %s" % (a, " ".join(signals[a][i:i + PER_LINE]))
              for a in signals for i in range(0, len(signals[a]), PER_LINE)]
    ends = [i for i, ln in enumerate(keep) if ln.strip().lower() == ".end"]
    at = ends[-1] if ends else len(keep)
    body = keep[:at] + prints + (keep[at:] if ends else [".end"])
    body.insert(1, OPTION_LINE)
    return "\n".join(body) + "\n"


# ---------------------------------------------------------------- .lis print tables
def parse_print_tables(lis):
    """[{'analysis', 'xname', 'head', 'rows'}] from the x ... y print blocks of an HSPICE .lis. A header repeated inside a
    long table continues that table; a different header (or one starting again at the first x) is a new table."""
    tables, inside, head, chunk = [], False, [], None
    for ln in lis.splitlines():
        s = ln.strip()
        if s == "x":
            inside, head, chunk = True, [], None
            continue
        if not inside:
            continue
        if s == "y":
            inside = False
            continue
        if not s:
            continue
        toks = s.split()
        vals = [number(t) for t in toks]
        if len(toks) >= 2 and None not in vals:
            if chunk is None or head:
                if head:
                    sig = tuple(" ".join(h.split()) for h in head)
                    x0 = head[0].split()[0].lower()
                    kind = "tran" if x0 == "time" else "ac" if x0.startswith("freq") else "dc"
                    chunk = next((t for t in tables if t["head"] == sig and t["analysis"] == kind
                                  and len(t["rows"][0]) == len(vals) and t["rows"][0][0] != vals[0]), None)
                    if chunk is None:
                        names = head[-1].split() if len(head) > 1 else []
                        chunk = {"analysis": kind, "xname": x0, "head": sig, "names": names, "rows": []}
                        tables.append(chunk)
                    head = []
                else:
                    continue
            if len(chunk["rows"]) == 0 or len(vals) == len(chunk["rows"][0]):
                chunk["rows"].append(vals)
        else:
            head.append(s)
    return [t for t in tables if t["rows"]]


def assemble_tables(tables, signals):
    """Joins the printed column groups of each analysis in .print order -> ({analysis: table}, [errors])."""
    out, errors = OrderedDict(), []
    for a, sigs in signals.items():
        group = [t for t in tables if t["analysis"] == a]
        if not group:
            errors.append("no printed %s table" % a)
            continue
        n = len(group[0]["rows"])
        width = sum(len(t["rows"][0]) - 1 for t in group)
        if width != len(sigs) or any(len(t["rows"]) != n for t in group):
            errors.append("%s table does not match the .print lines (%d columns for %d signals)" % (a, width, len(sigs)))
            continue
        rows = [[group[0]["rows"][i][0]] + [v for t in group for v in t["rows"][i][1:]] for i in range(n)]
        out[a] = {"columns": [group[0]["xname"]] + list(sigs), "rows": rows}
    return out, errors


def decimate(rows, n=MAX_POINTS):
    """Fewer rows for the page: per bucket the min and max of every column, plus every row where a column moved by more
    than 1 % of its range since the last kept row, so that edges and spikes survive."""
    if len(rows) <= n:
        return list(rows)
    cols = len(rows[0])
    buckets = max(1, n // (2 * (cols - 1) + 1))
    size = len(rows) / float(buckets)
    keep = {0, len(rows) - 1}
    for b in range(buckets):
        lo, hi = int(b * size), min(len(rows), int((b + 1) * size))
        if lo >= hi:
            continue
        keep.add(lo)
        for c in range(1, cols):
            idx = range(lo, hi)
            keep.add(min(idx, key=lambda i: rows[i][c]))
            keep.add(max(idx, key=lambda i: rows[i][c]))
    step = []
    for c in range(1, cols):
        col = [r[c] for r in rows]
        step.append((max(col) - min(col)) / 100.0)
    last = rows[0]
    for i, r in enumerate(rows):
        if any(step[c - 1] > 0 and abs(r[c] - last[c]) > step[c - 1] for c in range(1, cols)):
            keep.add(i)
            keep.add(i - 1 if i else 0)
            last = r
    return [rows[i] for i in sorted(keep)]


# ---------------------------------------------------------------- markers derived from the .meas lines
def evaluate(expr, meas):
    """'t20' / 'gain-3.0103' / 20n -> number from the measured values, or None."""
    expr = expr.strip().strip("'\"")
    v = number(expr)
    if v is not None:
        return v

    def walk(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name):
            return float(meas[n.id])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -walk(n.operand) if isinstance(n.op, ast.USub) else walk(n.operand)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a, b = walk(n.left), walk(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            return a * b if isinstance(n.op, ast.Mult) else a / b
        raise ValueError("unsupported expression")

    try:
        v = walk(ast.parse(expr, mode="eval").body)
    except (SyntaxError, KeyError, ValueError, ZeroDivisionError, TypeError):
        return None
    return v if math.isfinite(v) else None


def role_of(name):
    """Rejection-test role of a gain measured with 'find vdb(..) at=': Ad, Acm or Avdd, from the .meas name."""
    if "vdd" in name or "psgain" in name or name.startswith("aps"):
        return "Avdd"
    if "cm" in name and "cmrr" not in name:
        return "Acm"
    if name.startswith(("ad", "gain", "adm")):
        return "Ad"
    return None


def marks(deck_text, meas):
    """What the .meas lines looked at: crossing times / frequencies, levels, windows, single points."""
    sigs = SIG_RE.pattern
    out = {"markers": [], "refs": [], "points": [], "windows": [], "deriv": None, "roles": {}, "inputs": [], "outputs": []}
    parsed = [x for x in (parse_meas(ln) for ln in meas_lines(deck_text)) if x]
    crossing = {}                # (analysis, signal, level text) -> measured x
    for x in parsed:
        m = re.match(r"when\s+(%s)\s*=\s*('[^']*'|\S+)" % sigs, x["rest"])
        if not m:
            continue
        a, name, signal = x["analysis"], x["name"], m.group(1)
        level = evaluate(m.group(2), meas)
        val = meas.get(name)
        edge = re.search(r"\b(rise|fall|cross)\s*=", x["rest"])
        if val is not None:
            crossing[(a, signal, m.group(2))] = val
            out["markers"].append({"analysis": a, "name": name, "x": val, "signal": signal, "level": level,
                                   "edge": edge.group(1) if edge else None})
        if level is not None and not any(r["analysis"] == a and r["signal"] == signal and r["y"] == level for r in out["refs"]):
            out["refs"].append({"analysis": a, "signal": signal, "y": level, "label": m.group(2).strip("'")})
    for x in parsed:
        a, name, rest = x["analysis"], x["name"], x["rest"]
        val = meas.get(name)
        m = re.match(r"find\s+(%s)\s+at\s*=\s*('[^']*'|\S+)" % sigs, rest)
        if m:
            at = evaluate(m.group(2), meas)
            if at is not None and val is not None:
                out["points"].append({"analysis": a, "name": name, "signal": m.group(1), "x": at, "y": val})
            if a == "ac" and m.group(1).startswith("vdb(") and role_of(name):
                out["roles"][m.group(1)] = role_of(name)
            continue
        m = re.match(r"find\s+(%s)\s+when\s+(%s)\s*=\s*('[^']*'|\S+)" % (sigs, sigs), rest)
        if m:
            at = crossing.get((a, m.group(2), m.group(3)))
            if at is not None and val is not None:
                out["points"].append({"analysis": a, "name": name, "signal": m.group(1), "x": at, "y": val})
            continue
        m = re.match(r"(max|min|avg|pp|rms|integ)\s+(%s)(.*)$" % sigs, rest)
        if m:
            f = re.search(r"\bfrom\s*=\s*('[^']*'|\S+)", m.group(3))
            t = re.search(r"\bto\s*=\s*('[^']*'|\S+)", m.group(3))
            out["windows"].append({"analysis": a, "name": name, "kind": m.group(1), "signal": m.group(2), "value": val,
                                   "from": evaluate(f.group(1), meas) if f else None, "to": evaluate(t.group(1), meas) if t else None})
    # derivative sensor: par('i(vx)/C') in the .meas gives dV/dt = i(vx)/C
    for x in parsed:
        m = re.search(r"par\('\s*(i\([^()']*\))\s*/\s*([^'\s]+)\s*'\)", x["rest"])
        if x["analysis"] == "tran" and m and number(m.group(2)):
            out["deriv"] = {"signal": m.group(1), "div": number(m.group(2))}
            break
    tran = probe_signals(deck_text).get("tran", [])
    pulses = ["v(%s)" % t[1] for t in elements(deck_text) if t[0].startswith("v") and len(t) > 3 and any(k.startswith("pulse") for k in t[3:])]
    out["inputs"] = uniq(pulses)
    out["outputs"] = [s for s in tran if s.startswith("v(") and s not in pulses]
    return out


# ---------------------------------------------------------------- measures / errors
def read_meas(workdir, base):
    good, bad = {}, []
    found = False
    for ext in ("ma0", "ms0", "mt0"):
        f = Path(workdir) / (base + "." + ext)
        if f.exists():
            found = True
            g, b = sim.parse_measure_file(f)
            good.update({k: v for k, v in g.items() if math.isfinite(v)})
            bad += b
    return (good, sorted(set(bad))) if found else (None, [])


def compare_meas(new, orig):
    """Names whose re-simulated value differs from the original one by more than the print rounding (0.1 %)."""
    diff = []
    for k in sorted(set(new) | set(orig)):
        a, b = new.get(k), orig.get(k)
        if a is None or b is None or not math.isclose(a, b, rel_tol=1e-3, abs_tol=1e-15):
            diff.append({"name": k, "resim": a, "orig": b})
    return diff


def lis_errors(workdir, base):
    f = Path(workdir) / (base + ".lis")
    if not f.exists():
        return ["no .lis produced (HSPICE failed to start; license/VPN?)"]
    lines = f.read_text(errors="replace").splitlines()
    errs = []
    for i, ln in enumerate(lines):
        low = ln.lower()
        if "**error**" in low or "fatal" in low or "no license" in low or "unable to checkout" in low:
            errs.append(" ".join(x.strip() for x in lines[i:i + 2]).strip()[:300])
    return errs[:4]


# ---------------------------------------------------------------- running
def includes(text):
    return re.findall(r"(?im)^\s*\.inc(?:lude)?\s+['\"]?([^'\"\s]+)", text)


def prepare(src_dir, name):
    """(deck text, [(relative include name, bytes)]) of one deck; only reads."""
    src_dir = Path(src_dir).resolve()
    text = (src_dir / name).read_text(errors="replace")
    files, todo, seen = [], includes(text), set()
    while todo:
        inc = todo.pop(0)
        if inc in seen or Path(inc).is_absolute():
            continue
        seen.add(inc)
        f = (src_dir / inc).resolve()
        if ".." in Path(inc).parts or not f.is_file():
            continue
        data = f.read_bytes()
        files.append((inc, data))
        todo += includes(data.decode("utf-8", "replace"))
    return text, files


def cache_key(text, files):
    h = hashlib.sha1(text.encode("utf-8"))
    for name, data in sorted(files):
        h.update(name.encode("utf-8") + b"\0" + data)
    return h.hexdigest()


def simulate_one(wd, name, signals, run_fn):
    """Runs the already written wave deck wd/name and parses it."""
    base = name[:-3]
    rc = run_fn(wd, name)
    lis = Path(wd) / (base + ".lis")
    txt = lis.read_text(errors="replace") if lis.exists() else ""
    tables, errors = assemble_tables(parse_print_tables(txt), signals)
    meas, failed = read_meas(wd, base)
    hs = lis_errors(wd, base)
    if rc == -1:
        errors.insert(0, "HSPICE timed out")
    errors = hs + errors
    for t in tables.values():
        t["n_raw"] = len(t["rows"])
        t["rows"] = decimate(t["rows"])
    return {"tables": tables, "meas": meas or {}, "failed": failed, "errors": errors, "ok": not errors}


def run_waves(src_dir, deck_names, dest_root, run_fn):
    """Re-simulates copies of src_dir/<deck_names> in a new wave_* directory under dest_root.
    run_fn(workdir, deck_name) -> HSPICE return code. Returns ({deck name: result}, wave dir or None)."""
    src_dir = Path(src_dir)
    jobs, results, wd = [], OrderedDict(), None
    for name in deck_names:
        text, files = prepare(src_dir, name)
        wtext, signals = wave_deck(text), probe_signals(text)
        key = cache_key(wtext, files)
        with CACHE_LOCK:
            hit = CACHE.get(key)
        results[name] = {"text": text, "wave_text": wtext, "printed": signals, "key": key, "sim": hit}
        if hit is None and signals:
            if wd is None:
                Path(dest_root).mkdir(parents=True, exist_ok=True)
                wd = Path(tempfile.mkdtemp(prefix="wave_%s_" % time.strftime("%H%M%S"), dir=str(dest_root)))
            sub = wd / name[:-3]
            sub.mkdir()
            for inc, data in files:
                (sub / inc).parent.mkdir(parents=True, exist_ok=True)
                (sub / inc).write_bytes(data)
            (sub / name).write_text(wtext)
            jobs.append((name, sub, signals))
    if jobs:
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futs = [(n, pool.submit(simulate_one, sub, n, sig, run_fn)) for n, sub, sig in jobs]
            for n, f in futs:
                r = f.result()
                results[n]["sim"] = r
                if r["ok"]:
                    with CACHE_LOCK:
                        CACHE[results[n]["key"]] = r
                        while len(CACHE) > CACHE_MAX:
                            CACHE.popitem(last=False)
    out = OrderedDict()
    for name, r in results.items():
        s = r["sim"] or {"tables": {}, "meas": {}, "failed": [], "errors": ["nothing to print: the deck has no .meas signal"]}
        orig, orig_failed = read_meas(src_dir, name[:-3])
        diff = None if orig is None else compare_meas(s["meas"], orig)
        out[name] = {"deck": name, "printed": r["printed"], "tables": s["tables"], "meas": s["meas"], "meas_failed": s["failed"],
                     "meas_orig": orig, "meas_orig_failed": orig_failed,
                     "meas_match": None if orig is None else (not diff and s["failed"] == orig_failed), "meas_diff": diff or [],
                     "marks": marks(r["text"], s["meas"]), "meas_lines": meas_lines(r["text"]), "errors": s["errors"],
                     "text": r["text"][:20000], "wave_text": r["wave_text"][:20000]}
    return out, (str(wd) if wd else None)


def copy_source(dest_root, files):
    """New wave_* directory holding generated source files ({name: text}) so that run_waves can treat it as a source."""
    Path(dest_root).mkdir(parents=True, exist_ok=True)
    wd = Path(tempfile.mkdtemp(prefix="wave_src_", dir=str(dest_root)))
    for name, text in files.items():
        (wd / name).write_text(text)
    return wd


def remove(path):
    shutil.rmtree(str(path), ignore_errors=True)
