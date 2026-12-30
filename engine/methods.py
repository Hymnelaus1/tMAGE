"""Circuit-independent measurement methods for OTA-like circuits (CMRR, PSRR, slew rate, offset).

A method is a named procedure ("three DUT copies D/C/S", "unity-gain follower with a current sensor"). Pins, supplies
and bias sources are derived from the circuit card (`roles`, `bias`, `icmr`), never from pin names. The model chooses the
method parameters inside ranges that come from the card; the script builds the deck, validates the result and reports
what it saw. HSPICE decks are written here, the model never writes element lines for these tests.

Roles used from the card: input_pos, input_neg, output, supply_pos, supply_neg (required), bias_voltage, bias_current
(optional, any number). Any other role makes the methods not applicable (the caller then falls back to the model deck).
"""
import os
import re

import timescale as TS   # S3a: time/frequency scales from the circuit's own numbers (B10)

REQUIRED = ("input_pos", "input_neg", "output", "supply_pos", "supply_neg")
BIAS_ROLES = ("bias_voltage", "bias_current")
METHODS = {"cmrr": "ac_rejection", "psrr": "ac_rejection", "tran_slew": "slew_follower", "offset": "offset_follower",
           "ac_loop": "ac_response", "power_area": "supply_power"}
SERVO_LC = "1g"          # large DC servo: L = C = 1 G, AC measurements start at 0.1 Hz or above
TD, TE, PW = 5e-9, 50e-12, 20e-9
PW_SLEW = 100e-9
# S3b (audit B1): no absolute volts. A follower's input equals its output, so the step must lie inside BOTH the input range (ICMR) and the output range
# (Allen & Holberg 2e Sec. 6.6 p.316-317: "If the input step is sufficiently small (<0.5 V), the output should not slew"; the step has to be large enough
# to slew and small enough to be followed). The output range is measured per card (Agent.measure_out_range, card["out_range"]); only when it is not
# available the old rules are used, written as fractions of VDD (0.20 V, 0.2 V and 0.25 V at VDD = 1.2 V; empirical E14/E16, no source).
SLEW_EXT_FRAC = 1.0 / 6.0      # fallback fco step: ICMR +- this*VDD clipped to the rails
SLEW_MIN_FRAC = 1.0 / 6.0      # smallest slew step, fraction of VDD (deneysel (no book source))
TSO_HALF_FRAC = 5.0 / 24.0     # fallback tso half-step when the card has no vov_in, fraction of VDD (no source)
OUT_TOL_FRAC = 0.005           # follower output range: |(vout-vin) - (vout-vin at vcm)| <= this*VDD (no source; S3c turns the follow tolerance into a fraction of the step)
OUT_SWEEP_N = 200              # points of the follower DC sweep over the rails (no source)
OLD_RAIL = {"td": 20e-9, "te": 50e-12, "pw": 200e-9, "tstop": 400e-9, "step": 20e-12}   # rail-step fallback deck constants (S3a: derived when circuit data exist)
TE_SLEW = 10e-12        # slew input edge: far shorter than the output transition, the input never limits the slope
# tso slew step (E16): half-step h = SLEW_K * max(Vov_in, VOV_FLOOR), step vcm +- h clipped to the ICMR edges and the rails.
# SLEW_K = sqrt(2)/0.4 = 3.54, derivation: a MOS pair is fully switched at a differential input of sqrt(2)*Vov (Razavi, Design of Analog CMOS ICs 2e, Eq. 4.14 p.108,
#   local text knowledge/books_extra/razavi_design_2e.txt; Sansen, Analog Design Essentials, Ch.3 p.102-103); the slope is measured between the 20 % and 80 % points of
#   the output swing (20-80 % rise time, Weste & Harris, CMOS VLSI Design 4e, p.141), a window of 0.6 of the step, and a step of h = 3.54 Vov keeps the pair fully switched
#   (off side < STEER_MAX) over that window: the factor 0.4 and the product are the tMAGE choice (deneysel), the two ingredients are the books'.
# VOV_FLOOR = 75 mV ~ 2nkT/q (n ~ 1.4-1.5 at 300 K): below it the pair is in weak/moderate inversion and Vov is not the switching scale
#   (Sansen, Analog Design Essentials, Ch.1 p.19). Vov_in = mean(Vgs-|Vth|) of the input pair at the card vcm (card auto.vov_in).
VOV_FLOOR = 0.075
SLEW_K = 3.54
SR_BOUND = TS.SR_BOUND  # (0.90, 1.2) defined once in timescale.py; slew (peak dV/dt inside the 20-80 % window) / (I_tail / C_out,tot, S0c; was C_L): textbook SR = I_tail / C_tot; manual check 0.90-1.07 on 9 DAs (docs/47)
STEER_MAX = 0.2         # during the 20-80 % window the off-side input device must carry < 20 % of I_tail (pair fully switched)
RAIL_LO, RAIL_HI = 0.1, 0.9   # DC output inside 10..90 % of the supply is not "at a rail" (empirical; same constant as the "DC output at a supply rail" check, diagnose.RAIL_LO/HI)
HIGH_GAIN_DB = 60.0      # method: A&H 2e Sec. 6.6 p.311 (plain open loop only for moderate gain, servo otherwise); the 60 dB split is deneysel, validated on Golden90 DA90 (plain) / TSO90, FCO90 (servo) 2026-12-23 (runs/servo_vs_plain/RESULT.md); planned replacement: loop-gain measurement with the loop closed (Middlebrook 1975; Tian et al. 2001)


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
        if role == "supply_neg" and card.get("vss_ground") and len(r.get(role, [])) == 0:   # M-13: negative supply is ground (node 0), no pin
            continue
        if len(r.get(role, [])) != 1:
            return False, f"card has {len(r.get(role, []))} pins with role {role} (need exactly 1)"
    if len(r.get("output_neg", [])) > 1:
        return False, "card has more than one pin with role output_neg"
    extra = {k for k in r if k not in REQUIRED and k not in BIAS_ROLES and k != "output_neg"}
    if extra:
        return False, "unsupported pin roles: " + ", ".join(sorted(extra))
    b = card.get("bias") or {}
    for pin in r.get("bias_voltage", []):
        if _bias_v(card, pin) is None:
            return False, f"no bias voltage value for pin {pin}"
    for pin in r.get("bias_current", []):
        if not isinstance(ibias_of(card, pin), (int, float)):
            return False, f"no bias current value for pin {pin}"
    return True, ""


# ---------------------------------------------------------------- v5.8 WP1: fully differential circuits (role output_neg)
# Differential reading: Allen & Holberg 2e Sec. 7.3 p.385 Fig. 7.3-1 (differential = twice the single-ended amplitude); the output common mode needs its own
# stabilisation (same page), which tMAGE does not add. The CMRR/PSRR definitions below (Acm on the common-mode output) are tMAGE's choice (deneysel, no book page).
FD_NOT_APPLIED = {"offset": "not applied (FD): the offset test is a single-ended unity-gain follower; a differential closed loop is not built by tMAGE"}
FD_FOLLOWER = "not applied (FD): this test needs a single-ended feedback loop around one output"
# deneysel: when the differential supply response is this far below the common-mode supply response of the same copy, the two halves are identical to solver
# accuracy and the "differential" number is numerical residue (60 dB = 0.1 % imbalance, already better than a matched pair on silicon)
FD_RESIDUE_DB = 60.0
FD_PSRR_NOTE = ("PSRR not determined (FD): the two outputs follow the supply identically in this matched netlist (the differential part is numerical residue), "
                "so PSRR is set by device mismatch, which this simulation does not contain")
FD_DEFINITION = ("Fully differential: outputs %s (non-inverting) and %s, C_L on both. Gain, bandwidth, UGF and phase margin are read on v(%s)-v(%s) for a differential input. "
                 "CMRR = Ad/Acm with Ad = differential output / differential input and Acm = common-mode output (v(%s)+v(%s))/2 / common-mode input. "
                 "PSRR = Ad / (differential output / supply). No test-bench CMFB: the DC servo holds only the differential output at 0.")
# v5.9 P4: slew rate of a fully differential circuit (design note runs/v59_fd/DESIGN.md). Unity-gain step response with the output loading present: Allen & Holberg 2e
# Sec. 6.6 p.316-317 Fig. 6.6-14, here applied to the differential signal. Differential slew: Razavi 2e Sec. 9.9 p.394 Fig. 9.74 (each output +-I_SS/(2 C_L), difference
# I_SS/C_L, "usually used in closed-loop form"). The ideal behavioural sources that close the loop (no load, input common mode held at VCM) are deneysel.
FD_SLEW_DEFINITION = ("Slew rate (fully differential): unity-gain differential loop closed by ideal sources (inp = VCM + (vin - vod)/2, inn = VCM - (vin - vod)/2, "
                      "vod = v(outp) - v(outn); no resistor or capacitor added, C_L on both outputs), input step vin = -A..+A. SR = smaller of the two edges of the "
                      "peak |d vod/dt| in the 20-80 % window. The output common mode is left to the circuit's own CMFB.")
FD_SLEW_NO_CMFB = ("not applied (FD): no common-mode feedback was found in the netlist (structural check, deneysel), so the output common mode is not held during "
                   "a large step and a slew rate would not be a property of the circuit")
FD_FOLLOW_MIN = 0.5      # deneysel: the differential output must reach at least this part of the commanded 2A
FD_STEP_MULT = (1.0, 1.5, 2.0)   # deneysel: larger steps tried when the pair is not fully switched
FD_SECOND = ("sr_outp_rise", "sr_outp_fall", "sr_outn_rise", "sr_outn_fall", "cm0", "cm_hi", "cm_lo", "cm_min", "cm_max")
FD_CM_RIPPLE = tuple(f"cmosc_{k}_{s}" for s in ("h", "l") for k in ("pp", "avg", "x3"))


def is_fd(card):
    return "output_neg" in ((card or {}).get("roles") or {}).values()


def fd_residue(vals, rail):
    """True when the differential supply gain of rail "vdd" / "vss" (a<rail>_db) is numerical residue against the common-mode response a<rail>_cm_db."""
    d, c = vals.get(f"a{rail}_db"), vals.get(f"a{rail}_cm_db")
    return d is not None and c is not None and d < c - FD_RESIDUE_DB


def not_applied(card, test_id):
    return FD_NOT_APPLIED.get(test_id) if is_fd(card) else None


def fd_notes(card):
    """Report lines for a fully differential card: the definition used and the common-mode feedback status. [] for a single-ended card."""
    if not is_fd(card):
        return []
    r = pins_by_role(card)
    p, n = r["output"][0], r["output_neg"][0]
    out = [FD_DEFINITION % (p, n, p, n, p, n)]
    fd = (card.get("auto") or {}).get("fd") or {}
    if fd.get("sense"):
        out.append(FD_SLEW_DEFINITION)
    at = "" if fd.get("vocm") is None else " (output common mode %.3f V at VCM)" % fd["vocm"]
    out.append("Common-mode feedback: a sense path was found in the netlist (%s)%s; its stability is not checked." % (fd["sense"], at) if fd.get("sense") else
               "WARNING: no common-mode feedback was found in this fully differential netlist (structural check, deneysel)%s: the output common mode is set by the bias values alone "
               "and the numbers hold only at that bias; the circuit must carry its own CMFB." % at)
    return out


def ibias_of(card, pin):
    """Bias current of one pin: bias.ibias is a number (one current pin) or {pin: value} (several, M-22 T1/T4)."""
    v = (card.get("bias") or {}).get("ibias")
    return v.get(pin) if isinstance(v, dict) else v


def ibias_dir(card, pin):
    """Direction of one current pin: "source" (supply -> pin, NMOS diode) or "sink" (pin -> vss, PMOS diode). card["bias_current_dirs"] {pin: dir} when set, else card["bias_current_dir"]."""
    d = (card.get("bias_current_dirs") or {}).get(pin)
    return str(d or card.get("bias_current_dir", "sink")).lower()


def _bias_v(card, pin):
    b = card.get("bias") or {}
    v = b.get("vbias")
    if isinstance(v, dict):
        return v.get(pin)
    return b[pin] if b.get(pin) is not None else v   # per-pin value stored under the pin name


_LOGGED = set()


def card_vdd(card):
    """R1: the card's supply. No hidden 1.2 V default: a card without vdd stops with Problem / Cause / What to do (the PDK record value is put on the card by autocard)."""
    v = (card.get("bias") or {}).get("vdd")
    if v is None:
        raise ValueError("Problem: the circuit card has no supply voltage (bias.vdd). | Cause: the user gave no VDD and the card was not filled from the technology record "
                         "(config/tech/<id>.json vdd). | What to do: (a) give VDD in the job, (b) add vdd to the technology record, (c) rebuild the card with the technology id set.")
    return float(v)


def _vdd(card):
    return card_vdd(card)


def min_step(card_or_vdd):
    """Smallest slew step (V): SLEW_MIN_FRAC * VDD (was 0.2 V; identical at VDD 1.2 V)."""
    v = _vdd(card_or_vdd) if isinstance(card_or_vdd, dict) else float(card_or_vdd)
    return round(SLEW_MIN_FRAC * v, 6)


def out_range(card):
    """[lo, hi] V of the follower's own output range (tracking range of the unity-gain follower) from card["out_range"], or None (not measured)."""
    r = card.get("out_range")
    return [float(r[0]), float(r[1])] if r and len(r) == 2 else None


