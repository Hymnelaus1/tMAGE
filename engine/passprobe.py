"""M-19: value of a PDK passive instance (MIM cap, poly resistor, MOS cap, spiral inductor ...), measured by HSPICE.

A circuit that instantiates `XCC n2 nz mim_2p0fF c_width=16.8u c_length=16.8u m=1` has no C element the topology classifier could see. The
instance is read as an element of the kind the technology record gives (config/tech/<id>.json passive_models: kind, terminals); its value is
NOT a formula of the PDK parameters but what HSPICE reports for the real PDK subckt at the run corner and temperature: a tiny AC deck with the
device alone between a 1 V AC source and node 0 (extra pins, e.g. the body of a poly resistor, on node 0). The deck of the circuit itself still
instantiates the real PDK subckt; the measured value is only used for the card, the topology and the slew limit.

  C = Im(Y) / (2 pi f),  R = 1 / Re(Y),  L = Im(Z) / (2 pi f)     Y = I / V of the device (admittance), Z = 1 / Y
"""
import math
import os
import re

import tech as techmod

# Probe frequencies (Hz). "empirical": the PDK passive models are quasi-static (value independent of frequency up to far above this), so the
# frequency only has to make the wanted part of the admittance large against HSPICE's numerical floor (gmin 1e-12 S): a 1 fF capacitor gives
# Im(Y) = 6e-9 S at 1 MHz (the 1 kHz value would sit at 6e-12 S, in the gmin noise); a resistor is read where its own parasitic capacitances
# (fF) are still negligible against 1/R, so 1 kHz.
F_PROBE = {"C": 1e6, "L": 1e6, "R": 1e3}
KIND_TEXT = {"C": "capacitance", "R": "resistance", "L": "inductance"}


class PassiveProbeError(Exception):
    """Message in the Problem / Cause / Options form."""


def _problem(model, cause, rec):
    return PassiveProbeError(
        "Problem: the value of the PDK passive '%s' could not be measured by HSPICE. Cause: %s. Options: (1) check that HSPICE and its licence are "
        "available (VPN) and re-run; (2) check that the PDK file that defines '%s' loads for this corner (config/tech/%s.json passive_models); "
        "(3) check the instance parameters (width, length, m) against the PDK model's valid range; (4) replace the instance by an ideal R/C in the "
        "netlist yourself, knowing that the PDK's parasitics and temperature/corner dependence are then not simulated."
        % (model, cause, model, (rec or {}).get("id")))


def probe_deck(rec, corner, pdk, temp, p):
    """(deck text, frequency) for one passive dict of cardgen.flatten (pdk_model, pdk_params, pdk_pins, kind)."""
    kind = p["kind"].upper()
    f = F_PROBE[kind]
    # terminal positions: terminal 0 on the source node, terminal 1 on node 0, every other pin on node 0
    nodes = ["0"] * p["pdk_pins"]
    t0, t1 = p["pdk_terminals"]
    nodes[t0] = "a"
    nodes[t1] = "0"
    inst = "Xp " + " ".join(nodes) + " " + p["pdk_model"] + "".join(" %s=%s" % (k, v) for k, v in sorted(p["pdk_params"].items()))
    head = techmod.deck_header(rec, corner, inst + "\n", pdk, temp=temp)
    deck = ("* tMAGE M-19 passive probe: %s\n%s%s\nVp a 0 dc 0 ac 1\n.ac lin 1 %g %g\n"
            ".meas ac yre find par('-ir(vp)') at=%g\n.meas ac yim find par('-ii(vp)') at=%g\n.end\n"
            % (p["pdk_model"], head, inst, f, f, f, f))
    return deck, f


def _key(rec, corner, temp, p):
    return (rec.get("id"), corner, round(float(temp), 6), p["kind"], p["pdk_model"], tuple(sorted(p["pdk_params"].items())), p["pdk_pins"],
            tuple(p["pdk_terminals"]))


def measure(rec, corner, pdk, temp, p, work, cache, runner):
    """Measured value (F, ohm or H) of one PDK passive; `cache` (dict, one per run) keeps the result per distinct (model, parameters).
    `runner(work, tag, deck, check_mos=False)` is cardgen.run_hspice. Raises PassiveProbeError."""
    key = _key(rec, corner, temp, p)
    if key in cache:
        return cache[key]
    deck, f = probe_deck(rec, corner, pdk, temp, p)
    tag = "pprobe_%d" % len(cache)
    try:
        lis = runner(work, tag, deck, check_mos=False)
    except Exception as e:
        raise _problem(p["pdk_model"], "HSPICE did not run the probe deck (%s)" % e, rec)
    errs = [l.strip() for l in lis.splitlines() if "**error**" in l.lower()][:3]
    mt = os.path.join(work, tag + ".ma0")
    meas = {}
    if os.path.exists(mt):
        import cardgen
        meas = cardgen.parse_meas_file(mt)
    yre, yim = meas.get("yre"), meas.get("yim")
    if errs or yre is None or yim is None or yre != yre or yim != yim:
        raise _problem(p["pdk_model"], "the probe deck gave no admittance (%s)" % ("; ".join(errs) or "no .meas result in %s.ma0" % tag), rec)
    w = 2 * math.pi * f
    kind = p["kind"].upper()
    if kind == "C":
        val = yim / w
    elif kind == "R":
        val = 1.0 / yre if yre > 0 else float("nan")
    else:
        y = complex(yre, yim)
        val = (1.0 / y).imag / w if abs(y) > 0 else float("nan")
    if not (val == val) or val <= 0 or val in (float("inf"),):
        raise _problem(p["pdk_model"], "the measured %s is %g (not a positive number; Y = %g + j%g S at %g Hz)" % (KIND_TEXT[kind], val, yre, yim, f), rec)
    cache[key] = val
    return val


_UNIT = {"C": ("F", "fF", 1e15), "R": ("ohm", "ohm", 1.0), "L": ("H", "nH", 1e9)}


def describe(p, val):
    """'Cc = 564 fF (PDK model mim_2p0fF, measured by HSPICE)' style text ('XCC: ...' with the instance name)."""
    kind = p["kind"].upper()
    if kind == "R":
        s = ("%.4g kohm" % (val / 1e3)) if val >= 1e3 else ("%.4g ohm" % val)
    else:
        _, u, sc = _UNIT[kind]
        s = "%.4g %s" % (val * sc, u)
    return "%s = %s (PDK model %s, measured by HSPICE)" % (p["name"], s, p["pdk_model"])
