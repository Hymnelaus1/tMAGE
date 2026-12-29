"""D4 (class of a failed check): the script's cause -> class table, the message flag table and the evidence a deviation from the script default must rest on.

Rule (user decision 2026-12-22, fixes a-c): the LLM no longer translates a cause into a class. The script gives, for each ranked cause, its class (CAUSE_CLASS),
the regex default class (decisions.script_class) and whether the two agree. A class pick different from the script default is accepted only when the picked class
is supported by script evidence (top cause class or a message flag) AND the pick cites a class-bearing field of that evidence (deviation_check).
No table here has a book source: the cause ids come from engine/diagnose.py (their own sources are cited there), the cause -> class and flag -> class maps are deneysel.
"""
import re

# diagnose.py cause id -> D4 class. deneysel: no book source; the class names are the D4 menu of docs/62.
CAUSE_CLASS = {
    "sat_wrong_vcm": "structural_card",              # VCM outside the safe ICMR range: card/ICMR/VCM probe
    "vcm_outside_safe_range": "param_fixable",       # the user's VCM is outside the range; the script reruns at its own VCM
    "sat_headroom_limit": "real_circuit_property",   # best possible worst margin is still thin: the circuit has little headroom
    "sat_wrong_bias": "structural_pin_or_bias",
    "sat_step_level": "param_fixable",
    "sat_device_sizing": "real_circuit_property",
    "sat_thin_margin": "real_circuit_property",
    "systematic_offset_sizing": "real_circuit_property",   # M-26: same class as sat_device_sizing (a sizing cause)
    "slew_not_current_limited": "param_fixable",
    "slew_window_small": "param_fixable",
    "slew_window_too_narrow": "real_circuit_property",
    "slew_unstable": "real_circuit_property",
    "slew_feedthrough": "tool_limit_known",
    "servo_missing": "param_fixable",
    "ac_sign_no_gain": "structural_pin_or_bias",
    "ac_polarity_swapped": "structural_pin_or_bias",
    "ac_phase_wrap": "param_fixable",
    "no_valid_op": "structural_card",
}
# message flag -> (regex, classes the flag supports). deneysel; first column is the field name the LLM cites. A flag is a finer, additive reading of the message,
# it does not replace the regex default class: it only makes a deviation from the default admissible.
MESSAGE_FLAGS = (
    ("negative_margin", r"margin -\d+ mV", ("real_circuit_property",)),
    ("operating_point_vcm_named", r"operating point at VCM|no VCM saturates|pin-role confidence", ("structural_card",)),
    ("psp_table_contradiction", r"says Saturation|second PSP|official .* Operation Point", ("tool_limit_known",)),
    ("physically_impossible_value", r"faster than physically|spike or wrong node|below 0\.\d+ V for a", ("tool_limit_known",)),
    ("input_pair_not_switched", r"not fully switched|off-side device|not slew-limited", ("real_circuit_property", "param_fixable")),
    ("step_not_current_limited", r"the step is not current-limited|plateau check|outside the allowed", ("param_fixable",)),
    ("pin_role_error", r"source of a PMOS diode|ibias pin|bias pin|gate and drain on that pin|no bias|bias_current", ("structural_pin_or_bias",)),
    ("card_probe_missing", r"not derived|appears twice|margin unavailable|no input pair|dummy|multi-finger", ("structural_card",)),
    ("model_name_error", r"not found for the element|model/subckt|Definition of model|detect_tech|inner MOSFET name", ("structural_tech",)),
)
# class-bearing fields (last path segment) a cite must name to count as evidence for a deviation
EVIDENCE_FIELDS = ("script_class", "regex_default_class", "message_flags", "flag", "supports", "top_cause", "top_cause_class", "cause_class", "class", "agree", "class_support", "class_by_cause", "ranking")
EVIDENCE_KEYS = ("script_class", "message_flags", "top_cause_class", "class_support", "class_by_cause")   # keys of the D4 envelope evidence


def flags(message):
    return [{"flag": f, "supports": list(cl)} for f, rx, cl in MESSAGE_FLAGS if re.search(rx, message or "", re.I)]


def evidence(message, regex_class, ranking=()):
    """-> dict of script evidence. ranking: [cause ids] in the script's order (empty when no run data). All values come from the tables above."""
    by_cause = [{"cause": c, "class": CAUSE_CLASS.get(c)} for c in ranking]
    top = by_cause[0] if by_cause else None
    fl = flags(message)
    support = []
    if top and top["class"]:
        support.append(top["class"])
    for f in fl:
        support += [c for c in f["supports"] if c not in support]
    out = {"script_class": regex_class, "message_flags": fl, "class_support": support}
    if top:
        out.update(top_cause=top["cause"], top_cause_class=top["class"], class_by_cause=by_cause, agree=top["class"] == regex_class)
    return out


def deviation_check(pick, default, cites, ev):
    """-> (ok, reason). A pick different from the script default needs a cite of a class-bearing evidence field AND the picked class in the script's support set."""
    if pick == default:
        return True, ""
    cited = False
    for c in cites or []:
        if c.startswith("evidence."):
            cited |= c[9:].split(".")[0] in EVIDENCE_KEYS
        elif c.startswith("diagnose_rank."):
            cited |= c.rsplit(".", 1)[-1] in EVIDENCE_FIELDS or c.split(".")[1] in EVIDENCE_FIELDS
    if cited and pick in (ev.get("class_support") or []):
        return True, ""
    return False, "no contradicting evidence for the deviation"
