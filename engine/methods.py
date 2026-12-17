"""Circuit-independent measurement methods for OTA-like circuits (CMRR, PSRR, slew rate, offset).

A method is a named procedure ("three DUT copies D/C/S", "unity-gain follower with a current sensor"). Pins, supplies
and bias sources are derived from the circuit card (`roles`, `bias`, `icmr`), never from pin names. The model chooses the
method parameters inside ranges that come from the card; the script builds the deck, validates the result and reports
what it saw. HSPICE decks are written here, the model never writes element lines for these tests.

Roles used from the card: input_pos, input_neg, output, supply_pos, supply_neg (required), bias_voltage, bias_current
(optional, any number). Any other role makes the methods not applicable (the caller then falls back to the model deck).
"""
import re

import timescale as TS   # S3a: time/frequency scales from the circuit's own numbers (B10)

REQUIRED = ("input_pos", "input_neg", "output", "supply_pos", "supply_neg")
BIAS_ROLES = ("bias_voltage", "bias_current")
METHODS = {"cmrr": "ac_rejection", "psrr": "ac_rejection", "tran_slew": "slew_follower", "offset": "offset_follower",
           "ac_loop": "ac_response", "power_area": "supply_power"}
SERVO_LC = "1g"          # large DC servo: L = C = 1 G, AC measurements start at 0.1 Hz or above
TD, TE, PW = 5e-9, 50e-12, 20e-9
PW_SLEW = 100e-9
# fco slew step (folded cascode): input range plus this much on each side, clipped to the rails. Value is EMPIRICAL (E14), not from a textbook.
SLEW_EXT = 0.20
OLD_RAIL = {"td": 20e-9, "te": 50e-12, "pw": 200e-9, "tstop": 400e-9, "step": 20e-12}   # rail-step fallback deck constants (S3a: derived when circuit data exist)
TE_SLEW = 10e-12        # slew input edge: far shorter than the output transition, the input never limits the slope
SLEW_MIN_STEP = 0.2     # V
TSO_SLEW_HALF = 0.25    # fallback only (card without vov_in): two-stage half-step vcm +- this (V), logged when used
# tso slew step (E16): half-step h = SLEW_K * max(Vov_in, VOV_FLOOR), step vcm +- h clipped to the ICMR edges and the rails.
# SLEW_K = sqrt(2)/0.4 = 3.54: a MOS pair is fully switched at sqrt(2)*Vov (Razavi, Fundamentals of Microelectronics, Ch.10 eq. 10.146;
#   Sansen, Analog Design Essentials, Ch.3 p.102-103); the 0.4 is the 20-80 % window of the output swing in which the slope is measured.
# VOV_FLOOR = 2nkT/q ~ 70-80 mV: below it the pair is in weak/moderate inversion and Vov is not the switching scale
#   (Sansen, Analog Design Essentials, Ch.1 p.19). Vov_in = mean(Vgs-|Vth|) of the input pair at the card vcm (card auto.vov_in).
VOV_FLOOR = 0.075
SLEW_K = 3.54
SR_BOUND = (0.90, 1.2)  # slew (peak dV/dt inside the 20-80 % window) / (I_tail / C_out,tot, S0c; was C_L): textbook SR = I_tail / C_tot; manual check 0.90-1.07 on 9 DAs (docs/47)
FOLLOW_TOL = 0.03       # V: the follower output must settle within this of both step levels (step inside the output range)
STEER_MAX = 0.2         # during the 20-80 % window the off-side input device must carry < 20 % of I_tail (pair fully switched)
HIGH_GAIN_DB = 60.0      # above this the open-loop operating point needs a DC servo (observed on 5T, two-stage and folded-cascode OTAs)


def _g(x):
    return f"{x:.6g}"


def _fstop(ts, old, old_text):
    """Upper frequency of an .ac sweep: the old literal when the circuit gives nothing or the value is unchanged, else the derived one (S3a, timescale.ac_stop)."""
    f = TS.ac_stop(ts, old)
    return old_text if f == old else _g(f)


def pins_by_role(card):
    out = {}
    for pin in card["pins"]:
        out.setdefault(card["roles"].get(pin, "unknown"), []).append(pin)
    return out


def applicable(card):
    """(ok, reason). The methods need the five required roles once each and only known bias roles besides."""
    r = pins_by_role(card)
    for role in REQUIRED:
        if len(r.get(role, [])) != 1:
            return False, f"card has {len(r.get(role, []))} pins with role {role} (need exactly 1)"
    extra = {k for k in r if k not in REQUIRED and k not in BIAS_ROLES}
    if extra:
        return False, "unsupported pin roles: " + ", ".join(sorted(extra))
    b = card.get("bias") or {}
    for pin in r.get("bias_voltage", []):
        if _bias_v(card, pin) is None:
            return False, f"no bias voltage value for pin {pin}"
    for pin in r.get("bias_current", []):
        if not isinstance(b.get("ibias"), (int, float)):
            return False, f"no bias current value for pin {pin}"
    return True, ""


def _bias_v(card, pin):
    b = card.get("bias") or {}
    v = b.get("vbias")
    if isinstance(v, dict):
        return v.get(pin)
    return b[pin] if b.get(pin) is not None else v   # per-pin value stored under the pin name


_LOGGED = set()


