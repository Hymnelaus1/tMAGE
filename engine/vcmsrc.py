"""v5.8 VCM: where the common-mode voltage comes from, and how much the AC results depend on it.

Layer 1: read the VCM from the designer's testbench or spec file (script parser only, never the LLM).
Layer 2: when the script chose the VCM itself (vcm_source script_icmr_*), repeat the AC decks at VCM +-25 mV and +-50 mV and report the band.
Sources: ICMR definition, Allen & Holberg 2e Sec. 5.2 p.186; DC-feedback bench, Allen & Holberg 2e Sec. 6.6 p.311 Fig. 6.6-2.
"""
import re
from pathlib import Path

from detdecks import _num

# ---------------------------------------------------------------- layer 1: testbench / spec parser
VCM_NAMES = ("vcm", "vicm", "vcmi", "vin_cm", "vcm_in")
GROUND = ("0", "gnd", "gnd!")
_SPEC_RE = re.compile(r"(?i)\b(?:vcm|vicm|input[ _-]common[ _-]mode(?:[ _-](?:voltage|level))?)\b\s*[=:]\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)\s*(mv|m|v)?(?![\w.])")


def _lines(text):
    """[(line number, logical line, original first line)]: comments removed, '+' continuation lines joined."""
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = re.split(r"\$|;", raw, maxsplit=1)[0].strip()
        if not s or s.startswith("*"):
            continue
        if s.startswith("+") and out:
            out[-1][1] += " " + s[1:].strip()
        else:
            out.append([n, s, raw.strip()])
    return out


def _params(lines):
    """{name: (value, line number, line)} of the numeric .param definitions."""
    out = {}
    for n, s, raw in lines:
        if s.lower().startswith(".param"):
            for k, v in re.findall(r"([\w.]+)\s*=\s*['{]?\s*([\w.+-]+)\s*['}]?", s[6:]):
                val = _num(v)
                if val is None and v.lower() in out:
                    val = out[v.lower()][0]
                if val is not None:
                    out[k.lower()] = (val, n, raw)
    return out


def _value(tok, params):
    t = tok.strip("'{}").lower()
    return params[t][0] if t in params else _num(t)


def _dc_sources(lines, params):
    """[(name, n+, n-, dc volts, line number, line)] of the V sources that state a DC value."""
    out = []
    for n, s, raw in lines:
        t = s.lower().replace("=", " ").split()
        if len(t) < 4 or t[0][0] != "v":
            continue
        rest = t[3:]
        if "dc" in rest[:-1]:
            tok = rest[rest.index("dc") + 1]
        else:
            tok = rest[0]
        v = _value(tok, params)
        if v is not None:
            out.append((t[0], t[1], t[2], v, n, raw))
    return out


def _node_voltage(node, sources, seen):
    """DC voltage of a node through a chain of V sources to ground: (volts, [(line number, line)]) or None."""
    if node in GROUND:
        return 0.0, []
    seen = seen | {node}
    for _, p, m, v, n, raw in sources:
        other, sign = (m, 1) if p == node else (p, -1) if m == node else (None, 0)
        if other is None or other in seen:
            continue
        got = _node_voltage(other, sources, seen)
        if got:
            return got[0] + sign * v, [(n, raw)] + got[1]
    return None


