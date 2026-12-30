"""Recommendations (docs/68 Part A): fix candidates for the open items of a report, picked by the LLM inside the script's menu, re-checked by the script.

Rule that does not change: the script computes every number; the LLM picks inside menus the script built; the script re-checks every pick. User-given values are never
changed by tMAGE; a recommendation may mention them (labelled "user-given"). Recommendations are advice and are never applied automatically.

FIX_TABLE: cause id -> fix candidates. The cause ids are the ones engine/diagnose.py already produces (their remedies are the fix texts; their sources are reused below,
no page is invented); a fix with no book source says `deneysel` (shown to the user as "empirical" by report.user_labels).
build_menu(report_data, card) -> one entry per open item (diagnosis block G#, warning W#, stop reason S1) with its applicable fixes.
decide_recommendations(dec, menu, data): decision R1 (docs/62 envelope): the LLM picks up to 3 ordered recommendations, the script validates each pick
(validate_pick) and falls back to the script default list (default_list) when none is valid. Provenance goes to decisions.json.
"""
import json
import re
import time

import commentcheck as CC
import diagnose as DG

MAX_REC = 3
EMP = "deneysel (no book source)"
TURKISH = re.compile("[çğıİöşüÇĞÖŞÜ]")
SRC_ERR = "knowledge/error_cards.json (engine/diagnose.py error classes)"
SRC_BIAS = "engine/biasmoves.py (threshold x2 / x0.5: deneysel)"
SEV = {"FAIL": 0, "UNMEASURABLE (N)": 1, "warning": 2, "information": 3}


def _fix(fid, text, needs=(), choices=None, source=None):
    return {"fix_id": fid, "text": text, "needs": tuple(needs), "choices": choices, "source": source}