def slew_bounds(card):
    """tso/fco only (None otherwise): the script-computed slew step and the allowed bounds for vl/vh (E16/E17 rule).
    The step lies inside the window W = ICMR ^ output range ^ rails (S3b; a follower has input = output). tso: h = SLEW_K*max(vov_in, VOV_FLOOR), step vcm +- h
    clipped to W (must reach at least vl_s / vh_s); fco with a measured output range: the step is W itself, any vl/vh inside W with a step >= min_step is
    allowed (mode "window"); without an output range: the old rule ICMR +- SLEW_EXT_FRAC*VDD clipped to the rails (mode "reach", warning logged)."""
    ty = _topo_type(card)
    import topo as _T
    if ty not in _T.WINDOW_TYPES:
        return None
    b, (lo, hi) = card.get("bias") or {}, card.get("icmr") or [0.0, 0.0]
    vdd, vss = card_vdd(card), float(b.get("vss", 0.0))
    vcm = float(b.get("vcm", (lo + hi) / 2))
    orng = out_range(card)
    if orng is not None:   # window: ICMR ^ output range ^ rails
        lo, hi = max(lo, orng[0]), min(hi, orng[1])
    out = {"type": ty, "vcm": vcm, "out_range": orng, "mode": "reach"}
    if ty == "tso":
        vov = (card.get("auto") or {}).get("vov_in")
        if vov is None:
            h = round(TSO_HALF_FRAC * vdd, 6)
            if card.get("id") not in _LOGGED:
                _LOGGED.add(card.get("id"))
                import logging
                logging.getLogger("tmage").warning("slew step: card %s has no auto.vov_in, fallback half-step %.2f V", card.get("id"), h)
            out.update(vov=None, h=h, src="fallback half-step %.4g*VDD (no vov_in on the card)" % TSO_HALF_FRAC)
        else:
            h = SLEW_K * max(float(vov), VOV_FLOOR)
            out.update(vov=float(vov), h=h, src="Razavi Design of Analog CMOS ICs 2e Eq.4.14 p.108 with Sansen Ch.1 p.19 / Ch.3 p.102-103: h = 3.54*max(Vov_in, 0.075 V) (0.4 window and 3.54: no source)"
                       + (", clipped to the window ICMR ^ output range" if orng else ""))
        e_lo, e_hi = max(vss, lo), min(vdd, hi)
        out.update(vl_s=round(max(e_lo, vcm - h), 3), vh_s=round(min(e_hi, vcm + h), 3), vl_min=round(e_lo, 3), vh_max=round(e_hi, 3))
    elif orng is not None:
        e_lo, e_hi = max(vss, lo), min(vdd, hi)
        out.update(vov=None, h=None, mode="window", src="window ICMR ^ output range ^ rails (follower: input = output), A&H 2e Sec. 6.6 p.316-317",
                   vl_s=round(e_lo, 3), vh_s=round(e_hi, 3), vl_min=round(e_lo, 3), vh_max=round(e_hi, 3))
        if ty == "tel":
            # T1 fix (M-23): a telescopic stage has a very narrow ICMR (0.05-0.14 V) but a follower only has to hold DC (output tracks input, wide output range)
            # with every signal device saturated at both step levels (checked by the agent, >= 50 mV, Agent.slew_tel). So the legal bounds are the output range ^ rails;
            # the suggested step vl_s / vh_s stays the ICMR window. Razavi Design of Analog CMOS ICs 2e Sec. 9.2 p.350-351 Fig. 9.9 (unity-feedback output range);
            # hand testbench validation/unseen_1218/hand.py steps +-0.2 V around VCM with the follower holding DC.
            w_lo, w_hi = max(vss, orng[0]), min(vdd, orng[1])
            out.update(vl_min=round(w_lo, 3), vh_max=round(w_hi, 3), src=out["src"] + "; bounds for tel = output range ^ rails (follower holds DC, devices checked at both levels)")
    else:
        ext = SLEW_EXT_FRAC * vdd
        out.update(vov=None, h=None, src="input range +- %.3g V = %.3g*VDD (fallback: output range not measured; empirical E14)" % (ext, SLEW_EXT_FRAC),
                   vl_s=round(max(vss, lo - ext), 3), vh_s=round(min(vdd, hi + ext), 3), vl_min=round(vss, 3), vh_max=round(vdd, 3))
    out["h_lo"], out["h_hi"] = round(vcm - out["vl_s"], 3), round(out["vh_s"] - vcm, 3)
    return out


def suggestions(card):
    """Starting values the model sees as hints; every value is derived from the card (icmr, bias), not from golden numbers."""
    b, (lo, hi) = card.get("bias") or {}, card.get("icmr") or [0.0, 0.0]
    vdd = card_vdd(card)
    vcm = float(b.get("vcm", (lo + hi) / 2))
    # slew step rule (docs/47): the largest step inside the input range, so the input pair is switched fully to one side;
    # the measurement itself checks that (pair_steer) and compares the slope with the tail current limit I_tail / C_L
    # 0.1 V past each edge of the input range (clipped to the rails): a narrow range (0.17 V) cannot overdrive the pair
    # (off-side keeps 10 %); the window follows the output, the tail current is read during slewing (docs/49)
    sb = slew_bounds(card)
    ext = SLEW_EXT_FRAC * vdd if _topo_type(card) in ("fco", "tel") else 0.0   # DA (ota5t): unchanged rule, step = input range
    vl, vh = round(max(float(b.get("vss", 0.0)), lo - ext), 3), round(min(vdd, hi + ext), 3)
    if sb is not None:   # tso/fco: the script-computed step (slew_bounds), DA is untouched
        vl, vh = sb["vl_s"], sb["vh_s"]
    return {"vcm": vcm, "cl": float(b.get("cl", 1e-12)), "flo": FLO_DEFAULT, "servo": False, "vl": vl, "vh": vh, "vdd": vdd}


VCM_MARGIN = 0.10   # method: A&H 2e Sec. 5.2 p.186 Eqs. 5.2-14 to 5.2-17 (ICMR: "set vid to zero and vary vic until one of the transistors ... is no longer saturated"); the 10 %: deneysel. E7: the common mode stays this fraction of the input range away from both edges (devices at the edge are barely saturated)
# v5.6 gain frequency (reviewer spec, R53): A_v(0) is the gain as f -> 0 (A&H 2e Sec. 6.1 p.247, Eq. 6.1-6), so every AC sweep starts at FLO_DEFAULT = 1 mHz and the gain is
# read at the FIRST point. The old 10 Hz default (and "bandwidth >= 300 kHz" for FLO_MAX) is wrong: a two-stage amplifier has fp = GBW/A0 ~ 1 kHz/100 and a
# three-stage one lies below 1 Hz. The DC servo of the decks (L = 1 GH, C = 1 GF, A&H 2e Sec. 6.6 Fig. 6.6-2 p.311) acts only below ~1 uHz, so the sweep may start
# that low. The script (never the LLM) checks that the response is flat there: gain at f0 and 10 f0 within FLAT_DB (deneysel), else f0 goes a decade lower, down to FLO_MIN.
FLO_DEFAULT = 1e-3  # deneysel (no book source)
GAIN_MAX_DB = 200   # v5.6 (deneysel): was 140; see pipeline.GAIN_MAX_DB
FLO_MIN = 1e-6  # deneysel (no book source)
FLO_STEP = 10.0  # deneysel (no book source)
FLO_UP_MAX = 1.0     # deneysel: the script may move f0 up (never the LLM) to leave the servo's high-pass zone, at most to the old 1 Hz sweep start
FLAT_DB = 0.05       # deneysel: |gain(f0) - gain(10 f0)| allowed for "flat"
BW_RATIO_MIN = 10.0  # deneysel: the measured -3 dB frequency must be above this multiple of the read frequency, else the report warns


def user_vcm(card):
    """LLM-8: the VCM (V) the user gave (card.auto.vcm_source == "user"), else None. The user's value wins in every path (LLM and no-LLM), even outside ranges()."""
    a = card.get("auto") or {}
    v = (card.get("bias") or {}).get("vcm")
    return float(v) if a.get("vcm_source") == "user" and v is not None else None


def _vcm_script_range(card):
    lo, hi = card.get("icmr") or [0.0, card_vdd(card)]
    m = VCM_MARGIN * (hi - lo)
    return round(lo + m, 3), round(hi - m, 3)


def vcm_user_warning(card):
    """LLM-8: (text_tr, vcm, lo, hi) when the user's VCM lies outside the script's safe range, else None."""
    v = user_vcm(card)
    if v is None:
        return None
    lo, hi = _vcm_script_range(card)
    if lo - 1e-9 <= v <= hi + 1e-9:
        return None
    return (f"VCM {v:g} V is outside the safe range ({lo:g}–{hi:g} V); gain/margin may therefore come out low (the user value was kept).", v, lo, hi)


VCM_DEPENDENT = ("ac_loop", "cmrr", "psrr", "offset", "power_area", "tran_slew")
# M-20: all six method tests read the card's bias.vcm: ac_loop/cmrr/psrr/power_area put it on the DUT inputs (_ac_copy, build_power), offset sweeps the follower
# around it (build_offset), tran_slew derives its step levels vl/vh from it (slew_bounds: vcm +- h clipped to the ICMR); checked in the deck builders of this file.
SAFE_VCM_SRC = "Allen & Holberg 2e Sec. 5.2 p.186 (ICMR definition, Eq. 5.2-14..17), shrunk by VCM_MARGIN (E7)"


def safe_vcm(card):
    """M-20: (vcm, how) the script would use with NO user VCM, only when the user's VCM lies outside the safe range, else None.
    The margin-search value of the card (auto.vcm_check.vcm_from_search, = what the card search picked before the user value replaced it; auto.margin_vcm
    best_vcm if the check is missing) clamped into the safe range; without both, the middle of the safe range. Pure script arithmetic, the LLM never sees or picks it."""
    if vcm_user_warning(card) is None:
        return None
    a = card.get("auto") or {}
    lo, hi = _vcm_script_range(card)
    src = (a.get("vcm_check") or {}).get("vcm_from_search")
    how = "card VCM search (vcm_from_search)"
    if src is None:
        src = (a.get("margin_vcm") or {}).get("best_vcm")
        how = "card margin search (margin_vcm)"
    if src is None:
        return round(0.5 * (lo + hi), 3), "middle of the safe range (no search value)"
    v = min(max(float(src), lo), hi)
    return round(v, 3), how + ("" if abs(v - float(src)) < 1e-9 else f", clipped to the safe range ({lo:g}–{hi:g} V)")


def safe_card(card):
    """M-20: a copy of the card measured at the safe VCM: bias.vcm = safe VCM, vcm_source "tmage_safe", follower output range dropped so it is measured again there."""
    import copy
    sv = safe_vcm(card)
    if sv is None:
        return None
    c = copy.deepcopy(card)
    c["bias"]["vcm"] = sv[0]
    c.setdefault("auto", {})["vcm_source"] = "tmage_safe"
    c.pop("vcm_source", None)   # v5.7: the top-level label describes the replaced VCM
    for k in ("out_range", "out_range_basis", "out_range_status"):
        c.pop(k, None)
    return c


def ranges(card):
    lo, hi = card.get("icmr") or [0.0, card_vdd(card)]
    vdd = card_vdd(card)
    m = VCM_MARGIN * (hi - lo)
    cl = float((card.get("bias") or {}).get("cl", 1e-12))
    r = {"vcm": (round(lo + m, 3), round(hi - m, 3)), "cl": (cl, cl), "flo": (FLO_MIN, FLO_DEFAULT), "vl": (0.0, vdd), "vh": (0.0, vdd)}
    uv = user_vcm(card)
    if uv is not None:   # LLM-8: user VCM is the only allowed value (schema min = max), the LLM cannot pick inside the script range instead
        r["vcm"] = (uv, uv)
    sb = slew_bounds(card)
    if sb is not None and sb["mode"] == "window":   # fco, output range known: any step inside the window that is at least min_step
        ms = min_step(card)
        r["vl"], r["vh"] = (sb["vl_min"], round(sb["vh_max"] - ms, 4)), (round(sb["vl_min"] + ms, 4), sb["vh_max"])
    elif sb is not None:   # tso/fco: vl at most vcm - h_min, vh at least vcm + h_min (step at least the computed bound), inside ICMR/rails
        r["vl"], r["vh"] = (sb["vl_min"], round(sb["vl_s"] + 1e-3, 4)), (round(sb["vh_s"] - 1e-3, 4), sb["vh_max"])
    return r


def check_params(test_id, params, card):
    """Errors the model can act on; unknown keys are ignored, missing keys take the suggestion."""
    errs, rg, p = [], ranges(card), params or {}
    for k in ("vcm", "flo", "vl", "vh"):
        if k == "vcm" and (test_id in FIXED_VCM or user_vcm(card) is not None):
            continue   # LLM-8: a user VCM is not negotiable; resolve() overrides any other value, so it is no error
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
                if sb["mode"] == "window":
                    errs.append(f"{k}={v:g} outside the allowed {lo:g}..{hi:g} V: a follower's input equals its output, so both levels must lie inside "
                                f"{sb['vl_min']:g}..{sb['vh_max']:g} V (input range ^ measured output range) and differ by at least {min_step(card):g} V")
                else:
                    errs.append(f"{k}={v:g} outside the allowed {lo:g}..{hi:g} V: the step must reach at least vl={sb['vl_s']:g} and vh={sb['vh_s']:g} "
                                f"(vcm {sb['vcm']:g} V, {hh}) and stay inside {sb['vl_min']:g}..{sb['vh_max']:g} V")
            elif not lo <= v <= hi:
                errs.append(f"{k}={v:g} outside {lo:g}..{hi:g} (derived from the card)")
    if test_id == "tran_slew" and "vl" in p and "vh" in p and not errs:
        if float(p["vh"]) - float(p["vl"]) < min_step(card) - 1e-9:
            errs.append(f"vh - vl must be at least {min_step(card):g} V so that the input pair switches fully (slew-limited step)")
    return errs