def slew_bounds(card):
    """tso/fco only (None otherwise): the script-computed slew step and the allowed bounds for vl/vh (E16/E17 rule).
    tso: h = SLEW_K*max(vov_in, VOV_FLOOR), step vcm +- h clipped to the ICMR edges and the rails; fco: ICMR +- SLEW_EXT clipped to the rails.
    The step must be at least this big (vl <= vl_s, vh >= vh_s), at most the ICMR/rails (tso) or the rails (fco)."""
    ty = _topo_type(card)
    if ty not in ("tso", "fco"):
        return None
    b, (lo, hi) = card.get("bias") or {}, card.get("icmr") or [0.0, 0.0]
    vdd, vss = float(b.get("vdd", 1.2)), float(b.get("vss", 0.0))
    vcm = float(b.get("vcm", (lo + hi) / 2))
    out = {"type": ty, "vcm": vcm}
    if ty == "tso":
        vov = (card.get("auto") or {}).get("vov_in")
        if vov is None:
            h = TSO_SLEW_HALF
            if card.get("id") not in _LOGGED:
                _LOGGED.add(card.get("id"))
                import logging
                logging.getLogger("tmage").warning("slew step: card %s has no auto.vov_in, fallback half-step %.2f V", card.get("id"), h)
            out.update(vov=None, h=h, src="fallback TSO_SLEW_HALF (no vov_in on the card)")
        else:
            h = SLEW_K * max(float(vov), VOV_FLOOR)
            out.update(vov=float(vov), h=h, src="Razavi Ch.10 eq.10.146 with Sansen Ch.1 p.19 / Ch.3 p.102-103: h = 3.54*max(Vov_in, 0.075 V)")
        e_lo, e_hi = max(vss, lo), min(vdd, hi)
        out.update(vl_s=round(max(e_lo, vcm - h), 3), vh_s=round(min(e_hi, vcm + h), 3), vl_min=round(e_lo, 3), vh_max=round(e_hi, 3))
    else:
        out.update(vov=None, h=None, src="input range +- %.2f V (empirical, E14)" % SLEW_EXT,
                   vl_s=round(max(vss, lo - SLEW_EXT), 3), vh_s=round(min(vdd, hi + SLEW_EXT), 3), vl_min=round(vss, 3), vh_max=round(vdd, 3))
    out["h_lo"], out["h_hi"] = round(vcm - out["vl_s"], 3), round(out["vh_s"] - vcm, 3)
    return out


def suggestions(card):
    """Starting values the model sees as hints; every value is derived from the card (icmr, bias), not from golden numbers."""
    b, (lo, hi) = card.get("bias") or {}, card.get("icmr") or [0.0, 0.0]
    vdd = float(b.get("vdd", 1.2))
    vcm = float(b.get("vcm", (lo + hi) / 2))
    # slew step rule (docs/47): the largest step inside the input range, so the input pair is switched fully to one side;
    # the measurement itself checks that (pair_steer) and compares the slope with the tail current limit I_tail / C_L
    # 0.1 V past each edge of the input range (clipped to the rails): a narrow range (0.17 V) cannot overdrive the pair
    # (off-side keeps 10 %); the window follows the output, the tail current is read during slewing (docs/49)
    sb = slew_bounds(card)
    ext = SLEW_EXT if _topo_type(card) == "fco" else 0.0   # DA (ota5t): unchanged rule, step = input range
    vl, vh = round(max(float(b.get("vss", 0.0)), lo - ext), 3), round(min(vdd, hi + ext), 3)
    if sb is not None:   # tso/fco: the script-computed step (slew_bounds), DA is untouched
        vl, vh = sb["vl_s"], sb["vh_s"]
    return {"vcm": vcm, "cl": float(b.get("cl", 1e-12)), "flo": 10.0, "servo": False, "vl": vl, "vh": vh, "vdd": vdd}


VCM_MARGIN = 0.10   # E7: the common mode stays this fraction of the input range away from both edges (devices at the edge are barely saturated)
FLO_MAX = 1e3       # E7: low-frequency gain points well below the -3 dB bandwidth of every circuit seen so far (>= 300 kHz)


def ranges(card):
    lo, hi = card.get("icmr") or [0.0, float((card.get("bias") or {}).get("vdd", 1.2))]
    vdd = float((card.get("bias") or {}).get("vdd", 1.2))
    m = VCM_MARGIN * (hi - lo)
    cl = float((card.get("bias") or {}).get("cl", 1e-12))
    r = {"vcm": (round(lo + m, 3), round(hi - m, 3)), "cl": (cl, cl), "flo": (0.1, FLO_MAX), "vl": (0.0, vdd), "vh": (0.0, vdd)}
    sb = slew_bounds(card)
    if sb is not None:   # tso/fco: vl at most vcm - h_min, vh at least vcm + h_min (step at least the computed bound), inside ICMR/rails
        r["vl"], r["vh"] = (sb["vl_min"], round(sb["vl_s"] + 1e-3, 4)), (round(sb["vh_s"] - 1e-3, 4), sb["vh_max"])
    return r


def check_params(test_id, params, card):
    """Errors the model can act on; unknown keys are ignored, missing keys take the suggestion."""
    errs, rg, p = [], ranges(card), params or {}
    for k in ("vcm", "flo", "vl", "vh"):
        if k == "vcm" and test_id in FIXED_VCM:
            continue
        if k in p:
            try:
                v = float(p[k])
            except (TypeError, ValueError):
                eg = suggestions(card).get(k, (rg[k][0] + rg[k][1]) / 2)
                errs.append(f"{k} must be ONE plain number such as {eg:g}, not a range or text (got {p[k]!r})")
                continue
            lo, hi = rg[k]
            if not lo <= v <= hi and k in ("vl", "vh") and slew_bounds(card) is not None:
                sb = slew_bounds(card)
                hh = ("half-step h = %.3f V (Vov_in %.3f V, floor %.3f V)" % (sb["h"], sb["vov"], VOV_FLOOR)) if sb["vov"] is not None else \
                    ("half-step %.3f V" % (sb["h"] if sb["h"] is not None else max(sb["h_lo"], sb["h_hi"])))
                errs.append(f"{k}={v:g} outside the allowed {lo:g}..{hi:g} V: the step must reach at least vl={sb['vl_s']:g} and vh={sb['vh_s']:g} "
                            f"(vcm {sb['vcm']:g} V, {hh}) and stay inside {sb['vl_min']:g}..{sb['vh_max']:g} V")
            elif not lo <= v <= hi:
                errs.append(f"{k}={v:g} outside {lo:g}..{hi:g} (derived from the card)")
    if test_id == "tran_slew" and "vl" in p and "vh" in p and not errs:
        if float(p["vh"]) - float(p["vl"]) < SLEW_MIN_STEP:
            errs.append(f"vh - vl must be at least {SLEW_MIN_STEP:g} V so that the input pair switches fully (slew-limited step)")
    return errs


