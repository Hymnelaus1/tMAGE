"""Extra op-amp tests (v5.3 item 3): input-referred noise and output swing, measured by the script (no LLM), plus the deterministic spec check.

noise  : one DUT copy (differential drive, DC servo when the plain open-loop gain is high), HSPICE .noise from 1 Hz. Spot densities at script-chosen frequencies,
         integrated noise over a script-chosen band, thermal floor and 1/f corner read from the printed table. Book check: thermal floor of the input stage,
         Allen & Holberg 2e Sec. 5.2 Eq. 5.2-39/5.2-41 (p.194), Sec. 3.2 Eq. 3.2-13 (p.86), Sec. 7.5 Eq. 7.5-5/7.5-11 (p.405-406); 1/f slope e^2 ~ 1/f, Eq. 5.2-40 / 7.5-6.
stb_loop (v5.7 WP08b): unity-gain follower, HSPICE .lstb loop gain: loop_t0_db, loop_ugf, loop_pm. Informational only, never graded; the servo/plain 60 dB rule is unchanged.
         Sources in methods.build_stb_loop.
swing  : inverting amplifier (gain -1, R = 1 Mohm) around the DUT, DC sweep of the input over twice the supply range; output range where the closed-loop
         incremental gain stays within SWING_TOL of its mid value (A&H 2e Sec. 6.6 p.315 Fig. 6.6-11: "the linear part of the transfer curve corresponds to the
         output-voltage swing"). Book check: VDD - VSD,sat and VSS + VDS,sat of the output-node device stacks, A&H 2e Sec. 5.2 p.185 Eq. 5.2-13 and Sec. 6.3 p.272.
specs  : evaluate_specs() compares the user's limits with the measured values: pass / fail / not measured, with the margin. No LLM.

Nothing here can stop a run: run_all() catches every error and returns status "not_measured" with the reason.
"""
import json
import math
import re
from pathlib import Path

import methods as M
import sim

K_B, Q_E = 1.380649e-23, 1.602176634e-19

# ---- script choices (no LLM). Sources and labels: see the module docstring and docs/73.
NOISE_F_LOW = 1e3          # spot frequency 1 (inside the 1/f region of most CMOS stages)
NOISE_F_HIGH_MAX = 1e6     # spot frequency 2 (thermal region); lowered to a decade below UGF/3 when the UGF is lower
NOISE_BAND = (1.0, 1e5)    # integration band; A&H 2e Example 7.5-1 p.407-408 integrates 1 Hz to 100 kHz
NOISE_FSTOP = 1e9
THERMAL_BAND = (0.5, 2.5)  # method: A&H 2e Sec. 5.2 Eq. 5.2-39 and Eq. 5.2-41 p.194 (equivalent-input thermal noise); the 0.5-2.5 band: deneysel. Measured floor / book estimate accepted band (deneysel: one factor of 2 on the voltage density; first-stage-only estimate)
FLICKER_SLOPE = (-1.5, -0.6)   # log-log slope of e^2 vs f in the 1/f region; book: e^2 = B/(W L f) -> -1 (A&H 2e Sec. 7.5 Eq. 7.5-6 p.405; Gray, Hurst, Lewis, Meyer 4e Sec. 11.2.3 Eq. 11.7 p.753: i^2 = K1 I^a/f^b, "b = constant of about unity"); the -1.5..-0.6 window: deneysel
SWING_TOL = 0.10           # closed-loop gain within 10 % of its mid value (method: A&H 2e Sec. 6.6 p.315 Fig. 6.6-11 "the linear part of the transfer curve corresponds to the output-voltage swing"; the 10 %: deneysel)
SWING_R = 1e6              # feedback / input resistor (ohm): light load, the swing is the output stage limit, not a resistive-load limit (A&H 2e Sec. 6.6 p.315)
SWING_N = 600
SWING_GAIN_BAND = (0.7, 1.3)   # |mid closed-loop gain| must be near 1 for the inverting gain -1 loop to be valid (method: Sedra/Smith/Carusone/Gaudet 8e Sec. 2.2.2 Eq. 2.5 p.67 G = -(R2/R1)/(1+(1+R2/R1)/A); A&H 2e Sec. 6.6 p.315 Fig. 6.6-11 uses gain -10, tMAGE uses -1, input CM fixed in both; the 0.7-1.3 band: deneysel)
SWING_EST_TOL = 0.15       # method: A&H 2e Sec. 5.2 Eq. 5.2-12 and Eq. 5.2-13 p.185 (output limits = rail minus VDS,sat of the stack); the 0.15 V: deneysel. |measured edge - (rail -/+ sum of Vdsat of the output stack)| accepted, V (deneysel; Vdsat of the DC point, edges are at the large-signal point)
FIXED = "script rule"

