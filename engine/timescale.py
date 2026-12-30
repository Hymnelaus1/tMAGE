"""S3a (tech independence, audit item B10): time and frequency scales of the method decks from the circuit's own numbers.

Before S3a every deck carried constants sized for a fast SAED90 OTA (pulse width 20/100 ns, delay 5 ns, edge 10 ps, `.tran 1p`, `.ac ... 1g/10g`). Here the
scales come from one .op of the follower at the middle of the step (the S0c C_out,tot probe deck, methods.cout_probe_deck): total output capacitance
C_out,tot (captab), tail current, input-pair gm and the currents of the slew-limiting devices.

  SR_pred  = slew limit with C_out,tot       Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36 (SR = I/C); two-stage Sec. 6.3 p.270 Eq. 6.3-1 (SR = I5/Cc);
             tso: min(I_tail/Cc, I_out/C_out,tot), fco: min(I_tail, I_fold)/C_out,tot, ota5t: I_tail/C_out,tot  (same limits as engine/topo.py)
  UGF_pred = gm_in / (2 pi C_dom)            Allen & Holberg 2e Sec. 7.2 p.370 Eq. 7.2-1 (GB = gm_in/C_I, C_I = Cc for the two-stage, the output
             capacitance for the folded cascode); two-stage Sec. 6.3 p.270 Eq. 6.3-4 (GB = gm1/Cc)

Time scales from these (dv = pulse step in V):
  t_slew = dv / (SR_LOW * SR_pred)   SR_LOW = methods.SR_BOUND[0] = 0.90: the measured slope is >= 0.90 of the textbook limit (docs/47)
  PW     = t_slew + N_SETTLE * tau,  tau = 1/(2 pi UGF_pred)   (follower closed-loop first-order time constant, beta = 1, no page located;
           Allen & Holberg 2e Sec. 6.1 p.249 Fig. 6.1-7 defines the settling time to a tolerance, p.248-249 says 'a few tenths of a percent': SETTLE_TOL = 0.1 %)
  TD     = TD_FRAC * t_slew                 no source
  TE     = t_slew / EDGE_RATIO              no source (the input edge must be far shorter than the output transition)
  step   = t_slew / N_STEP                  no source (points inside the slewing edge)
  AC stop= AC_MARGIN * UGF_pred, rounded up to a decade   no source (one decade above the predicted unity-gain frequency)

Two variants. PURE uses the derived values as they are. B (the default, kept active) keeps the old constant where it already suffices:
durations and upper frequencies max(old, derived), edge time min(old, derived), tran step old unless the old step would give more than NPTS_MAX points
(a 1 ps step over a 20 us run), then the derived step. Without circuit data (ts is None) every builder emits the old constants unchanged.
"""
import math
import re

VARIANT = "B"            # "B" or "pure"
# R24: the one source of the slew-ratio band (methods.SR_BOUND re-exports it; textbook and report read it). It lives here because methods imports timescale (no import cycle).
SR_BOUND = (0.90, 1.2)   # method: A&H 2e Sec. 5.2 Eq. 5.2-36 p.193 (SR = I_SS/C); the 0.90-1.20 band: deneysel (docs/47)
SR_LOW = SR_BOUND[0]     # 0.90
DECK_TEMP_C = 25.0       # same value as provenance.TEMP_C (HSPICE default and the temperature of every tMAGE deck); kept here so timescale stays import-light
SETTLE_TOL = 1e-3        # Allen & Holberg 2e Sec. 6.1 p.249: settle within a few tenths of a percent
N_SETTLE = math.log(1.0 / SETTLE_TOL)   # first-order exponential e^(-t/tau) = tolerance (identity, no page)
TD_FRAC = 0.1            # no source
EDGE_RATIO = 100.0       # no source
N_STEP = 1000.0          # no source
AC_MARGIN = 10.0         # no source: one decade above the predicted unity-gain frequency; the .ac sweep only has to contain the unity crossing (UGF_pred vs measured: S3a report)
NPTS_MAX = 1.0e6         # no source: points of a transient above which the old 1 ps step is dropped

OLD = {"pw_da": 20e-9, "pw_slew": 100e-9, "td": 5e-9, "te": 10e-12, "step": 1e-12, "ac_probe": 1e9, "ac_resp": 10e9,
       "rail": {"td": 20e-9, "te": 50e-12, "pw": 200e-9, "tstop": 400e-9, "step": 20e-12}}


def _dev(devs, name):
    return devs.get(str(name).lower()) if name else None