FIXED_VCM = ("cmrr", "psrr", "offset")   # E9: defined at the card's balanced common mode; the model cannot move it


def resolve(test_id, params, card):
    s = suggestions(card)
    p = dict(s)
    for k, v in (params or {}).items():
        if k == "vcm" and (test_id in FIXED_VCM or user_vcm(card) is not None):
            continue   # LLM-8: user VCM wins (p starts from the suggestion = card vcm)
        if k in ("vcm", "flo", "vl", "vh"):   # E7: cl is the card's load, never the model's
            try:
                p[k] = float(v)
                if k == "flo":   # v5.6: the read point can only go down from the 1 mHz default (R53), never up
                    p[k] = min(max(p[k], FLO_MIN), FLO_DEFAULT)
            except (TypeError, ValueError):
                pass
        elif k == "flo_script":   # v5.6: the script's own read point (flatness search, both directions); the LLM's "flo" is clamped to <= 1 mHz above
            try:
                p["flo"] = min(max(float(v), FLO_MIN), FLO_UP_MAX)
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
        self.gnd = bool(card.get("vss_ground"))   # M-13: vss = node 0, no vss source, "vss" is spelled 0 in the deck
        self.vssn = "0" if self.gnd else "vss"

    def common(self):
        if not self.gnd:
            self.lines.append(f"vss vss 0 {_g(self.vss)}")
        for pin in self.roles.get("bias_voltage", []):
            self.lines.append(f"vb_{pin} b_{pin} 0 {_g(_bias_v(self.card, pin))}")

    def instance(self, tag, nodes, out):
        """nodes: role -> node name for the five required roles; bias pins get shared nets or a per-copy current source."""
        pinnode = {}
        for pin in self.card["pins"]:
            role = self.card["roles"].get(pin)
            if role in REQUIRED or role == "output_neg":
                pinnode[pin] = nodes[role]
            elif role == "bias_voltage":
                pinnode[pin] = f"b_{pin}"
            elif role == "bias_current":
                pinnode[pin] = f"ib_{pin}_{tag}"
                # card["bias_current_dir"]: "sink" (default, pin -> vss, PMOS-diode bias) or "source" (supply -> pin, NMOS-diode bias)
                if ibias_dir(self.card, pin) == "source":
                    self.lines.append(f"ib_{pin}_{tag} {nodes['supply_pos']} ib_{pin}_{tag} dc {_g(ibias_of(self.card, pin))}")
                else:
                    self.lines.append(f"ib_{pin}_{tag} ib_{pin}_{tag} {nodes['supply_neg']} dc {_g(ibias_of(self.card, pin))}")
        self.lines.append(f"x{tag} " + " ".join(pinnode[p] for p in self.card["pins"]) + f" {self.subckt}")
        self.lines.append(f"cl_{tag} {out} 0 {_g(self.p['cl'])}")
        if "output_neg" in nodes:
            self.lines.append(f"cl_{tag}n {nodes['output_neg']} 0 {_g(self.p['cl'])}")

    def sig(self, tag):
        """The measured output of copy `tag`: out_<tag>, or out_<tag>,outn_<tag> (differential voltage) for a fully differential circuit."""
        return f"out_{tag},outn_{tag}" if is_fd(self.card) else f"out_{tag}"


def vss_is_pin(card):
    """True when the DUT's negative rail is a subcircuit pin (else it is node 0 inside the netlist and cannot be driven)."""
    return len(pins_by_role(card).get("supply_neg", [])) == 1


def _ac_copy(d, tag, ac_p, ac_n, vdd_ac, vss_ac=False):
    """One DUT copy: own supply, input common mode vcm; vinp = cm + series AC source, vinn = (cm or servo node) + series AC source.
    vss_ac: the copy also gets its own negative supply source with AC 1 (the other copies share the global `vss`)."""
    p, out = d.p, f"out_{tag}"
    d.lines += [f"vdd_{tag} vdd_{tag} 0 dc {_g(p['vdd'])}" + (" ac 1" if vdd_ac else ""), f"vcm_{tag} cm_{tag} 0 dc {_g(p['vcm'])}"]
    d.lines.append(f"vp_{tag} inp_{tag} cm_{tag} dc 0" + (f" ac {ac_p[0]:g} {ac_p[1]:g}" if ac_p else ""))
    fd = is_fd(d.card)
    if p["servo"]:
        src = out
        target = (d.card.get("bias") or {}).get("out_target")
        if target is not None and not fd:   # v5.8 WP3 (M-92): offset source in series with the servo, DC output held at `target`, input stays at vcm (A&H 2e Sec. 6.6 pp.310-311)
            src = f"ofs_{tag}"
            d.lines.append(f"vofs_{tag} {src} {out} dc {_g(p['vcm'] - float(target))}")
        if fd:   # v5.8 WP1: the servo feeds back v(out) - v(outn) (around vcm) to the inverting input, so at DC the DIFFERENTIAL output is 0 and the common mode
            src = f"fbs_{tag}"   # stays where the circuit's own CMFB puts it; at AC the L/C low pass opens the loop as in the single-ended bench (A&H 2e Sec. 6.6 Fig. 6.6-2 p.311)
            d.lines.append(f"efb_{tag} {src} 0 vol='v(cm_{tag})+v(out_{tag})-v(outn_{tag})'")
        d.lines += [f"lfb_{tag} {src} nx_{tag} {SERVO_LC}", f"cfb_{tag} nx_{tag} 0 {SERVO_LC}"]
        base = f"nx_{tag}"
    else:
        base = f"cm_{tag}"
    d.lines.append(f"vn_{tag} inn_{tag} {base} dc 0" + (f" ac {ac_n[0]:g} {ac_n[1]:g}" if ac_n else ""))
    vssn = d.vssn
    if vss_ac:
        vssn = f"vss_{tag}"
        d.lines.append(f"vss_{tag} vss_{tag} 0 dc {_g(d.vss)} ac 1")
    nodes = {"input_pos": f"inp_{tag}", "input_neg": f"inn_{tag}", "output": out, "supply_pos": f"vdd_{tag}", "supply_neg": vssn}
    if fd:
        nodes["output_neg"] = f"outn_{tag}"
    d.instance(tag, nodes, out)


def build_probe(card, subckt, p, ts=None):
    """Plain (no servo) copy D only: DC output and open-loop gain. Used as an observation, not as a result."""
    q = dict(p, servo=False)
    d = _Deck(card, subckt, q)
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    d.lines += [".op", f".ac dec 5 {_g(q['flo'])} {_fstop(ts, 1e9, '1g')}"]
    return "\n".join(d.lines), f".meas ac ad_plain find vdb({d.sig('d')}) at={_g(q['flo'])}"


def build_ac_rejection(card, subckt, p, ts=None):
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE ac_rejection (method card): D differential, C common mode, S positive supply, T negative supply (v5.7, when it is a pin); same DC point in all copies")
    d.common()
    _ac_copy(d, "d", (0.5, 0), (0.5, 180), False)
    _ac_copy(d, "c", (1, 0), (1, 0), False)
    _ac_copy(d, "s", None, None, True)
    two_rails = vss_is_pin(card)
    if two_rails:
        _ac_copy(d, "t", None, None, False, vss_ac=True)
    acm = "out_c"
    if is_fd(card):   # v5.8 WP1: Acm is read on the common-mode output (v(out)+v(outn))/2
        acm = "ocm_c"
        d.lines.append("ecm_c ocm_c 0 vol='0.5*(v(out_c)+v(outn_c))'")
    d.lines += [".op", f".ac dec 20 {_g(p['flo'])} {_fstop(ts, 1e9, '1g')}"]
    f = _g(p["flo"])
    meas = [f".meas ac ad_db find vdb({d.sig('d')}) at={f}", f".meas ac acm_db find vdb({acm}) at={f}",
            f".meas ac avdd_db find vdb({d.sig('s')}) at={f}", ".meas ac cmrr param='ad_db-acm_db'", ".meas ac psrr param='ad_db-avdd_db'"]
    meas.append(".meas ac psrr_vdd_db param='ad_db-avdd_db'")
    if is_fd(card):   # v5.8 WP1: the common-mode supply response, the yardstick for the numerical residue (fd_residue)
        for tag, rail in (("s", "vdd"),) + ((("t", "vss"),) if two_rails else ()):
            d.lines.append(f"ecm_{tag} ocm_{tag} 0 vol='0.5*(v(out_{tag})+v(outn_{tag}))'")
            meas.append(f".meas ac a{rail}_cm_db find vdb(ocm_{tag}) at={f}")
    if two_rails:
        meas += [f".meas ac avss_db find vdb({d.sig('t')}) at={f}", ".meas ac psrr_vss_db param='ad_db-avss_db'", ".meas ac psrr_worst_db param='min(psrr_vdd_db,psrr_vss_db)'"]
    return "\n".join(d.lines), "\n".join(meas)


def _topo_type(card):
    import topo as T
    return (T.classify(card) or {}).get("type")


def slew_devices(card):
    """Topology (engine/topo.py) when the netlist is recognised: pair, tail, and for tso/fco the extra devices of the slew limit.
    Falls back to the older rules below."""
    import topo as T
    t = T.classify(card)
    if t and (t["type"] in T.WINDOW_TYPES or t.get("parallel")):   # DA (ota5t) keeps the E9-state finder untouched (parallel devices: only topo knows them)
        return t
    return _slew_devices_old(card)


def _slew_devices_old(card):
    """Input pair and tail device names (inside the subckt) from the card's device list, or None.
    Pair: the two devices whose gates are the input pins and that share a non-rail source; tail: the device whose drain is that node."""
    devs = (card.get("auto") or {}).get("devices") or []
    t = card.get("textbook") or {}
    if not devs:  # hand-written cards (Golden90) have no device list: tail from the textbook roles, no pair-steering check
        if not t.get("tail"):
            return None
        # F24 (S3fix): a hand-written card has no device list, but the input pair is still the pair of the card's own netlist (dut_file) with the
        # card's roles (topo.classify parses it, as for the other cards). Used only when its tail is the textbook tail; else no pair (as before).
        import topo as T
        c = T.classify(card)
        pair = list(c["pair"]) if c and c.get("tail") == t["tail"].lower() else []
        return {"pair": pair, "tail": t["tail"].lower()}
    r = {role: [p.lower() for p, x in card["roles"].items() if x == role] for role in ("input_pos", "input_neg", "supply_pos", "supply_neg")}
    ins = set(r["input_pos"] + r["input_neg"])
    rails = set(r["supply_pos"] + r["supply_neg"] + ["0"])
    pair = [d for d in devs if d["g"] in ins and d["s"] not in rails]
    if len(pair) != 2 or pair[0]["s"] != pair[1]["s"]:
        return None
    import topo as T
    tail = T.tail_devices(devs, pair, rails, set(r["supply_pos"]), ins)   # v5.8 WP2: also stacked / parallel tails
    if not tail:
        return None
    into, src = tail
    out = {"pair": [pair[0]["name"].lower(), pair[1]["name"].lower()], "tail": src["name"].lower()}
    if [d["name"].lower() for d in into] != [out["tail"]]:
        out["tail_into"] = [d["name"].lower() for d in into]
    return out


def _ip(card, x, dev):
    """Element path of DUT device `dev` below the DUT instance `x` for i1(): `xdut.m2` (bare M, SAED90) or, for wrapper technologies, the path
    the card recorded from the .op table (`xdut.xm2.m0`, mospath.py)."""
    import mospath
    return f"{x}.{mospath.rel(card.get('mos_paths'), dev)}"


def _isum(card, x, sd, dev):
    """par() expression of |i| of DUT device `dev`, summed over its parallel group (topo.merge_parallel)."""
    return "+".join(f"abs(i1({_ip(card, x, n)}))" for n in (sd.get("parallel") or {}).get(dev, [dev]))


def _itail(card, x, sd):
    """Tail current as an HSPICE par() expression: one device, or the sum of the devices feeding the source node (stacked / parallel tail, topo.tail_devices)."""
    return "+".join(f"abs(i1({_ip(card, x, n)}))" for n in (sd.get("tail_into") or [sd["tail"]]))