SRC_NOISE = ("A&H 2e Sec. 5.2 Eq. 5.2-39 and Eq. 5.2-41 p.194 (differential amplifier, equivalent-input thermal noise), e_n^2 = 8kT(1+eta)/(3 gm) from Sec. 3.2 Eq. 3.2-13 p.86, "
             "op-amp form Sec. 7.5 Eq. 7.5-5 / 7.5-11 p.405-406 (pages verified from the running headers of the local text); "
             "cross-check Razavi, Design of Analog CMOS ICs 2e Ch.7 Eq. 7.28 (In^2 = 4kT*gamma*gm; page to be checked: the local text has no page marks)")
SRC_FLICKER = "A&H 2e Sec. 5.2 Eq. 5.2-40 p.194 and Sec. 7.5 Eq. 7.5-6 p.405 (e^2 = B/(W L f)), corner Eq. 7.5-12 p.406; slope window deneysel"
SRC_BAND = "A&H 2e Example 7.5-1 p.407-408 (rms noise from 1 Hz to 100 kHz)"
SRC_SWING_METHOD = "A&H 2e Sec. 6.6 p.315 Fig. 6.6-11 (inverting-gain configuration, linear part of the transfer curve = output swing); the gain -1 and the 10 % are deneysel"
SRC_SWING_LIMIT = "A&H 2e Sec. 5.2 p.185 Eq. 5.2-13 (Vout <= VDD - VSD,sat of the load) and Sec. 6.3 p.272 (VDS,sat of the output device from the output-range specification)"


# ====================================================================== helpers
def _g(x):
    return f"{x:.6g}"


def _is_opamp(pl):
    return str(pl.ctx.get("topology", {}).get("id", "")).upper().startswith(("DA", "TSO", "FCO"))


def _read_table(lis_text, head, ncol):
    """Rows (floats) of the first printed table whose header line starts with `head` (HSPICE .print output); SI suffixes understood."""
    L = lis_text.splitlines()
    k = next((i for i, l in enumerate(L) if l.split()[:1] == [head]), None)
    if k is None:
        return []
    rows = []
    for l in L[k + 2:]:
        t = l.split()
        if len(t) != ncol:
            break
        try:
            rows.append(tuple(M._num_si(x) for x in t))
        except ValueError:
            break
    return rows


def _devs(card):
    """Plain device list of the DUT (name, type, d, g, s) in lower case, or []."""
    import topo as T
    try:
        devs, _ = T._netlist(card)
    except Exception:
        return []
    return [{k: (str(v).lower() if k in ("name", "d", "g", "s", "b", "type") else v) for k, v in d.items()} for d in devs]


def _op(card, lis_text):
    import timescale as TS
    return TS.op_devices(card, lis_text)


def _log_interp(f, f0, f1, y0, y1):
    """Value at f of a straight line in log f - log y between two points."""
    if y0 <= 0 or y1 <= 0 or f1 == f0:
        return y0
    return math.exp(math.log(y0) + (math.log(f) - math.log(f0)) / (math.log(f1) - math.log(f0)) * (math.log(y1) - math.log(y0)))


# ====================================================================== noise
def noise_frequencies(ugf):
    """The script's frequency choice: spot 1 kHz and a thermal-region frequency (1 MHz, lower when the UGF is low), band 1 Hz .. 100 kHz (or the UGF when lower)."""
    f2 = NOISE_F_HIGH_MAX
    if ugf and ugf > 0:
        dec = 10 ** math.floor(math.log10(ugf / 3.0))
        f2 = min(f2, max(dec, 1e4))
    band = (NOISE_BAND[0], min(NOISE_BAND[1], ugf) if ugf else NOISE_BAND[1])
    return NOISE_F_LOW, f2, band


