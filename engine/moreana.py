"""Additional analyses (v5.9a), OFF by default, informational only, never graded, never stop a run. The script computes every number; no LLM.

Request: job.json / context.json "analyses_extra": ["noise", "swing", "rejection", "closed_loop", "settling"] (or "all"), or env TMAGE_ANALYSES="rejection,settling".
User inputs (optional): "settle_error_pct" (default 1), "settle_step_v": a number (step height, centred on VCM) or [low, high] (input levels in V).

rejection    CMRR, PSRR+ and PSRR- against frequency: the SAME deck as the run's cmrr / psrr test (same bench, VCM, DC point), extra .meas lines only.
             CMRR = Ad/Acm (A&H 2e Sec. 5.2 Eq. 5.2-28 p.191), PSRR = Ad/Asupply (A&H 2e Sec. 6.4 Eq. 6.4-1 p.287; Gray, Hurst, Lewis, Meyer 4e p.422 Eqs. 6.49-6.51).
closed_loop  unity-gain follower, AC: gain error at low frequency, -3 dB bandwidth, peaking. Single dominant pole with feedback: A0 = a0/(1+T0), bandwidth
             (1+T0)|p1| (Gray, Hurst, Lewis, Meyer 4e Sec. 9.2 p.625 Eqs. 9.1-9.5); follower T0 = a0, so error = 1/(1+a0) and bandwidth about the UGF.
settling     unity-gain follower, small step, time from the input's 50 % point until the output stays within the error band of its final value
             (definition: A&H 2e Sec. 6.1 p.249 Fig. 6.1-7; follower measurement with a step small enough not to slew: Sec. 6.6 p.316-317 Fig. 6.6-14).

ACCEPTANCE RULES (written before the first run on the sample; every number below is deneysel, no book source):
  rejection    a curve above REJ_MAX_DB at the read frequency is withheld (added after the first sample run; withholding only);
               refused without the script's ac_rejection deck of the same run, or when a repeated low-frequency value differs from that test's own
               .meas value by more than IDENT_DB. FD PSRR that is numerical residue is withheld (methods.fd_residue).
  closed_loop  refused when the follower does not follow (|Vout - VCM| > FOLLOW_V_FRAC * supply span) or its gain is outside FOLLOW_GAIN.
               Check (rule 1, replaced): measured gain error / 1/(1+a0) (a0 of the ac_loop test) inside ERR_BAND.
               Check (rule 2, written 2026-12-30 12:54 +0300, before it was run): with inputs v+ = vin, v- = vout and vout = Ad (v+ - v-) + Acm (v+ + v-)/2 the follower gives
               error = (1 - Acm)/(1 + T0), T0 = Ad - Acm/2 the loop gain AT THE FOLLOWER'S OPERATING POINT. Two terms: 1/(1+T0) from a .lstb deck of the same
               follower (the open-loop a0 of the ac_loop deck belongs to another output level), and +- Acm/(1+T0) = about 1/CMRR (sign unknown: CMRR is a
               magnitude; CMRR is the cmrr test's value, taken at its own output level). Accepted: ERR_BAND[0]/(1+T0) - 1/CMRR <= error <= ERR_BAND[1]/(1+T0) + 1/CMRR
               (ERR_BAND unchanged from rule 1). This derivation is deneysel (superposition; no book page was opened for it).
               bandwidth / UGF inside BW_BAND, only when the phase margin is at least PM_MIN.
  settling     refused when the output step is not FOLLOW_STEP of the input step, or the output is not settled inside the window (also after one
               10 times longer window). Check: transient settling time / settling time of the LINEAR step response computed from the closed_loop
               AC table (another analysis of the same circuit) inside LIN_BAND; outside = the step is not small-signal (slew, bias point) or the
               AC and transient responses disagree. Without a closed_loop table the value is labelled "not checked".
"""
import math
import os
import re
from pathlib import Path

import extras as EX
import methods as M
import sim