# v5.7 WP05: SECOND slew measures, reported next to `slewrate` (never instead of it). They are diagnostics: a failed one must not make the slew result fail.
#   sr_peak      = min(sr_rise, sr_fall), the MAXIMUM dV/dt (same number as `slewrate`, named by its definition): Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36
#                  ("maximum output-voltage rate"), Sec. 6.6 p.317 Fig. 6.6-14; Gray-Hurst 4e Sec. 9.6 p.682 Eq. 9.127; Razavi 2e Sec. 9.9 p.392.
#   sr_1090*     = 10-90 % average slope of the output step, both edges, min: a VENDOR convention, TI AN-1516 (SNOA475F) Sec. 2.2 p.4; no textbook gives it.
#   t_half_*     = time from the 50 % point of the input edge to the 50 % point of the output step (propagation-delay points, Weste & Harris 4e Sec. 4.1.1 p.141); t_half_step =
#                  the slower edge. It lets the script recompute a designer "half step / time" slew figure; it depends on the step size of the deck (deneysel use).
SR_SECOND = ("sr_peak", "sr_1090_rise", "sr_1090_fall", "sr_1090", "t_half_rise", "t_half_fall", "t_half_step")
SR_HELPERS = ("lv10", "lv50", "lv90", "t10", "t90", "f90", "f10", "t50in_r", "t50in_f", "t50_r", "t50_f")
# v5.7 WP06: the two supply rails separately, A- = gain from the negative supply (Gray-Hurst 4e Sec. 6.2.6 p.422 Eqs. 6.49-6.51: PSRR+ = Adm/A+, PSRR- = Adm/A-;
# Allen & Holberg 2e Sec. 6.4 pp.287-292, p.292: which rail is worse depends on the input-pair type). `psrr` keeps its meaning (positive supply, the Golden90 definition);
# psrr_vdd_db is the same number under its rail name, psrr_vss_db the negative rail (copy T), psrr_worst_db the smaller of the two.
# Bias-voltage pins stay referred to node 0 in every copy (as before): A&H Sec. 6.4 p.290: PSRR- depends on what the bias voltage is connected to.
RAIL_MEAS = ("avss_db", "psrr_vdd_db", "psrr_vss_db", "psrr_worst_db")
VSS_NO_PIN = "rail not a pin"
OPTIONAL_MEAS = frozenset(SR_SECOND + SR_HELPERS + RAIL_MEAS + FD_CM_RIPPLE + tuple(f"osc_{k}_{s}" for s in ("h", "l") for k in ("pp", "avg", "x3")))
_NEEDS = (("sr_1090_rise", ("t10", "t90")), ("sr_1090_fall", ("f90", "f10")), ("sr_1090", ("t10", "t90", "f90", "f10")),
          ("t_half_rise", ("t50in_r", "t50_r")), ("t_half_fall", ("t50in_f", "t50_f")), ("t_half_step", ("t50in_r", "t50_r", "t50in_f", "t50_f")), ("psrr_vss_db", ("avss_db",)), ("psrr_worst_db", ("avss_db",)))


def clean_optional(vals, failed):
    """(vals, failed) of a slew deck: a second measure whose crossing times are missing is dropped (never a value built on a failed .meas), and the failed names of
    the optional measures are removed from `failed` (they do not make the slew test fail). Decks without them are returned unchanged."""
    for name, need in _NEEDS:
        if name in vals and any(k not in vals for k in need):
            vals = {k: v for k, v in vals.items() if k != name}
    return vals, [f for f in failed if f.lower() not in OPTIONAL_MEAS]


def _second_slew_meas(a, b, vin_mid):
    """.meas lines of the second slew definitions. a, b: the 20 % / 80 % output levels (numbers or measure names); vin_mid: 50 % level of the input pulse."""
    mid = _g(vin_mid)
    return ["* v5.7 second slew definitions (diagnostic): 10-90 % average slope (TI AN-1516 p.4, vendor) and input-50 % to output-50 % time (Weste & Harris 4e p.141)",
            f".meas tran lv10 param='({a})-(({b})-({a}))/6'", f".meas tran lv90 param='({b})+(({b})-({a}))/6'", f".meas tran lv50 param='0.5*(({a})+({b}))'",
            ".meas tran t10 when v(out)='lv10' rise=1", ".meas tran t90 when v(out)='lv90' rise=1",
            ".meas tran f90 when v(out)='lv90' fall=1", ".meas tran f10 when v(out)='lv10' fall=1",
            ".meas tran sr_1090_rise param='(lv90-lv10)/(t90-t10)'", ".meas tran sr_1090_fall param='(lv90-lv10)/(f10-f90)'",
            ".meas tran sr_1090 param='min(sr_1090_rise,sr_1090_fall)'",
            f".meas tran t50in_r when v(vin)={mid} rise=1", f".meas tran t50in_f when v(vin)={mid} fall=1",
            ".meas tran t50_r when v(out)='lv50' rise=1", ".meas tran t50_f when v(out)='lv50' fall=1",
            ".meas tran t_half_rise param='t50_r-t50in_r'", ".meas tran t_half_fall param='t50_f-t50in_f'",
            ".meas tran t_half_step param='max(t_half_rise,t_half_fall)'"]


def _slew_meas(card, p, a, b, t_op, tag="dut", vin_mid=None, limits=True):
    """Measures of one slew deck. Headline `slewrate` = the smaller of the two edges' PEAK dV/dt inside the 20-80 % window of the output swing (maximum
    output-voltage rate, A&H 2e Sec. 5.2 p.193 Eq. 5.2-36). Diagnostics: sr_avg / sr_avg_f = 20-80 % average slope per edge (deneysel, not scored); sr_1090* =
    vendor definition (TI AN-1516, cross-check grade only). Also: supply and tail current, off-side current of the input pair inside each window."""
    # a, b: 20 % / 80 % levels (numbers, or measure names of the output swing reached). Slew rate (Sedra 2.8.3, Razavi):
    # the slope while the tail current alone charges the load = peak dV/dt inside the 20-80 % window, both edges, SR = min.
    m = [f".meas tran t20 when v(out)='{a}' rise=1", f".meas tran t80 when v(out)='{b}' rise=1",
         f".meas tran f80 when v(out)='{b}' fall=1", f".meas tran f20 when v(out)='{a}' fall=1",
         ".meas tran sr_rise max deriv('v(out)') from='t20' to='t80'",     # E22 candidate C: derivative of v(out) (no sensor), .option method=gear in the deck
         ".meas tran sr_fall_n min deriv('v(out)') from='f80' to='f20'",
         ".meas tran sr_fall param='abs(sr_fall_n)'",
         ".meas tran slewrate param='min(sr_rise,sr_fall)'",
         "* 20-80 % average slope (diagnostic, deneysel: no book window), rising edge (sr_avg) and falling edge (sr_avg_f): lower than the peak when part of the window is linear settling",
         f".meas tran sr_avg param='(({b})-({a}))/(t80-t20)'",
         f".meas tran sr_avg_f param='(({b})-({a}))/(f20-f80)'",
         "* slewrate = min(sr_rise, sr_fall), kept for backward compatibility; the per-edge values are checked against their own limits (S3b)",
         ".meas tran sr_peak param='min(sr_rise,sr_fall)'",
         f".meas tran isupply find par('abs(i(vdd))') at={_g(t_op)}"]
    m += _second_slew_meas(a, b, 0.5 * (p["vl"] + p["vh"]) if vin_mid is None else vin_mid)
    sd = slew_devices(card)
    if sd:
        x = f"x{tag}"
        if sd.get("type") in (None, "ota5t", "unknown"):   # DA: itail (before the step) kept for pair_steer; the slew limit uses the window maximum (M-109, topo.tail_current)
            m += [f".meas tran itail find par('{_itail(card, x, sd)}') at={_g(t_op)}",
                  f".meas tran itail_max_r max par('{_itail(card, x, sd)}') from='t20' to='t80'",
                  f".meas tran itail_max_f max par('{_itail(card, x, sd)}') from='f80' to='f20'"]
        else:   # tso/fco: tail current DURING slewing (average inside both windows)
          m += [f".meas tran itail_r avg par('{_itail(card, x, sd)}') from='t20' to='t80'",
              f".meas tran itail_f avg par('{_itail(card, x, sd)}') from='f80' to='f20'",
              ".meas tran itail param='0.5*(itail_r+itail_f)'"]
        for k, dev in zip("ab", sd["pair"]):
            m += [f".meas tran ioff_r{k} min par('{_isum(card, x, sd, dev)}') from='t20' to='t80'",
                  f".meas tran ioff_f{k} min par('{_isum(card, x, sd, dev)}') from='f80' to='f20'"]
        if len(sd["pair"]) == 2:
            m += [".meas tran pair_steer param='max(min(ioff_ra,ioff_rb),min(ioff_fa,ioff_fb))/itail'"]
        import topo as T
        for dev in ([sd["out_src"]] if sd.get("out_src") else []) + list(sd.get("fold") or []):
            m += [f".meas tran i_{dev} avg par('{_isum(card, x, sd, dev)}') from='t20' to='t80'"]
        ed = T.fco_edge_limits(sd, float(p.get("cl") or 1e-12)) if limits and sd.get("type") == "fco" else None
        if ed:   # E17: fold currents of each edge in its own window; ratio = min over edges of sr_edge / limit_edge
            for dev in sd["fold"]:
                m += [f".meas tran i_{dev}_r param='i_{dev}'", f".meas tran i_{dev}_f avg par('{_isum(card, x, sd, dev)}') from='f80' to='f20'"]
            m += [f"* textbook slew limit, topology fco: {T.limit_text(sd)}", f".meas tran sr_lim_r param='{ed[0]}'", f".meas tran sr_lim_f param='{ed[1]}'",
                  ".meas tran sr_ratio param='min(sr_rise/sr_lim_r,sr_fall/sr_lim_f)'", ".meas tran sr_lim param='slewrate/sr_ratio'"]
        e = T.slew_limit_expr(sd, float(p.get("cl") or 1e-12)) if limits and sd.get("type") else None
        if e:
            m += [f"* textbook slew limit, topology {sd['type']}: {T.limit_text(sd)}", f".meas tran sr_lim param='{e}'"]
        # S0c: current numerators (no capacitance); the engine divides them by the measured C_out,tot (T.slew_limit_ctot)
        nums = T.slew_numerators(sd) if limits and sd.get("type") else {}
        if nums:
            m += ["* S0c: current numerators of the limit; the check divides by the measured total output-node capacitance"]
            m += [f".meas tran {k} param='{v}'" for k, v in nums.items()]
    return m


def _follower(d, vin_src):
    if is_fd(d.card):
        raise ValueError(FD_FOLLOWER)
    r = d.roles
    d.lines.append(vin_src)
    d.instance("dut", {"input_pos": "vin", "input_neg": "out", "output": "out", "supply_pos": "vdd", "supply_neg": d.vssn}, "out")


# M-109 unstable-follower check (all thresholds deneysel): in the last RIPPLE_TAIL of each constant-input segment the output must not oscillate, i.e. not (peak-to-peak
# above RIPPLE_FRAC of the input step AND at least 3 crossings of its own mean). A monotonic settling tail crosses its mean once. Stability itself: Razavi 2e Sec. 10.1.
RIPPLE_TAIL = 0.4
RIPPLE_FRAC = 0.05
RIPPLE_MEAS = tuple(f"osc_{k}_{s}" for s in ("h", "l") for k in ("pp", "avg", "x3"))


def _ripple_meas(t_hi_end, t_lo_start, td, tstop):
    m = ["* M-109 oscillation check (deneysel): output ripple while the input is constant, high and low segment"]
    for s, a, b in (("h", t_hi_end - RIPPLE_TAIL * (t_hi_end - td), t_hi_end), ("l", tstop - RIPPLE_TAIL * (tstop - t_lo_start), tstop)):
        m += [f".meas tran osc_pp_{s} pp v(out) from={_g(a)} to={_g(b)}", f".meas tran osc_avg_{s} avg v(out) from={_g(a)} to={_g(b)}",
              f".meas tran osc_x3_{s} when v(out)='osc_avg_{s}' td={_g(a)} cross=3"]
    return m


def ripple_ends(meas_text):
    """{"h": end, "l": end} (s): the ends of the two constant-input windows, read from the deck's own osc_pp_* lines."""
    return {m.group(1): float(m.group(2)) for m in re.finditer(r"^\.meas tran osc_pp_([hl]) pp v\(out\) from=\S+ to=(\S+)", meas_text, re.M)}


def slew_ripple(vals, p, ends):
    """Removes the osc_* helper measures from vals (in place). -> (oscillation text or None, unsettled text or None).
    Oscillating: ripple above RIPPLE_FRAC of the step AND the third crossing of the mean INSIDE the constant-input window (HSPICE searches on past the window
    end, and there the next pulse edge supplies crossings: M-131). Unsettled: the same ripple without three crossings inside the window (a ramp or a tail still
    moving, or an oscillation too slow for this window); the caller then lengthens the pulse. Limit (deneysel): a window of length W always holds 3 crossings
    when the period is <= W/1.5, only sometimes when it lies between W/1.5 and W; such a slow oscillation is seen as unsettled and is caught by the longer window
    of the retry; if the period is still above W/1.5 after the last retry the result says "not settled", not "unstable"."""
    got = {k: vals.pop(k) for k in RIPPLE_MEAS if k in vals}
    step = abs(float(p["vh"]) - float(p["vl"]))
    moving = None
    for s, name in (("h", "high"), ("l", "low")):
        pp, x3, end = got.get(f"osc_pp_{s}"), got.get(f"osc_x3_{s}"), ends.get(s)
        if pp is None or pp <= RIPPLE_FRAC * step:
            continue
        if x3 is not None and end is not None and x3 <= end * (1 + 1e-6):
            return f"the output keeps oscillating ({pp:.3g} V peak to peak) while the input is constant at the {name} level", None
        moving = moving or f"the output still moves {pp:.3g} V at the end of the {name} level"
    return None, moving


def ripple_checked(vals):
    """True when the oscillation check has its measures (peak-to-peak and mean of both segments; osc_x3 fails normally when there is no oscillation)."""
    return all(f"osc_{k}_{s}" in vals for k in ("pp", "avg") for s in ("h", "l"))


def pm_slew_warning(pm, checked):
    """M-109: AC phase margin <= 0 alone does not remove a slew value (a circuit with three or more stages can show it through the phase reading or conditional
    stability, Razavi 2e Sec. 10.8.1 p.439): only a warning, PASS/FAIL unchanged. None when pm is positive or unknown."""
    if pm is None or pm > 0:
        return None
    head = f"AC phase margin is not positive ({pm:.1f} deg)"
    if checked:
        return head + ", but the step response does not oscillate: check the phase reading"
    return head + " and the oscillation check of the step response could not be made (measures missing or failed): the slew value is kept"


