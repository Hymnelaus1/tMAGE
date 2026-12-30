"""Diagnosis of failed / warned tests (A) and design observations (B). Standard library only (+ engine modules methods, guards, errcodes, llm).

House rule: every error is Problem / Cause / 2-4 options, the user picks. Principle (B): a correct measurement of a weak design is the designer's
problem, never a FAIL; tMAGE only lists what it can see.

(A) analyze(ctx) builds, per failed or warned test group, a MENU of 2-4 candidate causes. Every cause has an id, evidence the SCRIPT computed from the run,
    required-evidence predicates (all must be true for the cause to be eligible), remedy options and a source. The script always ranks the menu itself.
    An optional LLM (llm=(url, model)) may pick among the eligible causes; the script re-checks the reply (verify_reply) and falls back to its own ranking.
(B) observations(ctx) lists design problems from quantities the engine already computes (value, threshold, source each). The LLM may only order them and
    write one short English sentence each (verify_obs_reply); numbers in any text must equal an evidence value within its rounding. The LLM does no math.

ctx = {"tests": {tid: {measures, errors, warnings, textbook, obs}}, "card": card dict or {}, "run_errors": [str], "vdd": V, "vss": V}  (from_run builds it from a run folder)
Provenance per diagnosis: llm_choice | llm_rejected | script_ranking (+ attempts, reasons)."""
import json
import re
from pathlib import Path

import guards as G
import methods as M

MARGIN_MIN_MV = G.MARGIN_MIN * 1e3      # 50 mV. Method: Gray, Hurst, Lewis, Meyer 4e Ch.6 Problem 6.20 p.483 (Vds margin over overdrive); 50 mV appears in Razavi, Design of Analog CMOS ICs 2e Ch.3 Problem 3.23(a) p.96 ("Choose Vb such that M1 is 50 mV away from the triode region"); the value: deneysel. (guards.MARGIN_MIN)
MARGIN_GRAY_MV = G.MARGIN_GRAY * 1e3    # 100 mV, Gray, Hurst, Lewis, Meyer 4e p.483
SRC_GRAY483 = "Gray, Hurst, Lewis, Meyer 4e p.483"
SRC_SLEW = "Allen & Holberg 2e Sec. 6.6 p.317; Sec. 5.2 p.193 Eq. 5.2-36"
SRC_TELE = "Razavi 2e Sec. 9.2 p.351"
SRC_PM = "Allen & Holberg 2e Sec. 6.2 p.255 (at least 45 deg, 60 deg preferable); Gray, Hurst, Lewis, Meyer 4e Ch.9 p.630 (45 deg lower limit, 60 deg more common; single-pole PM = 90 deg)"
SRC_ICMR = "Allen & Holberg 2e Sec. 6.6 p.314-315 (unity-gain linearity limited by the ICMR; sayfa kontrol edilecek)"
SRC_EMP = "deneysel (no book source)"
SRC_ICMR_DEF = "Allen & Holberg 2e Sec. 5.2 p.186 (ICMR definition, Eq. 5.2-14..17); VCM_MARGIN 10 % per side (deneysel)"   # M-20
RAIL_LO, RAIL_HI = M.RAIL_LO, M.RAIL_HI   # methods.validate: DC output inside 10..90 % of the supply is not "at a rail"
PM_LOW, PM_PREF, PM_HIGH = 45.0, 60.0, 90.0   # deg, SRC_PM
TB_OUT = "textbook"                     # the engine's own first-order check (pipeline textbook rows with ok == False)


# ================================================================== helpers
def _r(x, d=4):
    return None if x is None else float(f"{x:.{d}g}") if abs(x) < 1e6 else float(f"{x:.4g}")


def _msgs(t):
    um = t.get("unmeasurable")   # M-23: a test that could not be measured (status N) carries its reason instead of an error
    return ([str(um["reason"])] if isinstance(um, dict) and um.get("reason") else []) + [str(m) for m in (t.get("errors") or [])] + [str(m) for m in (t.get("warnings") or [])]


def _margins_mv(t, card):
    """{device: margin mV}: persisted .op margins of the test, else the card's table, else the numbers in the messages."""
    o = (t.get("obs") or {})
    if isinstance(o.get("margin_all"), dict) and o["margin_all"]:
        return {k: float(v) for k, v in o["margin_all"].items()}
    out = {}
    for m in _msgs(t):
        for dev, v in re.findall(r"(?:device|signal device) (\S+) margin (-?\d+(?:\.\d+)?) mV", m):
            out[dev] = float(v)
    return out


def _card_dev(card):
    return (((card or {}).get("auto") or {}).get("bias_saturation") or {}).get("devices") or {}


def _vss_vdd(ctx):
    b = (ctx.get("card") or {}).get("bias") or {}
    vdd = b.get("vdd", ctx.get("vdd"))
    if vdd is None:
        raise ValueError("Problem: no supply voltage in the card or the context. | Cause: VDD neither given by the user nor taken from the technology record. | What to do: give VDD or set vdd in config/tech/<id>.json.")
    return float(b.get("vss", ctx.get("vss", 0.0)) or 0.0), float(vdd)


def _rail_frac(v, ctx):
    return M.rail_fraction(v, {"bias": {"vss": _vss_vdd(ctx)[0], "vdd": _vss_vdd(ctx)[1]}})


def _chk(name, ok, note):
    return {"name": name, "ok": bool(ok), "note": note}


def _cause(cid, title, checks, required, evidence, remedies, source, text):
    """checks: list of _chk; required: names that must be true (the predicate); text: English template (str.format(**evidence))."""
    ok = {c["name"]: c["ok"] for c in checks}
    elig = all(ok.get(n, False) for n in required)
    ev = {k: v for k, v in evidence.items() if v is not None}
    try:
        txt = text.format(**ev)
    except (KeyError, IndexError):
        txt = title
    return {"id": cid, "title_tr": title, "checks": checks, "required": list(required), "eligible": elig,
            "score": round(sum(c["ok"] for c in checks) / max(1, len(checks)), 3), "evidence": ev, "remedies": remedies[:4], "source": source, "text_tr": txt}


def _other(why):
    return {"id": "other", "title_tr": "Unclassified cause", "checks": [], "required": [], "eligible": True, "score": 0.0, "evidence": {},
            "remedies": ["Read the raw HSPICE/rule message and fix the line by hand.", "Run the same test alone and read the .lis file."],
            "source": SRC_EMP, "text_tr": "The script could not link this error to a cause in the catalogue; raw message: " + why[:160]}


def _trim(C, n=4):
    """At most n candidate causes (eligible ones first, then by score; catalogue order kept for ties) + the always-present 'other' last. Menu order = catalogue order."""
    real = [c for c in C if c["id"] != "other"]
    keep = sorted(real, key=lambda c: (not c["eligible"], -c["score"], real.index(c)))[:n]
    return [c for c in real if c in keep] + [c for c in C if c["id"] == "other"]


def _rank(menu):
    """Script ranking: eligible causes first (score desc, catalogue order), then 'other' (the honest answer when nothing is eligible), then the causes whose
    required evidence is false."""
    idx = {c["id"]: i for i, c in enumerate(menu)}
    grp = lambda c: 0 if c["eligible"] and c["id"] != "other" else 1 if c["id"] == "other" else 2
    first = lambda c: 0 if c["id"] == "vcm_outside_safe_range" and c["eligible"] else 1 if c["id"] == "systematic_offset_sizing" and c["eligible"] else 2   # M-20: an out-of-range user VCM explains the failures best; M-26: then a large systematic offset
    return [c["id"] for c in sorted(menu, key=lambda c: (first(c), grp(c), -c["score"], idx[c["id"]]))]