def build_noise(card, subckt, p, f1, f2, band):
    d = M._Deck(card, subckt, p)
    d.lines.append("* tMAGE noise (extras.py): one DUT copy, differential drive from vp_dut, input-referred noise = onoise / gain from vp_dut")
    d.common()
    M._ac_copy(d, "dut", (0.5, 0), (0.5, 180), False)
    d.lines += [".op", f".ac dec 10 1 {_g(NOISE_FSTOP)}", f".noise v({d.sig('dut')}) vp_dut 0", ".print noise inoise onoise"]
    meas = [f".meas ac n_f1 find inoise at={_g(f1)}", f".meas ac n_f2 find inoise at={_g(f2)}",
            f".meas ac n_int2 integ par('inoise*inoise') from={_g(band[0])} to={_g(band[1])}"]
    return "\n".join(d.lines), "\n".join(meas)


def thermal_estimate(card, op, T_c):
    """Book estimate of the input-referred THERMAL density (V/sqrt(Hz)) of the first stage: A&H 2e Eq. 5.2-39 / 7.5-5 with e_n^2 = 8kT(1+eta)/(3 gm) (Eq. 3.2-13):
    e_eq^2 = 2 e_n1^2 [1 + mean_L (gmL/gm1)(1+etaL)/(1+eta1)], loads = devices whose drain sits on a drain of the input pair. Returns (value or None, text)."""
    import topo as T
    t = T.classify(card)
    if card.get("topology_unidentified"):
        return None, "textbook noise estimate withheld: topology not identified"
    if not t or not t.get("pair"):
        return None, "input pair not found in the card"
    op = T.merge_op(op, t.get("parallel"))
    pair = [op.get(x) for x in t["pair"]]
    if None in pair or not all(abs(x.get("gm") or 0) > 0 for x in pair):
        return None, "input pair gm not in the .op table"
    gm1 = sum(abs(x["gm"]) for x in pair) / 2
    eta1 = sum(abs(x.get("gmb") or 0) / abs(x["gm"]) for x in pair) / 2
    devs = _devs(card)
    pd = {d["d"] for d in devs if d["name"] in t["pair"]}
    loads = [op[d["name"]] for d in devs if d["name"] not in t["pair"] and d["d"] in pd and d["name"] in op and abs(op[d["name"]].get("gm") or 0) > 0]
    kT = K_B * (T_c + 273.15)
    en1 = 8 * kT * (1 + eta1) / (3 * gm1)
    if loads:
        s = sum((abs(x["gm"]) / gm1) * (1 + abs(x.get("gmb") or 0) / abs(x["gm"])) / (1 + eta1) for x in loads) / len(loads)
        note = f"gm1 {gm1 * 1e3:.3g} mS, {len(loads)} load device(s)"
    else:
        s, note = 0.0, f"gm1 {gm1 * 1e3:.3g} mS, no load device on the pair drains: lower bound (pair only)"
    return math.sqrt(2 * en1 * (1 + s)), note


def analyse_noise_table(rows, f1, f2):
    """From the printed (f, inoise, onoise) rows: thermal floor (minimum of inoise between f1 and the UGF), 1/f corner (first f below the floor frequency where
    inoise^2 = 2 floor^2, log-interpolated), log-log slope of inoise^2 between 10 Hz and 100 Hz. Pure arithmetic on the table."""
    pts = [(f, v) for f, v, _ in rows if v > 0]
    if len(pts) < 5:
        return {}
    win = [(f, v) for f, v in pts if f1 <= f <= f2 * 1.0001]   # f2 = the upper end of the floor window (UGF)
    floor_f, floor = min(win, key=lambda x: x[1]) if win else min(pts, key=lambda x: x[1])
    out = {"floor": floor, "floor_f": floor_f}
    corner = None
    below = [(f, v) for f, v in pts if f <= floor_f]
    for (fa, va), (fb, vb) in zip(below, below[1:]):    # f rises, v falls: crossing of sqrt(2)*floor
        if va >= math.sqrt(2) * floor > vb:
            lo, hi = math.log(fa), math.log(fb)
            lt = math.log(math.sqrt(2) * floor)
            corner = math.exp(lo + (lt - math.log(va)) / (math.log(vb) - math.log(va)) * (hi - lo)) if vb != va else fa
    out["corner"] = corner
    a = next(((f, v) for f, v in pts if f >= 10 - 1e-9), None)
    b = next(((f, v) for f, v in pts if f >= 100 - 1e-9), None)
    if a and b and b[0] > a[0]:
        out["slope"] = 2 * math.log(b[1] / a[1]) / math.log(b[0] / a[0])
    return out