NAMES = ("rejection", "closed_loop", "settling")
EXTRA_NAMES = ("noise", "swing")   # engine/extras.py tests; asked for by name they run for every accepted op-amp card (pipeline)
SPOTS = (100.0, 1e3, 1e5, 1e6)     # script choice (deneysel): spot frequencies of the rejection table
IDENT_DB = 0.01
CORNER_DB = 3.0
FOLLOW_V_FRAC = 0.05
FOLLOW_GAIN = (0.9, 1.1)
ERR_BAND = (0.5, 2.0)
BW_BAND = (0.7, 2.0)
PM_MIN = 45.0
FOLLOW_STEP = (0.9, 1.1)
SETTLE_ERR_PCT = 1.0               # default error band when the user gives none
STEP_FRAC = 0.02                   # default step height = this fraction of the supply span (small signal, A&H 2e Sec. 6.6 p.317)
WIN_TAU = 60.0                     # first window = this many time constants 1/(2 pi f_bw)
LIN_BAND = (0.7, 1.3)
CL_FLO = 1.0                       # first frequency of the closed-loop sweep (Hz)
CL_SPAN_UGF = 1000.0               # the sweep reaches this multiple of the UGF (the linear step response needs the fall-off), capped at CL_FSTOP_MAX
CL_FSTOP_MAX = 1e13
REJ_MAX_DB = 160.0                 # upper end of the engine's plausible CMRR / PSRR range (methods.plausibility); above it: numerical zero, no number

SRC_REJ = "A&H 2e Sec. 5.2 Eq. 5.2-28 p.191 (CMRR), Sec. 6.4 Eq. 6.4-1 p.287 (PSRR); Gray-Hurst 4e p.422 Eqs. 6.49-6.51"
SRC_CL = "Gray-Hurst 4e Sec. 9.2 p.625 Eqs. 9.1-9.5 (single-pole feedback amplifier); acceptance bands deneysel"
SRC_ERR = "superposition of differential and common-mode gain in the follower (deneysel, no book page); T0 from HSPICE .lstb; band deneysel"
SRC_SET = "A&H 2e Sec. 6.1 p.249 Fig. 6.1-7 and Sec. 6.6 p.316-317 Fig. 6.6-14; the step height, window and linear-response check are deneysel"
_g = EX._g


def requested(pl):
    """The analyses the user asked for, in run order. Empty = off (the default)."""
    raw = os.environ.get("TMAGE_ANALYSES") or pl.job.get("analyses_extra") or pl.ctx.get("analyses_extra") or []
    if isinstance(raw, str):
        raw = [x.strip() for x in raw.split(",")]
    want = {str(x).strip().lower() for x in raw}
    return [n for n in EXTRA_NAMES + NAMES if n in want or "all" in want]


def _refuse(why):
    return {"status": "not_measured", "reason": why}


def _run(pl, wd, name, text):
    (wd / f"{name}.sp").write_text(text)
    r = sim.run_hspice(wd, f"{name}.sp")
    lis = (wd / f"{name}.lis").read_text(errors="replace") if (wd / f"{name}.lis").exists() else ""
    if "Unable to checkout" in r["stdout"] or "Unable to checkout" in lis:
        raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
    return lis, sim.lis_problems(wd, name), sim.read_measures(wd, name, with_failed=True)


def _job(pl, key):
    v = pl.job.get(key)
    return pl.ctx.get(key) if v is None else v


def _chk(name, value, ok, text, source):
    return {"name": name, "value": value, "ok": ok, "text": text, "source": source}


# ====================================================================== rejection against frequency
def rejection_curves(card, deck):
    """{key: (label, expression in vdb of the copies of the ac_rejection deck)}."""
    fd = M.is_fd(card)
    d = "vdb(out_d,outn_d)" if fd else "vdb(out_d)"
    out = {"cmrr": ("CMRR", d + ("-vdb(ocm_c)" if fd else "-vdb(out_c)")),
           "psrr": ("PSRR+ (positive supply)", d + ("-vdb(out_s,outn_s)" if fd else "-vdb(out_s)"))}
    if re.search(r"(?m)^\.meas ac avss_db ", deck):
        out["psrrn"] = ("PSRR- (negative supply)", d + ("-vdb(out_t,outn_t)" if fd else "-vdb(out_t)"))
    return out


