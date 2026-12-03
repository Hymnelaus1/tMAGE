"""Circuit-independent measurement methods for OTA-like circuits (CMRR, PSRR, slew rate, offset).

A method is a named procedure ("three DUT copies D/C/S", "unity-gain follower with a current sensor"). Pins, supplies
and bias sources are derived from the circuit card (`roles`, `bias`, `icmr`), never from pin names. The model chooses the
method parameters inside ranges that come from the card; the script builds the deck, validates the result and reports
what it saw. HSPICE decks are written here, the model never writes element lines for these tests.

Roles used from the card: input_pos, input_neg, output, supply_pos, supply_neg (required), bias_voltage, bias_current
(optional, any number). Any other role makes the methods not applicable (the caller then falls back to the model deck).
"""
import re

REQUIRED = ("input_pos", "input_neg", "output", "supply_pos", "supply_neg")
BIAS_ROLES = ("bias_voltage", "bias_current")
METHODS = {"cmrr": "ac_rejection", "psrr": "ac_rejection", "tran_slew": "slew_follower", "offset": "offset_follower",
           "ac_loop": "ac_response", "power_area": "supply_power"}
SERVO_LC = "1g"          # large DC servo: L = C = 1 G, AC measurements start at 0.1 Hz or above
TD, TE, PW = 5e-9, 50e-12, 20e-9
HIGH_GAIN_DB = 60.0      # above this the open-loop operating point needs a DC servo (observed on 5T, two-stage and folded-cascode OTAs)


def _g(x):
    return f"{x:.6g}"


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
    v = (card.get("bias") or {}).get("vbias")
    return v.get(pin) if isinstance(v, dict) else v


def suggestions(card, handoff=None):
    """Starting values the model sees as hints; every value is derived from the card (icmr, bias), not from golden numbers.
    With a handoff (sessions mode) the slew levels are also clipped to the measured output swing."""
    b, (lo, hi) = card.get("bias") or {}, card.get("icmr") or [0.0, 0.0]
    vdd = float(b.get("vdd", 1.2))
    vcm = float(b.get("vcm", (lo + hi) / 2))
    vl = round(lo + 0.0 * (hi - lo), 3)
    span = max(0.6 * (hi - lo), min(0.3, 0.9 * (hi - lo)))   # a narrow input range still gets the largest step the slew rule asks for
    vh = round(lo + span, 3)
    if handoff:
        r0, r1 = io_range(card, handoff)["both"]
        vl, vh = _clip_levels(vl, vh, r0, r1)
    return {"vcm": vcm, "cl": float(b.get("cl", 1e-12)), "flo": 10.0, "servo": False, "vl": vl, "vh": vh, "vdd": vdd}


# parameters the model may set per test in sessions mode (cl is fixed by the spec there)
MODEL_KEYS = {"ac_loop": ("vcm", "flo", "servo"), "cmrr": ("vcm", "flo", "servo"), "psrr": ("vcm", "flo", "servo"),
              "tran_slew": ("vl", "vh"), "offset": (), "power_area": ()}   # offset/power: the shared operating point of the ac session, no model parameters
MIN_STEP = 0.25


def _fact(handoff, key):
    v = ((handoff or {}).get("facts") or {}).get(key)
    return v.get("value") if isinstance(v, dict) else None


def io_range(card, handoff=None):
    """Input range (card ICMR), measured output swing (handoff) and the usable range for slew levels.
    The intersection is only used when it is at least MIN_STEP wide; otherwise the ICMR alone applies (the rail fallback covers the rest)."""
    lo, hi = card.get("icmr") or [0.0, float((card.get("bias") or {}).get("vdd", 1.2))]
    sw = (_fact(handoff, "out_swing_lo"), _fact(handoff, "out_swing_hi"))
    out = {"icmr": (lo, hi), "swing": None, "both": (lo, hi), "narrow": False, "src": "card icmr"}
    if None not in sw and sw[1] > sw[0]:
        a, b = max(lo, sw[0]), min(hi, sw[1])
        out["swing"] = sw
        if b - a >= MIN_STEP:
            out["both"], out["src"] = (a, b), "icmr card.json, swing %s" % (((handoff.get("facts") or {}).get("out_swing_hi") or {}).get("source", "handoff"))
        else:
            out["narrow"] = True
    return out


def _clip_levels(vl, vh, a, b):
    vl, vh = min(max(vl, a), b), min(max(vh, a), b)
    if vh - vl < MIN_STEP:
        vl = max(a, vh - MIN_STEP)
        if vh - vl < MIN_STEP:
            vh = min(b, vl + MIN_STEP)
    return round(vl, 3), round(vh, 3)