def build_slew_follower(card, subckt, p, ts=None):
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE slew_follower (method card): unity-gain follower, pulse on the positive input, slope = deriv of v(out) (gear)")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    PW = PW_SLEW if _topo_type(card) in __import__("topo").WINDOW_TYPES else globals()["PW"]   # DA unchanged; long enough for a slow two-stage output (0.5 V at 10 V/us = 50 ns); the peak slope does not depend on it
    # S3a: with circuit data (ts, from the follower .op probe) PW/TD/TE/step come from dv and the predicted SR/UGF (timescale.py); without, the old constants
    TD_, TE_, PW, tstop, step, _d = TS.slew_times(ts, abs(p["vh"] - p["vl"]), PW, {"td": TD, "te": TE_SLEW, "pw": PW, "step": 1e-12})
    _follower(d, f"vin vin 0 pulse {_g(p['vl'])} {_g(p['vh'])} {_g(TD_)} {_g(TE_)} {_g(TE_)} {_g(PW)} {_g(tstop)}")
    d.lines += [".option method=gear", f".tran {'1p' if step == 1e-12 else _g(step)} {_g(tstop)}"]   # gear: no trapezoidal ringing in the derivative (E21/E22)
    # the input steps across the whole input range (pair strongly overdriven, tail stays saturated); the output may stop at the
    # edge of its own range, so the window is 20-80 % of the OUTPUT swing actually reached (vout_lo..vout_hi of this deck), docs/47
    meas = [f".meas tran vout_hi find v(out) at={_g(TD_ + PW - 1e-9)}", f".meas tran vout_lo find v(out) at={_g(tstop - 1e-9)}",
            ".meas tran lv20 param='vout_lo+0.2*(vout_hi-vout_lo)'", ".meas tran lv80 param='vout_lo+0.8*(vout_hi-vout_lo)'"]
    meas += _slew_meas(card, p, "lv20", "lv80", TD_ - min(1e-9, TD_ / 2))   # sample just before the edge (1 ns; half the delay when the derived delay is shorter)
    meas += _ripple_meas(TD_ + PW, TD_ + PW + 2 * TE_, TD_, tstop)
    return "\n".join(d.lines), "\n".join(meas)


def fd_slew_step(card):
    """(vcm, A, note) of the FD slew bench: A = SLEW_K * max(Vov_in, VOV_FLOOR), the half-step rule of the two-stage follower (Razavi 2e Eq. 4.14 p.108: a pair is fully
    switched at sqrt(2)*Vov), clipped so that VCM +- A (the input gates during the transition) stays inside the rails."""
    vdd, vss = card_vdd(card), float((card.get("bias") or {}).get("vss", 0.0))
    vcm = float(suggestions(card)["vcm"])
    vov = (card.get("auto") or {}).get("vov_in")
    a = TSO_HALF_FRAC * vdd if vov is None else SLEW_K * max(float(vov), VOV_FLOOR)
    return vcm, a, "no auto.vov_in on the card, fallback %.3g*VDD" % TSO_HALF_FRAC if vov is None else "3.54*max(Vov_in, 0.075 V)"


def fd_amplitude_cap(card, vcm):
    vdd, vss = card_vdd(card), float((card.get("bias") or {}).get("vss", 0.0))
    return max(0.0, min(vdd - vcm, vcm - vss))


def build_fd_slew(card, subckt, p, ts=None):
    """FD slew bench (FD_SLEW_DEFINITION). p["vl"], p["vh"] = -A, +A: the DIFFERENTIAL input levels. v(out) is the differential output (ideal source, no load), so the
    measures of the follower deck read the differential signal unchanged. ts: {"td", "te", "pw", "step"} or None (the old follower constants)."""
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE slew_fd (method card): differential unity-gain loop with ideal sources, pulse on the differential reference")
    d.common()
    w = ts or {"td": TD, "te": TE_SLEW, "pw": PW_SLEW, "step": 1e-11}
    td, te, pw = w["td"], w["te"], w["pw"]
    tstop = td + 2 * pw + 2 * te
    fb = "(v(vin)-v(outp)+v(outn))"
    d.lines += [f"vdd vdd 0 {_g(p['vdd'])}", f"vin vin 0 pulse {_g(p['vl'])} {_g(p['vh'])} {_g(td)} {_g(te)} {_g(te)} {_g(pw)} {_g(tstop + pw)}",
                f"einp inp 0 vol='{_g(p['vcm'])}+0.5*{fb}'", f"einn inn 0 vol='{_g(p['vcm'])}-0.5*{fb}'",
                "eout out 0 vol='v(outp)-v(outn)'", "ecm ocm 0 vol='0.5*(v(outp)+v(outn))'"]
    d.instance("dut", {"input_pos": "inp", "input_neg": "inn", "output": "outp", "output_neg": "outn", "supply_pos": "vdd", "supply_neg": d.vssn}, "outp")
    d.lines += [".option method=gear", f".tran {_g(w['step'])} {_g(tstop)}"]
    t_hi, t_op = td + pw - min(1e-9, pw / 100), td - min(1e-9, td / 2)
    meas = [f".meas tran vout_hi find v(out) at={_g(t_hi)}", f".meas tran vout_lo find v(out) at={_g(tstop - min(1e-9, pw / 100))}",
            ".meas tran lv20 param='vout_lo+0.2*(vout_hi-vout_lo)'", ".meas tran lv80 param='vout_lo+0.8*(vout_hi-vout_lo)'"]
    meas += _slew_meas(card, p, "lv20", "lv80", t_op, limits=False)
    meas += [".meas tran sr_outp_rise max deriv('v(outp)') from='t20' to='t80'", ".meas tran sr_outp_f_n min deriv('v(outp)') from='f80' to='f20'",
             ".meas tran sr_outp_fall param='abs(sr_outp_f_n)'", ".meas tran sr_outn_rise max deriv('v(outn)') from='f80' to='f20'",
             ".meas tran sr_outn_f_n min deriv('v(outn)') from='t20' to='t80'", ".meas tran sr_outn_fall param='abs(sr_outn_f_n)'",
             f".meas tran cm0 find v(ocm) at={_g(t_op)}", f".meas tran cm_hi find v(ocm) at={_g(t_hi)}", f".meas tran cm_lo find v(ocm) at={_g(tstop - min(1e-9, pw / 100))}",
             f".meas tran cm_min min v(ocm) from=0 to={_g(tstop)}", f".meas tran cm_max max v(ocm) from=0 to={_g(tstop)}"]
    ripple = _ripple_meas(td + pw, td + pw + 2 * te, td, tstop)
    meas += ripple + [l.replace("osc_", "cmosc_").replace("v(out)", "v(ocm)") for l in ripple[1:]]
    return "\n".join(d.lines), "\n".join(meas)


def fd_cm_ripple(vals, p, ends):
    """The oscillation check of slew_ripple on the output common mode (removes the cmosc_* helpers from vals). -> (oscillation text, unsettled text)."""
    got = {k[2:]: vals.pop(k) for k in FD_CM_RIPPLE if k in vals}
    o, m = slew_ripple(got, p, ends)
    return tuple(None if x is None else x.replace("the output", "the output common mode") for x in (o, m))


def fd_cm_at_rail(card, vals):
    """Text when the output common mode leaves RAIL_LO..RAIL_HI of the supply (DC, settled levels or during the transient), else None."""
    for k, what in (("cm0", "before the step"), ("cm_hi", "at the settled high level"), ("cm_lo", "at the settled low level"), ("cm_min", "during the transient"), ("cm_max", "during the transient")):
        v = vals.get(k)
        if v is not None and not RAIL_LO <= rail_fraction(v, card) <= RAIL_HI:
            return f"the output common mode is at a rail {what} ({v:.3g} V)"
    return None


def fd_slew_limit(card, vals, t, obs):
    """Current-limit check of the differential slew rate -> problems. t = topo.classify_for_limit(card).
    One stage: I_tail / C_out of ONE output (Razavi 2e p.394 Fig. 9.74; C_out = captab total node capacitance, A&H 2e Eq. 5.2-36); folded cascode: min(I_tail, fold source
    current) (FD form of the bound: deneysel). Two stage: I_tail / C_C, C_C per side (each output ramps I_tail/(2 C_C); Razavi 2e Sec. 10.6 p.433-434); the output
    current source of an FD second stage is not identified, so a LOW ratio gives no verdict (a HIGH one is still impossible).
    One stage: a LOW ratio with the pair fully switched is information, not a failure (the bound assumes a constant output common mode)."""
    import topo as T
    bad, sr, it, steer = [], vals.get("slewrate"), T.tail_current(vals), vals.get("pair_steer")
    lim, what = None, None
    if (t or {}).get("load") == "resistor":
        obs["slew_note"] = NO_LIMIT_NOTE
    elif (t or {}).get("type") == "tso" and t.get("cc"):   # before no_limit: the tail term I_tail/C_C is known; only a low ratio is withheld below
        lim, what = (it / t["cc"] if it else None), "I_tail/C_C"
    elif T.no_limit(t):
        obs["slew_note"] = "no slew current-limit verdict: %s" % t.get("why")
    else:
        cur, what = it, "I_tail/C_out,tot"
        if (t or {}).get("type") == "fco":
            fold = [vals.get("i_" + d) for d in t.get("fold") or []]
            if fold and all(x is not None for x in fold) and it and min(fold) < it:
                cur, what = min(fold), "I_fold/C_out,tot"
        if cur and vals.get("cout_tot"):
            lim = cur / vals["cout_tot"]
        else:
            obs["slew_note"] = "no slew current-limit verdict: the tail current or the output capacitance was not measured"
    if lim and sr:
        q = sr / lim
        vals["sr_limit"], vals["sr_ratio"] = lim, q
        if q > SR_BOUND[1]:
            bad.append(f"differential slew rate {sr:.3g} V/s is {q:.2f}x the tail-current limit {what} = {lim:.3g} V/s: faster than physically possible (spike or wrong node)")
        elif q < SR_BOUND[0]:
            if (t or {}).get("type") == "tso":
                obs["slew_note"] = f"no slew current-limit verdict: the output current source of the second stage is not identified (SR is {q:.2f}x {what}, which bounds only the first stage)"
            elif steer is not None and steer <= STEER_MAX:   # the step is large enough: the measured slope is the circuit's own, the bound needs an output common mode that stays put
                cm = [vals.get(k) for k in ("cm0", "cm_min", "cm_max")]
                obs["slew_note"] = (f"no slew current-limit verdict: SR is {q:.2f}x {what} with the input pair fully switched. That limit holds only while both outputs move "
                                    "by the same amount (constant output common mode, Razavi 2e Sec. 9.9 p.394)"
                                    + ("" if None in cm else "; here the output common mode moves %.3g..%.3g V around %.3g V during the step" % (cm[1], cm[2], cm[0])))
            else:
                bad.append(f"differential slew rate {sr:.3g} V/s is only {q:.2f}x {what} = {lim:.3g} V/s and full switching of the input pair is not shown: the step may not be current limited")
    if steer is not None and steer > STEER_MAX:
        bad.append(f"the input pair is not fully switched during the transition (off-side device keeps {steer:.0%} of I_tail): not slew-limited")
    return bad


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


def follower_range_deck(deck_text, vss, vdd):
    """S3b: the assembled follower deck with the stimulus replaced by a DC sweep of the input over the rails (OUT_SWEEP_N points) and `.print dc v(out)`.
    Gives the follower's tracking range (parse_follower_range), i.e. the output range for a step in which input = output."""
    keep = [l for l in deck_text.splitlines() if not re.match(r"\s*\.(dc|tran|meas|measure|end|op|option\s+captab)\b", l, re.I)]
    deck = [re.sub(r"^(\s*vin\s+vin\s+0\s+).*$", lambda m: f"{m.group(1)}{_g(vss)}", l, flags=re.I) if re.match(r"\s*vin\s+vin\s+0\b", l, re.I) else l for l in keep]
    return "\n".join(deck + [f".dc vin {_g(vss)} {_g(vdd)} {_g((vdd - vss) / OUT_SWEEP_N)}", ".print dc v(out)", ".end", ""])


def parse_follower_range(lis_text, vcm, tol):
    """S3b: (lo, hi) of the input levels at which the follower tracks, from the `.print dc v(out)` table of follower_range_deck: contiguous run of sweep points
    with |(vout - vin) - e_ref| <= tol around the point nearest to vcm (e_ref = vout - vin there, the follower's own offset), else the longest run. None when
    the table is missing or no point qualifies."""
    L = lis_text.splitlines()
    k = next((i for i, l in enumerate(L) if l.strip().startswith("volt") and "voltage" in l), None)
    if k is None:
        return None
    rows = []
    for l in L[k + 2:]:
        t = l.split()
        if len(t) != 2:
            break
        try:
            rows.append((_num_si(t[0]), _num_si(t[1])))
        except ValueError:
            break
    if len(rows) < 3:
        return None
    i0 = min(range(len(rows)), key=lambda i: abs(rows[i][0] - vcm))
    ref = rows[i0][1] - rows[i0][0]
    ok = [abs((o - v) - ref) <= tol for v, o in rows]
    runs, s0 = [], None
    for i, x in enumerate(ok + [False]):
        if x and s0 is None:
            s0 = i
        elif not x and s0 is not None:
            runs.append((s0, i - 1))
            s0 = None
    if not runs:
        return None
    run = next((r for r in runs if r[0] <= i0 <= r[1]), None) or max(runs, key=lambda r: r[1] - r[0])
    return rows[run[0]][0], rows[run[1]][0]


