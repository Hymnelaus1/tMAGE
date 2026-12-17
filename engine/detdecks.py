"""Deterministic decks for the DA90 tests the small models keep breaking: cmrr, psrr, tran_slew.

The script writes every element line; the model may only supply a few slot values (VCM, VBIAS, CL, pulse levels),
which are parsed from its own testbench and range-checked. Anything missing or out of range falls back to the
card defaults and is reported as such (source `skeleton_default` vs `skeleton_slots`), so a default never counts as
a model success.

Method (derived from the HSPICE User Guide and circuit theory, not from golden testbenches):
* CMRR/PSRR: one `.ac` run on three identical DUT copies that share DC sources: D (differential +-0.5 V, gives Ad),
  C (both inputs on one AC 1 source, gives Acm), S (AC 1 on its own VDD, inputs DC only, gives Avdd).
  CMRR = Ad - Acm, PSRR+ = Ad - Avdd (dB).
* Slew rate: unity-gain follower, pulse levels from the supply and input range, peak slope from a 1 fF capacitor-current
  sensor (`cder`/`vder`), result in V/s. The .tran stop time is computed from the same numbers as the pulse.
"""
import re

# Tests whose deck is written by the script (DA90 only, see pipeline.run_det_test).
AC_TESTS = ("cmrr", "psrr")
DET_TESTS = ("cmrr", "psrr", "tran_slew", "offset")
FLO = 10.0
SENS_C = 1e-15


def mode_of(ctx):
    m = str((ctx.get("rag") or {}).get("detdecks", "slots") or "off").lower()  # default on; jobs pass "off" to get the old behaviour
    return m if m in ("off", "defaults", "slots", "recipes", "agent") else "off"


def owned(mode):
    """True when the model's own deck for the DET tests is not used (script skeleton or agent loop)."""
    return mode in ("defaults", "slots", "agent")


AGENT_TESTS = ("ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area")


def agent_ok(card):
    """Cards that may use detdecks: the DA90 golden card and the cards generated from a user netlist (engine/autocard.py)."""
    return bool(card) and (str(card.get("id", "")).upper() == "DA90" or bool(card.get("agent")))


def agent_tests(card, mode):
    """Tests the script/agent owns: in agent mode all six method tests (DA90 and generated cards), otherwise the original four."""
    return AGENT_TESTS if mode == "agent" and agent_ok(card) else DET_TESTS


def scripted(mode):
    """True when the script writes the decks (the model's own deck for these tests is ignored)."""
    return mode in ("defaults", "slots")


def _g(x):
    return f"{x:.6g}"


def _num(tok):
    """HSPICE number with SI suffix -> float, or None."""
    m = re.fullmatch(r"([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)\s*(meg|mil|[tgkmunpfa])?[a-z]*", str(tok).strip().lower())
    if not m:
        return None
    scale = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18, "mil": 25.4e-6}
    return float(m.group(1)) * scale.get(m.group(2) or "", 1.0)


def defaults(card):
    b = card.get("bias") or {}
    vdd = float(b.get("vdd", 1.2))
    return {"vdd": vdd, "vcm": float(b.get("vcm", 0.9)), "vbias": float(b.get("vbias", 0.5)), "cl": float(b.get("cl", 1e-12)),
            "vl": round(vdd / 2 + 0.05, 2), "vh": round(vdd - 0.25, 2)}


RANGES = {"vcm": (0.3, 1.1), "vbias": (0.3, 0.8), "cl": (1e-13, 2e-11), "vl": (0.3, 1.0), "vh": (0.5, 1.1)}


def slots_from_model(text, test_id, card):
    """Pull the few allowed slots out of the model's own netlist. Returns (slots, from_model_keys)."""
    d, got = defaults(card), set()
    if not isinstance(text, str):
        return d, got
    low = text.lower()

    def dc_of(name):
        m = re.search(r"(?im)^\s*" + name + r"\s+\S+\s+\S+\s+(?:dc\s+)?([-+.\w]+)", low)
        return _num(m.group(1)) if m else None
    cand = {"vcm": dc_of("vcm"), "vbias": dc_of("vbias")}
    m = re.search(r"(?im)^\s*cl\w*\s+\S+\s+\S+\s+([-+.\w]+)", low)
    cand["cl"] = _num(m.group(1)) if m else None
    if test_id == "tran_slew":
        m = re.search(r"(?im)^\s*v\w*\s+\S+\s+\S+\s+pulse\s*\(?\s*([-+.\w]+)\s+([-+.\w]+)", low)
        if m:
            cand["vl"], cand["vh"] = _num(m.group(1)), _num(m.group(2))
    for k, v in cand.items():
        lo, hi = RANGES[k]
        if v is not None and lo <= v <= hi:
            d[k] = v
            got.add(k)
    if test_id == "tran_slew" and not d["vh"] - d["vl"] >= 0.25:  # a step that cannot fully slew the output
        d["vl"], d["vh"] = defaults(card)["vl"], defaults(card)["vh"]
        got -= {"vl", "vh"}
    return d, got