# choices: ("factor", [values], default value, "x{v}")  or  ("evidence", [(evidence key, label)], default index)
FACTOR_STEP = ("factor", [1.5, 2, 3], 2, "factor {v}")
SG, SE = DG.SRC_GRAY483, DG.SRC_EMP
FIX_TABLE = {
    "sat_wrong_vcm": [
        _fix("move_vcm_to_search_point", "Move the VCM to the point the card search found ({best_vcm_V} V; the VCM used is {vcm_V} V).", ("best_vcm_V", "vcm_V"), source=SG + "; " + SE),
        _fix("keep_edges_inside_range", "Run the test again with the same VCM and keep the step edge points (vl/vh) inside the input range.", source=SG + "; " + SE),
        _fix("give_vcm_by_hand", "Give the VCM by hand as a user value.", source=SE)],
    "sat_headroom_limit": [
        _fix("accept_headroom_limit", "Accept it: at this supply the circuit gives only this much margin (best worst margin {best_worst_margin_mV} mV); the measurement is right and the design is thin.",
             ("best_worst_margin_mV",), source=DG.SRC_TELE + "; " + SG),
        _fix("reduce_vdsat_per_stack", "Reduce VDSAT per stack by lowering device sizes or overdrive.", source=DG.SRC_TELE + "; " + SG),
        _fix("use_simpler_load", "Use a simple current-mirror load or a stack with fewer levels.", source=DG.SRC_TELE + "; " + SG),
        _fix("use_higher_supply", "Choose a technology or variant with a higher supply.", source=DG.SRC_TELE + "; " + SG)],
    "sat_wrong_bias": [
        _fix("rechoose_bias", "Choose the bias value again (use the value the card search found).", source=SG + "; " + SE),
        _fix("check_bias_pin", "Check the pin the bias source is connected to, and its direction.", source=SG + "; " + SE),
        _fix("review_mirror_ratio", "Review the current-mirror ratio and the sizes.", source=SG + "; " + SE)],
    "sat_step_level": [
        _fix("shrink_step", "Choose the step ends (vl/vh) inside the circuit's saturation range: make the step smaller by the chosen factor.", choices=FACTOR_STEP, source=SG + "; " + SE),
        _fix("recompute_step_levels", "Have the step levels recomputed around the card VCM.", source=SG + "; " + SE),
        _fix("accept_narrow_follower_range", "If the follower output range is narrow, accept it as a design observation.", source=SG + "; " + SE)],
    "sat_device_sizing": [
        _fix("check_device_sizing", "Check the W/L and the mirror ratio of {device} (margin {margin_mV} mV) and compare it with the sibling device.", ("device", "margin_mV"), source=SG + "; " + SE),
        _fix("check_series_device", "Check whether the series device can supply that current (triode if VDS is about 0).", source=SG + "; " + SE),
        _fix("fix_sizing_and_rerun", "Fix the device sizing and run again.", source=SG + "; " + SE)],
    "sat_thin_margin": [
        _fix("accept_thin_margin", "Accept it: the value was measured and is right; this is a design observation (Section 9).", source=SG),
        _fix("reduce_vdsat_of_device", "Reduce VDSAT by changing the device W/L or current.", source=SG),
        _fix("shift_vcm_to_larger_margin", "Shift the input VCM to a point where the margin is large.", source=SG)],
    "systematic_offset_sizing": [
        _fix("check_mirror_load_ratios", "Check the mirror and load W/L ratios against the zero-systematic-offset condition (input offset {vos_mV} mV, limit {limit_mV} mV).", ("vos_mV", "limit_mV"), source=DG.SRC_SYSOFF),
        _fix("check_second_stage_ratio", "Check the second-stage current ratio (W/L of the second-stage devices against the first-stage mirror).", source=DG.SRC_SYSOFF),
        _fix("ignore_if_offset_intended", "If the offset is intended, ignore this cause.", source=DG.SRC_SYSOFF)],
    "vcm_outside_safe_range": [
        _fix("choose_vcm_in_safe_range", "Your VCM ({user_vcm_V} V, user-given) is outside the safe range {safe_lo_V} to {safe_hi_V} V. tMAGE does not change it; to move it, use the chosen value.",
             ("user_vcm_V", "safe_lo_V", "safe_hi_V"), choices=("evidence", [("safe_vcm_V", "{v} V (the VCM tMAGE would choose)"), ("safe_lo_V", "{v} V (lower edge of the safe range)"), ("safe_hi_V", "{v} V (upper edge of the safe range)")], 0),
             source=DG.SRC_ICMR_DEF),
        _fix("compare_with_safe_vcm_run", "Read the second measurement at the safe VCM (V1 in Section 4): it shows which tests pass there.", source=DG.SRC_ICMR_DEF),
        _fix("widen_input_range", "If the circuit must work at this VCM, widen its input saturation range (input pair / tail current).", source=DG.SRC_ICMR_DEF),
        _fix("keep_user_vcm", "If you keep the VCM on purpose, treat the results as valid for your VCM (the measurement was not changed).", source=DG.SRC_ICMR_DEF)],
    "slew_not_current_limited": [
        _fix("enlarge_step", "Make the step larger (increase vl-vh inside the input range) by the chosen factor.", ("!at_max", "!part"), choices=FACTOR_STEP, source=DG.SRC_SLEW),
        _fix("check_output_current", "Check the output-node capacitance against C_L and whether the input pair fully switches and its current reaches the output.", ("part",), source=DG.SRC_SLEW),
        _fix("check_slewing_current", "The step is already at the largest legal value: check the current that charges the output node (carrier / fold-branch bias, a device in triode).", ("at_max",), source=DG.SRC_SLEW),
        _fix("rederive_time_scale", "Derive the pulse width and time scale again.", source=DG.SRC_SLEW),
        _fix("rail_step_fallback", "Use the rail-step fallback (0 to VDD).", source=DG.SRC_SLEW)],
    "slew_window_small": [
        _fix("spread_step_over_input_range", "Spread the step over the whole input range.", source=DG.SRC_SLEW + "; " + SE),
        _fix("choose_wider_follower_vcm", "Choose a VCM/step pair with a wider follower output range.", source=DG.SRC_SLEW + "; " + SE),
        _fix("accept_narrow_range", "If the range really is narrow, accept it as a design observation.", source=DG.SRC_SLEW + "; " + SE)],
    "slew_feedthrough": [
        _fix("keep_window_clear_of_spike", "Keep the 20-80 % window clear of the spike and make the step larger by the chosen factor.", ("!at_max",), choices=FACTOR_STEP, source=DG.SRC_SLEW),
        _fix("keep_window_clear_at_max_step", "Keep the 20-80 % window clear of the spike (the step is already at the largest legal value).", ("at_max",), source=DG.SRC_SLEW),
        _fix("check_measurement_node", "Check the measurement node (output) and C_out,tot.", source=DG.SRC_SLEW),
        _fix("lengthen_edge_time", "Lengthen the step edge time.", source=DG.SRC_SLEW)],
    "slew_window_too_narrow": [
        _fix("accept_follower_limit", "Accept this as a circuit property: in the follower setup the single-ended output range is narrow, so slew cannot be measured with the follower on this circuit.",
             source=DG.SRC_TELE.replace("Sec. 9.2 p.351", "Sec. 9.2 p.350-351 Fig. 9.9 (unity-feedback output range is narrow)")),
        _fix("measure_open_loop_step", "Measure slew with an open-loop large-signal step, not with the follower (a separate test setup is needed).", source=DG.SRC_TELE.replace("Sec. 9.2 p.351", "Sec. 9.2 p.350-351")),
        _fix("widen_output_range", "Widen the output range of the circuit (review cascode currents and device sizes) and run again.", source=DG.SRC_TELE.replace("Sec. 9.2 p.351", "Sec. 9.2 p.350-351"))],
    "slew_unstable": [
        _fix("compensate_loop", "Compensate the amplifier (Miller capacitor / nulling resistor) until the step response stops oscillating, then run again.", source=DG.SRC_PM)],
    "servo_missing": [
        _fix("add_servo", "Add a servo (DC feedback with an AC break).", source=SE + " (methods.HIGH_GAIN_DB)"),
        _fix("use_follower_setup", "Run the test in the follower (unity-gain) setup.", source=SE),
        _fix("set_vcm_to_balance_point", "Set the input VCM to the open-loop balance point.", source=SE)],
    "ac_sign_no_gain": [
        _fix("check_bias_and_vcm", "Check the bias sources and the input common mode; the DC output must be able to reach the point the servo holds.", source=SE + " (cardgen.ac_sign_check)"),
        _fix("confirm_polarity_by_hand", "Confirm the card's polarity check by hand.", source=SE + " (cardgen.ac_sign_check)")],
    "ac_polarity_swapped": [
        _fix("swap_inp_inn", "Swap the inp/inn pin mapping (the AC input polarity).", source=SE + " (cardgen.ac_sign_check)"),
        _fix("check_input_connections", "Check the input connections inside the subcircuit (the feedback becomes positive).", source=SE + " (cardgen.ac_sign_check)"),
        _fix("confirm_polarity_by_hand", "Confirm the card's polarity check by hand.", source=SE + " (cardgen.ac_sign_check)")],
    "ac_phase_wrap": [
        _fix("remeasure_unwrapped_phase", "Measure the phase again using the unwrapped phase.", source=DG.SRC_PM),
        _fix("check_ugf_point_and_node", "Check the UGF point and the output node.", source=DG.SRC_PM),
        _fix("verify_polarity_and_servo", "Verify the polarity and servo choice.", source=DG.SRC_PM)],
    "no_valid_op": [
        _fix("check_bias_and_vcm", "Check the bias and the VCM (the card-search point).", source=SE),
        _fix("check_bias_connection", "Check that the bias source and the supply are connected in the circuit.", source=SE),
        _fix("add_nodeset", "Add an initial condition (.nodeset) to verify the solution.", source=SE)],
    "model_out_of_range": [
        _fix("bring_size_into_model_range", "Bring W/L inside the wmin/wmax/lmin/lmax range of the model card.", source=SRC_ERR),
        _fix("split_with_multiplier", "Split a large width with the m multiplier or with fingers (nf).", source=SRC_ERR),
        _fix("verify_model_card", "Verify that you chose the right model card and PDK.", source=SRC_ERR)],
    "missing_include": [
        _fix("fix_include_path", "Fix the path or name of the missing file (the .include line).", source=SRC_ERR),
        _fix("copy_file_into_circuit_folder", "Copy the file into the circuit folder.", source=SRC_ERR),
        _fix("take_model_file_from_tech", "Take the model file from the technology selection.", source=SRC_ERR)],
    "missing_bias_source": [
        _fix("give_bias_source_value", "Give the bias pin a source (enter a current or voltage value).", source=SRC_ERR),
        _fix("use_card_search_bias", "Use the bias value the card search proposed.", source=SRC_ERR),
        _fix("mark_bias_pin", "Mark the bias pin in the pin mapping.", source=SRC_ERR)],
    "unsupported_topology": [
        _fix("use_supported_topology", "Try a supported topology (single stage, two stage, folded cascode).", source=SRC_ERR),
        _fix("wrap_in_subcircuit", "Wrap the circuit in a subcircuit that reduces it to a single-ended differential amplifier.", source=SRC_ERR),
        _fix("give_card_by_hand", "Give the card by hand (golden) and verify the pin mapping yourself.", source=SRC_ERR)],
    "floating_node": [
        _fix("give_every_node_dc_path", "Give every node a DC path (source or resistor).", source=SRC_ERR),
        _fix("check_unconnected_pins", "Check unconnected pins (including the bias pin).", source=SRC_ERR),
        _fix("remove_voltage_source_loop", "Remove a voltage-source loop if there is one.", source=SRC_ERR)],
    "syntax_error": [
        _fix("fix_faulty_line", "Fix the faulty line (HSPICE syntax).", source=SRC_ERR),
        _fix("convert_to_hspice_format", "Convert the netlist to HSPICE format.", source=SRC_ERR),
        _fix("use_plain_spice_lines", "Use plain SPICE lines only.", source=SRC_ERR)],
    "nonconvergence": [
        _fix("give_nodeset", "Give an initial point with .nodeset.", source=SRC_ERR),
        _fix("reduce_sweep_range", "Reduce the step or sweep range.", source=SRC_ERR),
        _fix("check_bias_and_vcm_again", "Check the bias and the VCM.", source=SRC_ERR)],
    "bias_moved": [
        _fix("compare_bias_with_design_value", "Compare the moved bias value with your design value; the circuit may only balance itself at this point.", source=SRC_BIAS),
        _fix("give_bias_value_by_hand", "Give the bias value by hand as a user value (a user value is never moved).", source=SRC_BIAS)],
}