FIXED_VCM = ("cmrr", "psrr", "offset")   # E9: defined at the card's balanced common mode; the model cannot move it


def resolve(test_id, params, card):
    s = suggestions(card)
    p = dict(s)
    for k, v in (params or {}).items():
        if k == "vcm" and test_id in FIXED_VCM:
            continue
        if k in ("vcm", "flo", "vl", "vh"):   # E7: cl is the card's load, never the model's
            try:
                p[k] = float(v)
            except (TypeError, ValueError):
                pass
        elif k == "servo":
            p["servo"] = bool(v) if not isinstance(v, str) else v.lower() in ("1", "true", "yes", "on")
    return p


# ---------------------------------------------------------------- deck building
class _Deck:
    def __init__(self, card, subckt, p):
        self.card, self.subckt, self.p = card, subckt, p
        self.roles = pins_by_role(card)
        self.lines = []
        self.vss = float((card.get("bias") or {}).get("vss", 0.0))

    def common(self):
        self.lines.append(f"vss vss 0 {_g(self.vss)}")
        for pin in self.roles.get("bias_voltage", []):
            self.lines.append(f"vb_{pin} b_{pin} 0 {_g(_bias_v(self.card, pin))}")

    def instance(self, tag, nodes, out):
        """nodes: role -> node name for the five required roles; bias pins get shared nets or a per-copy current source."""
        pinnode = {}
        for pin in self.card["pins"]:
            role = self.card["roles"].get(pin)
            if role in REQUIRED:
                pinnode[pin] = nodes[role]
            elif role == "bias_voltage":
                pinnode[pin] = f"b_{pin}"
            elif role == "bias_current":
                pinnode[pin] = f"ib_{pin}_{tag}"
                # card["bias_current_dir"]: "sink" (default, pin -> vss, PMOS-diode bias) or "source" (supply -> pin, NMOS-diode bias)
                if str(self.card.get("bias_current_dir", "sink")).lower() == "source":
                    self.lines.append(f"ib_{pin}_{tag} {nodes['supply_pos']} ib_{pin}_{tag} dc {_g(self.card['bias']['ibias'])}")
                else:
                    self.lines.append(f"ib_{pin}_{tag} ib_{pin}_{tag} vss dc {_g(self.card['bias']['ibias'])}")
        self.lines.append(f"x{tag} " + " ".join(pinnode[p] for p in self.card["pins"]) + f" {self.subckt}")
        self.lines.append(f"cl_{tag} {out} 0 {_g(self.p['cl'])}")


def _ac_copy(d, tag, ac_p, ac_n, vdd_ac):
    """One DUT copy: own supply, input common mode vcm; vinp = cm + series AC source, vinn = (cm or servo node) + series AC source."""
    p, out = d.p, f"out_{tag}"
    d.lines += [f"vdd_{tag} vdd_{tag} 0 dc {_g(p['vdd'])}" + (" ac 1" if vdd_ac else ""), f"vcm_{tag} cm_{tag} 0 dc {_g(p['vcm'])}"]
    d.lines.append(f"vp_{tag} inp_{tag} cm_{tag} dc 0" + (f" ac {ac_p[0]:g} {ac_p[1]:g}" if ac_p else ""))
    if p["servo"]:
        d.lines += [f"lfb_{tag} {out} nx_{tag} {SERVO_LC}", f"cfb_{tag} nx_{tag} 0 {SERVO_LC}"]
        base = f"nx_{tag}"
    else:
        base = f"cm_{tag}"
    d.lines.append(f"vn_{tag} inn_{tag} {base} dc 0" + (f" ac {ac_n[0]:g} {ac_n[1]:g}" if ac_n else ""))
    d.instance(tag, {"input_pos": f"inp_{tag}", "input_neg": f"inn_{tag}", "output": out, "supply_pos": f"vdd_{tag}", "supply_neg": "vss"}, out)


def build_probe(card, subckt, p, ts=None):
    """Plain (no servo) copy D only: DC output and open-loop gain. Used as an observation, not as a result."""
    q = dict(p, servo=False)
    d = _Deck(card, subckt, q)
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    d.lines += [".op", f".ac dec 5 {_g(min(q['flo'], 1.0))} {_fstop(ts, 1e9, '1g')}"]
    return "\n".join(d.lines), f".meas ac ad_plain find vdb(out_d) at={_g(q['flo'])}"


def build_ac_rejection(card, subckt, p, ts=None):
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE ac_rejection (method card): D differential, C common mode, S supply; same DC point in all copies")
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    _ac_copy(d, "c", (1, 0), (1, 0), False)
    _ac_copy(d, "s", None, None, True)
    d.lines += [".op", f".ac dec 20 {_g(min(p['flo'], 1.0))} {_fstop(ts, 1e9, '1g')}"]
    f = _g(p["flo"])
    meas = [f".meas ac ad_db find vdb(out_d) at={f}", f".meas ac acm_db find vdb(out_c) at={f}",
            f".meas ac avdd_db find vdb(out_s) at={f}", ".meas ac cmrr param='ad_db-acm_db'", ".meas ac psrr param='ad_db-avdd_db'"]
    return "\n".join(d.lines), "\n".join(meas)


def _topo_type(card):
    import topo as T
    return (T.classify(card) or {}).get("type")


def slew_devices(card):
    """Topology (engine/topo.py) when the netlist is recognised: pair, tail, and for tso/fco the extra devices of the slew limit.
    Falls back to the older rules below."""
    import topo as T
    t = T.classify(card)
    if t and t["type"] in ("tso", "fco"):   # DA (ota5t) keeps the E9-state finder untouched
        return t
    return _slew_devices_old(card)