# ================================================================== (A) catalogue
def _menu_sat(ctx, tid, t):
    card, auto = ctx.get("card") or {}, (ctx.get("card") or {}).get("auto") or {}
    marg = _margins_mv(t, card)
    dev, worst = (min(marg.items(), key=lambda kv: kv[1]) if marg else (None, None))
    mv = auto.get("margin_vcm") or {}
    vcm = (card.get("bias") or {}).get("vcm")
    best_v, best_m, how = mv.get("best_vcm"), mv.get("best_worst_margin_mV"), mv.get("how")
    probe = (t.get("obs") or {}).get("vcm_probe") or []
    probe_ok = [p["vcm"] for p in probe if p.get("saturated") and not p.get("planned")]
    bias_given = (card.get("bias") or {}).get("ibias") is not None or (card.get("bias") or {}).get("vbias") is not None
    bs = card.get("bias_source") or {}
    devinfo = _card_dev(card).get(dev or "", {})
    ev = {"device": dev, "margin_mV": _r(worst), "limit_mV": MARGIN_MIN_MV, "warn_mV": MARGIN_GRAY_MV, "vcm_V": _r(vcm), "best_vcm_V": _r(best_v),
          "best_worst_margin_mV": _r(best_m), "vcm_search": how, "device_class": devinfo.get("cls"), "bias_source": ",".join(sorted(set(bs.values()))) or None}
    fails = sorted(v for v in marg.values() if v < MARGIN_MIN_MV)
    rest = sorted(v for v in marg.values() if v >= MARGIN_MIN_MV)
    ev["devices_below_limit"] = len(fails)
    ev["next_margin_mV"] = _r(rest[0]) if rest else None
    probe_r = max(abs(x) for x in G.PROBE_OFFSETS)   # the tests already probe VCM +-probe_r (guards.PROBE_OFFSETS): a smaller shift cannot explain a failure
    vcm_off = best_v is not None and vcm is not None and abs(best_v - vcm) > probe_r + 1e-6
    C = []
    C.append(_cause("sat_wrong_vcm", "VCM chosen wrongly",
                    [_chk("vcm_exists", best_m is not None and best_m >= MARGIN_MIN_MV or bool(probe_ok), "some VCM keeps every device >= 50 mV"),
                     _chk("vcm_differs", vcm_off or bool(probe_ok), "the used VCM is not that point")],
                    ["vcm_exists", "vcm_differs"], dict(ev, probe_ok_vcm=probe_ok[:3] or None),
                    ["Move the VCM to the point the card search found.", "Run the test again with the same VCM and keep the edge points (vl/vh) inside the input range.",
                     "Give the VCM by hand as a user value."], SRC_GRAY483 + "; " + SRC_EMP,
                    "Device {device} has a margin of {margin_mV} mV (limit {limit_mV} mV); a VCM exists where every device stays >= {limit_mV} mV ({best_vcm_V} V), the VCM used is {vcm_V} V."))
    C.append(_cause("sat_headroom_limit", "Real headroom limit",
                    [_chk("no_vcm", how == "none", "no VCM gives every signal device >= 50 mV (card search)"),
                     _chk("still_saturated", best_m is not None and best_m >= 0, "at the best VCM every device is still saturated")],
                    ["no_vcm"], ev,
                    ["Accept it: at this supply the circuit gives only this much margin (the measurement is right, the design is thin).", "Reduce VDSAT per stack by lowering sizes/overdrive.",
                     "Use a simple current-mirror load / a stack with fewer levels.", "Choose a technology/variant with a higher supply."],
                    SRC_TELE + "; " + SRC_GRAY483,
                    "No VCM gives every device {limit_mV} mV; at the best VCM ({best_vcm_V} V) the worst margin is {best_worst_margin_mV} mV, device {device} has {margin_mV} mV."))
    C.append(_cause("sat_wrong_bias", "Bias current/voltage is wrong",
                    [_chk("bias_given", bias_given, "the card has a bias value (user or search)"),
                     _chk("several_devices", len(fails) >= 2, "two or more devices are below the limit"),
                     _chk("triode_everywhere", worst is not None and worst < 0 and ((best_m is not None and best_m < 0) or (bool(probe) and not probe_ok)), "negative margin at the best VCM too")],
                    ["bias_given", "several_devices", "triode_everywhere"], ev,
                    ["Choose the bias value again (use the value the card search found).", "Check the pin the bias source is connected to, and its direction.",
                     "Review the current-mirror ratio and the sizes."], SRC_GRAY483 + "; " + SRC_EMP,
                    "Device {device} is not in saturation ({margin_mV} mV) and no VCM fixes it (best margin {best_worst_margin_mV} mV); bias source: {bias_source}."))
    pts = (t.get("obs") or {}).get("margin_points") or {}
    lv = sorted(pts.items())
    sev = dict(ev)
    for k, (tag, v) in enumerate(lv[:2]):
        sev[f"level{k + 1}"] = tag
        sev[f"level{k + 1}_input_V"] = _r(v.get("input_V"))
        sev[f"level{k + 1}_worst_mV"] = _r(v.get("worst_mV"))
        sev[f"level{k + 1}_device"] = v.get("worst_device")
    wm = [v["worst_mV"] for _, v in lv if v.get("worst_mV") is not None]
    C.append(_cause("sat_step_level", "One of the step/measurement levels is outside the saturation range (not the VCM)",
                    [_chk("two_levels", len(wm) >= 2, "the follower test measured the margin at two input levels"),
                     _chk("level_fails", len(wm) >= 2 and min(wm) < MARGIN_MIN_MV, "at least one measured input level has a device under 50 mV"),
                     _chk("vcm_fine", how in ("kept", "moved") and (best_m or 0) >= MARGIN_MIN_MV, "the card VCM itself keeps every device >= 50 mV")],
                    ["two_levels", "level_fails", "vcm_fine"], sev,
                    ["Choose the step ends (vl/vh) inside the circuit's saturation range (a smaller step).", "If the follower output range is narrow, accept it as a design observation.",
                     "Have the step levels recomputed around the card VCM."], SRC_GRAY483 + "; " + SRC_EMP,
                    "At level {level1} ({level1_input_V} V) the worst margin is {level1_worst_mV} mV, at level {level2} ({level2_input_V} V) it is {level2_worst_mV} mV; the card VCM itself is fine."))
    C.append(_cause("sat_device_sizing", "One device's size/mirror ratio is wrong (only this device is out of saturation)",
                    [_chk("one_device", len(fails) == 1, "exactly one device is below the limit"),
                     _chk("negative", worst is not None and worst < 0, "the device is out of saturation (negative margin)"),
                     _chk("rest_fine", bool(rest) and rest[0] >= MARGIN_GRAY_MV, "every other device keeps >= 100 mV"),
                     _chk("vcm_cannot_fix", not probe_ok and not vcm_off, "no other VCM helps")],
                    ["one_device", "negative", "rest_fine", "vcm_cannot_fix"], ev,
                    ["Check the device's W/L and mirror ratio (compare with the sibling device).", "Check whether the series device can supply that current (triode if VDS ~ 0).",
                     "Fix the device sizing and run again."], SRC_GRAY483 + "; " + SRC_EMP,
                    "Device {device} is not in saturation ({margin_mV} mV); every other device has at least {next_margin_mV} mV: the problem is the size/mirror ratio of that single device."))
    C.append(_cause("sat_thin_margin", "Device is saturated but the margin is thin (the measurement is right, the design is at the limit)",
                    [_chk("saturated", worst is not None and worst >= 0, "every device has a non-negative margin"),
                     _chk("below_warn", worst is not None and worst < MARGIN_GRAY_MV, "the smallest margin is under 100 mV")],
                    ["saturated", "below_warn"], ev,
                    ["Accept it: the value was measured and is right; this is a design observation (listed below).", "Reduce VDSAT by changing the device W/L or current.",
                     "Shift the input VCM to a point where the margin is large."], SRC_GRAY483,
                    "Device {device} is saturated, margin {margin_mV} mV (below the {warn_mV} mV warning level); the measurement is valid."))
    C.append(_other("; ".join(_msgs(t))))
    return C