def model_params(tid, card, handoff=None):
    """JSON-schema property definitions for the parameters the model may set in sessions mode (min/max from card and handoff)."""
    io = io_range(card, handoff)
    rg = {"vcm": io["icmr"], "flo": (0.1, 1e4), "vl": io["both"], "vh": io["both"]}
    props = {}
    for k in MODEL_KEYS[tid]:
        props[k] = {"type": "boolean"} if k == "servo" else {"type": "number", "minimum": rg[k][0], "maximum": rg[k][1]}
    return props


def ranges(card):
    lo, hi = card.get("icmr") or [0.0, float((card.get("bias") or {}).get("vdd", 1.2))]
    vdd = float((card.get("bias") or {}).get("vdd", 1.2))
    return {"vcm": (lo, hi), "cl": (1e-13, 2e-11), "flo": (0.1, 1e4), "vl": (0.0, vdd), "vh": (0.0, vdd)}


def check_params(test_id, params, card, handoff=None):
    """Errors the model can act on; unknown keys are ignored, missing keys take the suggestion.
    With a handoff, vl/vh must also lie inside the measured output swing (intersected with the input range)."""
    errs, rg, p = [], ranges(card), params or {}
    io = io_range(card, handoff) if handoff else None
    for k in ("vcm", "cl", "flo", "vl", "vh"):
        if k in p:
            try:
                v = float(p[k])
            except (TypeError, ValueError):
                eg = suggestions(card).get(k, (rg[k][0] + rg[k][1]) / 2)
                errs.append(f"{k} must be ONE plain number such as {eg:g}, not a range or text (got {p[k]!r})")
                continue
            lo, hi = rg[k]
            if not lo <= v <= hi:
                errs.append(f"{k}={v:g} outside {lo:g}..{hi:g} (derived from the card)")
            elif io and k in ("vl", "vh") and io["both"] != io["icmr"] and not io["both"][0] - 1e-9 <= v <= io["both"][1] + 1e-9:
                errs.append(f"{k}={v:g} outside the input range∩output swing {io['both'][0]:.3g}..{io['both'][1]:.3g} V ({io['src']})")
    if test_id == "tran_slew" and "vl" in p and "vh" in p and not errs:
        if float(p["vh"]) - float(p["vl"]) < 0.25:
            errs.append("vh - vl must be at least 0.25 V so that the output slews fully")
    return errs


def resolve(test_id, params, card):
    s = suggestions(card)
    p = dict(s)
    for k, v in (params or {}).items():
        if k in ("vcm", "cl", "flo", "vl", "vh"):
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


def build_probe(card, subckt, p):
    """Plain (no servo) copy D only: DC output and open-loop gain. Used as an observation, not as a result."""
    q = dict(p, servo=False)
    d = _Deck(card, subckt, q)
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    d.lines += [".op", f".ac dec 5 {_g(min(q['flo'], 1.0))} 1g"]
    return "\n".join(d.lines), f".meas ac ad_plain find vdb(out_d) at={_g(q['flo'])}"


def mirror_node(card, dut_text):
    """Name of the mirror diode node (drain of the textbook 'load_diode' device) inside the DUT subcircuit, or None."""
    name = ((card.get("textbook") or {}).get("load_diode") or "").lower()
    if not name:
        return None
    m = re.search(r"(?im)^\s*" + re.escape(name) + r"\s+(\S+)", dut_text or "")
    return m.group(1).lower() if m else None


def mos_devices(dut_text):
    """[(name, drain, source)] of the MOSFET lines (m...) of the DUT subcircuit text."""
    return [(m.group(1).lower(), m.group(2).lower(), m.group(4).lower())
            for m in re.finditer(r"(?im)^\s*(m\w+)\s+(\S+)\s+(\S+)\s+(\S+)\s+\S+\s+\S+", dut_text or "")]


def build_sat_sweep(card, subckt, p, devs, step=0.01):
    """DC sweep of vcm over the input range for one plain copy D. margin(vcm) = min over all devices of (|vds| - |vdsat|) (saturation margin).
    The vcm with the largest margin is the best-saturated operating point. (A 5T output equals its mirror node at every vcm, so
    'balance' cannot select a vcm; the saturation margin can.)"""
    q = dict(p, servo=False)
    lo, hi = card.get("icmr") or [0.0, q["vdd"]]
    d = _Deck(card, subckt, q)
    d.lines.append("* tMAGE saturation-margin sweep: min over devices of |vds| - |vdsat| versus vcm")
    d.common()
    _ac_copy(d, "d", None, None, False)
    d.lines.append(f".dc vcm_d {_g(lo)} {_g(hi)} {_g(step)}")
    terms = [f"abs(v(xd.{dr})-v(xd.{sr}))-abs(lv10(xd.{m}))" for m, dr, sr in devs]
    e = terms[0]
    for t in terms[1:]:
        e = f"min({e},{t})"
    e = f"par('{e}')"
    meas = [f".meas dc mmax max {e}", f".meas dc mmin min {e}", f".meas dc vcm_sat when {e}='mmax'", f".meas dc m_card find {e} at={_g(p['vcm'])}"]
    return "\n".join(d.lines), "\n".join(meas)


