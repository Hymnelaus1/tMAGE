"""HSPICE koşusu ve çıktı okuma."""
import os
import fcntl
import json
import shutil
import re
import subprocess
import time
from pathlib import Path

ENV_SH = Path(__file__).resolve().parent.parent / "config" / "env.sh"


def hspice_env():
    env = dict(os.environ)
    for line in ENV_SH.read_text().splitlines():
        m = re.match(r"\s*export\s+(\w+)=(.*)", line)
        if m:
            val = m.group(2).strip().strip('"')
            val = re.sub(r"\$(\w+)|\$\{(\w+)\}", lambda x: env.get(x.group(1) or x.group(2), ""), val)
            env[m.group(1)] = val
    return env


def run_hspice(workdir, netlist, timeout=300):
    t0 = time.time()
    base = Path(netlist).stem
    workdir = Path(workdir)
    # One invocation owns this basename. Previous output is archived before reuse.
    with (workdir / (base + '.sim.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        history = workdir / 'sim_attempts' / base / str(time.time_ns())
        history.mkdir(parents=True)
        for path in workdir.glob(base + '.*'):
            if path.suffix not in ('.sp', '.lock', '.json') and path.is_file():
                previous = history / 'previous_outputs'
                previous.mkdir(exist_ok=True)
                shutil.move(str(path), str(previous / path.name))
        if (workdir / netlist).is_file():
            shutil.copy2(workdir / netlist, history / Path(netlist).name)
        try:
            p = subprocess.run(['hspice', '-i', netlist, '-o', base], cwd=workdir, env=hspice_env(), capture_output=True, text=True, timeout=timeout)
            out, rc = (p.stdout or '') + (p.stderr or ''), p.returncode
        except subprocess.TimeoutExpired:
            out, rc = f'TIMEOUT ({timeout} s)', -1
        except FileNotFoundError:
            out, rc = 'hspice command not found (check env.sh / installation)', -2
        if rc:
            for ext in ('ma0', 'mt0', 'ms0'):
                path = workdir / (base + '.' + ext)
                if path.exists():
                    shutil.move(str(path), str(history / ('failed_' + path.name)))
        result = {'rc': rc, 'stdout': out, 'ms': int((time.time() - t0) * 1000), 'base': base}
        (workdir / (base + '.sim.json')).write_text(json.dumps(result))
        for path in workdir.glob(base + '.*'):
            if path.is_file() and path.suffix != '.lock':
                shutil.copy2(path, history / path.name)
        return result


def parse_measure_file(path):
    """Parses one .mt0/.ma0/.ms0 file into ({name: value}, [failed names]).

    Layout: a header of measure names, then one row of values. A failed measure prints the token 'failed'
    in its own column, so values are matched to names by position (never by zipping the leading floats).
    """
    toks = []
    for ln in Path(path).read_text(errors="replace").splitlines():
        if ln.startswith(("$", ".")):
            continue
        toks += ln.split()

    def is_value(t):
        if t.lower() == "failed":
            return True
        try:
            float(t)
            return True
        except ValueError:
            return False

    k = 0
    while k < len(toks) and not is_value(toks[k]):
        k += 1
    names, vals = [t.lower() for t in toks[:k]], toks[k:k + k]
    good, bad = {}, []
    for n, v in zip(names, vals):
        if n in ("temper", "alter#"):
            continue
        if v.lower() == "failed":
            bad.append(n)
        else:
            good[n] = float(v)
    return good, bad


def read_measures(workdir, base, with_failed=False):
    """Reads measures from .mt0/.ma0/.ms0 as {name: value}. Failed measures are left out (never a fake number);
    with_failed=True also returns the list of failed measure names."""
    res, failed = {}, []
    for ext in ("mt0", "ma0", "ms0"):
        f = Path(workdir) / f"{base}.{ext}"
        if f.exists():
            g, b = parse_measure_file(f)
            res.update(g)
            failed += b
    return (res, failed) if with_failed else res


_MOS_COUNT = re.compile(r"#\s*mosfets\s*=\s*(\d+)", re.I)
_MOS_SUBCKT = re.compile(r"(?i)(mos|fet|nch|pch|^[np]\d)")


def deck_has_transistors(text, device_rx=None):
    """True when the deck text (DUT inline, no models) instantiates transistors: an M element, or an X line whose subckt name looks like a
    MOSFET wrapper (or matches the technology record's device regexes)."""
    for ln in text.splitlines():
        t = ln.split("$")[0].split()
        if not t or ln.lstrip().startswith(("*", ".", "+")):
            continue
        k = t[0][0].lower()
        if k == "m" and len(t) >= 6:
            return True
        if k == "x":
            nodes = [w for w in t[1:] if "=" not in w]
            if nodes and (_MOS_SUBCKT.search(nodes[-1]) or (device_rx and any(re.search(rx, nodes[-1], re.I) for rx in device_rx))):
                return True
    return False


def no_mosfet_problem(workdir, base, lis_text, device_rx=None):
    """S1 'no MOSFET' check: the .lis statistics say '# mosfets = 0' while the deck has transistors. Typical cause: model files written for
    another simulator (e.g. IHP ngspice/OSDI models) that HSPICE reads without an error but turns into no device. Returns the message or ''."""
    counts = [int(x) for x in _MOS_COUNT.findall(lis_text)]
    if not counts or max(counts) != 0:
        return ""
    sp = Path(workdir) / (base + ".sp")
    if not sp.exists() or not deck_has_transistors(sp.read_text(errors="replace"), device_rx):
        return ""
    return ("no MOSFET: the HSPICE output shows '# mosfets = 0' although the netlist instantiates transistors, so every result would come from "
            "leakage paths, not from the circuit. The model files probably are not in HSPICE format (e.g. models written for ngspice/OSDI): "
            "use an HSPICE-converted copy of the PDK and set it in the technology record (config/tech/<id>.json).")


def lis_problems(workdir, base, device_rx=None):
    f = Path(workdir) / f"{base}.lis"
    if not f.exists():
        return {"errors": ["output (.lis) was not created"], "warnings": [], "license": ""}
    status = Path(workdir) / (base + ".sim.json")
    failure = []
    if status.exists():
        result = json.loads(status.read_text())
        if result.get("rc"):
            failure = [f"HSPICE exited with code {result['rc']}: {result.get('stdout', '')[-500:]}"]
    txt = f.read_text(errors="replace")
    errs = [l.strip() for l in txt.splitlines() if "**error**" in l.lower() or "fatal" in l.lower()][:12]
    warns = [l.strip() for l in txt.splitlines() if "**warning**" in l.lower()][:8]
    lic = next((l.strip() for l in txt.splitlines() if "FLOATING license" in l), "")
    nomos = no_mosfet_problem(workdir, base, txt, device_rx)
    if nomos:
        errs = errs + [nomos]
    return {"errors": failure + errs, "warnings": warns, "license": lic}