def run_noise(pl, wd, tests):
    card, subckt = pl.card, pl.circ["subckt"]
    ok, why = M.applicable(card)
    if not ok:
        return {"status": "not_measured", "reason": "the measurement methods are not applicable to this card: " + why}
    ac = (tests.get("ac_loop") or {})
    obs, ugf = ac.get("obs") or {}, (ac.get("measures") or {}).get("ugf")
    p = M.resolve("ac_loop", {}, card)
    p["servo"] = M.default_servo(obs, card)
    f1, f2, band = noise_frequencies(ugf)
    (body, meas) = build_noise(card, subckt, p, f1, f2, band)
    (wd / "noise.sp").write_text(pl.assemble("noise", body, meas))
    r = sim.run_hspice(wd, "noise.sp")
    lis = (wd / "noise.lis").read_text(errors="replace") if (wd / "noise.lis").exists() else ""
    if "Unable to checkout" in r["stdout"] or "Unable to checkout" in lis:
        raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
    prob = sim.lis_problems(wd, "noise")
    vals, failed = sim.read_measures(wd, "noise", with_failed=True)
    if prob["errors"] or failed or "n_f1" not in vals:
        return {"status": "not_measured", "reason": "noise deck: " + " | ".join((prob["errors"] + ([f"failed .meas: {', '.join(failed)}"] if failed else []))[:3] or ["no .meas result"])}
    rows = _read_table(lis, "freq", 3)
    tab = analyse_noise_table(rows, f1, ugf if ugf and ugf > 10 * f1 else 1e8)
    m = {"noise_f1_hz": f1, "noise_f2_hz": f2, "noise_f1": vals["n_f1"], "noise_f2": vals["n_f2"], "noise_band_lo_hz": band[0], "noise_band_hi_hz": band[1],
         "noise_int": math.sqrt(max(vals["n_int2"], 0.0)), "servo": bool(p["servo"]), "vcm": p["vcm"]}
    checks = []
    if tab:
        m.update({"noise_floor": tab["floor"], "noise_floor_f_hz": tab["floor_f"]})
        if tab.get("corner"):
            m["noise_corner_hz"] = tab["corner"]
        try:   # v5.9a: the book check needs the .op table; when it cannot be read the measured noise stays and only the check is "not checked"
            est, note = thermal_estimate(card, _op(card, lis), float((card.get("bias") or {}).get("temp", 25.0)))   # 25 C = deck temperature (provenance.TEMP_C)
        except Exception as e:   # noqa: BLE001
            est, note = None, f"{type(e).__name__}: {e}"
        if est:
            ratio = tab["floor"] / est
            m["noise_thermal_est"], m["noise_thermal_ratio"] = est, ratio
            checks.append({"name": "thermal floor vs book estimate", "value": ratio, "band": list(THERMAL_BAND), "ok": THERMAL_BAND[0] <= ratio <= THERMAL_BAND[1],
                           "text": f"measured floor / estimate = {ratio:.2f} (band {THERMAL_BAND[0]}..{THERMAL_BAND[1]}, deneysel); {note}", "source": SRC_NOISE})
        else:
            checks.append({"name": "thermal floor vs book estimate", "value": None, "ok": None, "text": "not checked: " + note, "source": SRC_NOISE})
        if "slope" in tab:
            m["noise_slope"] = tab["slope"]
            if vals["n_f1"] ** 2 > 2 * tab["floor"] ** 2 and tab["slope"] is not None:   # only meaningful where 1/f dominates at 10..100 Hz (density at 1 kHz well above the floor)
                lo, hi = FLICKER_SLOPE
                checks.append({"name": "1/f slope", "value": tab["slope"], "band": [lo, hi], "ok": lo <= tab["slope"] <= hi,
                               "text": f"log-log slope of e^2 between 10 Hz and 100 Hz = {tab['slope']:.2f} (flicker: about -1; accepted {lo}..{hi}, deneysel)", "source": SRC_FLICKER})
            else:
                checks.append({"name": "1/f slope", "value": tab["slope"], "ok": None, "text": "not checked: the density at 1 kHz is not above the thermal floor (no 1/f region)", "source": SRC_FLICKER})
    else:
        checks.append({"name": "thermal floor vs book estimate", "value": None, "ok": None, "text": "not checked: the printed noise table was not readable", "source": SRC_NOISE})
    return {"status": "measured", "measures": m, "checks": checks, "files": ["noise.sp", "noise.lis"],
            "method": f".noise from 1 Hz to 1 GHz; spot at {f1:g} Hz and {f2:g} Hz; band {band[0]:g} Hz to {band[1]:g} Hz ({SRC_BAND})"}