# ---- failed user specifications (v5.3 item 3): cause id spec_* (engine/specs.py CAUSE). Sources: Allen & Holberg, CMOS Analog Circuit Design 2e; pages checked in the local text
# from the running headers; a fix with no book source says deneysel.
AH_63 = "A&H 2e Sec. 6.3 p.270 Eq. 6.3-1..6.3-6 (two-stage design relations)"
FIX_TABLE.update({
    "spec_gain_low": [
        _fix("raise_gm_lower_gds", "Raise the first-stage gain A_v1 = gm1/(gds2+gds4): lengthen the channel of the pair and load devices (lower gds) or raise gm1 (value {value_text}, limit {limit_text}).",
             ("value_text", "limit_text"), source="A&H 2e Sec. 6.3 p.270 Eq. 6.3-2"),
        _fix("raise_second_stage_gain", "Raise the second-stage gain A_v2 = -(gm6)/(gds6+gds7): lengthen the second-stage devices or lower their current.", source="A&H 2e Sec. 6.3 p.270 Eq. 6.3-3"),
        _fix("add_cascode_or_stage", "Add a cascode or another gain stage if the gain cannot be reached by sizing.", source=EMP + "; cascode gain: A&H 2e Sec. 5.3 (sayfa kontrol edilecek)")],
    "spec_pm_low": [
        _fix("raise_cc", "Raise the compensation capacitor Cc (for 60 deg: Cc > 0.22 CL).", source="A&H 2e Sec. 6.2 p.261-262 Eq. 6.2-22; Table 6.3-2 step 2 p.274"),
        _fix("raise_gm6", "Raise the output-stage transconductance gm6 (about 10 x gm1 puts the second pole 2.2 x GB).", source="A&H 2e Sec. 6.2 p.261-262 Eq. 6.2-20; Sec. 6.3 p.272"),
        _fix("add_nulling_resistor", "Add a nulling resistor in series with Cc to move the right-half-plane zero.", source="A&H 2e Sec. 6.2 p.264 (nulling resistor)")],
    "spec_ugf_low": [
        _fix("raise_gm1", "Raise the input-pair transconductance gm1 (wider W/L or more tail current): GB = gm1/Cc (value {value_text}, limit {limit_text}).", ("value_text", "limit_text"), source="A&H 2e Sec. 6.3 p.270 Eq. 6.3-4"),
        _fix("lower_cc", "Lower Cc (the phase margin must be checked again).", source="A&H 2e Sec. 6.3 p.270 Eq. 6.3-4; Sec. 6.2 p.261-262 Eq. 6.2-22"),
        _fix("lower_load_cap", "Lower the load capacitance seen by the output, if the design allows it.", source=EMP)],
    "spec_sr_low": [
        _fix("raise_tail_current", "Raise the tail current: SR = I5/Cc (value {value_text}, limit {limit_text}).", ("value_text", "limit_text"), source="A&H 2e Sec. 6.3 p.270 Eq. 6.3-1; single stage Sec. 5.2 p.193 Eq. 5.2-36"),
        _fix("lower_cc_for_sr", "Lower Cc or the load capacitance (check the phase margin).", source="A&H 2e Sec. 6.3 p.270 Eq. 6.3-1"),
        _fix("check_output_stage_current", "Check that the output-stage current can charge and discharge the load (second-stage current limit).", source=DG.SRC_SLEW)],
    "spec_cmrr_low": [
        _fix("raise_tail_rout", "Raise the tail output resistance (longer tail device or a cascode tail): CMRR = gm1 gm3 rds / ... grows with it.", source="A&H 2e Sec. 5.2 p.191 Eq. 5.2-28"),
        _fix("match_mirror", "Improve the matching of the mirror load and the input pair (layout, larger area); a mismatch limits the CMRR.", source="Razavi, Design of Analog CMOS ICs 2e Sec. 5.3.3 pp.158-159 Eq. 5.57; Gray, Hurst, Lewis, Meyer 4e p.299 Eqs. 4.184-4.187 (sub-section: sayfa kontrol edilecek); A&H 2e Sec. 5.2 p.191 Eq. 5.2-28"),
        _fix("accept_systematic_cmrr", "If the value is a simulation without mismatch, treat it as an upper bound.", source=EMP)],
    "spec_psrr_low": [
        _fix("cascode_second_stage", "Raise the PSRR with a cascode in the second stage (the A&H two-stage op amp with M8/M9 cascodes).", source="A&H 2e Sec. 6.4 p.287 Eq. 6.4-1 (definition) and Fig. 7.5-1 p.403 (cascode devices improve the PSRR)"),
        _fix("raise_gain_cc", "Raise the first-stage gain and Cc: the supply path through Cc couples the ripple to the output at high frequency.", source="A&H 2e Sec. 6.4 p.287 (page of the positive-PSRR derivation to be checked)"),
        _fix("filter_supply", "Add supply decoupling outside the amplifier.", source=EMP)],
    "spec_noise_high": [
        _fix("widen_input_pair", "Raise gm1 and the pair area W*L: thermal noise falls with 1/gm1, 1/f noise with 1/(W L) (value {value_text}, limit {limit_text}).", ("value_text", "limit_text"), source="A&H 2e Sec. 5.2 p.194 Eq. 5.2-40/5.2-41; Sec. 7.5 p.403-405"),
        _fix("longer_load_lower_gm", "Make the load devices longer than the pair and give them a smaller W/L: their noise is divided by (gm3/gm1)^2.", source="A&H 2e Sec. 5.2 p.194 Eq. 5.2-39; Sec. 7.5 p.405 Eq. 7.5-8"),
        _fix("pmos_input_pair", "Use a PMOS input pair (about two to five times less 1/f noise than NMOS in the book's process).", source="A&H 2e Sec. 7.5 p.403 (footnote with KF values: KF for a 0.6 um process)")],
    "spec_swing_low": [
        _fix("lower_vdsat_output", "Lower the VDS,sat of the output devices (wider W/L or less current); the limits are VDD - VSD,sat and VSS + VDS,sat (value {value_text}, limit {limit_text}).",
             ("value_text", "limit_text"), source="A&H 2e Sec. 6.3 p.272 Eq. 6.3-20; Sec. 5.2 p.185 Eq. 5.2-13"),
        _fix("fewer_stacked_devices", "Use an output stage with fewer stacked devices (a cascode output stack costs one VDS,sat per device).", source="A&H 2e Sec. 5.2 p.185 Eq. 5.2-13; Razavi 2e Sec. 9.2 p.351 (telescopic swing 2[VDD - (VOD1 + VOD3 + VISS + |VOD5| + |VOD7|)]: each stacked device costs one overdrive)"),
        _fix("move_vcm_for_input_limit", "If the low (or high) limit is set by the input pair (Vcm - Vgs + Vdsat), move the VCM away from that limit.", source="A&H 2e Sec. 5.2 p.185 Eq. 5.2-12")],
    "spec_power_high": [
        _fix("lower_bias_currents", "Lower the bias currents: power is VDD times the supply current (value {value_text}, limit {limit_text}); the output stage current usually dominates.",
             ("value_text", "limit_text"), source="A&H 2e Table 6.3-2 step 12 p.275-276 (check gain and power dissipation; page to be checked)"),
        _fix("resize_for_same_gm", "Raise W/L and lower the current at the same gm (weak to moderate inversion).", source=EMP),
        _fix("check_spec_trade_off", "Check whether the gain, bandwidth and slew specifications can be met at this power.", source=EMP)],
    "spec_offset_high": [
        _fix("check_mirror_balance_spec", "Check the zero-systematic-offset condition of the mirror and the second stage (this is a systematic offset: the limit applies to the random offset).", source=DG.SRC_SYSOFF),
        _fix("larger_area_for_random", "For the random offset: larger input-pair and mirror area (Pelgrom); the spec cannot be checked without a mismatch run.", source=EMP)],
})