def _num_si(x):
    m = re.match(r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)(meg|[afpnumkxgt])?$", x.strip().lower())
    if not m:
        raise ValueError(x)
    return float(m.group(1)) * (_SI[m.group(2)] if m.group(2) else 1.0)


def carrier_currents(card, sd, lis_text):
    """S3b: DC drain currents (A, absolute) that fix the capacity of each edge: fco: the series source of the edge's carrier when its gate is on a bias pin
    (topo.classify src_rise / src_fall, src_fixed_*), None otherwise; tso: the output current source on its own edge from the .op MOSFET table of the mid-swing follower probe. {"rise": I or None, "fall": I or None}."""
    out = {"rise": None, "fall": None}
    if not sd:
        return out
    import topo as _T
    devs = _T.merge_op(TS.op_devices(card, lis_text), sd.get("parallel"))
    names = {e: (sd.get("src_" + e) if sd.get("src_fixed_" + e) else None) for e in ("rise", "fall")}   # fco: bias-fixed series source of the edge
    if sd.get("type") == "tso":
        names = {"rise": None, "fall": None}
        if sd.get("out_src") and sd.get("out_src_edge"):
            names[sd["out_src_edge"]] = sd["out_src"]
    for e, n in names.items():
        d = devs.get(str(n).lower()) if n else None
        if d is not None and d.get("id") is not None:
            out[e] = abs(float(d["id"]))
    return out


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
        meas = [x for x in _slew_meas(card, p, _g(a), _g(b), t_op, vin_mid=0.5 * p["vdd"]) if ("itail" not in x or "itail_max" in x) and "ioff" not in x and "pair_steer" not in x]
    return "\n".join(d.lines), "\n".join(meas)


# deneysel (no book source) v5.7 L2: SR with a designer bench's own SMALL step (PREREG rule R-f). Off by default; a second follower deck, never the headline `slewrate`.
SR_BENCH_LABEL = "SR (bench definition), not book SR"
SR_BENCH_DEF = "0.5*step / time from the input edge (50 %) to 50 % of the output step, rising edge"


def sr_bench_option(ctx=None):
    """Option sr_bench_step: context.json "sr_bench_step", else env TMAGE_SR_BENCH_STEP. A number = step in V (centred on the card VCM); [lo, hi] or "lo,hi" =
    explicit input levels. None = off. An unreadable value is returned as text so that the run reports it (never silently ignored)."""
    v = (ctx or {}).get("sr_bench_step")
    if v is None:
        v = os.environ.get("TMAGE_SR_BENCH_STEP")
    if v is None or v == "":
        return None
    try:
        if isinstance(v, str) and "," in v:
            v = v.split(",")
        if isinstance(v, (list, tuple)):
            lo, hi = (float(x) for x in v)
            return (lo, hi)
        return float(v)
    except (TypeError, ValueError):
        return str(v)


def sr_bench_levels(opt, card, p):
    """(lo, hi, None) of the small-step deck, or (None, None, reason)."""
    b = card.get("bias") or {}
    vss, vdd = float(b.get("vss", 0.0)), card_vdd(card)
    if isinstance(opt, str):
        return None, None, f"sr_bench_step {opt!r} is neither a step in V nor lo,hi"
    if isinstance(opt, tuple):
        lo, hi = opt
    else:
        vcm = float(b["vcm"]) if b.get("vcm") is not None else 0.5 * (p["vl"] + p["vh"])
        lo, hi = vcm - 0.5 * opt, vcm + 0.5 * opt
    if not vss <= lo < hi <= vdd:
        return None, None, f"step levels {lo:g}..{hi:g} V are not an upward step inside the rails {vss:g}..{vdd:g} V"
    return lo, hi, None


def build_sr_bench(card, subckt, p, lo, hi, ts=None):
    """Unity-gain follower with the input step lo->hi of the designer bench; crossing times only, the script computes the rate (sr_bench_rate)."""
    d = _Deck(card, subckt, p)
    d.lines.append(f"* tMAGE slew_follower, {SR_BENCH_LABEL}: unity-gain follower, small input step of the bench definition")
    d.common()
    d.lines.append(f"vdd vdd 0 {_g(p['vdd'])}")
    TD_, TE_, PW_, tstop, step, _d = TS.slew_times(ts, hi - lo, PW_SLEW, {"td": TD, "te": TE_SLEW, "pw": PW_SLEW, "step": 1e-12})
    _follower(d, f"vin vin 0 pulse {_g(lo)} {_g(hi)} {_g(TD_)} {_g(TE_)} {_g(TE_)} {_g(PW_)} {_g(tstop)}")
    d.lines += [".option method=gear", f".tran {'1p' if step == 1e-12 else _g(step)} {_g(tstop)}"]
    meas = [f".meas tran vout_hi find v(out) at={_g(TD_ + PW_ - 1e-9)}", f".meas tran vout_lo find v(out) at={_g(tstop - 1e-9)}",
            ".meas tran lv50 param='0.5*(vout_lo+vout_hi)'", f".meas tran t50in_r when v(vin)={_g(0.5 * (lo + hi))} rise=1",
            ".meas tran t50_r when v(out)='lv50' rise=1"]
    return "\n".join(d.lines), "\n".join(meas)


def sr_bench_rate(vals, step):
    """(V/s, t_half s, None) from the measures of the small-step deck, or (None, None, reason). SR_BENCH_DEF."""
    a, b = vals.get("t50in_r"), vals.get("t50_r")
    if a is None or b is None:
        return None, None, "the output never crossed 50 % of its step"
    if not b > a:
        return None, None, f"non-positive time to half step ({b - a:g} s)"
    return 0.5 * step / (b - a), b - a, None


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
    # R74: .option unwrap = continuous phase (PrimeSim HSPICE Reference Manual, Simulation Control Options, ".OPTION UNWRAP": the default output is wrapped to -180..+180),
    # so PM = 180 + phase at the 0 dB point goes negative past -180 deg instead of reading ~ +359 deg.
    d.lines += [".option unwrap", ".op", f".ac dec 20 {_g(p['flo'])} {_fstop(ts, 10e9, '10g')}"]
    f = _g(p["flo"])
    o = d.sig("d")
    meas = [f".meas ac gain find vdb({o}) at={f}", f".meas ac gain_x10 find vdb({o}) at={_g(10 * p['flo'])}", f".meas ac bw when vdb({o})='gain-3.0103' fall=1",
            f".meas ac ugf when vdb({o})=0 fall=1", f".meas ac ph find vp({o}) when vdb({o})=0 fall=1",
            ".meas ac phase_margin param='180+ph'"]
    return "\n".join(d.lines), "\n".join(meas)


def build_stb_loop(card, subckt, p, ts=None):
    """WP08b (informational, not graded): loop gain of the unity-gain follower, HSPICE .lstb at the 0 V source vbrk_d in the feedback wire (successive injection,
    HSPICE User Guide: Basic Simulation and Analysis X-2025.06, "Using .LSTB for Loop Stability Analysis", pp.297-299; Middlebrook, Int. J. Electronics 38(4):485-512, 1975,
    DOI 10.1080/00207217508920421; Tian et al., IEEE Circuits and Devices Mag. 17(1):31-41, 2001, DOI 10.1109/101.900125). Same DUT, bias, load, VCM as ac_loop; deck pattern
    as runs/v57/lstb_golden. The loop includes the input loading of the inverting pin, so T(0) is not the open-loop A0 and must not share its field. No servo L/C: the follower sets the DC point."""
    if is_fd(card):
        raise ValueError(FD_FOLLOWER)
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE stb_loop (method card): unity-gain follower, loop broken for AC by .lstb at vbrk_d")
    d.common()
    d.lines += [f"vdd_d vdd_d 0 dc {_g(p['vdd'])}", f"vcm_d cm_d 0 dc {_g(p['vcm'])}", "vp_d inp_d cm_d dc 0 ac 1", "vbrk_d out_d inn_d 0"]
    d.instance("d", {"input_pos": "inp_d", "input_neg": "inn_d", "output": "out_d", "supply_pos": "vdd_d", "supply_neg": d.vssn}, "out_d")
    d.lines += [".option unwrap", ".op", f".ac dec 20 {_g(p['flo'])} {_fstop(ts, 10e9, '10g')}", ".lstb mode=single vsource=vbrk_d", ".probe ac lstb(db) lstb(p)"]
    meas = [".meas lstb loop_pm phase_margin", ".meas lstb loop_ugf unity_gain_freq", ".meas lstb loop_t0_db loop_gain_minifreq"]
    return "\n".join(d.lines), "\n".join(meas)


def build_supply_power(card, subckt, p):
    """Static supply power of one DUT copy at the common-mode input: power = (VDD - VSS) * |i(vdd_d)|, the current through the circuit's own supply pin.
    Boundary choice (deneysel, user decision 2026-12-24): an ideal bias current source that tMAGE adds between the supply and a bias pin is bench, not circuit. It is fed from
    its own node vddb_d (same voltage) and reported as power_bias_ext; power_total = power + power_bias_ext. Bias branches inside the netlist stay in power.
    Sink sources (pin -> vss) draw their current through the circuit's supply pin, so that current is part of power.
    The full supply span is counted so that a dual supply (VSS < 0) is not under-counted: Allen & Holberg 2e Eq. 5.2-47, Pdiss = (VDD + |VSS|) * I (p.197, sayfa kontrol edilecek);
    the two-stage case (Sec. 6.3) is the same sum of branch currents (example p.278, VSS = 0). With VSS = 0 the span is VDD, identical to the old vdd * |i(vdd)|."""
    d = _Deck(card, subckt, p)
    d.lines.append("* tMAGE supply_power (method card): DC supply current of one DUT copy at the chosen input level")
    d.common()
    _ac_copy(d, "d", None, None, False)
    ext = [i for i, line in enumerate(d.lines) if re.match(r"ib_\S+ vdd_d ", line)]
    for i in ext:
        d.lines[i] = d.lines[i].replace(" vdd_d ", " vddb_d ", 1)
    if ext:
        d.lines.append(f"vddb_d vddb_d 0 dc {_g(p['vdd'])}")
    d.lines += [f".dc vcm_d {_g(p['vcm'] - 0.01)} {_g(p['vcm'] + 0.01)} 0.01"]
    meas = [f".meas dc isup find par('abs(i(vdd_d))') at={_g(p['vcm'])}", f".meas dc power param='isup*{_g(p['vdd'] - (0.0 if d.gnd else d.vss))}'",
            f".meas dc vout_dc find v(out_d) at={_g(p['vcm'])}"]
    if ext:
        meas += [f".meas dc isup_ext find par('abs(i(vddb_d))') at={_g(p['vcm'])}",
                 f".meas dc power_bias_ext param='isup_ext*{_g(p['vdd'] - (0.0 if d.gnd else d.vss))}'", ".meas dc power_total param='power+power_bias_ext'"]
    return "\n".join(d.lines), "\n".join(meas)


def build(test_id, card, subckt, params, ts=None):
    """ts: circuit time/frequency scales (timescale.predict, from a follower .op probe), or None = the old constants (no circuit data)."""
    p = resolve(test_id, params, card)
    m = METHODS[test_id]
    fn = {"ac_response": build_ac_response, "supply_power": build_supply_power, "ac_rejection": build_ac_rejection, "slew_follower": build_slew_follower, "offset_follower": build_offset_follower}[m]
    if m == "slew_follower" and is_fd(card):   # v5.9 P4: p vl / vh are the differential input levels -A / +A
        return build_fd_slew(card, subckt, p, ts), p
    if m in ("ac_response", "ac_rejection", "slew_follower"):
        return fn(card, subckt, p, ts), p
    return fn(card, subckt, p), p


# ---------------------------------------------------------------- result validation
def rail_fraction(dc_out, card):
    b = card.get("bias") or {}
    vss, vdd = float(b.get("vss", 0.0)), card_vdd(card)
    return (dc_out - vss) / (vdd - vss) if vdd > vss else 0.5


def plain_at_rail(obs, card):
    """M-22: True when the plain (no servo) DC output sits at a supply rail (outside RAIL_LO..RAIL_HI of the supply). Then the open loop is saturated and the plain
    gain ad_plain (a saturated loop reads 6..41 dB) is meaningless: the servo is needed whatever ad_plain says. Empirical (observed on unseen T5 gf180/ptm130/saed90, T3 sky130)."""
    plain = (obs or {}).get("dc_out_plain")
    return bool(plain is not None and card is not None and not RAIL_LO <= rail_fraction(plain, card) <= RAIL_HI)


def point_needs_servo(card):
    """v5.8 WP3: reason text when the card's own DC checks require the servo whatever the plain gain is, else None. (1) the polarity check passed
    only with the output held at bias.out_target; (2) the plain DC output point spoils the measurement (auto.plain_point, cardgen.plain_point),
    valid at the VCM it was checked at."""
    b = (card or {}).get("bias") or {}
    if b.get("out_target") is not None:
        return "the polarity check passes only with the DC output held at %.3f V" % b["out_target"]
    pp = ((card or {}).get("auto") or {}).get("plain_point")
    if pp and b.get("vcm") is not None and abs(float(b["vcm"]) - pp["vcm"]) < 1e-6:
        return pp["why"]
    return None