def _slew_devices_old(card):
    """Input pair and tail device names (inside the subckt) from the card's device list, or None.
    Pair: the two devices whose gates are the input pins and that share a non-rail source; tail: the device whose drain is that node."""
    devs = (card.get("auto") or {}).get("devices") or []
    t = card.get("textbook") or {}
    if not devs:  # hand-written cards (Golden90) have no device list: tail from the textbook roles, no pair-steering check
        return {"pair": [], "tail": t["tail"].lower()} if t.get("tail") else None
    r = {role: [p.lower() for p, x in card["roles"].items() if x == role] for role in ("input_pos", "input_neg", "supply_pos", "supply_neg")}
    ins = set(r["input_pos"] + r["input_neg"])
    rails = set(r["supply_pos"] + r["supply_neg"] + ["0"])
    pair = [d for d in devs if d["g"] in ins and d["s"] not in rails]
    if len(pair) != 2 or pair[0]["s"] != pair[1]["s"]:
        return None
    tail = [d for d in devs if d["d"] == pair[0]["s"] and d["s"] in rails]
    if len(tail) != 1:
        return None
    return {"pair": [pair[0]["name"].lower(), pair[1]["name"].lower()], "tail": tail[0]["name"].lower()}


def _ip(card, x, dev):
    """Element path of DUT device `dev` below the DUT instance `x` for i1(): `xdut.m2` (bare M, SAED90) or, for wrapper technologies, the path
    the card recorded from the .op table (`xdut.xm2.m0`, mospath.py)."""
    import mospath
    return f"{x}.{mospath.rel(card.get('mos_paths'), dev)}"


def _slew_meas(card, p, a, b, t_op, tag="dut"):
    """Measures of one slew deck: 20-80 % average slope on both edges, SR = min of the two, peak slope (diagnostic),
    tail current before the step, off-side current of the input pair inside each window (pair fully switched?)."""
    # a, b: 20 % / 80 % levels (numbers, or measure names of the output swing reached). Slew rate (Sedra 2.8.3, Razavi):
    # the slope while the tail current alone charges the load = peak dV/dt inside the 20-80 % window, both edges, SR = min.
    m = [f".meas tran t20 when v(out)='{a}' rise=1", f".meas tran t80 when v(out)='{b}' rise=1",
         f".meas tran f80 when v(out)='{b}' fall=1", f".meas tran f20 when v(out)='{a}' fall=1",
         ".meas tran sr_rise max deriv('v(out)') from='t20' to='t80'",     # E22 candidate C: derivative of v(out) (no sensor), .option method=gear in the deck
         ".meas tran sr_fall_n min deriv('v(out)') from='f80' to='f20'",
         ".meas tran sr_fall param='abs(sr_fall_n)'",
         ".meas tran slewrate param='min(sr_rise,sr_fall)'",
         "* 20-80 % average slope (datasheet style): second value, lower when part of the window is linear settling",
         f".meas tran sr_avg param='(({b})-({a}))/(t80-t20)'",
         f".meas tran isupply find par('abs(i(vdd))') at={_g(t_op)}"]
    sd = slew_devices(card)
    if sd:
        x = f"x{tag}"
        if sd.get("type") in (None, "ota5t"):   # DA: unchanged (E9 state), tail current before the step
            m += [f".meas tran itail find par('abs(i1({_ip(card, x, sd['tail'])}))') at={_g(t_op)}"]
        else:   # tso/fco: tail current DURING slewing (average inside both windows)
          m += [f".meas tran itail_r avg par('abs(i1({_ip(card, x, sd['tail'])}))') from='t20' to='t80'",
              f".meas tran itail_f avg par('abs(i1({_ip(card, x, sd['tail'])}))') from='f80' to='f20'",
              ".meas tran itail param='0.5*(itail_r+itail_f)'"]
        for k, dev in zip("ab", sd["pair"]):
            m += [f".meas tran ioff_r{k} min par('abs(i1({_ip(card, x, dev)}))') from='t20' to='t80'",
                  f".meas tran ioff_f{k} min par('abs(i1({_ip(card, x, dev)}))') from='f80' to='f20'"]
        if len(sd["pair"]) == 2:
            m += [".meas tran pair_steer param='max(min(ioff_ra,ioff_rb),min(ioff_fa,ioff_fb))/itail'"]
        import topo as T
        for dev in ([sd["out_src"]] if sd.get("out_src") else []) + list(sd.get("fold") or []):
            m += [f".meas tran i_{dev} avg par('abs(i1({_ip(card, x, dev)}))') from='t20' to='t80'"]
        ed = T.fco_edge_limits(sd, float(p.get("cl") or 1e-12)) if sd.get("type") == "fco" else None
        if ed:   # E17: fold currents of each edge in its own window; ratio = min over edges of sr_edge / limit_edge
            for dev in sd["fold"]:
                m += [f".meas tran i_{dev}_r param='i_{dev}'", f".meas tran i_{dev}_f avg par('abs(i1({_ip(card, x, dev)}))') from='f80' to='f20'"]
            m += [f"* textbook slew limit, topology fco: {T.limit_text(sd)}", f".meas tran sr_lim_r param='{ed[0]}'", f".meas tran sr_lim_f param='{ed[1]}'",
                  ".meas tran sr_ratio param='min(sr_rise/sr_lim_r,sr_fall/sr_lim_f)'", ".meas tran sr_lim param='slewrate/sr_ratio'"]
        e = T.slew_limit_expr(sd, float(p.get("cl") or 1e-12)) if sd.get("type") else None
        if e:
            m += [f"* textbook slew limit, topology {sd['type']}: {T.limit_text(sd)}", f".meas tran sr_lim param='{e}'"]
        # S0c: current numerators (no capacitance); the engine divides them by the measured C_out,tot (T.slew_limit_ctot)
        nums = T.slew_numerators(sd) if sd.get("type") else {}
        if nums:
            m += ["* S0c: current numerators of the limit; the check divides by the measured total output-node capacitance"]
            m += [f".meas tran {k} param='{v}'" for k, v in nums.items()]
    return m