# ================================================================== menu
def _fmt_ev(ev):
    return {k: (f"{v:.4g}" if isinstance(v, float) else v) for k, v in (ev or {}).items() if v is not None}


def _choices(spec, ev):
    """Resolved choice rows [{id, value, text}] and the id of the script's default choice; ([], None) without a choice spec or without evidence."""
    if not spec:
        return [], None
    rows = []
    if spec[0] == "factor":
        rows = [{"id": str(v), "value": v, "text": spec[3].format(v=v)} for v in spec[1]]
        dflt = str(spec[2])
    else:
        for key, label in spec[1]:
            v = (ev or {}).get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and str(v) not in [r["id"] for r in rows]:
                rows.append({"id": str(v), "value": v, "text": label.format(v=f"{v:.4g}")})
        dflt = rows[spec[2]]["id"] if rows and spec[2] < len(rows) else (rows[0]["id"] if rows else None)
    return rows, dflt


def fixes_for(cause_id, ev):
    """Applicable fixes of a cause with the text filled from the script's evidence, in priority order (table order). A fix whose evidence keys are missing is not applicable."""
    out = []
    f = _fmt_ev(ev)
    for pr, x in enumerate(FIX_TABLE.get(cause_id, ()), 1):
        if any((k[1:] in f) if k.startswith("!") else (k not in f) for k in x["needs"]):   # "!key": only when the evidence is absent
            continue
        try:
            text = x["text"].format(**f)
        except (KeyError, IndexError):
            continue
        ch, dflt = _choices(x["choices"], ev)
        if x["choices"] and not ch:
            continue
        out.append({"fix_id": x["fix_id"], "text": text, "choices": ch, "default_choice": dflt, "source": x["source"] or EMP, "priority": pr})
    return out