def _inst(card, subckt, name, nodes):
    return f"{name} " + " ".join(nodes[p] for p in card["pins"]) + f" {subckt}"


def build_ac_rej(card, subckt, s):
    vss = {"vbias": "vbias", "vss": "vss"}
    L = ["* tMAGE ac_rej (cmrr + psrr), generated: three identical DUT copies with shared DC bias",
         "vss vss 0 0", f"vbias vbias 0 {_g(s['vbias'])}"]
    for tag, vdd_line, inp, inn, cmv in (
        ("d", f"vdd_d vdd_d 0 {_g(s['vdd'])}", "inp_d", "inn_d", f"vcm_d cm_d 0 {_g(s['vcm'])}"),
        ("c", f"vdd_c vdd_c 0 {_g(s['vdd'])}", "cm_c", "cm_c", f"vcm_c cm_c 0 dc {_g(s['vcm'])} ac 1"),
        ("s", f"vdd_s vdd_s 0 dc {_g(s['vdd'])} ac 1", "cm_s", "cm_s", f"vcm_s cm_s 0 {_g(s['vcm'])}"),
    ):
        L += [vdd_line, cmv]
        if tag == "d":
            L += ["vip_d inp_d cm_d dc 0 ac 0.5 0", "vin_d inn_d cm_d dc 0 ac 0.5 180"]
        nodes = dict(vss, vdd=f"vdd_{tag}", vinn=inn, vinp=inp, vout=f"out_{tag}")
        L += [_inst(card, subckt, f"x{tag}", nodes), f"cl_{tag} out_{tag} 0 {_g(s['cl'])}"]
    if s.get("ts"):
        import timescale as TS
        fstop = TS.ac_stop(s["ts"], 1e9)
        L += [".op", ".ac dec 20 1 %s" % ("1g" if fstop == 1e9 else _g(fstop))]
    else:
        L += [".op", ".ac dec 20 1 1g"]
    meas = [f".meas ac ad_db find vdb(out_d) at={FLO:g}", f".meas ac acm_db find vdb(out_c) at={FLO:g}",
            f".meas ac avdd_db find vdb(out_s) at={FLO:g}", ".meas ac cmrr param='ad_db-acm_db'", ".meas ac psrr param='ad_db-avdd_db'"]
    return "\n".join(L), "\n".join(meas)


def slew_times(s):
    """S3a hook: slot s["ts"] (timescale.predict result, optional; the pipeline does not set it yet) derives td/te/pw/step from the circuit; without it the old constants."""
    td, te, pw = 5e-9, 50e-12, 20e-9
    if s.get("ts"):
        import timescale as TS
        td, te, pw, tstop, step, _ = TS.slew_times(s["ts"], abs(s["vh"] - s["vl"]), pw, {"td": td, "te": te, "pw": pw, "step": 5e-12})
        s["_step"] = step
        return td, te, pw, tstop
    return td, te, pw, 2 * td + 2 * pw


def build_slew(card, subckt, s):
    td, te, pw, tstop = slew_times(s)
    vl, vh = s["vl"], s["vh"]
    lo, hi = vl + 0.2 * (vh - vl), vl + 0.8 * (vh - vl)
    nodes = {"vbias": "vbias", "vdd": "vdd", "vinn": "out", "vinp": "vin", "vout": "out", "vss": "vss"}
    L = ["* tMAGE tran_slew, generated: unity-gain follower, vinp = pulse, peak slope from a capacitor-current sensor",
         f"vdd vdd 0 {_g(s['vdd'])}", "vss vss 0 0", f"vbias vbias 0 {_g(s['vbias'])}",
         f"vin vin 0 pulse {_g(vl)} {_g(vh)} {_g(td)} {_g(te)} {_g(te)} {_g(pw)} {_g(2 * pw + 2 * td)}",
         _inst(card, subckt, "xdut", nodes), f"cl out 0 {_g(s['cl'])}",
         f"cder out dsn {SENS_C:g}", "vder dsn 0 0", f".tran {'5p' if s.get('_step', 5e-12) == 5e-12 else _g(s['_step'])} {_g(tstop)}"]
    sc = f"i(vder)/{SENS_C:g}"
    meas = [f".meas tran slewrate max par('{sc}') from={_g(td)} to={_g(td + pw)}",
            f".meas tran slewrate_fall min par('{sc}') from={_g(td + pw)} to={_g(tstop)}",
            f".meas tran tr2080 trig v(out) val={_g(lo)} rise=1 targ v(out) val={_g(hi)} rise=1",
            f".meas tran vout_hi find v(out) at={_g(td + pw - 1e-9)}",
            f".meas tran vout_lo find v(out) at={_g(tstop - 1e-9)}"]
    return "\n".join(L), "\n".join(meas)