def _menu_slew(ctx, tid, t):
    m = t.get("measures") or {}
    msgs = " | ".join(_msgs(t))
    qs = [m.get("sr_ratio_rise"), m.get("sr_ratio_fall")]
    qs = [q for q in qs if q is not None]
    if not qs:   # per-edge ratios not stored (single-limit path): the guard's own message carries the ratio ("is only 0.57x ...", "is 3.28x ...")
        qs = [float(x) for x in re.findall(r"(?:is only|is) (\d+(?:\.\d+)?)x", msgs)]
    qmin, qmax = (min(qs), max(qs)) if qs else (None, None)
    swing = (m["vout_hi"] - m["vout_lo"]) if m.get("vout_hi") is not None and m.get("vout_lo") is not None else None
    icmr = (ctx.get("card") or {}).get("icmr") or [None, None]
    span = (icmr[1] - icmr[0]) if icmr[0] is not None else None
    steer = m.get("pair_steer")
    ev = {"sr_ratio_min": _r(qmin), "sr_ratio_max": _r(qmax), "ratio_low_bound": M.SR_BOUND[0], "ratio_high_bound": M.SR_BOUND[1], "pair_steer": _r(steer),
          "steer_max": M.STEER_MAX, "out_swing_V": _r(swing), "icmr_span_V": _r(span), "slewrate_Vus": _r(m["slewrate"] / 1e6) if m.get("slewrate") else None}
    low = (qmin is not None and qmin < M.SR_BOUND[0]) or "not current-limited" in msgs or "not fully switched" in msgs
    hi = (qmax is not None and qmax > M.SR_BOUND[1]) or "faster than physically possible" in msgs
    small = "output swing" in msgs and "below" in msgs
    at_max = "largest legal step" in msgs   # methods.slew_limit_problems: no larger step exists
    ev["at_max"] = 1 if at_max else None
    ev["part"] = 1 if "not fully current limited" in msgs or "parasitic limited" in msgs else None
    um = t.get("unmeasurable") if isinstance(t.get("unmeasurable"), dict) else {}
    ev.update(window_V=_r(um.get("window_V")), offside_pct=_r(um.get("offside_pct")), unmeasurable_why=um.get("why"))
    part = "not fully current limited" in msgs or "parasitic limited" in msgs   # M-109: 5T against the window-maximum tail current
    title = "Parasitic limited: part of the current does not reach the output" if "parasitic limited" in msgs else "The edge is not fully current limited"
    fixes = ["Check the output-node capacitance against C_L (device size).", "Check whether the input pair fully switches and which current reaches the output node."]
    C = [_cause("slew_not_current_limited", title if part else "The slew current limit is not reached at the largest legal step" if at_max else "The step is not current-limited (the step is too small)",
                [_chk("ratio_low", low, "measured SR below 0.90 x the current limit or pair not fully switched"),
                 _chk("steer", steer is not None and steer > M.STEER_MAX, "off-side pair device keeps > 20 % of I_tail")],
                ["ratio_low"], ev, fixes if part else ["The step is already the largest legal one: check the current that charges the output node (carrier / fold-branch bias, a device in triode)." if at_max else "Make the step larger (increase vl-vh inside the input range).", "Derive the pulse width/time scale again.", "Use the rail-step fallback (0 -> VDD)."],
                SRC_SLEW, "SR ratio {sr_ratio_min} (lower bound {ratio_low_bound}); " + ("the edge is not fully current limited" if part else "the step is not current-limited") + ", SR {slewrate_Vus} V/us."),
         _cause("slew_window_small", "Output window/step window is too small",
                [_chk("swing_msg", small, "the guard says the output swing is below its minimum"),
                 _chk("span_small", span is not None and swing is not None and swing < 0.5 * span, "output swing under half the ICMR span")],
                ["swing_msg"], ev, ["Spread the step over the whole input range.", "Choose a VCM/step pair with a wider follower output range.", "If the range really is narrow, accept it as a design observation."],
                SRC_SLEW + "; " + SRC_EMP, "Output swing {out_swing_V} V, ICMR span {icmr_span_V} V: the window is too narrow to measure SR."),
         _cause("slew_feedthrough", "Capacitive feedthrough/spike, SR faster than is physically possible",
                [_chk("ratio_high", hi, "measured SR above 1.2 x the current limit"),
                 _chk("big_ratio", qmax is not None and qmax > 3, "more than 3x: a spike, not a slope")],
                ["ratio_high"], ev, ["Keep the 20-80 % window clear of the spike (the step is already the largest legal one)." if at_max else "Keep the 20-80 % window clear of the spike / make the step larger.", "Check the measurement node (output) and C_out,tot.", "Lengthen the step edge time."],
                SRC_SLEW, "SR ratio {sr_ratio_max} (upper bound {ratio_high_bound}); the measured slope is above the current limit: a spike."),
         _other(msgs)]
    c_narrow = (_cause("slew_window_too_narrow", "The step window does not switch the pair fully (slew cannot be measured, not a FAIL)",
                [_chk("unmeasurable", bool(um), "the script tried every legal step up to the largest one and the pair is still not fully switched"),
                 _chk("steer", um.get("offside_pct") is not None and um["offside_pct"] > 100 * M.STEER_MAX, "off-side pair device keeps > 20 % of I_tail at the largest legal step")],
                ["unmeasurable", "steer"], ev,
                ["Accept this as a circuit property: in the follower setup the single-ended output range is narrow, so slew cannot be measured with the follower on this circuit.",
                 "Measure slew with an open-loop large-signal step, not with the follower (a separate test setup is needed).",
                 "Widen the output range of the circuit (review cascode currents/device sizes) and run again."],
                SRC_TELE.replace("Sec. 9.2 p.351", "Sec. 9.2 p.350-351 Fig. 9.9 (unity-feedback output range is narrow)"),
                "Step window {window_V} V, the off-side input device keeps {offside_pct} % of I_tail: the pair is not fully switched, slew cannot be measured."))
    if um.get("kind") == "unstable":   # M-109
        return [_cause("slew_unstable", "The follower is unstable: slew cannot be measured", [_chk("unstable", True, "the output keeps oscillating with a constant input")],
                       ["unstable"], ev, ["Compensate the amplifier (Miller capacitor / nulling resistor) until the step response stops oscillating, then run again."],
                       "Razavi 2e Sec. 10.1; thresholds deneysel", "Slew not measurable: unstable ({unmeasurable_why}).")] + [_other(msgs)]
    if um:   # M-23: the cause is only in the menu of a test that was marked unmeasurable (menus of failed slew tests stay as before)
        C.insert(0, c_narrow)
    return C


def _menu_rail(ctx, tid, t):
    m, o = t.get("measures") or {}, t.get("obs") or {}
    card = ctx.get("card") or {}
    vout = m.get("vout_dc", m.get("vout_hi"))
    rf = _rail_frac(vout, ctx) if vout is not None else None
    ad, plain = o.get("ad_plain"), o.get("dc_out_plain")
    for t2 in (ctx.get("tests") or {}).values():      # same DUT: the plain open-loop gain / DC output measured by the ac_loop or power_area test explain this test too
        o2 = t2.get("obs") or {}
        ad = o2["ad_plain"] if ad is None and o2.get("ad_plain") is not None else ad
        plain = o2["dc_out_plain"] if plain is None and o2.get("dc_out_plain") is not None else plain
    if plain is None:
        mm = re.search(r"DC output sits at (-?\d+(?:\.\d+)?) V", " ".join(_msgs(t)))
        plain = float(mm.group(1)) if mm else None
    prf = _rail_frac(plain, ctx) if plain is not None else None
    sv = ((card.get("auto") or {}).get("ac_sign_check") or {}).get("verdict") or (card.get("ac_sign_check") or {}).get("verdict")
    ev = {"vout_dc_V": _r(vout), "rail_fraction": _r(rf), "rail_lo": RAIL_LO, "rail_hi": RAIL_HI, "ad_plain_dB": _r(ad), "high_gain_dB": M.HIGH_GAIN_DB,
          "plain_rail_fraction": _r(prf), "ac_sign_verdict": sv}
    msgs = " | ".join(_msgs(t))
    at_rail = (rf is not None and not RAIL_LO <= rf <= RAIL_HI) or (prf is not None and not RAIL_LO <= prf <= RAIL_HI)
    rfx = rf if rf is not None and not RAIL_LO <= rf <= RAIL_HI else prf
    ev["rail_fraction"] = _r(rfx)
    C = [_cause("servo_missing", "No DC servo / open loop is saturated",
                [_chk("gain_high", ad is not None and ad > M.HIGH_GAIN_DB, "plain open-loop gain above 60 dB"),
                 _chk("plain_rail", (prf is not None and not RAIL_LO <= prf <= RAIL_HI) or "use servo=true" in msgs or "open loop is saturated" in msgs, "without servo the DC output sits at a rail")],
                ["gain_high", "plain_rail"], ev, ["Add a servo (DC feedback + AC break).", "Run the test in the follower (unity-gain) setup.", "Set the input VCM to the open-loop balance point."],
                SRC_EMP + " (methods.HIGH_GAIN_DB)", "Plain open-loop gain {ad_plain_dB} dB (above {high_gain_dB} dB) and the DC output is at a rail: a servo is needed."),
         _cause("ac_polarity_swapped", "Input polarity is swapped (inp/inn exchanged)",
                [_chk("sign_flip", sv == "flip", "the card's AC sign check says the pin roles are flipped"),
                 _chk("not_confirmed", sv not in (None, "confirmed"), "the card could not confirm the polarity"),
                 _chk("rail", at_rail, "the follower output latched at a rail")],
                ["rail", "not_confirmed"], ev, ["Swap the inp/inn pin mapping.", "Check the input connections inside the subcircuit (the feedback becomes positive).", "Confirm the card's polarity check by hand."],
                SRC_EMP + " (cardgen.ac_sign_check)", "The follower output is at a rail (fraction {rail_fraction}) and the card polarity check says '{ac_sign_verdict}': the feedback is positive."),
         _cause("no_valid_op", "No valid DC operating point",
                [_chk("rail", at_rail, "DC output outside 10..90 % of the supply"),
                 _chk("servoed", ad is None or ad <= M.HIGH_GAIN_DB, "no servo explanation (gain not high)")],
                ["rail"], ev, ["Check the bias and the VCM (the card-search point).", "Check that the bias source/supply is connected in the circuit.", "Add an initial condition (.nodeset) to verify the solution."],
                SRC_EMP, "DC output supply fraction {rail_fraction} (valid range {rail_lo}..{rail_hi}): the operating point is invalid."),
         _other(msgs)]
    return C


def _menu_ac(ctx, tid, t):
    m = t.get("measures") or {}
    card = ctx.get("card") or {}
    sv = ((card.get("auto") or {}).get("ac_sign_check") or {}).get("verdict")
    gain, pm, ph = m.get("gain"), m.get("phase_margin"), m.get("ph")
    ev = {"gain_dB": _r(gain), "phase_margin_deg": _r(pm), "phase_at_ugf_deg": _r(ph), "ac_sign_verdict": sv}
    msgs = " | ".join(_msgs(t))
    C = [_cause("ac_polarity_swapped", "Input polarity is swapped (inp/inn)",
                [_chk("sign_flip", sv == "flip", "AC sign check: flipped"), _chk("not_confirmed", sv not in (None, "confirmed"), "polarity not confirmed"),
                 _chk("neg_gain", gain is not None and gain < 0, "DC gain negative / phase inverted")],
                ["not_confirmed"], ev, ["Swap the inp/inn mapping.", "Inspect the input connections in the subcircuit.", "Confirm the polarity check by hand."],
                SRC_EMP + " (cardgen.ac_sign_check)", "The card polarity check says '{ac_sign_verdict}', gain {gain_dB} dB."),
         _cause("ac_phase_wrap", "Phase wrap / phase measurement definition",
                [_chk("pm_range", pm is not None and (pm > 180 or pm < 0), "phase margin outside 0..180"), _chk("ph_pos", ph is not None and ph > 0, "phase at UGF positive")],
                ["pm_range"], ev, ["Measure the phase again using the unwrapped phase.", "Check the UGF point and the output node.", "Verify the polarity/servo choice."],
                SRC_PM, "Phase margin {phase_margin_deg} degrees, phase at UGF {phase_at_ugf_deg} degrees: out of range."),
         _cause("servo_missing", "No servo / output saturated: the AC signal does not reach the output",
                [_chk("no_ac", "no AC reaches the output" in msgs or "gain below -200" in msgs or (gain is not None and gain < -100), "no AC at the output")],
                ["no_ac"], ev, ["Turn the servo on.", "Check the bias."], SRC_EMP, "Gain {gain_dB} dB: AC does not reach the output."),
         _other(msgs)]
    return C