def rejection_deck(deck, curves, flo, fstop):
    """The test's own deck plus .meas lines (value at the read frequency and at the spot frequencies, -3 dB corner)."""
    add = []
    spots = [f for f in SPOTS if flo < f <= fstop]
    for k, (_, ex) in curves.items():
        add.append(f".meas ac rj_{k}_lf find par('{ex}') at={_g(flo)}")
        add += [f".meas ac rj_{k}_s{i} find par('{ex}') at={_g(f)}" for i, f in enumerate(spots)]
        add.append(f".meas ac rj_{k}_f3 when par('{ex}')='rj_{k}_lf-{CORNER_DB:g}' fall=1")
    body = re.sub(r"(?im)^\.end\s*$", "", deck).rstrip()
    return body + "\n\n* tMAGE rejection against frequency (moreana.py): same bench, extra measures only\n" + "\n".join(add) + "\n\n.end\n", spots


def run_rejection(pl, wd, tests):
    card = pl.card
    src = next((wd / f"{t}_agent.sp" for t in ("cmrr", "psrr") if (wd / f"{t}_agent.sp").exists()
                and "tMAGE ac_rejection (method card)" in (wd / f"{t}_agent.sp").read_text(errors="replace")), None)
    if src is None:
        return _refuse("no script ac_rejection deck of the cmrr / psrr test in this run (select CMRR or PSRR)")
    deck = src.read_text(errors="replace")
    ac = re.search(r"(?m)^\.ac dec \d+ (\S+) (\S+)", deck)
    if not ac:
        return _refuse("the .ac line of the source deck was not found")
    flo, fstop = M._num_si(ac.group(1)), M._num_si(ac.group(2))
    own = sim.read_measures(wd, src.stem)
    curves = rejection_curves(card, deck)
    text, spots = rejection_deck(deck, curves, flo, fstop)
    _, prob, (vals, failed) = _run(pl, wd, "rejection", text)
    if prob["errors"]:
        return _refuse("rejection deck: " + " | ".join(prob["errors"][:3]))
    m, checks, withheld = {"flo_hz": flo, "curves": {}}, [], []
    own_key = {"cmrr": "cmrr", "psrr": "psrr", "psrrn": "psrr_vss_db"}
    for k, (label, _) in curves.items():
        rail = {"psrr": "vdd", "psrrn": "vss"}.get(k)
        if M.is_fd(card) and rail and M.fd_residue(vals, rail):
            withheld.append(f"{label}: {M.FD_PSRR_NOTE}")
            continue
        if f"rj_{k}_lf" not in vals:
            withheld.append(f"{label}: .meas failed")
            continue
        if vals[f"rj_{k}_lf"] > REJ_MAX_DB:
            withheld.append(f"{label}: {vals[f'rj_{k}_lf']:.0f} dB is above {REJ_MAX_DB:g} dB, the supply or common-mode response is a numerical zero (cannot be checked)")
            continue
        c = {"label": label, "lf_db": vals[f"rj_{k}_lf"], "spots": {_g(f): vals.get(f"rj_{k}_s{i}") for i, f in enumerate(spots)}, "f3_hz": vals.get(f"rj_{k}_f3")}
        ref = own.get(own_key[k])
        if ref is not None:
            diff = c["lf_db"] - ref
            if abs(diff) > IDENT_DB:
                return _refuse(f"{label} at {_g(flo)} Hz is {c['lf_db']:.3f} dB here and {ref:.3f} dB in the {src.stem} test: the bench was not reproduced")
            checks.append(_chk(f"{label} at the read frequency = the test's value", diff, True, f"{c['lf_db']:.3f} dB, test value {ref:.3f} dB", SRC_REJ))
        m["curves"][k] = c
    if not m["curves"]:
        return _refuse("; ".join(withheld) or "no curve could be read")
    return {"status": "measured", "measures": m, "checks": checks, "withheld": withheld, "files": ["rejection.sp", "rejection.lis"],
            "method": f"the {src.stem} deck (same bench and DC point) read against frequency ({SRC_REJ})"}


# ====================================================================== follower benches
def _follower_params(pl, wd):
    p = M.resolve("ac_loop", {}, pl.card)
    flat = {}
    deck = wd / "ac_loop_agent.sp"   # the same common mode and stop frequency as the ac_loop result (as extras.run_stb_loop)
    if deck.exists():
        txt = deck.read_text(errors="replace")
        v = re.search(r"(?m)^vcm_d cm_d 0 dc (\S+)", txt)
        if v:
            p["vcm"] = M._num_si(v.group(1))
        a = re.search(r"(?m)^\.ac dec \d+ \S+ (\S+)", txt)
        if a:
            flat["fstop"] = M._num_si(a.group(1))
    return p, flat.get("fstop", 1e10)