def _stop_cause(text):
    if re.search(r"bias value of pin '?\S+'? is not given", text or ""):   # the D2 stop text (engine/decisions.py bias_decider); diagnose._ERR_CLASS has no regex for it
        return "missing_bias_source"
    for cid, rx, _ in DG._ERR_CLASS:
        if re.search(rx, text or "", re.I):
            return cid
    return None


def _warning_cause(text):
    """-> (cause id, evidence) of a warning text, or None. Only warnings the script can link to a catalogue cause are items."""
    m = re.search(r"WARN device (\S+) margin (-?\d+(?:\.\d+)?) mV", text)
    if m:
        mv = float(m.group(2))
        return ("sat_thin_margin" if mv >= 0 else "sat_step_level" if "at step level" in text else "sat_device_sizing"), {"device": m.group(1), "margin_mV": mv, "limit_mV": DG.MARGIN_MIN_MV, "warn_mV": DG.MARGIN_GRAY_MV}
    if re.search(r"bias \S+ was moved", text):
        return "bias_moved", {}
    return None


def build_menu(data, card=None):
    """One entry per open item of report_data `data`: diagnosis blocks (G#, with the script's top-1 cause), warnings the catalogue knows (W#), the stop reason (S1).
    -> {"items": [{item_id, kind, severity, tests, title, cause_id, evidence, fixes}], "uncovered": [item ids with no catalogue fix], "user_given": {...}}.
    Items are ordered FAIL, UNMEASURABLE, warning (stable). `card` (the full card) only names the values the user gave."""
    items, uncovered, causes = [], [], set()
    if (card or {}).get("topology_unidentified"):   # v5.9: the fix catalogue assumes an identified topology
        return {"items": [], "uncovered": [], "user_given": {}, "withheld": "Withheld: the topology is not identified, and the fix catalogue assumes a known one."}

    def add(item_id, kind, sev, tests, title, cid, ev):
        fx = fixes_for(cid, ev) if cid else []
        if cid == "sat_thin_margin" and sev == "warning":
            sev = "information"   # v5.9 P6: saturated, thin margin; never listed as a fault
        row = {"item_id": item_id, "kind": kind, "severity": sev, "tests": list(tests), "title": title, "cause_id": cid, "evidence": {k: v for k, v in (ev or {}).items() if v is not None}, "fixes": fx}
        if fx:
            items.append(row)
        else:
            uncovered.append(item_id)
        if cid:
            causes.add(cid)

    for g in data.get("diagnosis") or []:
        cid = g.get("cause_id")
        if cid in (None, "other") and (g.get("tests") or []) == ["run"]:   # a run-level stop the diagnosis could not name: the stop text may still match a class
            cid = _stop_cause(g.get("problem")) or cid
        add(g["id"], "diagnosis", g.get("kind") or "warning", g.get("tests") or [], g.get("title") or "", cid, g.get("cause_evidence") or {})
    for r in (data.get("spec_compliance") or {}).get("rows") or []:   # v5.3: a failed user specification is an open item (script verdict, never the LLM's)
        if r.get("status") == "fail":
            add(r["id"], "spec", "FAIL", [r["test"]], f"Specification {r['name']} not met", r.get("cause_id"),
                {"value_text": r["value_text"], "limit_text": r["limit_text"], "margin": r["margin_text"], "spec": r["key"]})
    nw = 0
    for w in data.get("warnings") or []:
        wc = _warning_cause(w["text"])
        if wc is None or wc[0] in causes or nw >= 4:
            continue
        nw += 1
        add(w["id"], "warning", "warning", [], w["text"][:120], wc[0], wc[1])
    if data.get("stopped"):
        cid = _stop_cause(data["stopped"].get("text"))
        if cid and cid not in causes:
            add("S1", "stop", "FAIL", [], str(data["stopped"].get("kind")), cid, {})
    items.sort(key=lambda r: SEV.get(r["severity"], 2))
    merged, first = [], {}   # v5.2: items that share a cause are ONE menu entry (the most severe first) that lists all their ids, so the model cannot pick the same fix twice
    for r in items:
        k = r["cause_id"]
        if k and k in first:
            first[k]["same_cause_items"].append(r["item_id"])
            first[k]["tests"] = sorted(set(first[k]["tests"]) | set(r["tests"]))
            continue
        r["same_cause_items"] = []
        if k:
            first[k] = r
        merged.append(r)
    items = merged
    ug = {}
    if card:
        ug = {"vcm": (card.get("auto") or {}).get("vcm_source") == "user", "bias_pins": sorted(p for p, s in (card.get("bias_source") or {}).items() if s == "user")}
    return {"items": items, "uncovered": uncovered, "user_given": ug}


def item_of(menu, item_id):
    return next((r for r in menu["items"] if r["item_id"] == item_id or item_id in (r.get("same_cause_items") or [])), None)


def fix_candidates(menu, item_id):
    """The skill result for one item (compact view of its fixes)."""
    it = item_of(menu, item_id)
    if it is None:
        return {"error": f"unknown item_id {item_id!r}; open items: {[r['item_id'] for r in menu['items']]}"}
    return {"item_id": item_id, "cause_id": it["cause_id"], "evidence": it["evidence"],
            "fixes": [{"fix_id": f["fix_id"], "text": f["text"], "choices": [{"id": c["id"], "text": c["text"]} for c in f["choices"]], "source": f["source"]} for f in it["fixes"]],
            "source": "engine/recommend.py FIX_TABLE (sources reused from engine/diagnose.py)"}