_ERR_CLASS = [
    ("model_out_of_range", r"does not fit into the wmax|wmax/wmin|lmax/lmin|model not found, or instance", "size outside the model range (wmax/wmin/lmax/lmin)"),
    ("missing_include", r"\.include|include file|can'?t open|cannot open|unable to open file|no such file|could not be opened|\.lis\) was not created", "include / file not found"),
    ("missing_bias_source", r"no bias (?:voltage|current) value|bias (?:pin|source|input)\b.*(?:missing|not supplied|floating|no dc path)", "no bias source"),
    ("unsupported_topology", r"not a single-ended differential amplifier|topology '[^']*' is not|could not be understood reliably.*topology", "topology not supported by the card"),
    ("floating_node", r"no dc path|floating|singular|voltage[- ]source loop|E_HSPICE_TOPOLOGY|matrix", "floating node / no DC path"),
    ("syntax_error", r"syntax|unrecognized|unknown (?:keyword|parameter)|E_HSPICE_SYNTAX|parse error", "syntax error"),
    ("nonconvergence", r"converge|timestep too small|E_HSPICE_CONV", "no convergence"),
]


def _menu_hspice(ctx, tid, t):
    import errcodes
    msgs = [x for x in errcodes.split_errors(_msgs(t))] if t else []
    msgs += [str(x) for x in ctx.get("run_errors") or []] if tid == "run" else []
    msgs += [str(x) for x in ctx.get("hspice_errors") or []]
    text = " | ".join(msgs)
    cls = [errcodes.classify(x).get("code") for x in msgs]
    miss = list(ctx.get("missing_includes") or [])
    ev0 = {"hspice_error_class": ",".join(sorted(set(c for c in cls if c))) or None, "first_error": (msgs[-1][:140] if ctx.get("hspice_errors") and msgs else (msgs[0][:140] if msgs else None))}
    inc = miss or re.findall(r"(?:inc(?:lude)?|file)\W+(?:file\W+)?['\"]?([\w./\-]+\.\w+)", text)
    card_bias = [p for p, r in ((ctx.get("card") or {}).get("roles") or {}).items() if r in ("bias_current", "bias_voltage")]
    C = []
    for cid, rx, label in _ERR_CLASS:
        hit = bool(re.search(rx, text, re.I)) or (cid == "missing_include" and bool(miss)) or (cid == "syntax_error" and "E_HSPICE_SYNTAX" in cls) or (cid == "floating_node" and "E_HSPICE_TOPOLOGY" in cls) \
            or (cid == "nonconvergence" and "E_HSPICE_CONV" in cls)
        ev = dict(ev0, missing_file=(inc[0] if inc and cid == "missing_include" else None), script_check=("circuit.sp .include of a file that does not exist" if miss and cid == "missing_include" else None), bias_pins=",".join(card_bias) if cid == "missing_bias_source" else None)
        rem = {"missing_include": ["Fix the path/name of the missing file (the .include line).", "Copy the file into the circuit folder.", "Take the model file from the technology selection."],
               "missing_bias_source": ["Give the bias pin a source (enter a current/voltage value).", "Use the bias value the card search proposed.", "Mark the bias pin in the pin mapping."],
               "floating_node": ["Give every node a DC path (source/resistor).", "Check unconnected pins (including the bias pin).", "Remove a voltage-source loop if there is one."],
               "syntax_error": ["Fix the faulty line (HSPICE syntax).", "Convert the netlist to HSPICE format.", "Use plain SPICE lines only."],
               "nonconvergence": ["Give an initial point with .nodeset.", "Reduce the step/sweep range.", "Check the bias and the VCM."],
               "unsupported_topology": ["Try a supported topology (single stage, two stage, folded cascode).", "Wrap the circuit in a subcircuit that reduces it to a single-ended differential amplifier.", "Give the card by hand (golden) and verify the pin mapping yourself."],
               "model_out_of_range": ["Bring W/L inside the wmin/wmax/lmin/lmax range of the model card.", "Split a large width with the m multiplier or with fingers (nf).", "Verify that you chose the right model card/PDK."]}[cid]
        prim = bool(re.search(rx, " | ".join(str(x) for x in (ctx.get("run_errors") or [])) + " " + " | ".join(_msgs(t)), re.I)) or (cid == "missing_include" and bool(miss))
        C.append(_cause(cid, label[0].upper() + label[1:], [_chk("pattern", hit, "error text matches the class"), _chk("verified", prim, "named in the run's own error (or script-verified file check)")], ["pattern"], ev, rem,
                        "knowledge/error_cards.json (" + (",".join(sorted(set(c for c in cls if c))) or "E_OTHER") + ")",
                        "The HSPICE/engine message '{first_error}' matches this class (class {hspice_error_class})."))
    if tid == "run":   # card-build errors (no measurement happened): polarity conflict and "no saturated VCM" come from the card's own HSPICE checks
        nogain = bool(re.search(r"AC sign check inconclusive", text))   # v5.8 WP3: no usable gain in either assignment says nothing about a swap
        pol = not nogain and bool(re.search(r"AC sign check contradicts|behaves as inverting|polarity", text, re.I))
        gains = re.findall(r"([AB]): (-?\d+(?:\.\d+)?) dB/(-?\d+(?:\.\d+)?) deg", text)
        gd = {k: (float(g), float(p)) for k, g, p in gains}
        nsat = re.search(r"no VCM saturates all signal-path MOSFETs.*?\((\d+): ([^)]*)\)", text)
        evp = dict(ev0, gain_A_dB=gd.get("A", (None,))[0], gain_B_dB=gd.get("B", (None,))[0], phase_A_deg=gd.get("A", (None, None))[1], phase_B_deg=gd.get("B", (None, None))[1])
        C.append(_cause("ac_polarity_swapped", "Input polarity is swapped (inp/inn)", [_chk("sign_conflict", pol, "the card's AC sign check contradicts the pin mapping"),
                                                                          _chk("gains", bool(gd), "both servo gains were measured")], ["sign_conflict"], evp,
                        ["Swap the inp/inn pin mapping.", "Check the input connections inside the subcircuit (the feedback becomes positive).", "Confirm the pin mapping by hand and run again."],
                        SRC_EMP + " (cardgen.ac_sign_check)", "The card's AC polarity check contradicts the mapping: {gain_A_dB} dB in arm A, {gain_B_dB} dB in arm B."))
        if nogain:
            C.append(_cause("ac_sign_no_gain", "No usable gain in the polarity check (DC operating point)", [_chk("inconclusive", nogain, "both servo assignments give no gain above 0 dB with a valid phase"),
                                                                              _chk("gains", bool(gd), "both servo gains were measured")], ["inconclusive"], evp,
                            ["Check the bias sources and the input common mode.", "Check the output range: the DC output must be able to reach the point the servo holds.", "Confirm the pin mapping by hand."],
                            SRC_EMP + " (cardgen.ac_sign_check)", "The polarity check found no usable gain ({gain_A_dB} dB in arm A, {gain_B_dB} dB in arm B); this does not show that the inputs are swapped."))
        evn = dict(ev0, nonsat_devices=(nsat.group(2) if nsat else None), nonsat_count=(int(nsat.group(1)) if nsat else None))
        few = bool(nsat) and int(nsat.group(1)) <= 2
        C.append(_cause("sat_device_sizing", "One device's size/mirror ratio is wrong", [_chk("no_vcm", bool(nsat), "the card found no VCM that saturates every signal device"),
                                                                              _chk("few", few, "only one or two devices stay out of saturation at the best VCM"),
                                                                              _chk("no_polarity_conflict", not pol, "no polarity conflict")], ["no_vcm", "few", "no_polarity_conflict"], evn,
                        ["Check the W/L and the mirror ratio of the device that is not saturated.", "Compare the device with its series device and its siblings (triode if VDS ~ 0).", "Fix the size and run again."],
                        SRC_GRAY483 + "; " + SRC_EMP, "In the card search only {nonsat_count} device(s) are not saturated at the best VCM: {nonsat_devices}; the problem is the size/mirror ratio of that device."))
        C.append(_cause("no_valid_op", "No valid operating point at any VCM", [_chk("no_vcm", bool(nsat) or "no usable input common-mode range" in text, "the card found no saturated VCM"),
                                                                              _chk("no_polarity_conflict", not pol, "a polarity conflict would explain it"),
                                                                              _chk("not_few", not few, "more than two devices (or no count)")], ["no_vcm", "no_polarity_conflict", "not_few"], evn,
                        ["Check the bias value and the supply/pin mapping.", "Verify the pin the bias source is connected to.", "Review the sizes (headroom)."],
                        SRC_GRAY483 + "; " + SRC_EMP, "In the card search no VCM kept every signal device in saturation; devices not saturated: {nonsat_devices}."))
    C.append(_other(text))
    # keep 2-4 most relevant: eligible ones first, then fill with the best of the rest, 'other' always last
    return _trim(C, 4 if tid == "run" else 3)