def _follower(d, vin_src):
    r = d.roles
    d.lines.append(vin_src)
    d.instance("dut", {"input_pos": "vin", "input_neg": "out", "output": "out", "supply_pos": "vdd", "supply_neg": "vss"}, "out")


def build_slew_follower(card, subckt, p, ts=None):
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE slew_follower (method card): unity-gain follower, pulse on the positive input, slope = deriv of v(out) (gear)")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    PW = PW_SLEW if _topo_type(card) in ("tso", "fco") else globals()["PW"]   # DA unchanged; long enough for a slow two-stage output (0.5 V at 10 V/us = 50 ns); the peak slope does not depend on it
    # S3a: with circuit data (ts, from the follower .op probe) PW/TD/TE/step come from dv and the predicted SR/UGF (timescale.py); without, the old constants
    TD_, TE_, PW, tstop, step, _d = TS.slew_times(ts, abs(p["vh"] - p["vl"]), PW, {"td": TD, "te": TE_SLEW, "pw": PW, "step": 1e-12})
    _follower(d, f"vin vin 0 pulse {_g(p['vl'])} {_g(p['vh'])} {_g(TD_)} {_g(TE_)} {_g(TE_)} {_g(PW)} {_g(tstop)}")
    d.lines += [".option method=gear", f".tran {'1p' if step == 1e-12 else _g(step)} {_g(tstop)}"]   # gear: no trapezoidal ringing in the derivative (E21/E22)
    # the input steps across the whole input range (pair strongly overdriven, tail stays saturated); the output may stop at the
    # edge of its own range, so the window is 20-80 % of the OUTPUT swing actually reached (vout_lo..vout_hi of this deck), docs/47
    meas = [f".meas tran vout_hi find v(out) at={_g(TD_ + PW - 1e-9)}", f".meas tran vout_lo find v(out) at={_g(tstop - 1e-9)}",
            ".meas tran lv20 param='vout_lo+0.2*(vout_hi-vout_lo)'", ".meas tran lv80 param='vout_lo+0.8*(vout_hi-vout_lo)'"]
    meas += _slew_meas(card, p, "lv20", "lv80", TD_ - min(1e-9, TD_ / 2))   # sample just before the edge (1 ns; half the delay when the derived delay is shorter)
    return "\n".join(d.lines), "\n".join(meas)