# ====================================================================== swing
def build_swing(card, subckt, p):
    d = M._Deck(card, subckt, p)
    d.lines.append("* tMAGE swing (extras.py): inverting amplifier, gain -1 (Rin = Rf), inp at vcm, DC sweep of vin")
    d.common()
    vss = d.vss
    span = p["vdd"] - vss
    d.lines += [f"vdd_dut vdd_dut 0 dc {_g(p['vdd'])}", f"vcm_dut cm_dut 0 dc {_g(p['vcm'])}", f"vp_dut inp_dut cm_dut dc 0",
                f"vin_dut vin 0 dc {_g(p['vcm'])}", f"rin_dut vin inn_dut {_g(SWING_R)}", f"rf_dut out_dut inn_dut {_g(SWING_R)}"]
    d.instance("dut", {"input_pos": "inp_dut", "input_neg": "inn_dut", "output": "out_dut", "supply_pos": "vdd_dut", "supply_neg": d.vssn}, "out_dut")
    d.lines += [".op", f".dc vin_dut {_g(p['vcm'] - span)} {_g(p['vcm'] + span)} {_g(2 * span / SWING_N)}", ".print dc v(out_dut)"]
    return "\n".join(d.lines), ""


def swing_from_rows(rows, vss, vdd, tol=SWING_TOL):
    """Output range of the linear part of the transfer curve: points around the one whose output is nearest to mid supply where the incremental gain
    stays within `tol` of the mid gain. rows: [(vin, vout)]. -> dict or {"why": ...}."""
    n = len(rows)
    if n < 20:
        return {"why": "the DC sweep table has only %d points" % n}
    g = [None] + [(rows[i + 1][1] - rows[i - 1][1]) / (rows[i + 1][0] - rows[i - 1][0]) for i in range(1, n - 1)] + [None]
    vmid = 0.5 * (vdd + vss)
    i0 = min(range(1, n - 1), key=lambda i: abs(rows[i][1] - vmid))
    g0 = g[i0]
    lo_b, hi_b = SWING_GAIN_BAND
    if not lo_b <= abs(g0) <= hi_b or g0 > 0:
        return {"why": f"the closed-loop gain at mid supply is {g0:.2f}, not near -1 (the inverting loop is not working: output at a rail or open-loop gain too low)", "gain_mid": g0}
    i1 = i0
    while i1 - 1 >= 1 and abs(g[i1 - 1] - g0) <= tol * abs(g0):
        i1 -= 1
    i2 = i0
    while i2 + 1 <= n - 2 and abs(g[i2 + 1] - g0) <= tol * abs(g0):
        i2 += 1
    outs = [rows[i][1] for i in range(i1, i2 + 1)]
    lo, hi = min(outs), max(outs)
    clipped = i1 <= 1 or i2 >= n - 2   # the whole sweep stayed linear: the swing is larger than the sweep
    return {"out_lo": lo, "out_hi": hi, "swing": hi - lo, "gain_mid": g0, "vin_lo": rows[i2][0], "vin_hi": rows[i1][0], "clipped": clipped, "points": i2 - i1 + 1}