# ================================================================== script default, rendering data
def default_list(menu):
    """The script default: the first applicable fix of each item (items ordered FAIL first), at most MAX_REC. -> [{item_id, fix_id, choice}]"""
    out, seen = [], set()
    for it in menu["items"]:   # two items with the same cause (e.g. G1 and G2 of one root cause) give one recommendation, not two copies
        k = (it["cause_id"], it["fixes"][0]["fix_id"])
        if k not in seen:
            seen.add(k)
            out.append({"item_id": it["item_id"], "fix_id": it["fixes"][0]["fix_id"], "choice": it["fixes"][0]["default_choice"]})
    return out[:MAX_REC]


def shown_row(menu, pick, origin, rationale=None):
    it = item_of(menu, pick["item_id"])
    fx = next(f for f in it["fixes"] if f["fix_id"] == pick["fix_id"])
    ch = next((c for c in fx["choices"] if c["id"] == pick.get("choice")), None)
    return {"item_id": it["item_id"], "kind": it["kind"], "severity": it["severity"], "tests": it["tests"], "cause_id": it["cause_id"], "fix_id": fx["fix_id"], "text": fx["text"],
            "choice": ch["id"] if ch else None, "choice_text": ch["text"] if ch else None, "source": fx["source"], "origin": origin, "rationale": rationale}


def script_section(menu, why="the LLM was not used"):
    shown = [shown_row(menu, p, "script default") for p in default_list(menu)]
    return {"menu": menu, "shown": shown, "selection": "script_default", "reason": why, "dropped": [], "all_pass": not menu["items"] and not menu["uncovered"] and not menu.get("withheld")}


def check_shown(rec):
    """Final-report check (docs/68 Part C): every shown recommendation names an item of the menu, a fix of that item, and a valid choice. -> list of problems (empty = ok)."""
    bad = []
    menu = rec.get("menu") or {"items": []}
    for r in rec.get("shown") or []:
        it = item_of(menu, r.get("item_id"))
        if it is None:
            bad.append(f"{r.get('item_id')}: item not in the menu")
            continue
        fx = next((f for f in it["fixes"] if f["fix_id"] == r.get("fix_id")), None)
        if fx is None:
            bad.append(f"{r['item_id']}: fix {r.get('fix_id')} not in the item's menu")
        elif fx["choices"] and r.get("choice") not in [c["id"] for c in fx["choices"]]:
            bad.append(f"{r['item_id']}: choice {r.get('choice')} not in the fix's menu")
        elif not fx["choices"] and r.get("choice") is not None:
            bad.append(f"{r['item_id']}: the fix has no choice")
        if r.get("rationale") and TURKISH.search(r["rationale"]):
            bad.append(f"{r['item_id']}: rationale has Turkish letters")
    return bad


def render_lines(d):
    """Section 7b of the report, deterministic from d['recommendations']."""
    rec = d.get("recommendations") or script_section(build_menu(d))
    L = ["## 7b. Recommendations", "",
         "Fix candidates for the open items of Sections 6 and 7. They come from the script's catalogue (engine/recommend.py) with the source of each fix. They are advice: tMAGE never applies them, and a value you gave is never changed."]
    ug = (rec.get("menu") or {}).get("user_given") or {}
    if ug.get("vcm") or ug.get("bias_pins"):
        L.append("User-given values in this run: " + ", ".join((["VCM"] if ug.get("vcm") else []) + [f"bias {p}" for p in ug.get("bias_pins") or []]) + ".")
    L.append("")
    if (rec.get("menu") or {}).get("withheld"):
        return L + [rec["menu"]["withheld"], ""]
    if rec.get("all_pass"):
        return L + ["No recommendations: all checks passed.", ""]
    sel = {"script_default": "Selection: script default list", "llm_pick": "Selection: LLM picks (decision R1), checked by the script", "llm_agree": "Selection: LLM picks (decision R1) equal to the script default list, checked by the script"}
    L += [f"{sel.get(rec.get('selection'), 'Selection: script default list')} ({rec.get('reason')}).", ""]
    if not rec.get("shown"):
        L += ["No catalogue fix is available for the open item(s): " + ", ".join(rec["menu"]["uncovered"]) + ". See Sections 6 and 7.", ""]
    for n, r in enumerate(rec["shown"], 1):
        t = f"{r['item_id']} ({', '.join(r['tests'])})" if r["tests"] else r["item_id"]
        L += [f"{n}. **{t}**, {r['severity']}{' (not a fault; nothing has to be done)' if r['severity'] == 'information' else ''}, cause {r['cause_id']}", f"   - Fix ({r['fix_id']}): {r['text']}"]
        if r.get("choice_text"):
            L.append(f"   - Choice: {r['choice_text']}")
        L += [f"   - Source: {r['source']}", f"   - Origin: {r['origin']}"]
        if r.get("rationale"):
            L.append(f"   - LLM comment (written by the model, checked by the script): {r['rationale']}")
    rest = [it["item_id"] for it in rec["menu"]["items"] if it["item_id"] not in {r["item_id"] for r in rec["shown"]}]
    if rest:
        L += ["", "Further open items with catalogue fixes (not listed above): " + ", ".join(rest) + "."]
    if rec["menu"]["uncovered"] and rec["shown"]:
        L += ["", "Open items with no catalogue fix: " + ", ".join(rec["menu"]["uncovered"]) + "."]
    if rec.get("dropped"):
        L += ["", f"{len(rec['dropped'])} LLM pick(s) failed the script check and were dropped: " + "; ".join(f"{x['item_id']}: {x['reason']}" for x in rec["dropped"]) + "."]
    return L + [""]


# ================================================================== validation of an LLM pick
def _nums_blob(menu, data, extra=None):
    import diagnose as D
    nums = []
    D._flat([menu, [m.get("raw") for m in data.get("measurements") or []], [(w["text"]) for w in data.get("warnings") or []], data.get("summary"), data.get("diagnosis"), extra], nums)
    blob = json.dumps([menu, data.get("warnings"), data.get("diagnosis"), data.get("measurements"), extra], ensure_ascii=False, default=str)
    return nums, blob