def bench_choice(obs, card):
    """(servo, reason) of the script default for the open-loop decks."""
    why = point_needs_servo(card)
    if why:
        return True, why
    if plain_at_rail(obs, card):
        return True, "the plain DC output is at a supply rail, so the plain gain is not valid"
    ad = (obs or {}).get("ad_plain")
    if ad is not None and ad > HIGH_GAIN_DB:
        return True, "plain open-loop gain %.1f dB is above %.0f dB (deneysel split)" % (ad, HIGH_GAIN_DB)
    return False, "plain open-loop gain is %s, not above %.0f dB, and the card records no output-level problem at the plain DC point" % (
        "unknown" if ad is None else "%.1f dB" % ad, HIGH_GAIN_DB)


def default_servo(obs, card):
    """Script default of the servo parameter: true when the card's DC checks require it (point_needs_servo), when the plain DC output is at a rail
    (ad_plain invalid), else plain gain above HIGH_GAIN_DB."""
    if point_needs_servo(card) or plain_at_rail(obs, card):
        return True
    ad = (obs or {}).get("ad_plain")
    return bool(ad is not None and ad > HIGH_GAIN_DB)


BENCH_SHOW_DB = 3.0      # deneysel: plain and servo gain / CMRR / PSRR further apart than this are both shown. 3 dB is a factor 1.41 in the ratio, twice the 1.5 dB textbook check band.
BENCH_NAMES = {"ac_loop": "Gain / bandwidth / phase margin", "cmrr": "CMRR", "psrr": "PSRR", "power_area": "Power"}


def _level_note(name, mine, v_mine, bench, other, v_other, o_bench):
    at = lambda v: "an unread level" if v is None else "%.3f V" % v
    return ("%s depends on the DC output point (output level): %.2f dB with the DC output at %s (%s bench, the value in the table above), %.2f dB with it at %s (%s bench). "
            "The two differ by more than %.0f dB (deneysel). Which number applies depends on the output level the designer assumes; information only." % (
                name, mine, at(v_mine), bench, other, at(v_other), o_bench, BENCH_SHOW_DB))


def _gain_note(tests, card):
    """v5.9 P6: the gain on both benches, from values the run already has. None when the circuit is fully differential, when the plain point is known
    to be spoiled (rail, or a DC check that requires the servo: then the plain reading is not an alternative), or when a value is missing."""
    ac = (tests or {}).get("ac_loop") or {}
    obs = ac.get("obs") or {}
    b, mine = obs.get("bench"), (ac.get("measures") or {}).get("gain")
    if not card or not b or mine is None or is_fd(card) or point_needs_servo(card):
        return None
    if b["bench"] == "servo":
        other, level, plain_level = obs.get("ad_plain"), obs.get("dc_out_plain"), obs.get("dc_out_plain")
    else:
        o = next((x for x in ((((tests.get(t) or {}).get("obs") or {}).get("bench") or {}).get("other") for t in ("cmrr", "psrr")) if x), None) or {}
        other, level, plain_level = o.get("gain"), o.get("vout_dc_V"), b.get("vout_dc_V")
    if other is None or level is None or plain_level is None or plain_at_rail({"dc_out_plain": plain_level}, card) or abs(mine - other) <= BENCH_SHOW_DB:
        return None
    return _level_note("Gain", mine, b.get("vout_dc_V"), b["bench"], other, level, "plain" if b["bench"] == "servo" else "servo")


def bench_lines(tests, card=None):
    """v5.8 WP3: report rows about the open-loop benches from tests[tid]["obs"]["bench"]: (table rows [test, bench, DC output, why], notes)."""
    rows, notes = [], []
    for tid, name in BENCH_NAMES.items():
        b = (((tests or {}).get(tid) or {}).get("obs") or {}).get("bench")
        if not b:
            continue
        v = b.get("vout_dc_V")
        how = "servo (DC feedback, AC open)" if b["bench"] == "servo" else "plain open loop"
        rows.append([name, how, "not read" if v is None else "%.3f V" % v, b["why"]])
        o = b.get("other")
        if not o:
            continue
        for key in ("cmrr", "psrr"):
            mine = (((tests.get(key) or {}).get("measures")) or {}).get(key)
            if mine is None or o.get(key) is None or abs(mine - o[key]) <= BENCH_SHOW_DB:
                continue
            notes.append(_level_note(key.upper(), mine, v, b["bench"], o[key], o.get("vout_dc_V"), o["bench"]))
    gain = _gain_note(tests, card)
    if gain:
        notes.insert(0, gain)
    return rows, notes


def servo_gain_problems(p, obs, card=None):
    """The gain/servo verdict of the LLM path (ac_loop, power_area): plain open-loop gain (obs["ad_plain"], from the plain copy D probe) above HIGH_GAIN_DB needs
    servo=true, at or below it servo=false. Threshold and rule: empirical (HIGH_GAIN_DB, observed on 5T, two-stage and folded-cascode OTAs); no book page is behind the 60 dB number. Script-computed; the model only chooses servo. Without the probe no verdict is given."""
    ad, bad = (obs or {}).get("ad_plain"), []
    why = point_needs_servo(card)
    if why:   # v5.8 WP3
        return [] if p.get("servo") else [why + ": use servo=true"]
    if plain_at_rail(obs, card):   # M-22: ad_plain is invalid at a rail, the only valid verdict is servo=true
        if not p.get("servo"):
            bad.append("the plain DC output sits at a supply rail, so the plain gain is not valid: the open loop is saturated, use servo=true")
        return bad
    if ad is None:
        return bad
    if not p.get("servo") and ad > HIGH_GAIN_DB:
        bad.append(f"the plain open-loop gain is {ad:.0f} dB (> {HIGH_GAIN_DB} dB): use servo=true")
    if p.get("servo") and ad <= HIGH_GAIN_DB:
        bad.append(f"the plain open-loop gain is only {ad:.0f} dB: servo=false")
    return bad


PM_SRC = "Razavi 2e Sec. 10.3 p.418: PM = 180 deg + angle(beta*H) at the gain crossover, stability calls for a positive PM; Allen & Holberg 2e Sec. 6.2 p.255"
PM_NOTE = "for a loop with three or more stages a negative PM alone does not prove instability (conditionally stable loop; Razavi 2e Sec. 10.8.1 p.439): the Nyquist criterion decides"


def wrap_pm(pm):
    """Phase margin from a PHASE THAT MAY BE WRAPPED. The AC decks now carry .option unwrap (continuous phase, R74), so 180 + phase is already the physical PM and a
    negative value (also below -180) is genuine: it is returned as is. Only a value above 180 deg can come from a wrapped phase (older decks / records without unwrap: the
    phase passed -180 before the crossover); it is the same phase minus 360 deg, i.e. a negative PM (Razavi 2e Sec. 10.3 p.418)."""
    return pm - 360.0 if pm > 180.0 else pm


def normalise_phase(vals, obs=None):
    """In place: phase_margin brought into (-180, 180]. Returns the raw value when it was wrapped, else None. The raw value is kept in obs["phase_wrap"]."""
    pm = vals.get("phase_margin")
    if pm is None:
        return None
    n = wrap_pm(pm)
    if n == pm:
        return None
    vals["phase_margin"] = n
    if obs is not None:
        obs["phase_wrap"] = {"raw_pm_deg": pm, "pm_deg": n, "source": PM_SRC}
    return pm


PLAUSIBLE_DB = {"cmrr": (20, 160), "psrr": (0, 160)}   # deneysel: plausible CMRR / PSRR (also the report's numerical-zero warning)


def numerical_zero_notes(values):
    """v5.9a: one report warning per CMRR / PSRR value above the plausible range. The value and its status are not changed. values: {code: dB or None}."""
    out = []
    for code, label, test in (("cmrr", "CMRR", "cmrr"), ("psrr", "PSRR", "psrr"), ("psrr_vss_db", "PSRR- (negative supply)", "psrr")):
        v = values.get(code)
        if isinstance(v, (int, float)) and v > PLAUSIBLE_DB[test][1]:
            out.append(f"{label} = {v:.1f} dB is above the plausible range ({PLAUSIBLE_DB[test][1]} dB): numerically zero response of a perfectly matched netlist; "
                       "in silicon it is set by mismatch, do not use the number.")
    return out


def validate(test_id, vals, p, card, obs=None):
    """Physical checks on the measured values; the strings are fed back to the model."""
    bad = []
    if test_id in ("cmrr", "psrr"):
        need = ("ad_db", "acm_db") if test_id == "cmrr" else ("ad_db", "avdd_db")
        got = {k: vals.get(k) for k in need}
        if None in got.values():
            return ["measurement missing: " + ", ".join(k for k in need if got[k] is None)]
        ad, other = got["ad_db"], got[need[1]]
        if test_id == "psrr" and is_fd(card) and fd_residue(vals, "vdd"):
            return []   # Agent.evaluate marks it: no PSRR number (FD_PSRR_NOTE)
        if min(got.values()) < -200:
            bad.append("gain below -200 dB: no AC reaches the output; if the DC output sits at a rail the open loop is saturated, try servo=true")
        if abs(ad - other) < 1:
            bad.append("the two gains differ by less than 1 dB: the copies are driven identically")
        if not other < ad:
            bad.append("the common-mode / supply gain must be below the differential gain")
        if not 0 <= ad <= GAIN_MAX_DB:
            bad.append(f"differential gain {ad:g} dB outside 0..{GAIN_MAX_DB:g} dB" + ("; try servo=true (DC servo) so that the output is not saturated" if not p.get("servo") else ""))
        o = obs or {}
        plain, ad_plain = o.get("dc_out_plain"), o.get("ad_plain")
        if plain is not None and not p.get("servo") and not 0.1 <= rail_fraction(plain, card) <= 0.9:
            bad.append(f"without servo the DC output sits at {plain:.3g} V, at a supply rail: the open loop is saturated, use servo=true")
        if point_needs_servo(card):   # v5.8 WP3
            if not p.get("servo"):
                bad.append(point_needs_servo(card) + ": use servo=true")
        elif ad_plain is not None and not plain_at_rail(o, card):   # M-22: at a rail ad_plain is invalid (the rail rule above decides)
            if not p.get("servo") and ad_plain > HIGH_GAIN_DB:
                bad.append(f"the plain open-loop gain is {ad_plain:.0f} dB (> {HIGH_GAIN_DB} dB): the DC operating point of a high-gain open loop is not reliable, use servo=true")
            if p.get("servo") and ad_plain <= HIGH_GAIN_DB:
                bad.append(f"the plain open-loop gain is only {ad_plain:.0f} dB (<= {HIGH_GAIN_DB} dB): the servo moves the operating point and changes CMRR/PSRR, use servo=false")
        r = vals.get(test_id)
        lo, hi = PLAUSIBLE_DB[test_id]
        if r is None:
            bad.append(f"{test_id} not measured")
        elif not lo <= r <= hi and obs is not None:   # R4: a systematic CMRR/PSRR outside the plausible range is information, not a failure
            obs.setdefault("info", []).append(f"{test_id} {r:.4g} dB outside {lo}..{hi} dB (systematic value, informational)")
    elif test_id == "ac_loop":
        g, bw, ugf, pm = (vals.get(k) for k in ("gain", "bw", "ugf", "phase_margin"))
        if None in (g, bw, ugf, pm):
            return ["measurement missing: " + ", ".join(k for k, v in zip(("gain", "bw", "ugf", "phase_margin"), (g, bw, ugf, pm)) if v is None)
                    + " (gain below 0 dB, or no -3 dB / unity-gain crossing inside the AC sweep (1 mHz..10 GHz))"]
        if not 0 < g <= GAIN_MAX_DB:
            bad.append(f"gain {g:g} dB outside 0..{GAIN_MAX_DB:g} dB" + ("; try servo=true so that the open loop is not saturated" if not p.get("servo") else ""))
        if not bw < ugf:
            bad.append("the -3 dB bandwidth must be below the unity-gain frequency")
        if pm <= 0:
            bad.append(f"phase margin {pm:g} deg is not positive: the open loop is unstable in unity feedback by the Bode criterion" + (f" (the raw 180 + phase was {obs['phase_wrap']['raw_pm_deg']:g} deg: the phase had wrapped past -180 deg and was normalised)" if obs and obs.get("phase_wrap") else "") + f"; {PM_NOTE} [{PM_SRC}]")
        elif pm >= 180:
            bad.append(f"phase margin {pm:g} deg is not below 180 (wrong polarity or output node)")
        bad += servo_gain_problems(p, obs, card)
    elif test_id == "power_area":
        pw, vo = vals.get("power"), vals.get("vout_dc")
        if pw is None or vo is None:
            return ["measurement missing: power / vout_dc"]
        if not 1e-7 <= pw <= 1e-1:
            bad.append(f"power {pw:g} W outside 1e-7..1e-1")
        if not 0.1 <= rail_fraction(vo, card) <= 0.9:
            bad.append(f"the DC output sits at {vo:.3g} V at a supply rail: the operating point is not valid" + ("; use servo=true" if not p.get("servo") else ""))
        bad += servo_gain_problems(p, obs, card)   # same gain/servo verdict as ac_loop: power is measured at the DC output point the servo sets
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
        if not sr > 0:   # S3b: the absolute 1e5..1e10 V/s band is gone (LPCAS fall is 2.4e4 V/s); spikes and non-slewing are caught by the per-edge ratio to the current limit
            bad.append(f"slewrate {sr:g} V/s outside the plausible range (> 0 V/s)")
        if hi - lo < min_step(card) - 1e-9:
            bad.append(f"the output swing {lo:.3g}..{hi:.3g} V is below {min_step(card):g} V for a {p['vl']:.3g}..{p['vh']:.3g} V input step: "
                       f"use the whole input range so the output can slew")
        import topo as _T
        bad += slew_limit_problems(vals, p, _T.classify_for_limit(card), obs, at_max=step_at_bounds(p, card))
    return bad