def op_devices(card, lis_text):
    """{device: .op row} of the DUT instance `xdut` from an HSPICE .op listing (S2 mospath for wrapper technologies, bare M elements otherwise)."""
    import mospath
    from score_golden import parse_op
    mp = card.get("mos_paths")
    devs = {}
    if mp:
        for copy, key, d in mospath.keyed(lis_text, mp):
            if copy == "xdut":
                devs[key] = d
    else:
        for (inst, name), d in parse_op(lis_text).items():
            if str(inst).lower() == "xdut":
                devs[str(name).lower()] = d
    return devs


def predict(card, lis_text, cl):
    """Circuit numbers from the .op listing of the follower probe deck (methods.cout_probe_deck). Returns a dict (SI) or None with `why`.
    keys: sr (V/s), ugf (Hz), c_out (F), c_src, i_tail (A), gm_in (S), type, sr_src, ugf_src."""
    import methods as M
    import mospath
    from score_golden import parse_op
    try:
        sd = M.slew_devices(card)
        if not sd or not sd.get("tail"):
            return {"why": "no input pair / tail device found in the card"}
        devs = op_devices(card, lis_text)
        tails = [_dev(devs, x) for x in sd.get("tail_into") or [sd["tail"]]]   # v5.8 WP2: stacked / parallel tail
        tail = tails[0] if all(tails) else None
        import topo as _T
        devs = _T.merge_op(devs, sd.get("parallel"))   # parallel devices: the representative carries the summed current and gm
        pair = [_dev(devs, x) for x in sd.get("pair") or []]
        if not tail or not pair or None in pair:
            return {"why": "tail/pair rows missing in the .op table (%s)" % ", ".join(sorted(devs)[:6])}
        itail = sum(abs(t["id"]) for t in tails)
        gm = sum(abs(d["gm"]) for d in pair) / len(pair)
        # plausibility (never trust a probe of a circuit that is not biased): in weak inversion g_m/I_D = q/(n k T) <= q/(k T), 1 < n < 3 (Allen & Holberg 2e Sec. 3.5, Eq. 3.5-5, p.97-99);
        # the pair carries I_tail/2 each. A larger ratio means the tail current read is not the current of a biased pair.
        tk = float((card.get("bias") or {}).get("temp", DECK_TEMP_C)) + 273.15   # the deck temperature (card temp, else the 25 C of the decks, provenance.TEMP_C)
        gm_over_id = gm / (itail / 2) if itail > 0 else float("inf")
        if gm_over_id > 1.1 * 1.602176634e-19 / (1.380649e-23 * tk):
            return {"why": "implausible probe: g_m/I_D = %.3g /V of the input pair exceeds q/kT = %.3g /V (I_tail %.3g A, gm_in %.3g S): the circuit is not biased at this point" % (
                gm_over_id, 1.602176634e-19 / (1.380649e-23 * tk), itail, gm)}
        cout = M.parse_cout(lis_text)
        csrc = "captab C_out,tot at the follower mid swing"
        if not cout or cout < cl:
            cout, csrc = cl, "C_L only (captab not available)"
        ty = sd.get("type") or "ota5t"
        import topo as T
        tc = T.classify(card)   # symmetrical OTA (B) is recognised by topo only; slew_devices keeps the DA finder for it
        if ty == "tso":
            cc = float(sd["cc"])
            sr, ssrc = itail / cc, "I_tail/Cc (Allen 2e Eq. 6.3-1)"
            o = _dev(devs, sd.get("out_src"))
            if o:
                sr, ssrc = min(sr, abs(o["id"]) / cout), "min(I_tail/Cc, I_out/C_out,tot) (Sedra 13.1.6, Allen 2e Eq. 5.2-36)"
            cdom, usrc = cc, "gm_in/(2 pi Cc) (Allen 2e Eq. 6.3-4)"
        elif ty == "fco":
            cur = [itail] + [abs(d["id"]) for d in (_dev(devs, x) for x in sd.get("fold") or []) if d]
            for e in ("rise", "fall"):   # S3b: an edge whose carrier has a bias-fixed series source cannot exceed that DC current (topo._series_sources)
                d = _dev(devs, sd.get("src_" + e)) if sd.get("src_fixed_" + e) else None
                if d:
                    cur.append(abs(d["id"]))
            sr, ssrc = min(cur) / cout, "min(I_tail, I_fold, bias-fixed edge source)/C_out,tot (Sedra Eq. 13.70, Allen 2e Eq. 5.2-36; S3b)"
            cdom, usrc = cout, "gm_in/(2 pi C_out,tot) (Allen 2e Eq. 7.2-1)"
        elif ty == "ota5t" and T.sym_b(tc):
            ty = "sym"
            sr, ssrc = T.sym_b(tc) * itail / cout, "B*I_tail/C_out,tot (Sansen Ch.7 p.215-216, current factor B; Allen 2e Eq. 5.2-36)"
            cdom, usrc = cout, "gm_in*B/(2 pi C_out,tot) (Sansen Ch.7 p.216: GBW multiplied by B)"
            gm = gm * T.sym_b(tc)
        else:
            sr, ssrc = itail / cout, "I_tail/C_out,tot (Allen 2e Eq. 5.2-36)"
            cdom, usrc = cout, "gm_in/(2 pi C_out,tot) (Allen 2e Eq. 7.2-1)"
        return {"type": ty, "sr": sr, "ugf": gm / (2 * math.pi * cdom), "c_out": cout, "c_src": csrc, "i_tail": itail, "gm_in": gm,
                "sr_src": ssrc, "ugf_src": usrc}
    except Exception as e:   # never silent: the caller logs `why` and falls back to the old constants
        return {"why": "%s: %s" % (type(e).__name__, e)}