def parse_vcm(text, pos_pin=None, ports=None, subckt=None):
    """The input common-mode voltage stated in a testbench or spec text, or None:
    {"value": volts, "how": ..., "line": number, "text": line}. Order: DC source on the non-inverting input pin, .param vcm=,
    common-mode source (vcm*/vicm* to ground), spec key line ("VCM = 0.4 V")."""
    lines = _lines(text)
    params = _params(lines)
    src = _dc_sources(lines, params)
    if pos_pin and ports and subckt:
        low = [p.lower() for p in ports]
        for n, s, raw in lines:
            t = [x for x in s.lower().split() if "=" not in x]
            if len(t) == len(low) + 2 and t[0][0] == "x" and t[-1] == subckt.lower() and pos_pin.lower() in low:
                got = _node_voltage(t[1 + low.index(pos_pin.lower())], src, set())
                if got and got[1]:
                    return dict(value=round(got[0], 9), how="DC source on the non-inverting input pin %s" % pos_pin, line=got[1][0][0],
                                text=" ; ".join("line %d: %s" % x for x in got[1]))
    for name in VCM_NAMES:
        if name in params:
            v, n, raw = params[name]
            return dict(value=v, how=".param %s" % name, line=n, text="line %d: %s" % (n, raw))
    for name, p, m, v, n, raw in src:
        if name.startswith(("vcm", "vicm")) and m in GROUND:
            return dict(value=v, how="common-mode source %s" % name, line=n, text="line %d: %s" % (n, raw))
    for n, raw in enumerate(text.splitlines(), 1):
        m = _SPEC_RE.search(raw)
        if m:
            v = float(m.group(1)) * (1e-3 if (m.group(2) or "").lower() in ("mv", "m") else 1.0)
            return dict(value=v, how="spec line", line=n, text="line %d: %s" % (n, raw.strip()))
    return None


def load(job_value, dirs):
    """A job field designer_tb / spec: inline text (contains a newline) or a file path (absolute, or relative to one of `dirs`) -> (name, text)."""
    s = str(job_value)
    if "\n" in s:
        return "inline text", s
    for p in [Path(s)] + [Path(d) / s for d in dirs if d]:
        if p.is_file():
            return p.name, p.read_text(errors="replace")
    raise FileNotFoundError(s)


# ---------------------------------------------------------------- layer 2: VCM sensitivity band
# deneysel: the +-50 mV span (with a +-25 mV midpoint) has no book source; it covers the 30-40 mV gap seen between the ICMR midpoint and the designer VCM (runs/v57/vcm_study)
OFFSETS_V = (-0.050, -0.025, 0.025, 0.050)
BAND_METRICS = (("gain", "ac_loop"), ("bw", "ac_loop"), ("cmrr", "cmrr"), ("psrr", "psrr"))
# tolerances when neither the card nor the technology record states one: held-out tolerances of runs/unseen3/PREREG.md Section 8 (gain 3 dB, CMRR/PSRR 6 dB);
# that table has no bandwidth row: the UGF value (20 %) is used for bw (deneysel)
DEFAULT_TOL = {"gain": {"abs": 3.0}, "bw": {"rel": 0.20}, "cmrr": {"abs": 6.0}, "psrr": {"abs": 6.0}}
_VCM_LINE = re.compile(r"(?im)^(vcm_\w+\s+cm_\w+\s+0\s+(?:dc\s+)?)(\S+)")


def tolerance(card, tech_rec, metric, value):
    """(tolerance in the metric's unit, source text)."""
    for src, tab in (("circuit card", (card.get("metrics") or {}).get(metric)), ("technology record", ((tech_rec or {}).get("tolerances") or {}).get(metric))):
        t = (tab or {}).get("tol", tab) if isinstance(tab, dict) else None
        if t and ("abs" in t or "rel" in t):
            return (t["abs"] if "abs" in t else t["rel"] * abs(value)), src
    t = DEFAULT_TOL[metric]
    return (t["abs"] if "abs" in t else t["rel"] * abs(value)), "held-out tolerance (runs/unseen3/PREREG.md Section 8)" + (", UGF value used, deneysel" if metric == "bw" else "")


def points(vcm, icmr):
    """The extra VCM values: vcm + offsets, clipped to the ICMR; duplicates and the chosen VCM itself are dropped."""
    lo, hi = icmr or (vcm - 0.05, vcm + 0.05)
    out = []
    for d in OFFSETS_V:
        v = round(min(max(vcm + d, lo), hi), 4)
        if abs(v - vcm) > 1e-6 and v not in out:
            out.append(v)
    return sorted(out)