def build_ac_rejection(card, subckt, p):
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE ac_rejection (method card): D differential, C common mode, S supply; same DC point in all copies")
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    _ac_copy(d, "c", (1, 0), (1, 0), False)
    _ac_copy(d, "s", None, None, True)
    d.lines += [".op", f".ac dec 20 {_g(min(p['flo'], 1.0))} 1g"]
    f = _g(p["flo"])
    meas = [f".meas ac ad_db find vdb(out_d) at={f}", f".meas ac acm_db find vdb(out_c) at={f}",
            f".meas ac avdd_db find vdb(out_s) at={f}", ".meas ac cmrr param='ad_db-acm_db'", ".meas ac psrr param='ad_db-avdd_db'"]
    return "\n".join(d.lines), "\n".join(meas)


def _follower(d, vin_src):
    r = d.roles
    d.lines.append(vin_src)
    d.instance("dut", {"input_pos": "vin", "input_neg": "out", "output": "out", "supply_pos": "vdd", "supply_neg": "vss"}, "out")


def build_slew_follower(card, subckt, p):
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE slew_follower (method card): unity-gain follower, pulse on the positive input, capacitor-current sensor on the output")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    tstop = 2 * TD + 2 * PW
    _follower(d, f"vin vin 0 pulse {_g(p['vl'])} {_g(p['vh'])} {_g(TD)} {_g(TE)} {_g(TE)} {_g(PW)} {_g(tstop)}")
    d.lines += ["cder out dsn 1e-15", "vder dsn 0 0", f".tran 5p {_g(tstop)}"]
    lo, hi = p["vl"] + 0.2 * (p["vh"] - p["vl"]), p["vl"] + 0.8 * (p["vh"] - p["vl"])
    meas = [f".meas tran t20 when v(out)={_g(lo)} rise=1", f".meas tran t80 when v(out)={_g(hi)} rise=1",
            ".meas tran slewrate max par('i(vder)/1e-15') from='t20' to='t80'",
            "* average slope of the same transition (cross-check; a peak far above it is an edge spike, not slewing)",
            ".meas tran slewrate_avg param='0.6*(" + _g(p["vh"] - p["vl"]) + ")/(t80-t20)'",
            f".meas tran f80 when v(out)={_g(hi)} fall=1", f".meas tran f20 when v(out)={_g(lo)} fall=1",
            ".meas tran slewrate_fall min par('i(vder)/1e-15') from='f80' to='f20'",
            f".meas tran vout_hi find v(out) at={_g(TD + PW - 1e-9)}", f".meas tran vout_lo find v(out) at={_g(tstop - 1e-9)}"]
    return "\n".join(d.lines), "\n".join(meas)


def build_slew_rail(card, subckt, p, levels=None):
    """Fallback for a follower step that cannot be measured inside the input range: rail-to-rail overdrive 0 -> VDD.
    First deck (levels=None): the output swing. Second deck: average slope between 40 % and 60 % of that swing, both edges."""
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE slew_follower, rail-step fallback: unity-gain follower, PULSE 0 -> VDD, slope in the middle of the output swing")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    _follower(d, f"vin vin 0 pulse 0 {_g(p['vdd'])} 20n 50p 50p 200n 400n")
    d.lines.append(".tran 20p 400n")
    if levels is None:
        meas = [".meas tran vout_hi max v(out) from=20n to=220n", ".meas tran vout_lo min v(out) from=1n to=19n"]
    else:
        a, b = (levels[0] + f * (levels[1] - levels[0]) for f in (0.4, 0.6))
        meas = [f".meas tran ra when v(out)={_g(a)} rise=1", f".meas tran rb when v(out)={_g(b)} rise=1",
                f".meas tran slewrate param='{_g(b - a)}/(rb-ra)'",
                f".meas tran fb when v(out)={_g(b)} fall=1", f".meas tran fa when v(out)={_g(a)} fall=1",
                f".meas tran slewrate_fall param='-{_g(b - a)}/(fa-fb)'"]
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


def build_ac_response(card, subckt, p):
    """Open-loop differential response of one DUT copy: DC gain, -3 dB bandwidth, unity-gain frequency, phase margin."""
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE ac_response (method card): one DUT copy, differential AC drive 1 V, optional DC servo")
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    d.lines += [".op", f".ac dec 20 {_g(min(p['flo'], 1.0))} 10g"]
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