def derived(ts, dv):
    """Pure derived values for a pulse step dv (V): dict t_slew, pw, td, te, step. None if ts has no usable sr/ugf."""
    if not ts or not ts.get("sr") or not ts.get("ugf") or ts["sr"] <= 0 or ts["ugf"] <= 0 or dv <= 0:
        return None
    t_slew = dv / (SR_LOW * ts["sr"])
    tau = 1.0 / (2 * math.pi * ts["ugf"])
    pw = t_slew + N_SETTLE * tau
    return {"t_slew": t_slew, "pw": pw, "td": TD_FRAC * t_slew, "te": t_slew / EDGE_RATIO, "step": t_slew / N_STEP}


def slew_times(ts, dv, old_pw, old=None, kind="main"):
    """(td, te, pw, tstop, step) for the pulse deck. old = dict td/te/pw/tstop/step of the old constants. ts None -> the old values."""
    o = dict(old or {"td": OLD["td"], "te": OLD["te"], "pw": old_pw, "step": OLD["step"]})
    o.setdefault("tstop", 2 * o["td"] + 2 * o["pw"])
    d = derived(ts, dv)
    if d is None:
        return o["td"], o["te"], o["pw"], o["tstop"], o["step"], None
    if VARIANT == "pure":
        td, te, pw, step = d["td"], d["te"], d["pw"], d["step"]
        tstop = 2 * td + 2 * pw
    else:
        td, te, pw = max(o["td"], d["td"]), min(o["te"], d["te"]), max(o["pw"], d["pw"])
        tstop = max(o["tstop"], 2 * td + 2 * pw) if (td, pw) != (o["td"], o["pw"]) else o["tstop"]
        step = o["step"] if tstop / o["step"] <= NPTS_MAX else max(d["step"], tstop / NPTS_MAX)
    return td, te, pw, tstop, step, d


def ac_stop(ts, old):
    """Upper frequency of the .ac sweep (Hz). ts None -> old."""
    if not ts or not ts.get("ugf") or ts["ugf"] <= 0:
        return old
    f = AC_MARGIN * ts["ugf"]
    f = 10.0 ** math.ceil(math.log10(f))
    return f if VARIANT == "pure" else max(old, f)


def pulse_pw(deck_text):
    """Pulse width (s) of the follower input source `vin vin 0 pulse v1 v2 td tr tf pw per` in a built deck, or None."""
    m = re.search(r"(?im)^vin\s+vin\s+0\s+pulse\s+(\S+\s+){5}(\S+)", deck_text)
    try:
        return float(m.group(2)) if m else None
    except ValueError:
        return None


def window_ts(dv, pw):
    """Synthetic time scales that give a pulse width pw (s) for a step dv: half of it slewing, half settling (timescale.derived)."""
    return {"sr": dv / (SR_LOW * 0.5 * pw), "ugf": N_SETTLE / (2 * math.pi * 0.5 * pw), "c_out": None, "i_tail": None, "gm_in": None}


def too_short(ts, vals, dv, pw_used):
    """Pass-1 result check (S3a): True when the pulse is shorter than the measured slew time of the whole step plus the settling time, dv/SR_meas + N_SETTLE*tau
    (no margin; the margins are added by `derived` in the next pass). SR_meas = vals['slewrate'] (min of the two edges, V/s). Needed because the textbook SR_pred
    (quiescent currents) can be far above the measured slope of one edge (LPCAS fall: 6x). False when nothing to compare."""
    sr = vals.get("slewrate")
    if not ts or not sr or sr <= 0 or not pw_used or not ts.get("ugf") or dv <= 0:
        return False
    return pw_used < dv / sr + N_SETTLE / (2 * math.pi * ts["ugf"])


def with_measured_sr(ts, vals):
    """ts for the second pass: the measured slope replaces the predicted SR (never raises it)."""
    return dict(ts, sr=min(ts["sr"], vals["slewrate"]), sr_src="measured in pass 1 (min of the two edges)")