TRIGGER_RX = {"sat": r"margin", "slew": r"slew rate|output swing|fully switched|slew cannot be measured", "rail": r"rail|servo|saturated", "ac": r"gain|phase|AC", "hspice": r"HSPICE|error|include|bias"}
GROUPS = {"sat": _menu_sat, "slew": _menu_slew, "rail": _menu_rail, "ac": _menu_ac, "hspice": _menu_hspice}
PROBLEM_TR = {"sat": "Saturation margin too small (VDS-VDSAT)", "slew": "Slew measurement is invalid", "rail": "DC output is at the supply rail",
              "ac": "AC check (polarity/phase) is inconsistent", "hspice": "HSPICE/engine error",
              "vcm": "User VCM is outside the safe range"}


def _groups_of(ctx, tid, t):
    """(group, kind) pairs a test triggers; kind = fail (error) or warn."""
    out, msgs = [], _msgs(t)
    errs = [str(e) for e in t.get("errors") or []]
    m = t.get("measures") or {}
    isw = lambda x: x.startswith(("WARN device", "signal device"))
    if any(re.search(r"device \S+ margin .* mV <", e) for e in errs):
        out.append(("sat", "fail"))
    elif any(isw(w) for w in map(str, t.get("warnings") or [])):
        out.append(("sat", "warn"))
    elif tid == "offset" and errs and m.get("vos") is not None and abs(m["vos"]) * 1e3 > VOS_SYS_MV:   # M-26: failed offset test, no margin message: the systematic-offset cause may still apply
        so = _sysoff_cause(ctx, {tid: t})
        if so is not None and so["eligible"]:
            out.append(("sat", "fail"))
    if tid == "tran_slew" and (any(re.search(r"slew rate|output swing|fully switched", e) for e in errs) ):
        out.append(("slew", "fail"))
    elif t.get("unmeasurable"):
        out.append(("slew", "unmeasurable"))   # M-23: status N, shown as UNMEASURABLE, not FAIL
    vout = m.get("vout_dc")
    if tid in ("offset", "power_area") and vout is not None and not RAIL_LO <= _rail_frac(vout, ctx) <= RAIL_HI:
        out.append(("rail", "fail" if errs else "warn"))
    elif any(re.search(r"supply rail|open loop is saturated|use servo=true", e) for e in errs):
        out.append(("rail", "fail"))
    pm, gain, ph = m.get("phase_margin"), m.get("gain"), m.get("ph")
    if tid == "ac_loop" and ((pm is not None and (pm > 180 or pm <= 0)) or (gain is not None and gain <= 0) or (ph is not None and ph > 0)
                             or ((((ctx.get("card") or {}).get("auto") or {}).get("ac_sign_check") or {}).get("verdict") == "flip")):
        out.append(("ac", "fail"))
    if any(re.search(r"HSPICE error|HSPICE exited|measurement missing|failed \.meas|\.lis\) was not created|\*\*error\*\*|no measurement|include|bias (?:voltage|current) value", e, re.I) for e in errs):
        out.append(("hspice", "fail"))
    return out


VOS_SYS_MV = 10.0   # M-26: |vos| above this at an all-saturated measured point reads as a systematic (sizing) offset; the 10 mV offset limit of the report; method: A&H 2e Sec. 5.2 p.181 ("Typically, the input offset voltage of a CMOS differential amplifier is 5-20 mV"), balance Sec. 6.3 Eq. 6.3-18 p.272; the 10 mV: deneysel
SRC_SYSOFF = ("Allen & Holberg, CMOS Analog Circuit Design 2e, Sec. 6.3: Eq. 6.3-18 p.272 (Vsg4 = Vsg6 mirror balance, S6 = S4 gm6/gm4) and Eq. 6.3-21 p.273 "
              "(S7 balance); the term 'systematic offset' is used in Sec. 6.6 p.312; the 10 mV limit is deneysel")


def _sysoff_cause(ctx, tests):
    """M-26: every signal device is saturated at the measured point AND |vos| > VOS_SYS_MV: the circuit balances itself with a large input offset, so a sizing /
    mirror-ratio fault (zero-systematic-offset condition broken) explains it better than VCM or margin. None when vos was not measured."""
    card = ctx.get("card") or {}
    vos, ot = None, None
    for tid, t in tests.items():
        v = (t.get("measures") or {}).get("vos")
        if v is not None:
            vos, ot = float(v), t
            break
    if vos is None:
        return None
    cd = _card_dev(card)
    marg = _margins_mv(ot, card)
    sig = {d: m for d, m in marg.items() if (cd.get(d) or {}).get("cls", "signal") == "signal"}
    cs = {d for d, v in cd.items() if v.get("cls") == "signal"}   # the card's signal devices: all of them must have a measured margin (a partial table proves nothing)
    allsat = bool(cs) and cs <= set(sig) and min(sig.values()) >= 0 and not any((cd.get(d) or {}).get("off") for d in sig)
    big = abs(vos) * 1e3 > VOS_SYS_MV
    dev, worst = min(sig.items(), key=lambda kv: kv[1]) if sig else (None, None)
    ev = {"vos_mV": _r(vos * 1e3), "limit_mV": VOS_SYS_MV, "n_signal_devices": len(sig), "device": dev, "min_margin_mV": _r(worst)}
    return _cause("systematic_offset_sizing", "Large systematic offset with every signal device saturated (mirror / load ratio or stage-2 current ratio)",
                  [_chk("all_saturated", allsat, "every signal device has a non-negative margin at the measured point"),
                   _chk("large_offset", big, "|vos| above %g mV (deneysel)" % VOS_SYS_MV)],
                  ["all_saturated", "large_offset"], ev,
                  ["Check the mirror and load W/L ratios against the zero-systematic-offset condition.", "Check the second-stage current ratio (W/L of the second-stage devices against the first-stage mirror).",
                   "If the offset is intended, ignore this cause."], SRC_SYSOFF,
                  "All {n_signal_devices} signal devices are saturated (smallest margin {min_margin_mV} mV at {device}) but the input offset is {vos_mV} mV (limit {limit_mV} mV): "
                  "the circuit balances itself with a large systematic offset, which points to a sizing or mirror-ratio fault, not to the operating point.")


def _vcm_cause(ctx, tests):
    """M-20: user VCM outside the script's safe range (A&H 2e Sec. 5.2 p.186 ICMR). Eligible when VCM-dependent tests failed or signal devices are out of saturation at the card VCM.
    None when the VCM is the script's or inside the safe range."""
    card = ctx.get("card") or {}
    uw = M.vcm_user_warning(card) if card else None
    if not uw:
        return None
    auto = card.get("auto") or {}
    failed = sorted(t for t, x in tests.items() if t in M.VCM_DEPENDENT and (x.get("errors") or []))
    nsat = [str(d) for d in (auto.get("triode_devices_at_vcm") or []) + (auto.get("devices_never_saturated") or [])]
    lo, hi = card.get("icmr") or (None, None)
    sv = M.safe_vcm(card)
    sr = ctx.get("vcm_safe") or {}
    ok_safe = sorted(t for t, x in (sr.get("tests") or {}).items() if x.get("measures") and not x.get("errors"))
    ev = {"user_vcm_V": _r(uw[1]), "safe_lo_V": _r(uw[2]), "safe_hi_V": _r(uw[3]), "icmr_lo_V": lo, "icmr_hi_V": hi, "safe_vcm_V": _r(sv[0]) if sv else None,
          "failed_tests": ", ".join(failed) or None, "nonsat_devices": ", ".join(nsat[:4]) or None, "ok_at_safe_vcm": ", ".join(ok_safe) or None}
    checks = [_chk("outside_range", True, "the user's VCM lies outside the script's safe range (ICMR shrunk by VCM_MARGIN)"),
              _chk("affected", bool(failed or nsat), "a VCM-dependent test failed or signal devices are not saturated at this VCM")]
    return _cause("vcm_outside_safe_range", "User VCM is outside the safe input range", checks, ["outside_range", "affected"], ev,
                  ["Move the VCM into the safe range ({safe_lo_V}–{safe_hi_V} V); the value tMAGE would choose is {safe_vcm_V} V.".format(**{k: ev.get(k, "?") for k in ("safe_lo_V", "safe_hi_V", "safe_vcm_V")}),
                   "See the 'Measurement at the safe VCM' section of the report: which tests pass at the safe VCM.",
                   "If the circuit must work at this VCM, widen its input saturation range (ICMR) in the circuit (input pair/tail current).",
                   "If you keep the VCM at this value on purpose, treat the results as valid for the user VCM (the measurement was not changed)."],
                  SRC_ICMR_DEF,
                  "The VCM {user_vcm_V} V is outside the safe range ({safe_lo_V}–{safe_hi_V} V; input range {icmr_lo_V}–{icmr_hi_V} V); outside the common-mode range the input pair/tail "
                  "leaves saturation (Allen-Holberg 2e Sec. 5.2 p.186), so the tests that depend on this VCM may fail.")


def _thin_info_cause(t):
    """v5.9 P6: the only cause of a block whose margin lines are all about saturated devices: it is information about robustness, not a fault."""
    low = []
    for w in map(str, t.get("warnings") or []):
        m = re.search(r"device (\S+) margin (\d+(?:\.\d+)?) mV", w)
        if m and G.thin_positive(w):
            low.append((float(m.group(2)), m.group(1)))
    v, dev = min(low)
    return _cause("sat_thin_margin", "Saturated, thin margin (information, not a fault)", [_chk("saturated", True, "every listed device has a non-negative margin")], ["saturated"],
                  {"device": dev, "margin_mV": _r(v), "limit_mV": MARGIN_MIN_MV, "warn_mV": MARGIN_GRAY_MV},
                  ["Nothing has to be done: the measured value stands.", "For more robustness, reduce VDSAT by changing the device W/L or current.",
                   "For more robustness, move the input VCM to a point where the margin is larger."], SRC_GRAY483,
                  "Device {device} is saturated; the smallest margin listed for this test is {margin_mV} mV (information level {warn_mV} mV). This says how robust the operating point is.")


