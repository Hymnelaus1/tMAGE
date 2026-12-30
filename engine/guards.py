"""R1 guards (docs/57): plan validators that do not trust the HSPICE 'region' flag and do not trust a single operating point.

(a) saturation by margin: every MOS of the DUT needs |Vds| - |Vdsat| >= MARGIN_MIN (50 mV) at the test's DC operating point.
    Vds and Vdsat are read from the .op table of the deck itself (lx3 / lv10 of the element template), not from the region text.
(b) gain plateau (ac_loop on tso/fco only): the open-loop gain at the planned vcm is compared with a 5-point probe vcm +- 20, +- 40 mV
    (script-computed, clipped to the card's saturated tracking range auto.vcm_track_range); the plan is rejected when its gain is more
    than PLATEAU_DB below the best probe point whose devices are all saturated by the margin of (a).
Pure functions here; engine/agent.py runs the probe decks and calls them.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from score_golden import parse_op  # noqa: E402  (read-only use: the .lis operating-point parser)
import mospath  # noqa: E402  (device key of a table entry, S2)

import devclass  # noqa: E402  (stdlib only: the margin constants shared with the card VCM search, S3d-b)

MARGIN_MIN = devclass.MARGIN_ACTIVE   # V: |Vds| - |Vdsat| must be at least this for every signal-path MOS (active value, blocks). Method: Gray, Hurst, Lewis, Meyer 4e Ch.6 Problem 6.20 p.483 (Vds margin over overdrive); 50 mV appears in Razavi, Design of Analog CMOS ICs 2e Ch.3 Problem 3.23(a) p.96 ("Choose Vb such that M1 is 50 mV away from the triode region"); the value: deneysel.
MARGIN_GRAY = devclass.MARGIN_WARN    # V: warning level, Gray, Hurst, Lewis, Meyer 4e printed p.483 (100 mV); WARN only, never FAIL
PLATEAU_DB = 3.0            # dB below the probe maximum
PROBE_OFFSETS = (-0.040, -0.020, 0.0, 0.020, 0.040)   # V around the planned vcm


def margins(lis_text, mos_paths=None, swapped=None, stacks=None):
    """{device: margin_V} (worst copy of each device) from the first .op mosfet table of a .lis; {} if there is none.
    mos_paths: the card's {device: path below the DUT} (wrapper technologies, S2): devices are then keyed by the DUT-level name
    (`xm2` for `xdut.xm2.m0`), else by the element name as before.
    margin = sign(Vdsat)*Vds - |Vdsat|: positive when the device is in saturation, negative in triode or with reversed Vds.
    stacks (v5.5, card auto.stacks, devclass.find_stacks): series chains of one-gate units are one long transistor; each chain is reported once,
    by its drain-end unit (largest Vds), the units in between are left out.
    Source: Gray, Hurst, Lewis, Meyer 4e, Ch.2 Problem 2.18 p.166 Fig. 2.79 (two series MOS transistors with identical W are one transistor of length L1+L2; body effect and channel-length modulation ignored in the book); drain-end saturation = pinch-off at the drain end of the long channel."""
    out = {}
    vds_of = {}
    if mos_paths:
        items = [((copy, key), d) for copy, key, d in mospath.keyed(lis_text, mos_paths)]
    else:
        items = list(parse_op(lis_text or "").items())
    for (inst, name), d in items:
        vds, vdsat = d.get("vds"), d.get("vdsat")
        if vds is None or vdsat is None:
            continue
        s = 1.0 if vdsat >= 0 else -1.0
        key = str(name).lower() if mos_paths else mospath.dev_key(inst, name)
        if swapped and key in swapped:   # S3d-a: drain and source listed the wrong way round: reverse-mode device, Vds' = -Vds
            vds = -vds
        m = s * vds - abs(vdsat)
        out[key] = min(out.get(key, m), m)
        vds_of[key] = min(vds_of.get(key, vds), vds)
    for st in stacks or []:
        mem = [str(x).lower() for x in st if str(x).lower() in out]
        if len(mem) >= 2:
            rep = max(mem, key=lambda x: vds_of[x])
            for x in mem:
                if x != rep:
                    del out[x]
    return out


def split_by_class(marg, classes):
    """S3d-a: (signal_margins, other_margins). classes = {device: 'signal'|'bias'|'dummy'} (card auto.device_classes). A device the map does not know
    counts as signal (the old rule), and an empty map keeps every device in the signal set."""
    if not classes:
        return dict(marg), {}
    cl = {str(k).lower(): v for k, v in classes.items()}
    sig, other = {}, {}
    for n, m in marg.items():
        (sig if cl.get(str(n).lower(), "signal") == "signal" else other)[n] = m
    return sig, other


def other_report(other, classes):
    """Information about bias-chain / dummy devices: per class the margins (mV) and the names below 50 / 100 mV. Never blocks."""
    cl = {str(k).lower(): v for k, v in (classes or {}).items()}
    rep = {}
    for n, m in other.items():
        c = cl.get(str(n).lower(), "bias")
        r = rep.setdefault(c, {"margins_mV": {}, "below_50mV": [], "below_100mV": []})
        r["margins_mV"][n] = round(m * 1e3, 1)
        if m < MARGIN_MIN:
            r["below_50mV"].append(n)
        if m < MARGIN_GRAY:
            r["below_100mV"].append(n)
    return rep


def gray_below(marg):
    """Signal-path devices below the 100 mV margin of Gray 4e p.483 (information next to the active 50 mV rule)."""
    return sorted(n for n, m in marg.items() if m < MARGIN_GRAY)


def margin_warnings(marg):
    """S3d-b: one WARN text per signal-path device with MARGIN_MIN <= margin < MARGIN_GRAY (50 to 100 mV). Never a failure. Cites the source of the 100 mV level."""
    near = sorted((m, n) for n, m in marg.items() if MARGIN_MIN <= m < MARGIN_GRAY)
    return [f"WARN device {n} margin {m * 1e3:.0f} mV is between {MARGIN_MIN * 1e3:.0f} and {MARGIN_GRAY * 1e3:.0f} mV: saturated, but under the "
            f"{MARGIN_GRAY * 1e3:.0f} mV margin of Gray, Hurst, Lewis, Meyer 4e p.483 (warning only)" for m, n in near]


_THIN_RX = re.compile(r"(?:WARN device|signal device) \S+ margin \d+(?:\.\d+)? mV")   # a minus sign does not match \d: negative margins are never "thin"


def thin_positive(text):
    """v5.9 P6: True for a margin line about a device that is saturated (margin >= 0) but thin. The report calls it information, not a fault."""
    return bool(_THIN_RX.search(str(text)))


def is_margin_line(text):
    return str(text).startswith(("WARN device", "signal device"))


def margin_step_warnings(allm, relax=None):
    """v5.7: one WARN per signal device under MARGIN_MIN at a slew step level (worst level), not blocking. allm = {level: (input_V, {device: margin_V})}.
    50 mV is deneysel; Gray, Hurst, Lewis, Meyer 4e p.483 (100 mV level) is the cited neighbour. With relax, 0 <= margin is left to margin_relaxed_warnings."""
    worst_at = {}
    for tag, (v, marg) in allm.items():
        for n, m in marg.items():
            if n not in worst_at or m < worst_at[n][0]:
                worst_at[n] = (m, tag, v)
    low = sorted((m, n, tag, v) for n, (m, tag, v) in worst_at.items() if m < MARGIN_MIN and not (relax and m >= 0))
    return [f"WARN device {n} margin {m * 1e3:.0f} mV < {MARGIN_MIN * 1e3:.0f} mV at step level {tag}={v:g} V (not blocking; {MARGIN_MIN * 1e3:.0f} mV is deneysel, "
            f"Gray, Hurst, Lewis, Meyer 4e p.483 gives the {MARGIN_GRAY * 1e3:.0f} mV level)" for m, n, tag, v in low]


def relax_record(auto):
    """S3d-c: the card's margin_vcm record when it says no VCM gives every signal device MARGIN_ACTIVE (how == "none" with a best margin), else None.
    Cards without the record (forced / golden) and cards that found a >= 50 mV VCM return None: no relaxation."""
    mv = (auto or {}).get("margin_vcm")
    if mv and mv.get("how") == "none" and mv.get("best_worst_margin_mV") is not None and mv.get("best_vcm") is not None:
        return mv
    return None


def margin_relaxed_warnings(marg, relax):
    """S3d-c: WARN texts for signal devices with 0 <= margin < MARGIN_MIN when relax (relax_record) is set; [] otherwise. A negative margin is not listed."""
    if not relax:
        return []
    low = sorted((m, n) for n, m in marg.items() if 0 <= m < MARGIN_MIN)
    return [f"signal device {n} margin {m * 1e3:.0f} mV < {MARGIN_MIN * 1e3:.0f} mV; no VCM reaches {MARGIN_MIN * 1e3:.0f} mV for this circuit "
            f"(best {relax['best_worst_margin_mV']:g} mV at VCM {relax['best_vcm']:g} V, card search); measured, check this device" for m, n in low]


def margin_problems(marg, relax=None):
    """One problem string per device below the margin, worst first (at most 4 are listed, the rest is counted).
    relax (S3d-c, relax_record): devices with 0 <= margin < MARGIN_MIN are not problems (see margin_relaxed_warnings); negative margins stay."""
    bad = sorted((m, n) for n, m in marg.items() if m < MARGIN_MIN and not (relax and m >= 0))
    msgs = [f"device {n} margin {m * 1e3:.0f} mV < {MARGIN_MIN * 1e3:.0f} mV (|Vds|-|Vdsat| at this DC point; the device is not safely saturated)"
            for m, n in bad[:4]]
    if len(bad) > 4:
        msgs.append(f"{len(bad) - 4} more devices below the {MARGIN_MIN * 1e3:.0f} mV margin")
    return msgs


def worst(marg):
    """(device, margin_V) of the smallest margin, or (None, None)."""
    if not marg:
        return None, None
    m, n = min((m, n) for n, m in marg.items())
    return n, m


def probe_points(vcm, card):
    """The vcm values of the 5-point probe: planned vcm + offsets, each clipped to the card's saturated tracking range
    (auto.vcm_track_range, else the input range), duplicates removed. The planned value itself is never clipped."""
    lo, hi = (card.get("auto") or {}).get("vcm_track_range") or card.get("icmr") or (None, None)
    pts = []
    for o in PROBE_OFFSETS:
        v = vcm + o
        if o != 0.0 and lo is not None and hi is not None:
            v = min(max(v, lo), hi)
        v = round(v, 4)
        if v not in pts:
            pts.append(v)
    return pts


def plateau_problem(probe, vcm_plan):
    """probe = [{vcm, gain, margin_mV, saturated}] (the planned point included). Returns (problem or None, best point or None)."""
    sat = [p for p in probe if p.get("saturated") and p.get("gain") is not None]
    me = next((p for p in probe if abs(p["vcm"] - round(vcm_plan, 4)) < 1e-9), None)
    if not sat or me is None or me.get("gain") is None:
        return None, None
    best = max(sat, key=lambda p: p["gain"])
    d = best["gain"] - me["gain"]
    if d > PLATEAU_DB:
        return (f"gain plateau check: the planned vcm {vcm_plan:.3f} V gives {me['gain']:.1f} dB, {d:.1f} dB below the best saturated probe point "
                f"({best['gain']:.1f} dB at vcm {best['vcm']:.3f} V; limit {PLATEAU_DB:g} dB); probe " +
                ", ".join(f"{p['vcm']:.3f} V: {p['gain']:.1f} dB" + ("" if p.get("saturated") else " (not saturated)") for p in probe if p.get("gain") is not None)), best
    return None, best