def build(test_id, card, subckt, params):
    p = resolve(test_id, params, card)
    m = METHODS[test_id]
    fn = {"ac_response": build_ac_response, "supply_power": build_supply_power, "ac_rejection": build_ac_rejection, "slew_follower": build_slew_follower, "offset_follower": build_offset_follower}[m]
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
        if r is None or not lo <= r <= hi:
            bad.append(f"{test_id} {r} outside {lo}..{hi} dB")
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
        sr, fall, hi, lo = (vals.get(k) for k in ("slewrate", "slewrate_fall", "vout_hi", "vout_lo"))
        if None in (sr, hi, lo):
            return ["measurement missing: slewrate / vout_hi / vout_lo"]
        if not 1e5 <= sr <= 1e10:
            bad.append(f"slewrate {sr:g} V/s outside 1e5..1e10")
        if hi - lo < 0.8 * (p["vh"] - p["vl"]):
            bad.append(f"the output moved {hi - lo:.3g} V for a {p['vh'] - p['vl']:.3g} V input step: it did not follow (output clipped? lower vh or raise vl)")
        avg = vals.get("slewrate_avg")
        if avg and sr and not 0.7 <= sr / avg <= 2.5:
            bad.append(f"peak slope {sr:.3g} V/s is {sr / avg:.1f}x the average slope {avg:.3g} V/s of the same transition: edge spike or non-linear transition")
        if fall is not None and sr and not 0.5 <= abs(fall) / sr <= 2:
            bad.append("rise and fall slopes differ by more than 2x (output limited on one side)")
    return bad


def describe(card):
    """Short text of the methods and the allowed parameters for the model prompt."""
    s, rg = suggestions(card), ranges(card)
    f = lambda k: f"{rg[k][0]:g}..{rg[k][1]:g}"
    return {
        "methods": {
            "ac_rejection": {"tests": ["cmrr", "psrr"], "idea": "three identical DUT copies at the same DC point: D differential AC (gives Ad), C both inputs on one AC source (Acm), S AC on its own supply (Avdd); CMRR = Ad - Acm, PSRR = Ad - Avdd in dB",
                             "params": {"vcm": f"input common mode, {f('vcm')} V", "cl": f"load, {f('cl')} F", "flo": f"measurement frequency, {f('flo')} Hz (well below the -3 dB bandwidth)", "servo": "true adds a huge DC feedback (L=C=1G) so a high-gain open loop is not saturated; false for low-gain circuits"}},
            "slew_follower": {"tests": ["tran_slew"], "idea": "unity-gain follower, PULSE vl->vh on the positive input, peak slope from a capacitor-current sensor, result in V/s",
                              "params": {"vl": f"low level, {f('vl')} V", "vh": f"high level, {f('vh')} V (vh - vl >= 0.25 V; both inside the input range and the output swing)", "cl": f"load, {f('cl')} F"}},
            "ac_response": {"tests": ["ac_loop"], "idea": "one DUT copy driven differentially (1 V AC): DC gain, -3 dB bandwidth, unity-gain frequency, phase margin", "params": {"vcm": f"input common mode, {f('vcm')} V", "cl": f"load, {f('cl')} F", "flo": f"gain frequency, {f('flo')} Hz", "servo": "true for a high-gain open loop (> 60 dB)"}},
            "supply_power": {"tests": ["power_area"], "idea": "static supply power vdd*|i(supply)| of one DUT copy at the common-mode input", "params": {"vcm": f"input common mode, {f('vcm')} V", "cl": f"load, {f('cl')} F", "servo": "true for a high-gain open loop (> 60 dB)"}},
            "offset_follower": {"tests": ["offset"], "idea": "unity-gain follower, DC sweep around vcm, vos = v(out) - v(vin) at vcm", "params": {"vcm": f"input level, {f('vcm')} V"}},
        },
        "suggested": {k: v for k, v in s.items() if k != "vdd"},
        "input_range_icmr": card.get("icmr"), "vdd": s["vdd"],
    }


def describe_session(card, tid, handoff=None):
    """The one method of this test with only the parameters the model may set in sessions mode (cl is fixed by the spec)."""
    m = METHODS[tid]
    d = dict(describe(card)["methods"][m])
    io = io_range(card, handoff)
    keep = {k: v for k, v in d["params"].items() if k in MODEL_KEYS[tid]}
    if "vl" in keep:
        keep["vl"] = f"low level, {io['both'][0]:g}..{io['both'][1]:g} V"
        keep["vh"] = f"high level, {io['both'][0]:g}..{io['both'][1]:g} V (vh - vl >= {MIN_STEP} V; the range is the input range ∩ measured output swing)"
    d["params"] = keep
    d["tests"] = [tid]
    return {m: d}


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