def build_menus(ctx):
    """[{group, kind, problem_tr, tests, trigger, menu, ranking}] with identical group+evidence merged over the tests."""
    blocks = {}
    vc = _vcm_cause(ctx, ctx.get("tests") or {})
    so = _sysoff_cause(ctx, ctx.get("tests") or {})   # M-26
    for tid, t in (ctx.get("tests") or {}).items():
        for grp, kind in _groups_of(ctx, tid, t):
            menu = _trim(GROUPS[grp](ctx, tid, t))
            if so is not None and so["eligible"] and grp == "sat":
                menu = _trim([so] + menu, 5)   # M-26: outranks sat_wrong_vcm / sat_thin_margin (see _rank)
            lines = [w for w in map(str, t.get("warnings") or []) if G.is_margin_line(w)]
            if grp == "sat" and kind == "warn" and lines and all(map(G.thin_positive, lines)) and not (so and so["eligible"]) and not (vc and vc["eligible"]):
                thin = _thin_info_cause(t)   # v5.9 P6: the block is shown as information; kind, menu and ranking stay as they were
            else:
                thin = None
            if vc is not None:
                menu = _trim([vc] + menu, 5)   # M-20: first in the catalogue, score 1.0 when eligible, so the ranking puts it first
            key = (grp, json.dumps([[c["id"], {k: v for k, v in c["evidence"].items() if k != "first_error"}] for c in menu], sort_keys=True, default=str))
            b = blocks.setdefault(key, {"group": grp, "kind": kind, "problem_tr": PROBLEM_TR[grp], "tests": [], "trigger": [], "menu": menu})
            b["tests"].append(tid)
            b["info"] = b.get("info", True) and thin is not None
            if thin is not None:
                b.setdefault("info_cause", thin)
            if kind == "fail":
                b["kind"] = "fail"
            hits = [m for m in _msgs(t) if re.search(TRIGGER_RX[grp], m, re.I)]
            if grp == "sat" and thin is None:   # v5.9 P6: thin but saturated devices are listed apart, not as part of the problem
                for x in [m for m in hits if G.thin_positive(m)][:3]:
                    if x not in b.setdefault("information", []):
                        b["information"].append(x)
                hits = [m for m in hits if not G.thin_positive(m)]
            for x in hits[:3] or ([] if b.get("information") else _msgs(t)[:2]):
                if x not in b["trigger"]:
                    b["trigger"].append(x)
    if vc is not None and vc["eligible"] and not blocks:   # M-20: no group claimed the failure (e.g. a plain failed test): the VCM cause gets its own block
        bad = [(tid, t) for tid, t in (ctx.get("tests") or {}).items() if tid in M.VCM_DEPENDENT and t.get("errors")]
        blocks[("vcm", "all")] = {"group": "vcm", "kind": "fail", "problem_tr": PROBLEM_TR["vcm"], "tests": [t for t, _ in bad], "menu": _trim([vc, _other("")], 5),
                                  "trigger": [str(m) for _, t in bad for m in t["errors"]][:3]}
    for e in ctx.get("run_errors") or []:   # run-level: card could not be built / precheck / missing file
        menu = _menu_hspice(ctx, "run", {})
        if vc is not None:
            menu = _trim([vc] + menu, 5)   # M-20: the run-level issues of a failed candidate come from the same failed tests
        b = blocks.setdefault(("hspice", "run:" + e[:80]), {"group": "hspice", "kind": "fail", "problem_tr": PROBLEM_TR["hspice"], "tests": ["run"], "trigger": [e[:300]], "menu": menu})
    out = list(blocks.values())
    for b in out:
        b["ranking"] = _rank(b["menu"])
    return out


# ================================================================== (B) observations
def observations(ctx):
    """Design observations of a MEASURED run, only from quantities the engine already computes. [{id, device, value, unit, threshold, source, severity, text_tr}]."""
    card = ctx.get("card") or {}
    auto = card.get("auto") or {}
    out = []
    devs = {d: v for d, v in _card_dev(card).items() if v.get("cls") == "signal" and v.get("margin_mV") is not None}
    where = {d: "kart VCM" for d in devs}
    for tid, t in (ctx.get("tests") or {}).items():   # persisted .op margins of the tests refine the card table (same threshold); keep the test of the minimum
        for d, v in _margins_mv(t, card).items():
            if d in devs and v < devs[d]["margin_mV"]:
                devs[d] = dict(devs[d], margin_mV=v)
                where[d] = tid + " test"
    low = sorted((v["margin_mV"], d) for d, v in devs.items() if v["margin_mV"] < MARGIN_GRAY_MV)
    for v, d in low[:6]:
        sev = 3 if v < MARGIN_MIN_MV else 2
        note = f"thin margin, information level {MARGIN_GRAY_MV:g} mV (saturated, not a fault)" if v >= 0 else f"warning level {MARGIN_GRAY_MV:g} mV"
        out.append({"id": "obs_margin_" + d, "device": d, "where": where[d], "value": _r(v), "unit": "mV", "threshold": MARGIN_GRAY_MV, "source": SRC_GRAY483, "severity": sev,
                    "text_tr": f"Device {d}: VDS-VDSAT {_r(v)} mV ({where[d]}); {note}."})
    mv = auto.get("margin_vcm") or {}
    if mv.get("best_worst_margin_mV") is not None and mv["best_worst_margin_mV"] < MARGIN_GRAY_MV:
        out.append({"id": "obs_headroom_limit", "device": None, "value": _r(mv["best_worst_margin_mV"]), "unit": "mV", "threshold": MARGIN_GRAY_MV, "source": SRC_GRAY483 + "; " + SRC_TELE,
                    "severity": 3, "text_tr": f"No VCM gives every signal device {MARGIN_GRAY_MV:g} mV; at the best point (VCM {_r(mv.get('best_vcm'))} V) the worst margin is {_r(mv['best_worst_margin_mV'])} mV."})
    uw = M.vcm_user_warning(card)   # LLM-8: user VCM outside the script's safe range (kept, but said)
    if uw:
        out.append({"id": "obs_vcm_user_range", "device": None, "value": _r(uw[1]), "unit": "V", "threshold": f"{_r(uw[2])}..{_r(uw[3])}", "source": SRC_ICMR_DEF,
                    "severity": 3, "text_tr": uw[0]})
    icmr = card.get("icmr")
    if icmr and len(icmr) == 2:
        lo, hi = icmr
        vcm = (card.get("bias") or {}).get("vcm")
        if vcm is not None and not lo - 1e-9 <= vcm <= hi + 1e-9:
            out.append({"id": "obs_icmr_vcm", "device": None, "value": _r(vcm), "unit": "V", "threshold": f"{_r(lo)}..{_r(hi)}", "source": SRC_ICMR, "severity": 3,
                        "text_tr": f"The card VCM {_r(vcm)} V is outside the measured input range ({_r(lo)}..{_r(hi)} V)."})
        lv = {}
        for t in (ctx.get("tests") or {}).values():
            for tag, v in ((t.get("obs") or {}).get("margin_points") or {}).items():
                if tag in ("vl", "vh") and v.get("input_V") is not None:
                    lv[tag] = v["input_V"]
        out_lv = {k: v for k, v in lv.items() if not lo - 1e-9 <= v <= hi + 1e-9}
        if out_lv:
            k, v = sorted(out_lv.items())[0]
            out.append({"id": "obs_icmr_step", "device": None, "value": _r(v), "unit": "V", "threshold": f"{_r(lo)}..{_r(hi)}", "source": SRC_ICMR, "severity": 2,
                        "text_tr": f"The follower range limits the slew step: {k} = {_r(v)} V, input range {_r(lo)}..{_r(hi)} V."})
        elif not any(o["id"] == "obs_icmr_vcm" for o in out):
            out.append({"id": "obs_icmr_span", "device": None, "value": _r(hi - lo), "unit": "V", "threshold": "info", "source": SRC_ICMR, "severity": 0, "info": True,
                        "text_tr": f"Input common-mode range {_r(hi - lo)} V (info)."})
    win_pm = [t.get("measures", {}).get("phase_margin") for t in (ctx.get("tests") or {}).values() if t.get("measures", {}).get("phase_margin") is not None]
    if win_pm:
        pm = min(win_pm) if min(win_pm) < PM_PREF else max(win_pm)
        base = {"device": None, "value": _r(pm), "unit": "deg", "source": SRC_PM}
        if 0 < pm < PM_LOW:
            out.append(dict(base, id="obs_phase_margin_low", threshold=PM_LOW, severity=3, text_tr=f"PM is low: {_r(pm)} degrees; lower bound {PM_LOW:g} degrees."))
        elif PM_LOW <= pm < PM_PREF:
            out.append(dict(base, id="obs_phase_margin_pref", threshold=PM_PREF, severity=1, info=True, text_tr=f"The book prefers {PM_PREF:g} degrees; measured PM {_r(pm)} degrees."))
        elif pm > PM_HIGH:
            out.append(dict(base, id="obs_phase_margin_high", threshold=PM_HIGH, severity=2, text_tr=f"PM {_r(pm)} degrees is unusual (single pole: {PM_HIGH:g}); check the measurement."))
    nsat = [d for d in (auto.get("triode_devices_at_vcm") or []) + (auto.get("devices_never_saturated") or [])]
    if nsat:
        out.append({"id": "obs_triode_devices", "device": ",".join(map(str, nsat[:4])), "value": len(nsat), "unit": "count", "threshold": 0, "source": "HSPICE .op region data (card)", "severity": 3,
                    "text_tr": f"Devices not saturated at the VCM: {', '.join(map(str, nsat[:4]))}."})
    for tid, t in (ctx.get("tests") or {}).items():
        tb = t.get("textbook")
        if isinstance(tb, list):
            for r in tb:
                if r.get("ok") is False and isinstance(r.get("measured"), (int, float)) and isinstance(r.get("predicted"), (int, float)):
                    out.append({"id": f"obs_textbook_{tid}_{r['metric']}", "device": None, "value": _r(r["measured"], 4), "unit": r["metric"], "threshold": _r(r["predicted"], 4),
                                "source": TB_OUT + " (bant " + str(r.get("band")) + ")", "severity": 1,
                                "text_tr": f"{tid}/{r['metric']}: measured {_r(r['measured'], 4)}, first-order textbook estimate {_r(r['predicted'], 4)}; the difference is outside the band ({r.get('band')})."})
    seen, uniq = set(), []
    for o in sorted(out, key=lambda o: -o["severity"]):
        if o["id"] not in seen:
            seen.add(o["id"])
            uniq.append(o)
    return uniq