def validate_pick(pick, menu, nums, blob, seen=()):
    """-> (ok, reason, normalized pick). Rejections: malformed, unknown_item, fix_not_in_menu, choice_not_in_menu, choice_not_allowed, duplicate, rationale_missing, rationale_language,
    rationale_no_item (must name the item id), rationale_no_cause (needs a cause/consequence word, commentcheck.CAUSE_STEMS), rationale_number (numbers and identifiers must be in the menu/data)."""
    import diagnose as D
    if not isinstance(pick, dict):
        return False, "malformed: a pick is not an object", None
    iid, fid, ch, why = pick.get("item_id"), pick.get("fix_id"), pick.get("choice"), pick.get("rationale")
    it = item_of(menu, iid) if isinstance(iid, str) else None
    if it is None:
        return False, f"unknown_item: {iid!r} is not an open item {[r['item_id'] for r in menu['items']]}", None
    fx = next((f for f in it["fixes"] if f["fix_id"] == fid), None)
    if fx is None:
        return False, f"fix_not_in_menu: {fid!r} is not a fix of {iid} {[f['fix_id'] for f in it['fixes']]}", None
    if ch in ("", "none", "null"):
        ch = None
    if isinstance(ch, bool) or isinstance(ch, (int, float)):
        ch = str(ch)
    ids = [c["id"] for c in fx["choices"]]
    if fx["choices"]:
        if ch is None:
            ch = fx["default_choice"]
        elif ch not in ids:
            try:   # '2.0' for the choice '2'
                ch = next(c["id"] for c in fx["choices"] if abs(float(c["value"]) - float(ch)) < 1e-9)
            except (ValueError, StopIteration):
                return False, f"choice_not_in_menu: {ch!r} is not one of {ids}", None
    elif ch is not None:
        return False, f"choice_not_allowed: fix {fid} has no choice", None
    if (it["cause_id"], fid) in seen:
        return False, "duplicate: the same fix for the same cause was picked twice", None
    if not isinstance(why, str) or not why.strip():
        return False, "rationale_missing", None
    if TURKISH.search(why):
        return False, "rationale_language: Turkish letters (the report is English)", None
    if len(why) > 320:
        return False, "rationale_number: longer than 320 characters", None
    own = {it["item_id"], *(it.get("same_cause_items") or [])}   # any id of a merged entry may be named
    if not CC.cited_ids(why, own) & own:
        return False, f"rationale_no_item: the rationale does not name {iid}", None
    if not CC.has_cause(why):
        return False, "rationale_no_cause: no cause or consequence word", None
    good, reason = D.numbers_ok(why, nums)
    if not good:
        return False, "rationale_number: " + reason, None
    for ident in re.findall(r"\b[A-Za-z_][A-Za-z0-9_.]*[0-9_][A-Za-z0-9_.]*\b", why):
        if ident not in blob:
            return False, f"rationale_number: identifier {ident} is not in the data", None
    return True, "", {"item_id": iid, "fix_id": fid, "choice": ch, "rationale": why.strip()}


# ================================================================== decision R1
R1_SYSTEM = ("You are the recommendation reviewer of tMAGE. The script built, for each open item of a circuit-measurement report, a list of fix candidates from its catalogue; every number in it is the script's. "
             "Pick at most 3 recommendations, most useful first, as JSON {\"picks\": [{\"item_id\": \"<id>\", \"fix_id\": \"<fix id of that item>\", \"choice\": \"<choice id or empty>\", \"rationale\": \"<one English sentence>\"}]}. "
             "item_id, fix_id and choice must come from evidence.skills.fix_candidates (the skill fix_candidates(item_id) returns the same). The rationale must name the item id (for example G1) and say why this fix helps "
             "(its cause or consequence) using only numbers and names in the evidence. FAIL items before warnings. Prefer picks for different items; give several fixes of one item only when it is the only open item. The script default is the first fix of each item: keep it unless an evidence field contradicts it. "
             "Never write a new number, never change a value the user gave, never propose a PDK change. Recommendations are advice; nothing is applied.")
R1_SCHEMA = {"type": "object", "properties": {"picks": {"type": "array", "maxItems": MAX_REC, "items": {"type": "object", "properties": {
    "item_id": {"type": "string"}, "fix_id": {"type": "string"}, "choice": {"type": "string"}, "rationale": {"type": "string", "maxLength": 300}},
    "required": ["item_id", "fix_id", "choice", "rationale"]}}}, "required": ["picks"]}


def _key(p):
    return (p["item_id"], p["fix_id"], p.get("choice"))