def build_follower(card, subckt, p, source, analyses, meas):
    d = M._Deck(card, subckt, p)
    d.lines.append("* tMAGE follower (moreana.py): unity-gain follower, C_L on the output")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    M._follower(d, source)
    d.lines += analyses
    return "\n".join(d.lines), "\n".join(meas)


def closed_loop_eval(vals, t0_db, ugf, pm, cmrr_db=None):
    """Gain error (%) and the two checks. Pure arithmetic."""
    gain = 10 ** (vals["cl_lf"] / 20.0)
    m = {"gain_lf": gain, "gain_err_pct": 100.0 * (1.0 - gain), "bw_hz": vals.get("cl_bw"), "peaking_db": max(0.0, vals.get("cl_max", vals["cl_lf"]) - vals["cl_lf"])}
    checks = []
    if t0_db is None:
        checks.append(_chk("gain error vs 1/(1+T0) +- 1/CMRR", None, None, "not checked: no loop gain at the follower's operating point (.lstb failed)", SRC_ERR))
    else:
        pred = 100.0 / (1.0 + 10 ** (t0_db / 20.0))
        w = 100.0 * 10 ** (-cmrr_db / 20.0) if cmrr_db is not None else 0.0
        lo, hi = ERR_BAND[0] * pred - w, ERR_BAND[1] * pred + w
        m.update({"gain_err_pred_pct": pred, "loop_t0_db": t0_db, "cm_term_pct": w})
        cm = f"common-mode term 1/CMRR = {w:.4g} % of either sign" if cmrr_db is not None else "no CMRR value, common-mode term left out"
        only = w > pred   # the common-mode term dominates: the check limits the magnitude, it does not confirm the loop-gain value
        checks.append(_chk("gain error vs 1/(1+T0) +- 1/CMRR" + (" (bound only)" if only else ""), m["gain_err_pct"], lo <= m["gain_err_pct"] <= hi,
                           ("bound only, the common-mode term is larger than the loop-gain term: " if only else "") + f"measured {m['gain_err_pct']:.4g} %; loop gain at the follower point T0 = {t0_db:.1f} dB gives {pred:.4g} %, {cm}; accepted {lo:.4g} to {hi:.4g} %", SRC_ERR))
        checks[-1]["bound_only"] = only
    if not (ugf and m["bw_hz"] and pm is not None):
        checks.append(_chk("bandwidth vs UGF", None, None, "not checked: UGF, phase margin or the -3 dB point is missing", SRC_CL))
    elif pm < PM_MIN:
        checks.append(_chk("bandwidth vs UGF", None, None, f"not checked: phase margin {pm:.1f} deg is below {PM_MIN:g} deg (not a single-pole loop)", SRC_CL))
    else:
        ratio = m["bw_hz"] / ugf
        checks.append(_chk("bandwidth vs UGF", ratio, BW_BAND[0] <= ratio <= BW_BAND[1],
                           f"closed-loop -3 dB / UGF = {ratio:.2f} (single pole: 1), accepted {BW_BAND[0]} to {BW_BAND[1]}", SRC_CL))
    return m, checks