def build_offset(card, subckt, s):
    """Input offset: unity-gain follower (vinn = vout), vinp swept around VCM; vos = vout - vin at VCM (V)."""
    nodes = {"vbias": "vbias", "vdd": "vdd", "vinn": "out", "vinp": "vin", "vout": "out", "vss": "vss"}
    lo, hi = round(s["vcm"] - 0.05, 3), round(s["vcm"] + 0.05, 3)
    L = ["* tMAGE offset, generated: unity-gain follower, vos = v(out) - v(vin) at VCM",
         f"vdd vdd 0 {_g(s['vdd'])}", "vss vss 0 0", f"vbias vbias 0 {_g(s['vbias'])}", f"vin vin 0 {_g(s['vcm'])}",
         _inst(card, subckt, "xdut", nodes), f"cl out 0 {_g(s['cl'])}", f".dc vin {_g(lo)} {_g(hi)} 0.01"]
    meas = [f".meas dc vos find par('v(out)-v(vin)') at={_g(s['vcm'])}", f".meas dc vout_dc find v(out) at={_g(s['vcm'])}"]
    return "\n".join(L), "\n".join(meas)


def build(test_id, card, subckt, slots):
    if test_id == "tran_slew":
        return build_slew(card, subckt, slots)
    if test_id == "offset":
        return build_offset(card, subckt, slots)
    return build_ac_rej(card, subckt, slots)


RECIPE_NOTE = ("RECIPES: for every test listed in 'recipes' copy 'netlist_text' (stimulus stage) or 'meas' (measure stage) EXACTLY. "
               "These are verified methods: three identical DUT copies for cmrr/psrr (D differential, C common mode, S supply), "
               "a unity-gain follower with a capacitor-current sensor for tran_slew, a unity-gain follower DC sweep for offset. "
               "You may change only the numbers of VCM, VBIAS, CL and the pulse levels to fit the circuit card. "
               "Do not add, remove or rename elements, nodes or .meas names; do not change the instance pin order.")


def recipes(card, subckt, test_ids, stage):
    """Method text for the prompt: the same builders the script path uses, so prompt and script cannot drift apart."""
    s, out = defaults(card), {}
    for tid in test_ids:
        if tid in DET_TESTS:
            body, meas = build(tid, card, subckt, s)
            out[tid] = {"meas": meas} if stage == "measure" else {"netlist_text": body, "note": "copy exactly"}
    return out


def validate(test_id, vals, slots):
    """Physical validators that reject the failure signatures seen in the DA lab (0 dB, -560 dB, output did not move)."""
    bad = []
    if test_id in AC_TESTS:
        # cmrr needs Ad and Acm, psrr needs Ad and Avdd (a model may legitimately measure only what the test needs)
        need = ("ad_db", "acm_db") if test_id == "cmrr" else ("ad_db", "avdd_db")
        got = {k: vals.get(k) for k in need}
        if None in got.values():
            return [f"{' / '.join(k for k in need if got[k] is None)} measurement missing"]
        ad, other = got["ad_db"], got[need[1]]
        if min(got.values()) < -200:
            bad.append("no AC excitation on one copy (gain < -200 dB)")
        if abs(ad - other) < 1:
            bad.append("copies are driven identically (|Ad - second gain| < 1 dB)")
        if not other < ad:
            bad.append("Acm/Avdd must be below Ad")
        if not 10 <= ad <= 80:
            bad.append(f"Ad {ad:g} dB outside 10..80 dB for a one-stage OTA")
        r = vals.get(test_id)
        lo, hi = (20, 140) if test_id == "cmrr" else (6, 120)
        if r is None or not lo <= r <= hi:
            bad.append(f"{test_id} {r} outside {lo}..{hi} dB")
    elif test_id == "offset":
        vos, vout = vals.get("vos"), vals.get("vout_dc")
        if vos is None or vout is None:
            return ["vos/vout_dc missing"]
        if abs(vos) > 0.05:
            bad.append(f"vos {vos:g} V outside +-50 mV (follower not closed or input outside the input range)")
        if abs(vout - slots["vcm"]) > 0.1:
            bad.append("follower output does not track the input")
    else:
        sr, fall, hi, lo = (vals.get(k) for k in ("slewrate", "slewrate_fall", "vout_hi", "vout_lo"))
        if sr is None or hi is None or lo is None:
            return ["slewrate/vout_hi/vout_lo missing"]
        if not 1e6 <= sr <= 1e10:
            bad.append(f"slewrate {sr:g} V/s outside 1e6..1e10")
        if hi - lo < 0.8 * (slots["vh"] - slots["vl"]):
            bad.append("output did not slew over the pulse (vout_hi - vout_lo too small)")
        if fall is not None and sr and not 0.5 <= abs(fall) / sr <= 2:
            bad.append("rise and fall slopes differ by more than 2x")
    return bad