_SI = {"a": 1e-18, "f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6, "x": 1e6, "g": 1e9, "t": 1e12}


def cout_probe_deck(deck_text, p):
    """S0c: the follower deck (assembled) with the input frozen at the middle of its step, 0.5*(vl+vh), HSPICE .option captab and .op instead of the
    analysis. The follower output sits at about that level, so the captab nodal capacitance of node `out` is C_out,tot at mid swing (C_L + all
    device capacitances on the node, + Cc for a Miller stage). Same stimulus-freezing pattern as the W21 follower frozen-op decks (agent.guard_margin_follower)."""
    keep = [l for l in deck_text.splitlines() if not re.match(r"\s*\.(dc|tran|meas|measure|end|option\s+captab)\b", l, re.I)]
    vm = 0.5 * (float(p["vl"]) + float(p["vh"]))
    deck = [re.sub(r"^(\s*vin\s+vin\s+0\s+).*$", lambda m: f"{m.group(1)}{_g(vm)}", l, flags=re.I) if re.match(r"\s*vin\s+vin\s+0\b", l, re.I) else l for l in keep]
    return "\n".join(deck + [".option captab", ".op", ".end", ""])


def parse_cout(lis_text, node="out"):
    """S0c: nodal capacitance (F) of top-level node `node` from the HSPICE captab table in a .lis, or None. The follower decks name the output
    `out` themselves (method card), so no DUT-internal name is used."""
    i = lis_text.find("nodal  capacitance table")
    if i < 0:
        i = lis_text.lower().find("nodal capacitance table")
    if i < 0:
        return None
    m = re.search(r"(?<![\w:.])0:" + re.escape(node) + r"\s*=\s*([-+]?[0-9.]+(?:[eE][-+]?\d+)?)\s*(meg|[afpnumkxgt])?(?![\w])", lis_text[i:], re.I)
    if not m:
        return None
    return float(m.group(1)) * (_SI[m.group(2).lower()] if m.group(2) else 1.0)


def build_slew_rail(card, subckt, p, levels=None, ts=None):
    """Fallback for a follower step that cannot be measured inside the input range: rail-to-rail overdrive 0 -> VDD.
    First deck (levels=None): the output swing. Second deck: average slope between 40 % and 60 % of that swing, both edges."""
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE slew_follower, rail-step fallback: unity-gain follower, PULSE 0 -> VDD, slope in the middle of the output swing")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    ro = OLD_RAIL
    td, te, pw, tstop, step, _d = TS.slew_times(ts, float(p["vdd"]), ro["pw"], ro)
    if (td, te, pw, tstop, step) == (ro["td"], ro["te"], ro["pw"], ro["tstop"], ro["step"]):   # unchanged: the old literals (byte-identical decks)
        _follower(d, f"vin vin 0 pulse 0 {_g(p['vdd'])} 20n 50p 50p 200n 400n")
        d.lines += [".option method=gear", ".tran 20p 400n"]
        w_hi, w_lo, t_op = "from=20n to=220n", "from=1n to=19n", 19e-9
    else:   # S3a: the rail step (dv = VDD - VSS) on the derived time scale; measuring windows follow td/pw (old: 20n..220n and 1n..19n)
        _follower(d, f"vin vin 0 pulse 0 {_g(p['vdd'])} {_g(td)} {_g(te)} {_g(te)} {_g(pw)} {_g(tstop)}")
        d.lines += [".option method=gear", f".tran {_g(step)} {_g(tstop)}"]
        w_hi, w_lo, t_op = f"from={_g(td)} to={_g(td + pw)}", f"from={_g(td / 20)} to={_g(td - td / 20)}", td - td / 20
    if levels is None:
        meas = [f".meas tran vout_hi max v(out) {w_hi}", f".meas tran vout_lo min v(out) {w_lo}"]
    else:  # same definition as the in-range step: 20-80 % of the output swing, both edges, SR = min
        a, b = (levels[0] + f * (levels[1] - levels[0]) for f in (0.2, 0.8))
        meas = [x for x in _slew_meas(card, p, _g(a), _g(b), t_op) if "itail" not in x and "ioff" not in x and "pair_steer" not in x]
    return "\n".join(d.lines), "\n".join(meas)


def build_offset_follower(card, subckt, p):
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE offset_follower (method card): unity-gain follower, vos = v(out) - v(vin) at VCM")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    _follower(d, f"vin vin 0 {_g(p['vcm'])}")
    d.lines.append(f".dc vin {_g(p['vcm'] - 0.05)} {_g(p['vcm'] + 0.05)} 0.01")
    meas = [f".meas dc vos find par('v(out)-v(vin)') at={_g(p['vcm'])}", f".meas dc vout_dc find v(out) at={_g(p['vcm'])}"]
    return "\n".join(d.lines), "\n".join(meas)


def build_ac_response(card, subckt, p, ts=None):
    """Open-loop differential response of one DUT copy: DC gain, -3 dB bandwidth, unity-gain frequency, phase margin."""
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE ac_response (method card): one DUT copy, differential AC drive 1 V, optional DC servo")
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    d.lines += [".op", f".ac dec 20 {_g(min(p['flo'], 1.0))} {_fstop(ts, 10e9, '10g')}"]
    f = _g(p["flo"])
    meas = [f".meas ac gain find vdb(out_d) at={f}", ".meas ac bw when vdb(out_d)='gain-3.0103' fall=1",
            ".meas ac ugf when vdb(out_d)=0 fall=1", ".meas ac ph find vp(out_d) when vdb(out_d)=0 fall=1",
            ".meas ac phase_margin param='180+ph'"]
    return "\n".join(d.lines), "\n".join(meas)


def build_supply_power(card, subckt, p):
    """Static supply power of one DUT copy at the common-mode input: vdd * |i(supply)| (bias sources that draw from the supply are included)."""
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE supply_power (method card): DC supply current of one DUT copy at the chosen input level")
    d.common()
    _ac_copy(d, "d", None, None, False)
    d.lines += [f".dc vcm_d {_g(p['vcm'] - 0.01)} {_g(p['vcm'] + 0.01)} 0.01"]
    meas = [f".meas dc isup find par('abs(i(vdd_d))') at={_g(p['vcm'])}", f".meas dc power param='isup*{_g(p['vdd'])}'",
            f".meas dc vout_dc find v(out_d) at={_g(p['vcm'])}"]
    return "\n".join(d.lines), "\n".join(meas)


def build(test_id, card, subckt, params, ts=None):
    """ts: circuit time/frequency scales (timescale.predict, from a follower .op probe), or None = the old constants (no circuit data)."""
    p = resolve(test_id, params, card)
    m = METHODS[test_id]
    fn = {"ac_response": build_ac_response, "supply_power": build_supply_power, "ac_rejection": build_ac_rejection, "slew_follower": build_slew_follower, "offset_follower": build_offset_follower}[m]
    if m in ("ac_response", "ac_rejection", "slew_follower"):
        return fn(card, subckt, p, ts), p
    return fn(card, subckt, p), p


# ---------------------------------------------------------------- result validation
def rail_fraction(dc_out, card):
    b = card.get("bias") or {}
    vss, vdd = float(b.get("vss", 0.0)), float(b.get("vdd", 1.2))
    return (dc_out - vss) / (vdd - vss) if vdd > vss else 0.5


def validate(test_id, vals, p, card, obs=None):
    """Physical checks on the measured values; the strings are fed back to the model."""
    bad = []
    if test_id in ("cmrr", "psrr"):
        need = ("ad_db", "acm_db") if test_id == "cmrr" else ("ad_db", "avdd_db")
        got = {k: vals.get(k) for k in need}
        if None in got.values():
            return ["measurement missing: " + ", ".join(k for k in need if got[k] is None)]
        ad, other = got["ad_db"], got[need[1]]
        if min(got.values()) < -200:
            bad.append("gain below -200 dB: no AC reaches the output; if the DC output sits at a rail the open loop is saturated, try servo=true")
        if abs(ad - other) < 1:
            bad.append("the two gains differ by less than 1 dB: the copies are driven identically")
        if not other < ad:
            bad.append("the common-mode / supply gain must be below the differential gain")
        if not 0 <= ad <= 140:
            bad.append(f"differential gain {ad:g} dB outside 0..140 dB" + ("; try servo=true (DC servo) so that the output is not saturated" if not p.get("servo") else ""))
        o = obs or {}
        plain, ad_plain = o.get("dc_out_plain"), o.get("ad_plain")
        if plain is not None and not p.get("servo") and not 0.1 <= rail_fraction(plain, card) <= 0.9:
            bad.append(f"without servo the DC output sits at {plain:.3g} V, at a supply rail: the open loop is saturated, use servo=true")
        if ad_plain is not None:
            if not p.get("servo") and ad_plain > HIGH_GAIN_DB:
                bad.append(f"the plain open-loop gain is {ad_plain:.0f} dB (> {HIGH_GAIN_DB} dB): the DC operating point of a high-gain open loop is not reliable, use servo=true")
            if p.get("servo") and ad_plain <= HIGH_GAIN_DB:
                bad.append(f"the plain open-loop gain is only {ad_plain:.0f} dB (<= {HIGH_GAIN_DB} dB): the servo moves the operating point and changes CMRR/PSRR, use servo=false")
        r = vals.get(test_id)
        lo, hi = (20, 160) if test_id == "cmrr" else (0, 160)
        if r is None:
            bad.append(f"{test_id} not measured")
        elif not lo <= r <= hi and obs is not None:   # R4: a systematic CMRR/PSRR outside the plausible range is information, not a failure
            obs.setdefault("info", []).append(f"{test_id} {r:.4g} dB outside {lo}..{hi} dB (systematic value, informational)")
    elif test_id == "ac_loop":
        g, bw, ugf, pm = (vals.get(k) for k in ("gain", "bw", "ugf", "phase_margin"))
        if None in (g, bw, ugf, pm):
            return ["measurement missing: " + ", ".join(k for k, v in zip(("gain", "bw", "ugf", "phase_margin"), (g, bw, ugf, pm)) if v is None)
                    + " (gain below 0 dB, or no -3 dB / unity-gain crossing inside 1 Hz..10 GHz)"]
        if not 0 < g <= 140:
            bad.append(f"gain {g:g} dB outside 0..140 dB" + ("; try servo=true so that the open loop is not saturated" if not p.get("servo") else ""))
        if not bw < ugf:
            bad.append("the -3 dB bandwidth must be below the unity-gain frequency")
        if not 0 < pm < 180:
            bad.append(f"phase margin {pm:g} deg outside 0..180 (phase wrapped or wrong polarity)")
        o = obs or {}
        if o.get("ad_plain") is not None and not p.get("servo") and o["ad_plain"] > HIGH_GAIN_DB:
            bad.append(f"the plain open-loop gain is {o['ad_plain']:.0f} dB (> {HIGH_GAIN_DB} dB): use servo=true")
        if o.get("ad_plain") is not None and p.get("servo") and o["ad_plain"] <= HIGH_GAIN_DB:
            bad.append(f"the plain open-loop gain is only {o['ad_plain']:.0f} dB: servo=false")
    elif test_id == "power_area":
        pw, vo = vals.get("power"), vals.get("vout_dc")
        if pw is None or vo is None:
            return ["measurement missing: power / vout_dc"]
        if not 1e-7 <= pw <= 1e-1:
            bad.append(f"power {pw:g} W outside 1e-7..1e-1")
        if not 0.1 <= rail_fraction(vo, card) <= 0.9:
            bad.append(f"the DC output sits at {vo:.3g} V at a supply rail: the operating point is not valid" + ("; use servo=true" if not p.get("servo") else ""))
    elif test_id == "offset":
        vos, vo = vals.get("vos"), vals.get("vout_dc")
        if vos is None or vo is None:
            return ["measurement missing: vos / vout_dc"]
        if abs(vos) > 0.05:
            bad.append(f"vos {vos:g} V outside +-50 mV: the follower output does not follow the input (input outside the input range?)")
    else:
        sr, hi, lo = (vals.get(k) for k in ("slewrate", "vout_hi", "vout_lo"))
        if None in (sr, hi, lo):
            return ["measurement missing: slewrate (20-80 % on both edges) / vout_hi / vout_lo"]
        if not 1e5 <= sr <= 1e10:
            bad.append(f"slewrate {sr:g} V/s outside 1e5..1e10")
        if hi - lo < SLEW_MIN_STEP:
            bad.append(f"the output swing {lo:.3g}..{hi:.3g} V is below {SLEW_MIN_STEP:g} V for a {p['vl']:.3g}..{p['vh']:.3g} V input step: "
                       f"use the whole input range so the output can slew")
        bad += slew_limit_problems(vals, p)
    return bad


def slew_limit_problems(vals, p):
    """Physical check of a slew value (no golden): ratio to the current limit I_tail / C_out,tot (Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36: SR = I/C,
    C = capacitance from the output node to ac ground; C_out,tot measured by the agent at mid swing, vals["cout_tot"], includes C_L) and full switching
    of the input pair. Without vals["cout_tot"] the deck's C_L-only limit is used and the messages say so ("C_L only (parasitics not measured)")."""
    bad, sr, it, steer = [], vals.get("slewrate"), vals.get("itail"), vals.get("pair_steer")
    cl = float(p.get("cl") or 0)
    cout = vals.get("cout_tot")
    if sr and (vals.get("sr_lim") or (it and cl)):
        lim_cl = vals.get("sr_lim") or it / cl   # topology-aware C_L-only limit from the deck (topo.py), else I_tail/C_L
        import topo as T
        lim = T.slew_limit_ctot(vals, cout) if cout else None
        if lim:
            what = "I_tail/C_out,tot"
        else:
            lim, what = lim_cl, "I_tail/C_L (C_L only, parasitics not measured)"
        vals["sr_limit"] = lim
        vals["sr_limit_cl"] = lim_cl
        q = sr / lim
        if q > SR_BOUND[1]:
            bad.append(f"slew rate {sr:.3g} V/s is {q:.2f}x the tail-current limit {what} = {lim:.3g} V/s: faster than physically possible (spike or wrong node)")
        elif q < SR_BOUND[0]:
            bad.append(f"slew rate {sr:.3g} V/s is only {q:.2f}x {what} = {lim:.3g} V/s: the step is not current-limited (make the step larger)")
    if steer is not None and steer > STEER_MAX:
        bad.append(f"the input pair is not fully switched during the transition (off-side device keeps {steer:.0%} of I_tail): not slew-limited, make the step larger")
    return bad


def why_number_check(card, why, tol=0.05):
    """Layer 3 (tso/fco only): a Vov or half-step number written in the model's 'why' is compared with the script value;
    returns a feedback text when it is more than tol off, else None. The model does no arithmetic, the script recomputes."""
    import re
    sb = slew_bounds(card)
    if sb is None or not why:
        return None
    ref = {"Vov": sb["vov"], "h": sb["h"]}
    pat = {"Vov": r"\bVov(?:_?in)?\b[^0-9\n]{0,20}?(\d*\.?\d+)\s*(mV|V)?", "h": r"\bh\b(?:\s*[-_]?\s*step)?[^0-9\n]{0,15}?(\d*\.?\d+)\s*(mV|V)?"}
    msgs = []
    for k, rx in pat.items():
        m = re.search(rx, why, flags=re.I if k == "Vov" else 0)
        if not m or ref[k] is None:
            continue
        x = float(m.group(1)) * (1e-3 if (m.group(2) or "").lower() == "mv" else 1.0)
        if abs(x - ref[k]) > tol * abs(ref[k]):
            msgs.append(f"your {k} number is {x:g} V, the script value is {ref[k]:.3f} V (computed from the card; use the script range)")
    return "; ".join(msgs) or None


def describe(card):
    """Short text of the methods and the allowed parameters for the model prompt."""
    s, rg = suggestions(card), ranges(card)
    f = lambda k: f"{rg[k][0]:g}..{rg[k][1]:g}"
    sb = slew_bounds(card)
    out = {
        "methods": {
            "ac_rejection": {"tests": ["cmrr", "psrr"], "idea": "three identical DUT copies at the same DC point: D differential AC (gives Ad), C both inputs on one AC source (Acm), S AC on its own supply (Avdd); CMRR = Ad - Acm, PSRR = Ad - Avdd in dB",
                             "params": {"flo": f"measurement frequency, {f('flo')} Hz (well below the -3 dB bandwidth); vcm is fixed at the card's balanced point", "servo": "true adds a huge DC feedback (L=C=1G) so a high-gain open loop is not saturated; false for low-gain circuits"}},
            "slew_follower": {"tests": ["tran_slew"], "idea": "unity-gain follower, PULSE vl->vh (10 ps edges); slew rate = min of the rising and falling peak slopes inside 20-80 % of the output swing, in V/s; checked against I_tail/C_out,tot, the measured total output-node capacitance incl. C_L (0.90-1.2) and full switching of the input pair",
                              "params": {"vl": f"low level, {f('vl')} V", "vh": f"high level, {f('vh')} V (slew test only: the suggested vl/vh already span the input range; the output may stop earlier, the window follows the output)"}},
            "ac_response": {"tests": ["ac_loop"], "idea": "one DUT copy driven differentially (1 V AC): DC gain, -3 dB bandwidth, unity-gain frequency, phase margin", "params": {"vcm": f"input common mode, {f('vcm')} V", "flo": f"gain frequency, {f('flo')} Hz", "servo": "true for a high-gain open loop (> 60 dB)"}},
            "supply_power": {"tests": ["power_area"], "idea": "static supply power vdd*|i(supply)| of one DUT copy at the common-mode input", "params": {"vcm": f"input common mode, {f('vcm')} V", "servo": "true for a high-gain open loop (> 60 dB)"}},
            "offset_follower": {"tests": ["offset"], "idea": "unity-gain follower, DC sweep around vcm, vos = v(out) - v(vin) at vcm", "params": {}, "note": "no parameters: measured at the card's balanced common mode"},
        },
        "suggested": {k: v for k, v in s.items() if k != "vdd"},
        "input_range_icmr": card.get("icmr"), "vdd": s["vdd"],
    }
    if sb is not None:   # tso/fco: the computed range and its source, one short sentence
        rl = rg["vl"], rg["vh"]
        hs = ("minimum half-step h=%.3f V around vcm=%.3f" % (sb["h"], sb["vcm"])) if sb["h"] is not None else ("minimum step reaches %.3f..%.3f V" % (sb["vl_s"], sb["vh_s"]))
        out["methods"]["slew_follower"]["params"]["vl"] = f"low level, allowed {rl[0][0]:g}..{rl[0][1]:g} V"
        out["methods"]["slew_follower"]["params"]["vh"] = f"high level, allowed {rl[1][0]:g}..{rl[1][1]:g} V"
        sn = {"vcm_V": sb["vcm"], "suggested_vl_V": sb["vl_s"], "suggested_vh_V": sb["vh_s"], "step_V": round(sb["vh_s"] - sb["vl_s"], 3),
              "vl_allowed_V": [rl[0][0], rl[0][1]], "vh_allowed_V": [rl[1][0], rl[1][1]]}   # all computed here by the script (W21 item 5c)
        if sb["vov"] is not None:
            sn.update(Vov_in_V=round(sb["vov"], 4), floor_V=VOV_FLOOR, k=SLEW_K, h_V=round(sb["h"], 4))
        elif sb["h"] is not None:
            sn.update(h_V=round(sb["h"], 4))
        else:
            sn.update(h_below_vcm_V=sb["h_lo"], h_above_vcm_V=sb["h_hi"])
        out["methods"]["slew_follower"]["script_numbers"] = sn
        out["methods"]["slew_follower"]["step_rule"] = f"{hs}, so vl<={rl[0][1]:g} and vh>={rl[1][0]:g} (as far as ICMR/rails allow); source: {sb['src']}; the numbers are computed by the script (script_numbers): do not recompute them, choose vl and vh inside the allowed ranges"
    return out


def op_nodes(lis_text):
    """{node: volts} from the first 'operating point information' node-voltage block of an HSPICE .lis."""
    i = lis_text.find("operating point information")
    if i < 0:
        return {}
    block = lis_text[i:i + 6000].split("\n\n")[0:3]
    unit = {"t": 1e12, "g": 1e9, "x": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
    out = {}
    for name, val, suf in re.findall(r"\d+:(\w+)\s*=\s*([-+]?\d*\.?\d+(?:e[-+]?\d+)?)([a-z]?)", "\n".join(block), re.I):
        out[name.lower()] = float(val) * unit.get(suf.lower(), 1.0)
    return out