def run_closed_loop(pl, wd, tests):
    card, subckt = pl.card, pl.circ["subckt"]
    p, fstop = _follower_params(pl, wd)
    vss = float((card.get("bias") or {}).get("vss", 0.0))
    ugf = ((tests.get("ac_loop") or {}).get("measures") or {}).get("ugf")
    if ugf:
        fstop = max(fstop, min(CL_SPAN_UGF * ugf, CL_FSTOP_MAX))
    body, meas = build_follower(card, subckt, p, f"vin vin 0 dc {_g(p['vcm'])} ac 1",
                                [".option unwrap numdgt=7 co=132", ".op", f".ac dec 40 {_g(CL_FLO)} {_g(fstop)}", ".print ac vr(out) vi(out)"],
                                [f".meas ac cl_lf find vdb(out) at={_g(CL_FLO)}", ".meas ac cl_bw when vdb(out)='cl_lf-3.0103' fall=1", ".meas ac cl_max max vdb(out)"])
    lis, prob, (vals, failed) = _run(pl, wd, "closed_loop", pl.assemble("closed_loop", body, meas))
    if prob["errors"] or "cl_lf" not in vals:
        return _refuse("closed_loop deck: " + " | ".join(prob["errors"][:3] or ["no .meas result"]))
    vout = M.op_nodes(lis).get("out")
    lim = FOLLOW_V_FRAC * (p["vdd"] - vss)
    if vout is not None and abs(vout - p["vcm"]) > lim:
        return _refuse(f"the follower does not follow: output {vout:.3f} V at input {p['vcm']:.3f} V (limit {lim * 1e3:.0f} mV)")
    gain = 10 ** (vals["cl_lf"] / 20.0)
    if not FOLLOW_GAIN[0] <= gain <= FOLLOW_GAIN[1]:
        return _refuse(f"the follower gain is {gain:.3f}, not near 1")
    am = (tests.get("ac_loop") or {}).get("measures") or {}
    body, meas = M.build_stb_loop(card, subckt, dict(p, flo=CL_FLO))   # loop gain of the same follower, its own deck (.lstb)
    _, lprob, (lvals, _f) = _run(pl, wd, "closed_loop_lstb", pl.assemble("closed_loop_lstb", body, meas))
    t0 = None if lprob["errors"] else lvals.get("loop_t0_db")
    m, checks = closed_loop_eval(vals, t0, am.get("ugf"), am.get("phase_margin"), ((tests.get("cmrr") or {}).get("measures") or {}).get("cmrr"))
    m.update({"vcm": p["vcm"], "vout_dc": vout, "fstop_hz": fstop})
    return {"status": "measured", "measures": m, "checks": checks, "files": ["closed_loop.sp", "closed_loop.lis", "closed_loop_lstb.sp", "closed_loop_lstb.lis"],
            "method": f"unity-gain follower, .ac from {CL_FLO:g} Hz to {fstop:g} Hz ({SRC_CL})"}


# ====================================================================== settling
def si_integral(x):
    """Sine integral Si(x), x >= 0. Power series below 4, else the rational auxiliary functions of Abramowitz & Stegun 5.2.38 / 5.2.39."""
    if x < 4.0:
        term, s, n = x, x, 0
        while abs(term) > 1e-12 * (abs(s) + 1e-30) and n < 60:
            n += 1
            term *= -x * x / ((2 * n) * (2 * n + 1))
            s += term / (2 * n + 1)
        return s
    y = x * x

    def rat(a, b):
        num = den = 1.0
        for c in a:
            num = num * y + c
        for c in b:
            den = den * y + c
        return num / den

    f = rat((38.027264, 265.187033, 335.677320, 38.102495), (40.021433, 322.624911, 570.236280, 157.105423)) / x
    g = rat((42.242855, 302.757865, 352.018498, 21.821899), (48.196927, 482.485984, 1114.978885, 449.690326)) / y
    return math.pi / 2 - f * math.cos(x) - g * math.sin(x)


def linear_step(freqs, re_h, times):
    """Unit step response of a causal stable linear system from the real part of its frequency response:
    y(t) = (2/pi) integral Re H(w) sin(wt)/w dw, Re H piecewise linear between the table points, constant below the first, zero above the last."""
    w = [2 * math.pi * f for f in freqs]
    out = []
    for t in times:
        si = [si_integral(x * t) for x in w]
        co = [math.cos(x * t) for x in w]
        s = re_h[0] * si[0]
        for i in range(len(w) - 1):
            b = (re_h[i + 1] - re_h[i]) / (w[i + 1] - w[i])
            a = re_h[i] - b * w[i]
            s += a * (si[i + 1] - si[i]) - b * (co[i + 1] - co[i]) / t
        out.append(2 / math.pi * s)
    return out


def last_outside(times, y, final, band):
    """Time of the last exit from final +- band (linear interpolation to the re-entry), 0 when never outside."""
    k = next((i for i in range(len(y) - 1, -1, -1) if abs(y[i] - final) > band), None)
    if k is None:
        return 0.0
    if k == len(y) - 1:
        return times[-1]
    edge = final + math.copysign(band, y[k] - final)
    d = y[k + 1] - y[k]
    return times[k] + (times[k + 1] - times[k]) * ((edge - y[k]) / d if d else 0.0)