# ================================================================== verification of LLM replies
_NUM = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?(?![\w])")
_CITE = re.compile(r"(?:\bp\.\s?\d+[\d\-]*|\bSec\.?\s?\d+(?:\.\d+)*|\bEq\.?\s?\d+(?:\.\d+)*(?:-\d+)?)")


def _flat(o, acc):
    if isinstance(o, bool) or o is None:
        return
    if isinstance(o, (int, float)):
        acc.append(float(o))
    elif isinstance(o, dict):
        for v in o.values():
            _flat(v, acc)
    elif isinstance(o, (list, tuple)):
        for v in o:
            _flat(v, acc)
    elif isinstance(o, str):
        for n in _NUM.findall(o):
            try:
                acc.append(float(n.replace(",", ".")))
            except ValueError:
                pass


def numbers_ok(text, evidence_values, source_text=""):
    """Every number in `text` (citations of the menu removed) equals one of the evidence values within the rounding of its written decimals. Returns (ok, reason)."""
    bad = []
    for c in _CITE.findall(text):
        if c.replace(" ", "") not in source_text.replace(" ", ""):
            bad.append("citation not in the menu: " + c)
    t = _CITE.sub(" ", text)
    for n in _NUM.findall(t):
        x = float(n.replace(",", "."))
        dec = len(re.split(r"[.,]", n)[1].split("e")[0].split("E")[0]) if re.search(r"\d[.,]\d", n) else 0
        tol = 0.5 * 10 ** (-dec) + 1e-9
        if not any(abs(x - v) <= tol or (v != 0 and abs(x - v) <= 0.0051 * abs(v)) for v in evidence_values):
            bad.append("number not in the evidence: " + n)
    return (not bad), "; ".join(bad[:3])


def verify_reply(rep, block):
    """(ok, reason) for the reply of the diagnosis question. Rules: ids from the menu; chosen cause eligible (required predicates true); ranking = permutation of the
    menu ids; evidence_used keys exist in the chosen cause's evidence; numbers of explanation_tr equal evidence values; citations are the menu's."""
    menu = {c["id"]: c for c in block["menu"]}
    if not isinstance(rep, dict):
        return False, "reply is not a JSON object"
    cid = rep.get("cause_id")
    if cid not in menu:
        return False, f"cause_id {cid!r} is not in the menu {sorted(menu)}"
    if not menu[cid]["eligible"]:
        return False, f"cause {cid} has its required evidence predicate false ({', '.join(menu[cid]['required'])}); choose an eligible cause"
    rk = rep.get("ranking")
    if not isinstance(rk, list) or sorted(map(str, rk)) != sorted(menu):
        return False, f"ranking must list exactly the menu ids {sorted(menu)}"
    if rk[0] != cid:
        return False, "ranking[0] must equal cause_id"
    used = rep.get("evidence_used")
    if not isinstance(used, list) or (not used and menu[cid]["evidence"]):
        return False, "evidence_used must be a non-empty list of evidence keys"
    miss = [k for k in used if k not in menu[cid]["evidence"]]
    if miss:
        return False, f"evidence_used keys not in the evidence of {cid}: {miss}"
    tx = rep.get("explanation_tr")
    if not isinstance(tx, str) or not tx.strip():
        return False, "explanation_tr is missing"
    vals = []
    _flat([c["evidence"] for c in block["menu"]], vals)
    src = " ".join(c["source"] for c in block["menu"])
    ok, why = numbers_ok(tx, vals, src)
    if not ok:
        return False, why
    cit = rep.get("citations") or rep.get("source")
    if cit:
        for s in ([cit] if isinstance(cit, str) else cit):
            if str(s) not in src:
                return False, f"citation {s!r} is not one of the menu sources"
    return True, ""


def verify_obs_reply(rep, obs):
    ids = [o["id"] for o in obs]
    if not isinstance(rep, dict):
        return False, "reply is not a JSON object"
    if sorted(map(str, rep.get("order") or [])) != sorted(ids):
        return False, f"order must be a permutation of {ids}"
    notes = rep.get("notes_tr")
    if not isinstance(notes, dict) or sorted(notes) != sorted(ids):
        return False, "notes_tr must have exactly one sentence per observation id"
    for o in obs:
        s = str(notes[o["id"]]).strip()
        if len(s) > 240 or len(re.findall(r"[.!?](?:\s|$)", s)) > 1:
            return False, f"{o['id']}: write ONE short sentence"
        vals = []
        _flat([o["value"], o["threshold"], o["text_tr"]], vals)
        ok, why = numbers_ok(s, vals, o["source"])
        if not ok:
            return False, f"{o['id']}: {why}"
    return True, ""


# ================================================================== LLM
def _ask(url, model, system, user, history=None):
    import llm
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}] + (history or [])
    r = llm.chat(url, model, msgs, temperature=0.0, timeout=240, json_mode=True, num_predict=700, num_ctx=6144)
    return llm.parse_json(r["text"]), r["text"]


SYS_A = ("You diagnose a failed or warned circuit simulation test. You get a MENU of candidate causes with evidence the script computed. "
         "Reply with ONE JSON object: {\"cause_id\": <id from the menu>, \"ranking\": [all menu ids, best first], \"evidence_used\": [evidence keys of the chosen cause], "
         "\"explanation_tr\": <1-2 short English sentences>}. Rules: choose only an id with eligible=true; use evidence values exactly as given, do no arithmetic, "
         "write a number only if it appears in the evidence (same digits); cite only the menu's sources.")
SYS_B = ("You order design observations of an op-amp by importance. Reply with ONE JSON object: {\"order\": [all observation ids, most important first], "
         "\"notes_tr\": {id: ONE short English sentence}}. Use only numbers given in the observation (same digits), do no arithmetic.")


def llm_diagnose(block, url, model, ask=_ask):
    """-> (reply|None, provenance dict). One re-ask with the rejection reason, then the caller falls back to the script ranking."""
    menu = [{"id": c["id"], "title": c["title_tr"], "eligible": c["eligible"], "evidence": c["evidence"], "source": c["source"],
             "options": c["remedies"]} for c in block["menu"]]
    user = json.dumps({"problem": block["problem_tr"], "tests": block["tests"], "trigger": block["trigger"][:3], "menu": menu}, ensure_ascii=False)
    prov = {"attempts": 0, "reasons": []}
    hist = []
    for _ in range(2):
        prov["attempts"] += 1
        try:
            rep, raw = ask(url, model, SYS_A, user, hist)
        except Exception as e:   # noqa: BLE001  (transport / JSON): not a model verdict
            prov["reasons"].append("llm unreachable or unparsable: %s" % str(e)[:120])
            prov["source"] = "script_ranking"
            return None, prov
        ok, why = verify_reply(rep, block)
        if ok:
            prov["source"] = "llm_choice"
            return rep, prov
        prov["reasons"].append(why)
        hist = [{"role": "assistant", "content": raw[:900]}, {"role": "user", "content": "Rejected by the script: " + why + ". Answer again with one corrected JSON object."}]
    prov["source"] = "llm_rejected"
    return None, prov


def llm_observations(obs, url, model, ask=_ask):
    user = json.dumps([{k: o[k] for k in ("id", "device", "value", "unit", "threshold", "source")} for o in obs], ensure_ascii=False)
    prov, hist = {"attempts": 0, "reasons": []}, []
    for _ in range(2):
        prov["attempts"] += 1
        try:
            rep, raw = ask(url, model, SYS_B, user, hist)
        except Exception as e:   # noqa: BLE001
            prov["reasons"].append("llm unreachable or unparsable: %s" % str(e)[:120])
            prov["source"] = "script_ranking"
            return None, prov
        ok, why = verify_obs_reply(rep, obs)
        if ok:
            prov["source"] = "llm_choice"
            return rep, prov
        prov["reasons"].append(why)
        hist = [{"role": "assistant", "content": raw[:900]}, {"role": "user", "content": "Rejected by the script: " + why + ". Answer again with one corrected JSON object."}]
    prov["source"] = "llm_rejected"
    return None, prov