def carry_limit(vals, inrange, t):
    """Numbers the rail-step fallback takes over from the in-range deck for its current limit: always the output carriers; for a two-stage amplifier also the
    two terms of its own limit (I_tail/Cc and the output source current), without which the check would fall back to the one-stage I_tail/C_out,tot (M-140).
    A current the rail deck measured itself wins (SR = I/C with the current flowing during that edge, A&H 2e Sec. 5.2 p.193 Eq. 5.2-36): the rail deck's sr_i is
    the output source current averaged in its RISING 20-80 % window, so when that source drives the rising edge neither the in-range sr_i nor the in-range DC
    carrier current replaces it. For a source driving the falling edge the rising-window value is not the current of that edge: the DC carrier is kept."""
    keys = ("car_i_rise", "car_i_fall")
    if (t or {}).get("type") == "tso":
        keys += ("sr_lim_tail", "sr_i")
        if t.get("out_src_edge") == "rise" and vals.get("sr_i") is not None:
            keys = ("sr_lim_tail",)
    for k in keys:
        if inrange.get(k) is not None:
            vals[k] = inrange[k]
    return vals


def step_at_bounds(p, card):
    """True when vl / vh already sit at the legal bounds (ranges(card)): no larger step exists."""
    if not card or p.get("vl") is None or p.get("vh") is None:
        return False
    rg = ranges(card)
    return float(p["vl"]) <= rg["vl"][0] + 1e-3 and float(p["vh"]) >= rg["vh"][1] - 1e-3


AT_MAX_TEXT = ("off-side current remains at the largest legal step (circuit property) "
               "[current limit: Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36]")


AT_MAX_RATIO_TEXT = ("already at the largest legal step (circuit property): check the current that charges the output node "
                     "(output carrier / fold-branch bias, a device in triode) [Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36]")


NO_LIMIT_NOTE = "no current-limit check for this load (resistor load, no current mirror: the output slope is not set by I_tail/C)"
PARASITIC_CRATIO = 1.2   # deneysel (no book source): C_out,tot/C_L from which a low 5T slew ratio is called parasitic limited (M-109 cases: w200 1.37, the others <= 1.14)


def slew_limit_problems(vals, p, t=None, obs=None, at_max=False):
    """Physical check of a slew value (no golden). S3b: each edge against ITS OWN limit (Allen & Holberg 2e Sec. 6.6 p.317: slew rate = slope of the output
    waveform during the rise or fall; Example 6.6-1 p.319-321: the negative slew is limited by the current left to discharge C_L), limits from topo.slew_edges
    (I/C_out,tot, Allen & Holberg 2e Sec. 5.2 p.193 Eq. 5.2-36; C_out,tot measured by the agent at mid swing, vals["cout_tot"], includes C_L). `slewrate` = min of
    the two edges is kept for backward compatibility. Also full switching of the input pair. Without vals["cout_tot"] (or without both edge values) the old single
    check against the deck's C_L-only limit is used and the messages say so ("C_L only (parasitics not measured)").
    t = topo.classify(card) (carriers). obs (optional dict) receives obs["slew_edges"]. at_max (step_at_bounds): no message asks for a larger step."""
    import topo as T
    if (t or {}).get("load") == "resistor":   # M-109: I/C does not apply to a load without a current mirror (the output slope is an RC response)
        if obs is not None:
            obs["slew_note"] = NO_LIMIT_NOTE
        return []
    bad, sr, it, steer = [], vals.get("slewrate"), T.tail_current(vals), vals.get("pair_steer")
    if T.no_limit(t):   # M-140: no current-limit verdict without a positively recognised type; the pair-switching check needs no type
        if obs is not None:
            obs["slew_note"] = "no slew current-limit verdict: %s" % t.get("why")
        if steer is not None and steer > STEER_MAX:
            se = edge_steer(vals) or {"": steer}
            bad += ["the input pair is not fully switched during the %s (off-side device keeps %.0f%% of I_tail): not slew-limited, %s" % (
                e + " edge" if e else "transition", 100 * v, AT_MAX_TEXT if at_max else "make the step larger") for e, v in se.items() if v > STEER_MAX]
        return bad
    five_t = ((t or {}).get("type") or "ota5t") == "ota5t" and vals.get("itail_max_r") is not None
    larger = AT_MAX_TEXT if at_max else "make the step larger"
    spike_tail = "; the step is already at the largest legal step" if at_max else ""
    low_tail = f"not current-limited, {AT_MAX_RATIO_TEXT}" if at_max else "the step is not current-limited (make the step larger)"
    cl = float(p.get("cl") or 0)
    cout = vals.get("cout_tot")
    if five_t:   # M-109: with the maximum window current a low ratio does not say that the step is too small
        if cout and cl and cout / cl >= PARASITIC_CRATIO:
            low_tail = f"parasitic limited (C_out,tot/C_L = {cout / cl:.3g}, threshold {PARASITIC_CRATIO:g} deneysel): part of the current does not reach the output"
        else:
            low_tail = "the edge is not fully current limited (the pair does not fully switch or part of the current does not reach the output)"
    edges = T.slew_edges(t, vals, cout) if (sr and cout) else None
    if edges:
        qs = []
        for e in ("rise", "fall"):
            d = edges[e]
            q = d["ratio"]
            qs.append(q)
            what = f"{d['binds']}" + (f" (carrier {d['carrier']})" if d.get("carrier") else "")
            if q > SR_BOUND[1]:
                bad.append(f"{e} slew rate {d['sr']:.3g} V/s is {q:.2f}x the tail-current limit {what} = {d['limit']:.3g} V/s: faster than physically possible (spike or wrong node){spike_tail}")
            elif q < SR_BOUND[0]:
                bad.append(f"{e} slew rate {d['sr']:.3g} V/s is only {q:.2f}x {what} = {d['limit']:.3g} V/s: {low_tail}")
        vals["sr_limit_rise"], vals["sr_limit_fall"] = edges["rise"]["limit"], edges["fall"]["limit"]
        vals["sr_ratio_rise"], vals["sr_ratio_fall"] = qs
        vals["sr_limit"] = sr / min(qs)   # limit of the binding edge expressed against slewrate = min(rise, fall) (old meaning)
        vals["sr_limit_cl"] = vals.get("sr_lim") or vals["sr_limit"]
        if obs is not None:
            obs["slew_edges"] = {e: {k: (float("%.6g" % v) if isinstance(v, float) else v) for k, v in edges[e].items()} for e in edges}
            obs["slewrate_label"] = "slewrate = min(sr_rise, sr_fall) (backward compatible); per-edge values in slew_edges"
    elif sr and (vals.get("sr_lim") or (it and cl)):
        lim_cl = vals.get("sr_lim") or it / cl   # topology-aware C_L-only limit from the deck (topo.py), else I_tail/C_L
        lim = T.slew_limit_ctot(vals, cout) if cout else None
        if lim:
            what = "I_tail/C_out,tot"
        else:
            lim, what = lim_cl, "I_tail/C_L (C_L only, parasitics not measured)"
        vals["sr_limit"] = lim
        vals["sr_limit_cl"] = lim_cl
        q = sr / lim
        if q > SR_BOUND[1]:
            bad.append(f"slew rate {sr:.3g} V/s is {q:.2f}x the tail-current limit {what} = {lim:.3g} V/s: faster than physically possible (spike or wrong node){spike_tail}")
        elif q < SR_BOUND[0]:
            bad.append(f"slew rate {sr:.3g} V/s is only {q:.2f}x {what} = {lim:.3g} V/s: {low_tail}")
    if steer is not None and steer > STEER_MAX:
        se = edge_steer(vals) if edges else None
        if se is None:   # no per-edge data: the old rule for the whole transition
            bad.append(f"the input pair is not fully switched during the transition (off-side device keeps {steer:.0%} of I_tail): not slew-limited, {larger}")
        else:
            lim_by = {e: carrier_limited(edges[e], vals.get("itail"), cout) for e in ("rise", "fall")}
            for e in ("rise", "fall"):
                if lim_by[e]:
                    continue   # judged by its own carrier ratio above; the pair need not switch fully for an edge a smaller fixed source limits
                if se[e] > STEER_MAX:
                    bad.append(f"the input pair is not fully switched during the {e} edge (off-side device keeps {se[e]:.0%} of I_tail): not slew-limited, {larger}")
            if obs is not None:
                obs["steer_edges"] = {e: {"steer": round(se[e], 4), "judged_by": ("own carrier ratio (bias-fixed source < I_tail)" if lim_by[e] else "pair steer check (I_tail-limited)")} for e in se}
    return bad


def edge_steer(vals):
    """S3d-b: off-side input-device current of each edge's own window over I_tail, from the deck's existing .meas values (ioff_r*/ioff_f*, itail). None if absent."""
    it = vals.get("itail")
    if not it:
        return None
    out = {}
    for e, k in (("rise", "r"), ("fall", "f")):
        a, b = vals.get(f"ioff_{k}a"), vals.get(f"ioff_{k}b")
        if a is None or b is None:
            return None
        out[e] = min(abs(a), abs(b)) / abs(it)
    return out


def carrier_limited(edge, itail, cout):
    """S3d-b: True when the edge's limiting carrier is a bias-fixed source smaller than I_tail (S3b fco extension, topo.slew_edges binds "bias-fixed series
    source DC current/C_out,tot" and limit * C_out,tot < I_tail). Such an edge is current-limited by that source whatever the pair does.
    Sources: Allen & Holberg 2e Sec. 6.6 p.316-317 (slew rate = output slope during the edge) and Example 6.6-1 p.319-321 (the edge is limited by the current left in a fixed
    source); Razavi 2e Sec. 10.6 p.434 and Example 10.8 (the edge is limited by the smaller of the currents). Applying it to a fixed sink smaller than the tail
    is tMAGE's extension (no textbook formula)."""
    if not itail or not cout or not str(edge.get("binds", "")).startswith("bias-fixed"):
        return False
    return edge["limit"] * cout < abs(itail)


# S3b (user decision item 7): the rail-step fallback is a safety net. It runs when the in-range step fails one of the checks below (follow: the output does
# not reach the 20/80 % levels or the swing is too small; steer: the pair is not fully switched; limit: slew rate against the per-edge current limit; a spike or a
# step outside the allowed window), not only when there is no slew rate at all.
RAIL_TRIGGERS = ("measurement missing", "failed .meas", "edge spike", "tail-current limit", "not current-limited", "not fully switched", "output swing",
                 "outside the plausible range", "the follower output only reached", "outside the allowed", "vh - vl must", "textbook check: slew")


def rail_trigger_problems(problems):
    """The problems of an in-range slew result that make the rail-step fallback run (empty list: no fallback)."""
    return [x for x in (problems or []) if any(k in x for k in RAIL_TRIGGERS)]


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
                             "params": {"flo": f"measurement frequency, {f('flo')} Hz (the script's low-frequency point, fixed); vcm is fixed at the card's balanced point", "servo": "true adds a huge DC feedback (L=C=1G) so a high-gain open loop is not saturated; false for low-gain circuits"}},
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
        if sb["mode"] == "window":
            out["methods"]["slew_follower"]["step_rule"] = (f"a follower's input equals its output: both levels must lie inside {sb['vl_min']:g}..{sb['vh_max']:g} V (input range ^ measured output range) "
                f"and differ by at least {min_step(card):g} V; suggested = the whole window; source: {sb['src']}; the numbers are computed by the script (script_numbers): do not recompute them")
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


def flo_slope(gain, gain_x10):
    """v5.6: +1 when the gain at f0 exceeds the gain at 10 f0 by more than FLAT_DB (still rolling off: dominant pole near or below f0, A&H 2e Sec. 6.1 p.247 Eq. 6.1-6),
    -1 when it is lower by more than FLAT_DB (the DC servo's high-pass zone: the servo of A&H 2e Sec. 6.6 Fig. 6.6-2 p.311 acts up to ~A0 x its own corner, so f0 = 1 mHz
    is below the plateau of a 100 dB amplifier; deneysel, seen in unseen2 dev Sau_CFCC / Yan_AZ), 0 when flat or when a value is missing."""
    if gain is None or gain_x10 is None or abs(gain - gain_x10) <= FLAT_DB:
        return 0
    return 1 if gain > gain_x10 else -1


def next_flo(flo, slope):
    """Next gain frequency (Hz): a decade lower for slope +1 (floor FLO_MIN), a decade higher for slope -1 (ceiling FLO_UP_MAX); None at the bound or for slope 0."""
    if slope > 0 and flo > FLO_MIN * (1 + 1e-9):
        return max(FLO_MIN, flo / FLO_STEP)
    if slope < 0 and flo < FLO_UP_MAX * (1 - 1e-9):
        return min(FLO_UP_MAX, flo * FLO_STEP)
    return None


def bw_warning(flo, bw):
    """v5.6: text when the measured -3 dB frequency is not above BW_RATIO_MIN x the read frequency (the gain may not be A_v(0)); None otherwise or without bw."""
    if bw is None or bw != bw or bw > BW_RATIO_MIN * flo:
        return None
    return "bandwidth %.3g Hz is not above %g x the gain frequency %.3g Hz: the gain may not be the low-frequency gain A_v(0)" % (bw, BW_RATIO_MIN, flo)