def linear_settling(freqs, re_h, err, window, npts=600, im_h=None):
    """Settling time of the linear step response to the relative error `err`, or (None, reason). A response that ends on a flat real level (direct
    feedthrough, e.g. through a compensation capacitor) is split into that level (an immediate jump) and the rest."""
    if len(freqs) < 20:
        return None, "the AC table has too few points"
    final = re_h[0]
    tol = err / 3 * abs(final)
    k = next((i for i in range(len(freqs) - 1, -1, -1) if freqs[i] <= freqs[-1] / 10), 0)
    h_inf = re_h[-1]
    last_im = im_h[-1] if im_h else 0.0
    if abs(h_inf - re_h[k]) > tol or abs(last_im) > tol:
        return None, "the AC sweep stops before the response has settled to its high-frequency level"
    t0 = 1.0 / (2 * math.pi * freqs[-1])
    times = [t0 * (window / t0) ** (i / (npts - 1)) for i in range(npts)]
    y = [h_inf + v for v in linear_step(freqs, [r - h_inf for r in re_h], times)]
    ts = last_outside(times, y, final, err * abs(final))
    if ts >= 0.8 * window:
        return None, "the linear response does not settle inside the window"
    return ts, ""


def settle_edge(rows, t0, t_end, v_in_step, err):
    """One edge of the transient table [(t, vout, vin)]: final value, settling time from t0 (input 50 %), overshoot; {"why": ...} when not settled."""
    seg = [(t, v) for t, v, _ in rows if t0 <= t <= t_end]
    if len(seg) < 50:
        return {"why": "too few time points"}
    span = t_end - t0
    tail = [v for t, v in seg if t >= t_end - 0.05 * span]
    mid = [v for t, v in seg if t0 + 0.75 * span <= t <= t0 + 0.8 * span]
    before = [v for t, v, _ in rows if t <= t0 and t >= t0 - 0.05 * span]
    if not (tail and mid and before):
        return {"why": "too few time points"}
    final, start = sum(tail) / len(tail), before[-1]
    drift = abs(sum(mid) / len(mid) - final)
    if drift > err * abs(v_in_step) / 2:   # still moving: a slow edge, not a wrong level
        return {"why": "not settled inside the window", "retry": True}
    step = final - start
    ratio = step / v_in_step
    if not FOLLOW_STEP[0] <= ratio <= FOLLOW_STEP[1]:
        return {"why": f"the output step is {ratio:.3f} of the input step (the follower does not follow)"}
    band = err * abs(step)
    ts = last_outside([t for t, _ in seg], [v for _, v in seg], final, band)
    ts = 0.0 if ts == 0.0 else ts - t0
    if ts > 0.75 * span:
        return {"why": "not settled inside the window", "retry": True}
    over = max(0.0, max((v - final) / step for _, v in seg))

    def at(k):   # v5.9a band sensitivity (information): the same edge read with another band; None when it does not settle inside the window
        x = last_outside([t for t, _ in seg], [v for _, v in seg], final, k * band)
        x = 0.0 if x == 0.0 else x - t0
        return None if x > 0.75 * span else x

    return {"t": ts, "t_half_band": at(0.5), "t_double_band": at(2.0), "start": start, "final": final, "overshoot_pct": 100 * over}


def step_levels(user, vcm, vss, vdd):
    """(low, high, note) of the input step: the user's levels / height, else STEP_FRAC of the supply span around VCM."""
    if isinstance(user, (list, tuple)):
        lo, hi = float(user[0]), float(user[1])
        note = "user levels"
    else:
        h = float(user) if user is not None else STEP_FRAC * (vdd - vss)
        lo, hi = vcm - h / 2, vcm + h / 2
        note = "user step height" if user is not None else f"script step {STEP_FRAC:g} x supply span (deneysel)"
    if not (vss < lo < hi < vdd):
        raise ValueError(f"step levels {lo:g} V .. {hi:g} V are not inside the supply rails")
    return lo, hi, note