def _stack(devs, op, out, rails, typ, rail_nodes, pair=(), vcm=None, side=1, limit=4):
    """Series stack of `typ` devices from the output node to the rail: the device with its drain on `out`, then the same-type device whose drain is on that
    device's source, ... until a rail. Returns (limit offset from the rail in V, [names]) or (None, []) when no clean chain exists. When the chain meets an input-pair
    device its source node is set by the input (vcm - Vgs), so the limit is vcm -/+ (|Vgs| - |Vdsat|) instead (A&H 2e Eq. 5.2-12, p.185); the offset is then
    returned as ("abs", value)."""
    cands = [d for d in devs if d["d"] == out and d["type"] == typ]
    best = None
    for first in cands:
        chain, node, tot, ok, cur = [], out, 0.0, False, first
        for _ in range(limit):
            r = op.get(cur["name"])
            if not r or r.get("vdsat") is None:
                break
            chain.append(cur["name"])
            if cur["name"] in pair and vcm is not None and r.get("vgs") is not None and (r["vgs"] > 0) == (side < 0):   # NMOS (vgs > 0) limits the low side, PMOS the high side
                return ("abs", vcm + side * (abs(r["vgs"]) - abs(r["vdsat"]))), chain
            tot += abs(r["vdsat"])
            if cur["s"] in rail_nodes:
                ok = True
                break
            nxt = [d for d in devs if d["d"] == cur["s"] and d["type"] == typ and d["name"] not in chain]
            if not nxt:
                break
            cur = max(nxt, key=lambda d: abs((op.get(d["name"]) or {}).get("vdsat") or 0))
        if ok and (best is None or tot < best[0]):
            best = (tot, chain)
    return best if best else (None, [])


def swing_estimate(card, lis, vss, vdd):
    """Book estimate from the .op table: hi = VDD - sum |Vdsat| of the PMOS stack on the output, lo = VSS + sum |Vdsat| of the NMOS stack (A&H 2e Eq. 5.2-13 and Sec. 6.3)."""
    import topo as T
    roles = {}
    for pin, r in (card.get("roles") or {}).items():
        roles.setdefault(r, []).append(pin.lower())
    out = (roles.get("output") or [None])[0]
    if out is None:
        return {"why": "no output pin"}
    devs, op = _devs(card), _op(card, lis)
    if not devs or not op:
        return {"why": "no device list or .op table"}
    pos = set(roles.get("supply_pos", []))
    neg = set(roles.get("supply_neg", []) + ["0", "gnd"])
    pair = tuple((T.classify(card) or {}).get("pair", []))
    vcm = (card.get("bias") or {}).get("vcm")
    vcm = float(vcm) if vcm is not None else None
    res = {}
    for typ in sorted({d["type"] for d in devs}):
        hi_sum, hi_names = _stack(devs, op, out, pos, typ, pos, pair, vcm, +1)
        lo_sum, lo_names = _stack(devs, op, out, neg, typ, neg, pair, vcm, -1)
        if hi_sum is not None and "hi" not in res:
            res["hi"], res["hi_devs"], res["hi_pair"] = (hi_sum[1] if isinstance(hi_sum, tuple) else vdd - hi_sum), hi_names, isinstance(hi_sum, tuple)
        if lo_sum is not None and "lo" not in res:
            res["lo"], res["lo_devs"], res["lo_pair"] = (lo_sum[1] if isinstance(lo_sum, tuple) else vss + lo_sum), lo_names, isinstance(lo_sum, tuple)
    if "hi" not in res and "lo" not in res:
        return {"why": "no device stack from the output node to a rail was found"}
    return res


def _swing_reason(side, diff):
    """Script sentence for an edge that differs from the saturation estimate by more than SWING_EST_TOL (empty when it agrees)."""
    if abs(diff) <= SWING_EST_TOL:
        return ""
    beyond = diff > 0 if side == "hi" else diff < 0   # measured edge closer to the rail than the saturation limit
    if beyond:
        return "; the edge lies beyond the saturation limit: the output device goes into triode while the closed-loop gain is still inside the band (high open-loop gain)"
    return "; the edge lies inside the saturation limit: the closed-loop gain left the band before the output device reached Vdsat (low open-loop gain near the edge, or another device limits)"