def band(pl, wd, tests):
    """Re-runs the winner's ac_loop / cmrr / psrr decks (wd/<test>_agent.sp) with only the vcm_* source values changed.
    -> {"vcm", "icmr", "vcm_source", "points", "metrics": {name: {value, min, max, tol, tol_source, vcm_sensitive, at}}} or None."""
    import sim
    card = pl.card
    decks = {}
    for metric, tid in BAND_METRICS:
        f = Path(wd) / (tid + "_agent.sp")
        if (tests.get(tid) or {}).get("measures", {}).get(metric) is not None and f.exists():
            decks[tid] = f.read_text()
    if not decks:
        return None
    first = _VCM_LINE.search(next(iter(decks.values())))
    if not first:
        return None
    vcm = float(first.group(2))
    pts = points(vcm, card.get("icmr"))
    cache, got = {}, {}   # identical deck bodies (cmrr and psrr) are simulated once
    for tid, text in decks.items():
        for v in pts:
            new = _VCM_LINE.sub(lambda m: m.group(1) + "%.6g" % v, text)
            key = "\n".join(x for x in new.splitlines() if x.strip() and not x.startswith("*"))
            if key not in cache:
                name = "vcmband_%s_%d" % (tid, round(v * 1000))
                (Path(wd) / (name + ".sp")).write_text(new)
                r = sim.run_hspice(wd, name + ".sp")
                if "Unable to checkout" in r["stdout"]:
                    from pipeline import LicenseError
                    raise LicenseError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
                errs = sim.lis_problems(wd, name)["errors"]
                cache[key] = {} if errs else sim.read_measures(wd, name)
            got[(tid, v)] = cache[key]
    metrics = {}
    for metric, tid in BAND_METRICS:
        if tid not in decks:
            continue
        value = tests[tid]["measures"][metric]
        at = {"%g" % v: got[(tid, v)].get(metric) for v in pts}
        vals = [value] + [x for x in at.values() if x is not None]
        tol, src = tolerance(card, pl.tech_rec, metric, value)
        metrics[metric] = dict(value=value, min=min(vals), max=max(vals), tol=tol, tol_source=src, at=at,
                               vcm_sensitive=bool(max(vals) - min(vals) > tol), not_measured=sum(1 for x in at.values() if x is None))
    return dict(vcm=vcm, icmr=card.get("icmr"), vcm_source=card.get("vcm_source"), points=pts, metrics=metrics,
                source="ICMR: Allen & Holberg 2e Sec. 5.2 p.186; DC-feedback bench: Sec. 6.6 p.311 Fig. 6.6-2; the +-50 mV span is empirical")


# ---------------------------------------------------------------- report text
_UNIT = {"gain": "dB", "cmrr": "dB", "psrr": "dB", "bw": "Hz"}
_NAME = {"gain": "Gain", "bw": "Bandwidth", "cmrr": "CMRR", "psrr": "PSRR"}


def report_rows(rec):
    """Plain dict for report.py: table rows and the warning lines of the VCM-sensitive metrics."""
    rows, warns = [], []
    for k, m in rec["metrics"].items():
        u = _UNIT[k]
        rows.append([_NAME[k], "%.4g %s" % (m["value"], u), "%.4g .. %.4g %s" % (m["min"], m["max"], u), "%.3g %s" % (m["tol"], u),
                     ("yes" if m["vcm_sensitive"] else "no") + (" (%d point(s) not measured)" % m["not_measured"] if m["not_measured"] else "")])
        if m["vcm_sensitive"]:
            warns.append("VCM not given (fallback). VCM-sensitive: %s at VCM %g V is %.4g %s; range %.4g..%.4g %s over ±50 mV; give the designer VCM." % (
                _NAME[k], rec["vcm"], m["value"], u, m["min"], m["max"], u))
    head = ("VCM not given (fallback): the VCM is a required user input. The script chose VCM %g V (%s), so the AC decks were repeated at %s V (±25 and ±50 mV, clipped to the ICMR %s V). %s." % (
        rec["vcm"], rec["vcm_source"], ", ".join("%g" % v for v in rec["points"]), rec["icmr"], rec["source"]))
    return dict(intro=head, rows=rows, warnings=warns)