def decide_recommendations(dec, menu, data):
    """Decision R1. dec: decisions.Decider (None = decision field off). -> report section dict (script_section() shape plus the selection). The record goes to decisions.json."""
    import decisions as DC
    import skills as SK
    import llm
    if not menu["items"]:
        return script_section(menu, "no open item has a catalogue fix" if menu["uncovered"] else "all checks passed")
    if dec is None:
        return script_section(menu)
    t0 = time.time()
    dflt = default_list(menu)
    rows = [{"id": f"{p['item_id']}:{p['fix_id']}", "label": "script default", "values": {"choice": p["choice"]}, "default": True} for p in dflt]
    dflt_id = "+".join(f"{p['item_id']}:{p['fix_id']}" for p in dflt)
    base = {"decision": "R1", "label": "R1 recommendations", "question": "Which recommendations (at most 3, ordered) fit the open items best?", "evidence_keys": ["skills", "items"], "skill_calls": [], "lessons_offered": [],
            "tokens": {}, "checks": {}, "cites": [], "why": None, "llm_pick_id": None, "stop": False, "default_id": dflt_id, "menu_hash": DC.menu_hash(menu),
            "menu": [{"id": it["item_id"], "label": it["title"][:80], "values": {"fixes": [f["fix_id"] for f in it["fixes"]]}} for it in menu["items"]]}

    def finish(prov, reason, sec, final=None, pick=None, **kw):
        rec = dict(base, provenance=prov, reason=reason, final_id=final or dflt_id, pick_id=pick, seconds=round(time.time() - t0, 1), **kw)
        dec._note(f"decision R1: {prov} ({reason[:120]}) default={dflt_id} final={rec['final_id']}")
        dec._record(rec)
        return sec

    def fallback(prov, reason, dropped=()):
        sec = script_section(menu, reason)
        sec["dropped"] = list(dropped)
        return finish(prov, reason, sec)

    if not (dec.url and dec.model) and dec.chat is None:
        return fallback("script_default", "no LLM endpoint configured")
    why_mode = DC.mode_of(dec.run) if dec.run is not None else None
    if why_mode:
        return fallback("script_default", why_mode)
    dec.env.rec_menu = menu
    up = {}
    for it in menu["items"]:
        r = SK.call(dec.env, "fix_candidates", {"item_id": it["item_id"]})
        base["skill_calls"].append({"name": "fix_candidates", "args": {"item_id": it["item_id"]}, "ok": "error" not in r, "upfront": True})
        up[it["item_id"]] = {k: v for k, v in r.items() if k not in ("item_id", "source", "evidence")}
    sim = {}   # Part B memory: similar old runs per item (script-ranked, hold-out switches inside skills.similar_runs_result); empty results add nothing
    for it in menu["items"]:
        try:
            r = SK.similar_runs_result(dec.env, (it["tests"] or [None])[0], it["cause_id"])
        except Exception:   # noqa: BLE001  the memory never blocks the recommendations
            r = {"cases": []}
        if r.get("cases"):
            sim[it["item_id"]] = [{"case_id": c["case_id"], "line": c["line"]} for c in r["cases"]]
            base["skill_calls"].append({"name": "similar_runs", "args": {"check": (it["tests"] or [None])[0], "cause": it["cause_id"]}, "ok": True, "upfront": True})
    lessons = SK.retrieve(" ".join(it["title"] + " " + str(it["cause_id"]) for it in menu["items"]), dec.env.topology, dec.env.tech) if dec.use_lessons else []
    base["lessons_offered"] = [x["id"] for x in lessons]
    env_json = {"decision": "R1", "question": base["question"],
                "items": [{"item_id": it["item_id"], "same_cause_items": it.get("same_cause_items") or [], "severity": it["severity"], "tests": it["tests"], "cause_id": it["cause_id"], "problem": it["title"][:100], "evidence": it["evidence"]} for it in menu["items"]],
                "evidence": {"skills": dict({"fix_candidates": up}, **({"similar_runs": sim} if sim else {}))}, "lessons": lessons}
    if dec.brief_short:
        env_json["tech_brief_short"] = dec.brief_short
    user_msg = json.dumps(env_json, ensure_ascii=False, separators=(",", ":"), default=SK.rnd)
    est = DC.est_tokens(R1_SYSTEM + user_msg)
    npred = 700
    if est > DC.PROMPT_HARD_CAP or est + npred > DC.CTX_FRACTION * dec.num_ctx:
        return fallback("script_default", f"context budget: prompt ~{est} tokens (cap {DC.PROMPT_HARD_CAP}, 85 % of num_ctx {dec.num_ctx})")
    msgs = [{"role": "system", "content": R1_SYSTEM}, {"role": "user", "content": user_msg}]
    chat_fn = dec.chat or llm.chat_message
    try:
        r = chat_fn(dec.url, dec.model, msgs, tools=None, fmt=R1_SCHEMA, num_predict=npred, num_ctx=dec.num_ctx)
        base["tokens"] = {"prompt": r.get("prompt_tokens") or 0, "output": r.get("output_tokens") or 0}
        try:
            ans = llm.parse_json(r["text"])
        except Exception:   # one repair ask, as in decisions.decide
            r = chat_fn(dec.url, dec.model, msgs + [{"role": "user", "content": "Reply with the final JSON answer only."}], tools=None, fmt=R1_SCHEMA, num_predict=npred, num_ctx=dec.num_ctx)
            ans = llm.parse_json(r["text"])
    except Exception as e:   # noqa: BLE001
        return fallback("script_default", f"LLM unreachable or failed: {type(e).__name__}: {e}"[:200])
    picks = ans.get("picks") if isinstance(ans, dict) else None
    if not isinstance(picks, list):
        base["why"] = None
        return fallback("llm_rejected", "the answer has no list of picks")
    nums, blob = _nums_blob(menu, data, sim)
    good, dropped, seen = [], [], set()
    for p in picks:
        ok, reason, norm = validate_pick(p, menu, nums, blob, seen)
        if ok and len(good) >= MAX_REC:
            ok, reason = False, "limit: more than 3 valid picks"
        if ok:
            good.append(norm)
            seen.add((item_of(menu, norm["item_id"])["cause_id"], norm["fix_id"]))
        else:
            dropped.append({"item_id": str(p.get("item_id")) if isinstance(p, dict) else "?", "fix_id": str(p.get("fix_id")) if isinstance(p, dict) else "?", "reason": reason})
    base["cites"] = [f"{g['item_id']}:{g['fix_id']}" for g in good]
    base["why"] = " ".join(g["rationale"] for g in good)[:400] or None
    base["llm_pick_id"] = "+".join(f"{g['item_id']}:{g['fix_id']}" for g in good) or None
    base["checks"] = {"picks": len(picks), "valid": len(good), "rejected": dropped}
    if not good:
        return fallback("llm_rejected", "no pick passed the script check: " + (dropped[0]["reason"] if dropped else "empty answer"), dropped)
    shown = [shown_row(menu, g, "LLM pick (menu R1, verified by the script)", g["rationale"]) for g in good]
    same = [_key(g) for g in good] == [_key(p) for p in dflt]
    prov = "llm_agree" if same else "llm_pick"
    sec = {"menu": menu, "shown": shown, "selection": prov, "reason": f"{len(good)} of {len(picks)} pick(s) valid", "dropped": dropped, "all_pass": False}
    return finish(prov, f"{len(good)} valid pick(s)" + (f", {len(dropped)} dropped" if dropped else ""), sec, final="+".join(f"{g['item_id']}:{g['fix_id']}" for g in good), pick=base["llm_pick_id"])