def run_swing(pl, wd, tests):
    card, subckt = pl.card, pl.circ["subckt"]
    ok, why = M.applicable(card)
    if not ok:
        return {"status": "not_measured", "reason": "the measurement methods are not applicable to this card: " + why}
    if M.is_fd(card):
        return {"status": "not_measured", "reason": M.FD_FOLLOWER}
    p = M.resolve("ac_loop", {}, card)
    vss = float((card.get("bias") or {}).get("vss", 0.0))
    body, meas = build_swing(card, subckt, p)
    (wd / "swing.sp").write_text(pl.assemble("swing", body, meas))
    r = sim.run_hspice(wd, "swing.sp")
    lis = (wd / "swing.lis").read_text(errors="replace") if (wd / "swing.lis").exists() else ""
    if "Unable to checkout" in r["stdout"] or "Unable to checkout" in lis:
        raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
    prob = sim.lis_problems(wd, "swing")
    rows = _read_table(lis, "volt", 2) or _read_table(lis, "vin_dut", 2)
    if prob["errors"] or not rows:
        return {"status": "not_measured", "reason": "swing deck: " + " | ".join(prob["errors"][:3] or ["the DC sweep table is missing"])}
    sw = swing_from_rows(rows, vss, p["vdd"])
    if sw.get("why"):
        return {"status": "not_measured", "reason": sw["why"]}
    m = {"swing": sw["swing"], "out_lo": sw["out_lo"], "out_hi": sw["out_hi"], "gain_mid": sw["gain_mid"], "vdd": p["vdd"], "vss": vss, "tol": SWING_TOL}
    checks = []
    if sw["clipped"]:
        checks.append({"name": "sweep range", "ok": False, "value": None, "text": "the closed-loop gain stayed linear over the whole sweep: the swing is larger than the sweep range", "source": SRC_SWING_METHOD})
    try:   # v5.9a: as for noise, a failed book check does not remove the measured swing
        est = swing_estimate(card, lis, vss, p["vdd"])
    except Exception as e:   # noqa: BLE001
        est = {"why": f"{type(e).__name__}: {e}"}
    if est.get("why"):
        checks.append({"name": "swing vs VDD - VSD,sat / VSS + VDS,sat", "ok": None, "value": None, "text": "not checked: " + est["why"], "source": SRC_SWING_LIMIT})
    else:
        for side, key, meas_v in (("hi", "out_hi", sw["out_hi"]), ("lo", "out_lo", sw["out_lo"])):
            if side in est:
                diff = meas_v - est[side]
                m["est_" + side], m["est_" + side + "_devs"] = est[side], est[side + "_devs"]
                m["est_" + side + "_diff"] = diff
                checks.append({"name": f"output {'high' if side == 'hi' else 'low'} limit vs book estimate", "value": diff, "ok": abs(diff) <= SWING_EST_TOL,
                               "text": f"measured {meas_v:.3f} V, estimate {est[side]:.3f} V from {'VDD' if side == 'hi' else 'VSS'} {'-' if side == 'hi' else '+'} Vdsat of {', '.join(est[side + '_devs'])}{' (input-pair device: VCM -/+ (|Vgs| - |Vdsat|), Eq. 5.2-12)' if est.get(side + '_pair') else ''} (difference {diff * 1e3:+.0f} mV, accepted +-{SWING_EST_TOL * 1e3:.0f} mV, deneysel){_swing_reason(side, diff)}",
                               "source": SRC_SWING_LIMIT})
    return {"status": "measured", "measures": m, "checks": checks, "files": ["swing.sp", "swing.lis"],
            "method": f"inverting gain -1, R = {SWING_R:g} ohm, DC sweep; range where the closed-loop gain is within {SWING_TOL * 100:g} % of the mid value ({SRC_SWING_METHOD})"}


# ====================================================================== loop gain (informational)
SRC_LSTB = ("HSPICE User Guide X-2025.06 .lstb pp.297-299; Middlebrook 1975 DOI 10.1080/00207217508920421; Tian et al. 2001 DOI 10.1109/101.900125")