def run_settling(pl, wd, tests, cl=None):
    card, subckt = pl.card, pl.circ["subckt"]
    p, _ = _follower_params(pl, wd)
    vss = float((card.get("bias") or {}).get("vss", 0.0))
    err_pct = float(_job(pl, "settle_error_pct") or SETTLE_ERR_PCT)
    if not 0.001 <= err_pct <= 20:
        return _refuse(f"settle_error_pct {err_pct:g} is outside 0.001 .. 20 %")
    err = err_pct / 100.0
    try:
        lo, hi, note = step_levels(_job(pl, "settle_step_v"), p["vcm"], vss, p["vdd"])
    except (ValueError, TypeError) as e:
        return _refuse(f"settle_step_v: {e}")
    cm = (cl or {}).get("measures") or {}
    fbw = cm.get("bw_hz") or ((tests.get("ac_loop") or {}).get("measures") or {}).get("ugf")
    if not fbw:
        return _refuse("no bandwidth to size the time window (neither closed_loop nor ac_loop UGF)")
    tau = 1.0 / (2 * math.pi * fbw)
    res, why = None, ""
    for mult in (1.0, 10.0):
        pw, td, te = max(WIN_TAU * mult * tau, 1e-9), max(5 * tau, 2e-10), max(tau / 50, 1e-12)
        tstop = td + 2 * pw + 2 * te
        step = max(tau / 40, tstop / 40000)
        body, meas = build_follower(card, subckt, p, f"vin vin 0 pulse {_g(lo)} {_g(hi)} {_g(td)} {_g(te)} {_g(te)} {_g(pw)} {_g(4 * tstop)}",
                                    [".option numdgt=7 runlvl=6 co=132", f".tran {_g(step)} {_g(tstop)}", ".print tran v(out) v(vin)"], [])
        lis, prob, _m = _run(pl, wd, "settling", pl.assemble("settling", body, meas))
        rows = EX._read_table(lis, "time", 3)
        if prob["errors"] or len(rows) < 100:
            return _refuse("settling deck: " + " | ".join(prob["errors"][:3] or ["the transient table is missing"]))
        t_up, t_dn = td + te / 2, td + te + pw + te / 2
        up = settle_edge(rows, t_up, td + te + pw, hi - lo, err)
        dn = settle_edge(rows, t_dn, tstop, lo - hi, err)
        bad = [x for x in (up, dn) if x.get("why")]
        if not bad:
            res = (up, dn, pw)
            break
        why = bad[0]["why"]
        if not any(x.get("retry") for x in bad):
            break
    if res is None:
        return _refuse(why)
    up, dn, pw = res
    m = {"error_pct": err_pct, "step_lo": lo, "step_hi": hi, "step_note": note, "t_rise_s": up["t"], "t_fall_s": dn["t"], "t_settle_s": max(up["t"], dn["t"]),
         "overshoot_rise_pct": up["overshoot_pct"], "overshoot_fall_pct": dn["overshoot_pct"], "window_s": pw}
    for key in ("t_half_band", "t_double_band"):
        v = (up[key], dn[key])
        m[key + "_s"] = None if None in v else max(v)
    table = EX._read_table((wd / "closed_loop.lis").read_text(errors="replace"), "freq", 3) if (cl or {}).get("status") == "measured" else []
    checks = []
    if not table:
        checks.append(_chk("settling time vs linear response", None, None, "not checked: no closed-loop AC table (request closed_loop together with settling)", SRC_SET))
    else:
        tl, w = linear_settling([r[0] for r in table], [r[1] for r in table], err, pw, im_h=[r[2] for r in table])
        if not tl:
            checks.append(_chk("settling time vs linear response", None, None, "not checked: " + (w or "the linear response is inside the band from the start"), SRC_SET))
        else:
            ratio = m["t_settle_s"] / tl
            m["t_linear_s"] = tl
            checks.append(_chk("settling time vs linear response", ratio, LIN_BAND[0] <= ratio <= LIN_BAND[1],
                               f"transient {m['t_settle_s']:.4g} s, linear response from the AC table {tl:.4g} s; ratio {ratio:.2f}, accepted {LIN_BAND[0]} to {LIN_BAND[1]}", SRC_SET))
    return {"status": "measured", "measures": m, "checks": checks, "files": ["settling.sp", "settling.lis"],
            "method": f"unity-gain follower, step {lo:.4g} V to {hi:.4g} V ({note}), error band {err_pct:g} % of the output step ({SRC_SET})"}


