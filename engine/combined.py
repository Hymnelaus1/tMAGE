"""One testbench file for all six method tests (agent-mode metrics), with a fixed, numbered layout.

    0 header   1 library   2 DUT subcircuit   3 common supplies and bias
    4 TB1  AC: three DUT copies D (differential), C (common mode), S (supply)  -> gain bw ugf pm cmrr psrr power
    5 TB2  slew: unity-gain follower with PULSE                                -> slewrate
    6 TB3  offset: unity-gain follower with a DC sweep                         -> vos
    7 analyses (.op .ac .dc .tran)   8 measurements, grouped like the TB sections

The DUT, library and common sources appear once; the six separate decks repeat them. Element lines and .meas statements come
from engine/methods.py, so the numbers are the same quantities as in the separate decks. Constraint: one common VCM, load and
servo setting for the whole file; one failing analysis can take the file down, so the agent loop still uses separate decks.
"""
import re

import methods as M


def _elements(body, skip=()):
    return [ln for ln in body.splitlines() if ln.strip() and not ln.startswith(("*", ".")) and ln.split()[0].lower() not in skip]


def _meas(meas, rename=()):
    out = []
    for ln in meas.splitlines():
        if ln.startswith(".meas"):
            for a, b in rename:
                ln = re.sub(a, b, ln)
            out.append(ln)
    return out


def build(card, subckt, params=None):
    """-> dict of sections for one combined deck; params are the shared method parameters (missing ones take the suggestion)."""
    params = dict(params or {})
    built = {t: M.build(t, card, subckt, params) for t in ("ac_loop", "cmrr", "tran_slew", "offset", "power_area")}
    p = built["cmrr"][1]
    rej, slew, off = (built[t][0][0] for t in ("cmrr", "tran_slew", "offset"))
    common = [ln for ln in _elements(rej) if ln.split()[0].lower().startswith(("vss", "vb_", "ib_"))]
    names = {ln.split()[0].lower() for ln in common}
    tb1 = _elements(rej, skip=names)
    tb2 = _elements(slew, skip=names)
    follower = (("vin vin 0", "vin_os vin_os 0"), (r"\bxdut\b", "xos"), (r"\bcl_dut out\b", "cl_os out_os"), (r"\bout vin out\b", "out_os vin_os out_os"))
    tb3 = []
    for ln in _elements(off, skip=names | {"vdd"}):  # the follower supply vdd is already in TB2
        for a, b in follower:
            ln = re.sub(a, b, ln)
        ln = re.sub(r"(?<![\w])out(?![\w])", "out_os", ln)
        ln = re.sub(r"(?<![\w])vin(?![\w])", "vin_os", ln)
        tb3.append(ln)
    dc = next(ln for ln in off.splitlines() if ln.startswith(".dc")).replace(".dc vin ", ".dc vin_os ")
    tran = next(ln for ln in slew.splitlines() if ln.startswith(".tran"))
    off_ren = ((r"v\(out\)", "v(out_os)"), (r"v\(vin\)", "v(vin_os)"))
    power = [ln for ln in _meas(built["power_area"][0][1]) if " vout_dc " not in ln]  # at=VCM is on the offset sweep axis; copy D is constant there
    return {"params": p, "common": common, "tb1": tb1, "tb2": tb2, "tb3": tb3,
            "analyses": [".op", ".ac dec 20 1 10g", dc, tran],
            "meas": [("TB1 gain, bandwidth, UGF, phase margin (copy D)", _meas(built["ac_loop"][0][1])),
                     ("TB1 CMRR and PSRR (copies D, C, S)", _meas(built["cmrr"][0][1])),
                     ("TB1 supply power (copy D)", power),
                     ("TB2 slew rate", _meas(slew and built["tran_slew"][0][1])),
                     ("TB3 offset voltage", _meas(built["offset"][0][1], off_ren))]}


def render(card, subckt, lib, dut, params=None, title="all"):
    s = build(card, subckt, params)
    p = s["params"]
    L = [f"* tMAGE combined testbench: {title}", f"** shared parameters: vcm={p['vcm']:g} V, cl={p['cl']:g} F, flo={p['flo']:g} Hz, servo={p['servo']}",
         "", "** 1 Library", lib.strip(), "", "** 2 Subcircuit Definition", dut.strip(), "", "** 3 Common supplies and bias"] + s["common"]
    for head, key in (("** 4 TB1 AC copies: D differential, C common mode, S supply", "tb1"),
                      ("** 5 TB2 slew rate: unity-gain follower, pulse", "tb2"), ("** 6 TB3 offset: unity-gain follower, DC sweep", "tb3")):
        L += ["", head] + s[key]
    L += ["", "** 7 Analyses"] + s["analyses"] + ["", "** 8 Measurements"]
    for head, lines in s["meas"]:
        L += ["* " + head] + lines
    return "\n".join(L + ["", ".end", ""])