def run_stb_loop(pl, wd, tests):
    card, subckt = pl.card, pl.circ["subckt"]
    ok, why = M.applicable(card)
    if not ok:
        return {"status": "not_measured", "reason": "the measurement methods are not applicable to this card: " + why}
    if M.is_fd(card):
        return {"status": "not_measured", "reason": M.FD_FOLLOWER}
    p = M.resolve("ac_loop", {}, card)
    ac_deck = wd / "ac_loop_agent.sp"   # the same common mode and start frequency as the ac_loop result, when that deck exists
    if ac_deck.exists():
        txt = ac_deck.read_text(errors="replace")
        for key, rx in (("vcm", r"(?m)^vcm_d cm_d 0 dc (\S+)"), ("flo", r"(?m)^\.ac dec \d+ (\S+)")):
            found = re.search(rx, txt)
            if found:
                p[key] = M._num_si(found.group(1))
    body, meas = M.build_stb_loop(card, subckt, p)
    (wd / "stb_loop.sp").write_text(pl.assemble("stb_loop", body, meas))
    r = sim.run_hspice(wd, "stb_loop.sp")
    lis = (wd / "stb_loop.lis").read_text(errors="replace") if (wd / "stb_loop.lis").exists() else ""
    if "Unable to checkout" in r["stdout"] or "Unable to checkout" in lis:
        raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
    prob = sim.lis_problems(wd, "stb_loop")
    vals, failed = sim.read_measures(wd, "stb_loop", with_failed=True)
    m = {k: vals[k] for k in ("loop_t0_db", "loop_ugf", "loop_pm") if k in vals}
    if prob["errors"] or not m:
        return {"status": "not_measured", "reason": "stb_loop deck: " + " | ".join((prob["errors"] + ([f"failed .meas: {', '.join(failed)}"] if failed else []))[:3] or ["no .meas result"])}
    m["vcm"] = p["vcm"]
    vout = M.op_nodes(lis).get("out_d")
    if vout is not None:
        m["vout_dc"] = vout
    return {"status": "measured", "measures": m, "checks": [], "files": ["stb_loop.sp", "stb_loop.lis"], "failed": failed,
            "method": f".lstb on a unity follower (includes input loading), informational, not graded ({SRC_LSTB})"}


# ====================================================================== driver
def switched_on(pl):
    import os
    return os.environ.get("TMAGE_EXTRAS") != "0" and pl.ctx.get("extras") is not False


def enabled(pl):
    return switched_on(pl) and _is_opamp(pl)


def run_loop(pl, ci, wd, tests):
    """v5.8 (WP10): the loop gain alone, for a circuit whose topology id is not an op-amp family (user netlists carry "unknown"). Informational, never graded."""
    if not pl.card:
        r = {"status": "not_measured", "reason": "no circuit card (the run stopped before the card was built)"}
    else:
        try:
            r = run_stb_loop(pl, wd, tests)
        except RuntimeError as e:
            if "Unable to checkout" in str(e):
                raise
            r = {"status": "not_measured", "reason": f"{type(e).__name__}: {e}"}
        except Exception as e:   # noqa: BLE001  an extra test never stops the run
            r = {"status": "not_measured", "reason": f"{type(e).__name__}: {e}"}
    pl.lg.info("stb_loop: " + ("measured" if r["status"] == "measured" else f"not measured ({r['reason']})"), test="stb_loop")
    return {"stb_loop": r}


def run_one(pl, name, wd, tests):
    """v5.9a: one extra test ("noise" / "swing") on explicit request, for any op-amp card. Never raises (except the licence error)."""
    if not pl.card:
        r = {"status": "not_measured", "reason": "no circuit card (the run stopped before the card was built)"}
    else:
        try:
            r = {"noise": run_noise, "swing": run_swing}[name](pl, wd, tests)
        except RuntimeError as e:
            if "Unable to checkout" in str(e):
                raise
            r = {"status": "not_measured", "reason": f"{type(e).__name__}: {e}"}
        except Exception as e:   # noqa: BLE001  an extra test never stops the run
            r = {"status": "not_measured", "reason": f"{type(e).__name__}: {e}"}
    pl.lg.info(f"{name} (requested): " + ("measured" if r["status"] == "measured" else f"not measured ({r['reason']})"), test=name)
    return r


def run_all(pl, ci, wd, tests):
    """{"noise": {...}, "swing": {...}, "stb_loop": {...}} for one candidate. Never raises (except the licence error, which stops every run alike)."""
    out = {}
    for name, fn in (("noise", run_noise), ("swing", run_swing), ("stb_loop", run_stb_loop)):
        if not pl.card:
            out[name] = {"status": "not_measured", "reason": "no circuit card (the run stopped before the card was built)"}
            continue
        try:
            out[name] = fn(pl, wd, tests)
        except RuntimeError as e:
            if "Unable to checkout" in str(e):
                raise
            out[name] = {"status": "not_measured", "reason": f"{type(e).__name__}: {e}"}
        except Exception as e:   # noqa: BLE001  an extra test never stops the run
            out[name] = {"status": "not_measured", "reason": f"{type(e).__name__}: {e}"}
        if out[name]["status"] != "measured":
            pl.lg.warn(f"{name}: not measured ({out[name]['reason']})", test=name)
        else:
            pl.lg.info(f"{name}: measured", test=name, measures=out[name]["measures"])
    return out