# ================================================================== entry points
def bias_search_info(card):
    """M-22 (H2/H3 follow-up): info-level entries (never a failure, no metric changes) when a bias value came from the card search: [text_tr]."""
    src = card.get("bias_source") or {}
    pins = [p for p, v in src.items() if "search" in str(v)]
    if not pins:
        return []
    b = card.get("bias") or {}
    def val(p):
        if (card.get("roles") or {}).get(p) == "bias_current":
            v = M.ibias_of(card, p)
            return "%s = %.4g uA" % (p, v * 1e6) if isinstance(v, (int, float)) else None
        v = b.get("vbias")
        v = v.get(p) if isinstance(v, dict) else v
        return "%s = %.4g V" % (p, v) if isinstance(v, (int, float)) else None
    vals = [x for x in (val(p) for p in pins) if x]
    return ["The bias was found by the tMAGE card search: %s; please compare it with your design value and confirm." % ", ".join(vals or pins)] if (vals or pins) else []


def analyze(ctx, llm=None, ask=_ask):
    """llm = (url, model) or None. -> {"diagnoses": [...], "observations": [...], "obs_provenance": {...}}. Never raises on LLM problems."""
    res = {"measured": bool(ctx.get("measured", True)), "diagnoses": [], "observations": [], "obs_provenance": {"source": "script_ranking", "attempts": 0, "reasons": []}}
    for b in build_menus(ctx):
        prov, rep = {"source": "script_ranking", "attempts": 0, "reasons": []}, None
        vcm_first = any(c["id"] == "vcm_outside_safe_range" and c["eligible"] for c in b["menu"])   # M-20: the script's ranking stands, the model is not asked
        if llm and not vcm_first:
            rep, prov = llm_diagnose(b, llm[0], llm[1], ask)
        by_id = {c["id"]: c for c in b["menu"]}
        top = rep["cause_id"] if rep else b["ranking"][0]
        d = dict(b, chosen=top, provenance=prov, explanation_tr=(rep["explanation_tr"].strip() if rep else by_id[top]["text_tr"]))
        if rep:
            d["ranking"] = rep["ranking"]
        d["script_top1"] = b["ranking"][0]
        d["script_ranking"] = b["ranking"]
        res["diagnoses"].append(d)
    res["diagnoses"].sort(key=lambda d: d["tests"] == ["run"] and d["chosen"] == "other")   # M-20: the run-level 'other' block ranks below the test blocks (stable sort)
    res["info"] = bias_search_info(ctx.get("card") or {})
    obs = observations(ctx)
    if not ctx.get("measured", True):   # M-20: nothing was measured: only the VCM check (it needs the card, not a measurement) is kept
        obs = [o for o in obs if o["id"] == "obs_vcm_user_range"]
        res["observations"] = obs
    elif obs:
        prov, rep = {"source": "script_ranking", "attempts": 0, "reasons": []}, None
        if llm:
            rep, prov = llm_observations(obs, llm[0], llm[1], ask)
        if rep:
            pos = {k: i for i, k in enumerate(rep["order"])}
            obs = sorted(obs, key=lambda o: pos[o["id"]])
            for o in obs:
                if o["id"] == "obs_vcm_user_range":   # LLM-8: the script's warning wording is kept (the model only orders it)
                    continue
                o["text_tr"] = str(rep["notes_tr"][o["id"]]).strip()
        res["observations"], res["obs_provenance"] = obs, prov
    return res


def render(res):
    """Markdown. -> (diagnosis_lines, observation_lines): the first goes in the middle of the report, the second at its END."""
    D = []
    PV = {"llm_choice": "LLM choice (script verified)", "llm_rejected": "LLM reply rejected, script ranking used", "script_ranking": "script ranking"}
    VCM = "vcm_outside_safe_range"
    top = next((c for d in res["diagnoses"] for c in d["menu"] if c["id"] == VCM and c["eligible"]), None)   # M-20: shown once at the top, not in every block
    blocks = []
    for d in res["diagnoses"]:
        if top is not None:
            rk = [i for i in d["ranking"] if i != VCM]
            if not rk:   # a block that only carried the VCM cause is the top block itself
                continue
            by = {c["id"]: c for c in d["menu"]}
            if d["chosen"] == VCM:
                d = dict(d, chosen=rk[0], explanation_tr=by[rk[0]]["text_tr"])
            d = dict(d, ranking=rk, menu=[c for c in d["menu"] if c["id"] != VCM])
        blocks.append(d)
    if blocks or top is not None:
        D += ["## Diagnosis", ""]
    if top is not None:
        D += ["### User VCM is outside the safe range (all tests)", "", "- **Cause:** `%s` %s: %s" % (top["id"], top["title_tr"], top["text_tr"]), "- **Options (the user chooses):**"]
        D += [f"  {n}. {r}" for n, r in enumerate(top["remedies"], 1)]
        D += [f"- **Source:** {top['source']}", "- **Evidence:** " + ", ".join(f"{k}={v}" for k, v in top["evidence"].items()), ""]
    for d in blocks:
        by_id = {c["id"]: c for c in d["menu"]}
        ch = d["info_cause"] if d.get("info") else by_id[d["chosen"]]
        D += [f"### {d['problem_tr']} ({', '.join(d['tests'])}; {'information' if d.get('info') else 'FAIL' if d['kind'] == 'fail' else ('UNMEASURABLE (N)' if d['kind'] == 'unmeasurable' else 'warning')})", "",
              ("- **Information:** " if d.get("info") else "- **Problem:** ") + "; ".join(d["trigger"][:2])[:400],
              f"- **Cause (chosen):** `{ch['id']}` {ch['title_tr']}: {ch['text_tr'] if d.get('info') else d['explanation_tr']}",
              "- **Ranking:** " + " > ".join(f"`{i}`" + ("" if by_id[i]["eligible"] else " (evidence insufficient)") for i in d["ranking"]),
              "- **Options (the user chooses):**"]
        D += [f"  {n}. {r}" for n, r in enumerate(ch["remedies"], 1)]
        D += [f"- **Source:** {ch['source']}", "- **Evidence:** " + ", ".join(f"{k}={v}" for k, v in ch["evidence"].items()),
              f"- **Origin:** {PV[d['provenance']['source']]}" + (f" (attempt {d['provenance']['attempts']}; rejected because: {d['provenance']['reasons'][-1]})" if d["provenance"]["reasons"] else ""), ""]
    if res.get("info"):   # M-22: information, not a failure
        D += ["## Info", ""] + ["- " + t for t in res["info"]] + [""]
    O = ["## Design observations", ""]
    if not res["observations"]:
        O += ["No observations" + ("" if res.get("measured", True) else " (no measurement was made)"), ""]
    else:
        O += ["If the measurement is right, a weak design is the designer's problem; these are not FAILs.", "", "| # | Observation | Value | Threshold | Source |", "|---|---|---|---|---|"]
        for i, o in enumerate(res["observations"], 1):
            O.append(f"| {i} | {o['text_tr']} | {o['value']} {o['unit']} | {o['threshold']} | {o['source']} |")
        O += ["", f"_Ranking/text origin: {PV[res['obs_provenance']['source']]}_", ""]
    return D, O


# ================================================================== run folder / CLI
def scan_run(run):
    """Script-computed evidence for run-level errors: .include files of circuit.sp that do not exist, and the **error** lines of the HSPICE listings under work/."""
    run, miss, errs = Path(run), [], []
    c = run / "circuit.sp"
    if c.exists():
        for inc in re.findall(r"(?im)^\s*\.inc(?:lude)?\s+['\"]?([^'\"\s]+)", c.read_text(errors="replace")):
            if not (run / inc).exists() and not (Path(inc).is_absolute() and Path(inc).exists()) and not any((Path(d) / inc).exists() for d in [run.parent]):
                miss.append(inc)
    for f in sorted((run / "work").glob("*/*.lis"))[:12]:
        errs += [l.strip()[:200] for l in f.read_text(errors="replace").splitlines() if "**error**" in l.lower()][:2]
    return {"missing_includes": sorted(set(miss)), "hspice_errors": errs[:4]}


def from_run(run, cand=None):
    """ctx from a run folder (work/cand<k>/result.json of the winner, card.json, report.md for run-level errors)."""
    run = Path(run)
    cands = sorted((run / "work").glob("cand*/result.json"))
    res = {}
    for f in cands:
        r = json.loads(f.read_text())
        if (cand is None and r.get("rules_passed")) or (cand is not None and r.get("candidate") == cand):
            res = r
            break
    if not res and cands:
        res = json.loads(cands[0].read_text())
    card = json.loads((run / "card.json").read_text()) if (run / "card.json").exists() else {}
    rerr = []
    if not res and (run / "report.md").exists():
        m = re.search(r"## (?:Run stopped by the DUT precheck|Run error|(?:0\. Run stopped: (?:DUT precheck|run error)|0\. Koşu durdu: (?:DUT ön kontrolü|çalışma hatası)))\n\n(.*?)(?:\n\n##|\Z)", (run / "report.md").read_text(), re.S)
        rerr = [m.group(1).strip()] if m else []
    return {"tests": res.get("tests") or {}, "card": card, "run_errors": rerr, "measured": bool(res.get("tests")), **scan_run(run),
            "vdd": (card.get("bias") or {}).get("vdd"), "vss": (card.get("bias") or {}).get("vss")}


if __name__ == "__main__":
    import sys
    c = from_run(sys.argv[1])
    out = analyze(c)
    d, o = render(out)
    print("\n".join(d + o))