# ====================================================================== driver and report
def run_all(pl, ci, wd, tests, names):
    """{name: result} of the requested analyses. Never raises (except the licence error, which stops every run alike)."""
    out = {}
    for name in names:
        try:
            if not pl.card:
                out[name] = _refuse("no circuit card (the run stopped before the card was built)")
            else:
                ok, why = M.applicable(pl.card)
                if not ok:
                    out[name] = _refuse("the measurement methods are not applicable to this card: " + why)
                elif name != "rejection" and M.is_fd(pl.card):
                    out[name] = _refuse(M.FD_FOLLOWER)
                elif name == "rejection":
                    out[name] = run_rejection(pl, wd, tests)
                elif name == "closed_loop":
                    out[name] = run_closed_loop(pl, wd, tests)
                else:
                    out[name] = run_settling(pl, wd, tests, out.get("closed_loop"))
        except RuntimeError as e:
            if "Unable to checkout" in str(e):
                raise
            out[name] = _refuse(f"{type(e).__name__}: {e}")
        except Exception as e:   # noqa: BLE001  an additional analysis never stops the run
            out[name] = _refuse(f"{type(e).__name__}: {e}")
        r = out[name]
        pl.lg.info(f"{name}: " + ("measured" if r["status"] == "measured" else f"not measured ({r['reason']})"), test=name)
    return out


def _si(v, unit):
    if v is None:
        return "—"
    from report import si
    return si(v, unit)


def report_lines(more):
    """Markdown section of the report (English); [] when nothing was requested."""
    if not more:
        return []
    cell = lambda s: str(s).replace("|", "/").replace("\n", " ")
    L = ["## 4c. Additional analyses (requested; information, not graded)", ""]
    title = {"rejection": "Rejection against frequency", "closed_loop": "Unity-gain closed loop", "settling": "Settling time"}
    for name in NAMES:
        r = more.get(name)
        if not r:
            continue
        L += [f"### {title[name]}", ""]
        if r["status"] != "measured":
            L += [f"Not measured: {r['reason']}", ""]
            continue
        m = r["measures"]
        if name == "rejection":
            spots = sorted({f for c in m["curves"].values() for f in c["spots"]}, key=float)
            head = ["Quantity", f"at {_si(m['flo_hz'], 'Hz')}"] + [f"at {_si(float(f), 'Hz')}" for f in spots] + ["-3 dB corner"]
            L += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            for c in m["curves"].values():
                vals = [f"{c['lf_db']:.1f} dB"] + [f"{c['spots'][f]:.1f} dB" if c["spots"].get(f) is not None else "—" for f in spots]
                L.append("| " + " | ".join([c["label"]] + vals + [_si(c["f3_hz"], "Hz") if c.get("f3_hz") else "not in the sweep"]) + " |")
            L += [""] + [f"- Not given: {w}" for w in r.get("withheld") or []]
        elif name == "closed_loop":
            L += ["| Quantity | Value |", "|---|---|", f"| Gain error at low frequency | {m['gain_err_pct']:.4g} % |", f"| -3 dB bandwidth | {_si(m['bw_hz'], 'Hz')} |",
                  f"| Peaking | {m['peaking_db']:.2f} dB |", ""]
        else:
            L += ["| Quantity | Value |", "|---|---|", f"| Settling time to {m['error_pct']:g} % (slower edge) | {_si(m['t_settle_s'], 's')} |",
                  f"| Rising / falling edge | {_si(m['t_rise_s'], 's')} / {_si(m['t_fall_s'], 's')} |",
                  f"| Overshoot rising / falling | {m['overshoot_rise_pct']:.2f} % / {m['overshoot_fall_pct']:.2f} % |",
                  f"| Band sensitivity: time to {m['error_pct'] / 2:g} % / to {2 * m['error_pct']:g} % | {_si(m['t_half_band_s'], 's') if m.get('t_half_band_s') is not None else 'not inside the window'} / {_si(m['t_double_band_s'], 's')} |", "",
                  "Band sensitivity: when these two times are far apart, a slow tail or ringing sits near the band edge and the settling time changes a lot with a small change of the circuit or the band.", ""]
        L += [f"Method: {cell(r['method'])}", ""]
        for c in r.get("checks") or []:
            st = "ok" if c.get("ok") else ("not checked" if c.get("ok") is None else "out of band")
            if c.get("bound_only"):
                st = "bound only" if c.get("ok") else "out of band, bound only"
            L.append(f"- Check ({st}): {cell(c['name'])}: {cell(c['text'])}")
        L.append("")
    return L
