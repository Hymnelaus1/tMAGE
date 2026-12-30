"""Circuit card for a USER netlist in agent mode (detdecks = agent, no golden card).

engine/cardgen.py infers the pin roles from the structure and checks them in HSPICE (bias search, input-range sweep, AC
polarity check). This module decides whether that card is trustworthy enough to run the measurement methods on it, and adds
the textbook device roles of a one-stage mirror-load differential amplifier. It never guesses: an uncertain card stops the run
with the reasons. No golden number is involved.
"""
import json
import os
import sys
import re
from pathlib import Path

import cardgen
import tech as techmod
import methods as M
import topo as T

MIN_CONFIDENCE, MIN_ICMR_V = 0.65, 0.10
# Telescopic cascode: the input common-mode range is intrinsically narrow, Vin,CM "must be controlled tightly" (Razavi, Design of Analog CMOS ICs 2e Sec. 9.2 p.351);
# a hand design of the SAED90 T1 has 0.05 V at the 50 mV margin rule. The smallest accepted width is 4 sweep steps of 0.01 V: deneysel (no book value). Citation: Razavi 2e Sec. 9.2 p.351 Fig. 9.8: "Thus, Vin,CM (and Vb1 and Vb2) must be controlled tightly, a serious issue." (supports "narrow", not the 0.04 V floor).
MIN_ICMR_V_TEL = 0.04


class CardError(RuntimeError):
    pass


def _num(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def _param(ctx, key):
    for a in ctx.get("analyses", []):
        v = _num((a.get("params") or {}).get(key))
        if v is not None:
            return v
    return None


def textbook_roles(card):
    """Device roles of the 5T one-stage amplifier from the device list; None when the structure is anything else."""
    devs = (card.get("auto") or {}).get("devices") or []
    pins = {r: p.lower() for p, r in card["roles"].items()}
    out, inputs = pins.get("output"), {pins.get("input_pos"), pins.get("input_neg")}
    rails = {pins.get("supply_pos"), pins.get("supply_neg"), "0"}
    pair = [d for d in devs if d["g"] in inputs and d["s"] not in rails]
    if len(pair) != 2 or pair[0]["s"] != pair[1]["s"] or pair[0]["type"] != pair[1]["type"] or pair[0]["g"] == pair[1]["g"]:
        return None
    on_out = [d for d in pair if d["d"] == out]
    other = [d for d in pair if d["d"] != out]
    if len(on_out) != 1 or len(other) != 1:
        return None
    n1, tail_node = other[0]["d"], pair[0]["s"]
    ptype = pair[0]["type"]
    diode = [d for d in devs if d["type"] != ptype and d["d"] == n1 and d["g"] == n1 and d["s"] in rails]
    load = [d for d in devs if d["type"] != ptype and d["d"] == out and d["g"] == n1 and d["s"] in rails]
    tail = [d for d in devs if d["d"] == tail_node and d["s"] in rails]
    ref = 1 if "bias_current" in card["roles"].values() else 0
    if not (len(diode) == len(load) == len(tail) == 1) or len(devs) != 5 + ref:
        return None
    return {"type": "ota5t", "pair_out": on_out[0]["name"], "load_out": load[0]["name"], "load_diode": diode[0]["name"],
            "tail": tail[0]["name"], "psrr_equals_ad": ptype == "n", "ref_branch": bool(ref)}


def reject_reasons(card, accept_unsaturated=False):
    """Reasons to refuse the card. accept_unsaturated (v5.2, the user's explicit choice in the pin map): a "no VCM saturates all signal-path MOSFETs" question is not a
    reason; the run continues at the best VCM and says so (card["unsaturated_warning"]). Default False: ICMR is defined as the range where every device
    stays saturated (A&H 2e Sec. 5.2 p.186), so a design with no such VCM is stopped unless the user accepts it."""
    why = []
    auto = card.get("auto") or {}
    other = None if "output_neg" in card.get("roles", {}).values() else T.fd_second_output(card)
    if other:   # v5.8 WP1 (M-90): a half-circuit number would be 6 dB low and read at the wrong crossover
        return [FD_REFUSAL % (next((p for p, r in card["roles"].items() if r == "output"), "?"), other)]
    fd = auto.get("fd") or {}
    if fd.get("cm_at_rail"):
        why.append("fully differential circuit without a working common-mode feedback: with the differential output held at 0 the output common mode is %.3g V, at a supply rail. "
                   "tMAGE adds no test-bench CMFB; the circuit must carry its own" % fd["vocm"])
    # M-142: refused on every path - a regenerative stage (cross-coupled pair not out-weighed by diode loads, topo.cross_coupled) is a latch / comparator, not an
    # amplifier; open-loop numbers at a balanced DC point would be meaningless. deneysel
    reg = [c for c in T.cross_coupled(card) if c["regenerative"]]
    if reg:
        why.append("regenerative cross-coupled pair on the signal path (%s): positive feedback not out-weighed by diode loads, a latch or comparator stage is not "
                   "measured as an amplifier" % ", ".join("/".join(c["devices"]) for c in reg))
    topo = str(card.get("topology", ""))
    general = topo.startswith("auto:OTA_")   # pair found, structure not identified: measured only on evidence (general_path_reasons)
    if general:
        why.extend(general_path_reasons(card, accept_unsaturated))
    elif not topo.startswith(("auto:single_stage_OTA", "auto:two_stage_OTA", "auto:folded_cascode_OTA", "auto:symmetrical_OTA", "auto:telescopic_cascode_OTA")):
        why.append("topology '%s' is not a single-ended differential amplifier (one stage, two stage, symmetrical, telescopic or folded cascode)" % topo)
    conf = (auto.get("confidence") or {}).get("overall", 0)
    if conf < MIN_CONFIDENCE:
        why.append("pin-role confidence %.2f is below %.2f" % (conf, MIN_CONFIDENCE))
    for q in auto.get("open_questions", []):
        if "no VCM saturates" in q and accept_unsaturated:
            card["unsaturated_warning"] = q
        elif "inconclusive" in q or "no VCM saturates" in q or "contradicts" in q:
            why.append("open question: " + q)
    ic = card.get("icmr")
    min_icmr = MIN_ICMR_V_TEL if topo.startswith("auto:telescopic_cascode_OTA") else MIN_ICMR_V
    if not ic:
        why.append("no usable input common-mode range (%s)" % ic)
    elif ic[1] - ic[0] < min_icmr - 1e-9:
        if auto.get("vcm_source") == "user":
            # v5.6 (deneysel, planner decision): a VCM the user gave wins; a narrow ICMR is a property of the design (A&H 2e Sec. 5.2 p.186: ICMR is the range
            # where all devices stay saturated, it can be small), so the amplifier is measured at the user's VCM and the report warns (methods.vcm_user_warning)
            card["narrow_icmr_warning"] = "input common-mode range %.3f-%.3f V is narrower than %.2f V; measured at the user's VCM %s V" % (
                ic[0], ic[1], min_icmr, (card.get("bias") or {}).get("vcm"))
        else:
            why.append("no usable input common-mode range (%s)" % ic)
    ok, msg = M.applicable(card)
    if not ok:
        why.append(msg)
    vc = auto.get("vcm_check") or {}
    if general and not why:
        card["topology_unidentified"] = dict(reason=GENERAL_REASON, withheld=GENERAL_WITHHELD)
        if auto.get("triode_devices_at_vcm"):   # only reachable with accept_unsaturated
            card["vcm_unsaturated_warning"] = "at VCM %s V the signal-path device(s) %s are not saturated (accepted by the user)" % (
                (card.get("bias") or {}).get("vcm"), ", ".join(auto["triode_devices_at_vcm"]))
    if vc.get("signal_devices_not_saturated") and not why:   # M-142: never silent. A recognised circuit is still measured (the VCM is the user's), with this warning
        card["vcm_unsaturated_warning"] = "at the user's VCM %s V the signal-path device(s) %s are not saturated" % (
            vc.get("vcm"), ", ".join(vc["signal_devices_not_saturated"]))
    return why


GENERAL_REASON = ["pin roles from the pin map / confidence at or above the threshold", "DC servo VCM sweep converged over the reported range and contains the VCM",
                  "every signal-path device saturated at that VCM", "AC sign check confirms the input polarity",
                  "fully differential: common mode off the rails and both outputs declared (single-ended: one output)", "no cross-coupled pair on the signal path"]
GENERAL_WITHHELD = ["slew current-limit verdict", "step search bound to a topology type", "textbook predictions (poles, noise, first-order estimates)",
                    "topology recommendations"]


def general_path_reasons(card, accept_unsaturated=False):
    """v5.9 (runs/v59_topo/ANALYSIS.md 3(b); deneysel, no book criterion): why a circuit whose topology is not identified may NOT be measured; [] when all the
    evidence is there. Pin-role confidence (condition 1) and the fully differential rules (condition 5) are reject_reasons' own checks."""
    why, auto = [], card.get("auto") or {}
    head = "topology not identified, and "
    vcm = (card.get("bias") or {}).get("vcm")
    sv = auto.get("servo")
    if not sv or sv["how"] != "DC servo":
        why.append(head + "the DC servo sweep of the common-mode range could not be simulated")
    elif vcm is None or not sv["ok"] and not accept_unsaturated:
        why.append(head + "the DC servo sweep has no VCM with every signal-path device saturated")
    elif sv["range_ends_at_cut"] or (sv["cut_at_V"] is not None and vcm > sv["cut_at_V"]):
        why.append(head + "the DC servo sweep stopped at %.2f V (no convergence) inside the range or below the VCM" % sv["cut_at_V"])
    elif sv["ok"] and not sv["lo"] - 0.01 <= vcm <= sv["hi"] + 0.01 and not accept_unsaturated:
        why.append(head + "the VCM %s V is outside the range %.2f-%.2f V of the DC servo sweep, so signal-path devices are not saturated" % (vcm, sv["lo"], sv["hi"]))
    if auto.get("triode_devices_at_vcm") and not accept_unsaturated:
        why.append(head + "signal-path device(s) %s are not saturated at VCM %s V (only accept_unsaturated overrides)" % (", ".join(auto["triode_devices_at_vcm"]), vcm))
    if (auto.get("ac_sign_check") or {}).get("verdict") != "confirmed":
        why.append(head + "the AC sign check does not confirm the input polarity")
    if "output_neg" in (card.get("roles") or {}).values() and (auto.get("fd") or {}).get("vocm") is None:
        why.append(head + "the output common mode of the fully differential circuit could not be measured")
    cross = T.cross_coupled(card)
    if cross:
        why.append(head + "there is a cross-coupled pair on the signal path (%s)" % ", ".join("/".join(c["devices"]) for c in cross))
    return why


_NO_MODEL_RE = re.compile(r'Definition of model/subckt "([^"]+)" is not found')


def missing_models_note(work):
    """M-157: the refusal names a model HSPICE could not find first ('' when there is none). Read from the listings of this card build; text only."""
    names = set()
    for f in Path(work).rglob("*.lis"):
        names.update(_NO_MODEL_RE.findall(f.read_text(errors="ignore")))
    if not names:
        return ""
    return ("Problem: HSPICE found no model or sub-circuit %s used by the netlist, so no simulation ran; the reasons below follow from that. | Cause: neither the netlist "
            "nor the selected technology record defines it. | Options: (a) select the technology whose models the netlist uses, (b) include the model cards in the "
            "netlist, (c) rename the models to ones the selected technology has. || " % ", ".join("'%s'" % n for n in sorted(names)))


FD_REFUSAL = ("Problem: the circuit is fully differential (structure: '%s' and '%s' are mirror images under a swap of the inputs) but only one output is given. | "
              "Cause: one output against a differential drive is a half circuit: gain 6 dB below Ad, unity-gain frequency and phase margin read at the wrong point. | "
              "Options: (a) give vout_n in the pin map (the second output must be a port of the .subckt; do not load it yourself, tMAGE puts C_L on both outputs); "
              "(b) wrap the circuit with your own differential-to-single-ended stage and give that output as vout; (c) measure it with your own differential testbench.")


# canonical pin names shown in the UI (same as the DA lab) -> card roles
PIN_ROLES = {"vinp": "input_pos", "vinn": "input_neg", "vout": "output", "vdd": "supply_pos", "vss": "supply_neg",
             "vout_n": "output_neg",   # v5.8 WP1: second output of a fully differential circuit (optional)
             "vbias": "bias_voltage", "ibias": "bias_current"}
_BIAS_RE = re.compile(r"^(vbias|ibias)(\d*)$")   # vbias, vbias2 ... vbiasN, ibias, ibias2 ... (any number of bias pins, lane B)


def _role_of(k):
    m = _BIAS_RE.match(k)
    return None if not m else ("bias_voltage" if m.group(1) == "vbias" else "bias_current")


def _vkey(k):   # "vbias" -> "vbias_v", "vbias4" -> "vbias4_v"
    return k + "_v"
REQUIRED = ("vinp", "vinn", "vout", "vdd")   # M-13: vss is optional; none, 0 or gnd means the negative supply is ground (node 0)
GROUND_NAMES = ("0", "gnd", "gnd!")           # names that mean node 0 (same set as cardgen._dnode)


def user_roles(pin_map, ports):
    """{canonical: netlist pin} entered by the user -> {netlist pin: role}; every port must be used exactly once."""
    pins = (pin_map or {}).get("pins") or {}
    used = {k: str(v).strip().lower() for k, v in pins.items() if str(v).strip()}
    if not used:
        return None
    low = [p.lower() for p in ports]
    if used.get("vss") in GROUND_NAMES and used["vss"] not in low:   # M-13: "0"/"gnd" entered and no such port: vss is ground, no pin, no source
        used.pop("vss")
    bad = [f"unknown role '{k}'" for k in used if k not in PIN_ROLES and not _role_of(k)]
    bad += [f"'{v}' is not a port of the sub-circuit" for v in used.values() if v not in low]
    bad += [f"no pin entered for {k}" for k in REQUIRED if k not in used]
    bad += [f"pin '{v}' entered more than once" for v in set(used.values()) if list(used.values()).count(v) > 1]
    bad += [f"port '{p}' has no role" for p in low if p not in used.values()]
    if bad:
        raise CardError("pin map: " + " | ".join(bad[:5]))
    return {v: (PIN_ROLES.get(k) or _role_of(k)) for k, v in used.items()}


def _ibias_user(pin_map):
    """Bias current (uA) the user gave, or None. The engine drives every bias-current pin with ONE value; a given value that cannot be used stops the run, it is
    never dropped silently (M-158)."""
    pm = pin_map or {}
    ub, pins = pm.get("bias") or {}, pm.get("pins") or {}
    ikeys = sorted(k for k in pins if re.match(r"^ibias\d*$", k) and str(pins.get(k) or "").strip())
    named = {k: _num(ub.get(k + "_ua")) for k in ikeys if _num(ub.get(k + "_ua"))}
    if len(ikeys) <= 1:
        return next(iter(named.values()), None) or _num(ub.get("ibias_ua"))
    if set(named) <= {"ibias"}:   # one value for all pins, as before
        return _num(ub.get("ibias_ua"))
    if len(named) == len(ikeys) and len(set(named.values())) == 1:
        return next(iter(named.values()))
    raise CardError("Problem: the bias currents %s were given for %d current pins. | Cause: tMAGE drives every bias-current pin with one common value. | "
                    "Options: (a) give one value as ibias_ua for all pins; (b) put the other current sources inside the netlist and give one pin." % (
                        ", ".join("%s = %g uA" % kv for kv in sorted(named.items())), len(ikeys)))


def _vbias_user(pin_map):
    """{netlist pin: volts} for the bias-voltage pins that have a value; pins without a value are searched.
    A map with only the single 'vbias' pin keeps the old {"*": v} form."""
    pm = pin_map or {}
    ub, pins = pm.get("bias") or {}, pm.get("pins") or {}
    vkeys = [k for k in pins if re.match(r"^vbias\d*$", k)]
    if len(vkeys) <= 1 and not any(k in pins for k in ("vbias2", "vbias3")):   # M-158: the value under the pin's own name (vbias1 -> vbias1_v) counts too
        v = (_num(ub.get(_vkey(vkeys[0]))) if vkeys else None) or _num(ub.get("vbias_v"))
        return {"*": v} if v else None
    out = {}
    for pk in sorted(vkeys, key=lambda k: int(k[5:] or 1)):
        vk = _vkey(pk)
        v, pin = _num(ub.get(vk)), str(pins.get(pk) or "").strip().lower()
        if v and pin:
            out[pin] = v
    return out or None


def user_vcm(pin_map, job_vcm=None):
    """The VCM (volts) the user gave: pin_map["vcm_v"], else job["vcm_v"]; None when empty. Never guessed."""
    for v in ((pin_map or {}).get("vcm_v"), job_vcm):
        try:
            if v is not None and str(v).strip() != "":
                return float(v)
        except (TypeError, ValueError):
            raise CardError("pin map: VCM '%s' is not a number (volts)" % v)
    return None


def vss_is_ground(card):
    """M-13: True when the card has no negative-supply pin, or that pin is named 0/gnd (node 0): vss = 0 V and no vss source is written."""
    neg = [p for p, r in card["roles"].items() if r == "supply_neg"]
    return not neg or all(p.lower() in GROUND_NAMES for p in neg)


ALLOW_VCM_PROMPT = False   # v5.7: only engine/pipeline.py run as a program sets it; in-process drivers (regress, held-out, benches) never ask


def vcm_prompt_on():
    """True when the designer may be asked for the VCM: CLI entry, a terminal on stdin and stdout, and TMAGE_NONINTERACTIVE not set to 1."""
    try:
        return bool(ALLOW_VCM_PROMPT and os.environ.get("TMAGE_NONINTERACTIVE") != "1" and sys.stdin.isatty() and sys.stdout.isatty())
    except (AttributeError, ValueError):
        return False


def vcm_asker(lg, state, vss, vdd):
    """cardgen.VCM_ASKER: asks once; state["skipped"] = True when the run is not interactive (the script value is used)."""
    def ask(mid, icmr, label="script_icmr_mid"):
        what = "ICMR midpoint" if label == "script_icmr_mid" else "script pick in the ICMR"
        if not vcm_prompt_on():
            state["skipped"] = True
            lg.info("vcm_prompt_skipped: non-interactive run, VCM %.3f V (%s, deneysel)" % (mid, what), stage="spec")
            return None
        if "answer" not in state:
            try:
                text = input("Designer VCM? [Enter = %s %.3f V, deneysel] " % (what, mid)).strip().replace(",", ".")
            except EOFError:
                text = ""
            v = None
            if text:
                try:
                    v = float(text.rstrip("Vv "))
                except ValueError:
                    v = None
                if v is None or not vss <= v <= vdd:
                    lg.warn("autocard: VCM '%s' is not a number between %g and %g V; the script value %.3f V is used" % (text, vss, vdd, mid), stage="spec")
                    v = None
            state["answer"] = v
        return state["answer"]
    return ask


def user_temp(pin_map, job_temp=None):
    """M-12: the temperature (degC) the user gave: pin_map["temp_c"], else job["temp_c"]; None when empty (the record's temp_nom is used).
    Outside -55..150 C (engine/docconds.py RANGES) it is refused with a Problem / Cause / Options message."""
    try:
        return techmod.user_temp((pin_map or {}).get("temp_c"), job_temp)
    except techmod.TechError as e:
        raise CardError(str(e))


def tb_vcm_reader(files, state, lg, vss, vdd, run_dir, ctx):
    """v5.8: cardgen.VCM_FROM_TB. files: {"designer_tb"|"spec": path or inline text} from the job; parsed by the script (engine/vcmsrc.py), never the LLM."""
    import vcmsrc
    orig = (ctx.get("circuit") or {}).get("path")
    loaded = []
    for field in ("designer_tb", "spec"):
        if files.get(field):
            try:
                loaded.append((field,) + vcmsrc.load(files[field], [run_dir, os.path.dirname(orig) if orig else None]))
            except OSError:
                raise CardError("job field %s: file '%s' not found" % (field, files[field]))

    def read(pos_pin, ports, subckt):
        if "hit" not in state:
            state["hit"] = None
            for field, name, text in loaded:
                got = vcmsrc.parse_vcm(text, pos_pin, ports, subckt)
                if not got:
                    lg.warn("autocard: no VCM found in %s (%s)" % (field, name), stage="spec")
                elif not vss <= got["value"] <= vdd:
                    lg.warn("autocard: VCM %g V of %s (%s, %s) is outside %g..%g V and is ignored" % (got["value"], field, name, got["text"], vss, vdd), stage="spec")
                else:
                    state["hit"] = dict(got, field=field, file=name)
                    lg.info("autocard: VCM %g V read from %s %s (%s): %s" % (got["value"], field, name, got["how"], got["text"]), stage="spec")
                    break
        return state["hit"]["value"] if state["hit"] else None
    return read


def build(ctx, run_dir, lg, pin_map=None, job_vcm=None, job_temp=None, job_files=None):
    run_dir = Path(run_dir)
    tech = ctx.get("technology") or {}
    try:
        rec = techmod.require(tech.get("id"))
        corner = (tech.get("corners") or ["TT"])[0]
        if not techmod.lib_lines(rec, corner, tech.get("pdk") or None):
            raise techmod.TechError("technology '%s' has no library line for corner '%s' (config/tech/%s.json lib_lines)" % (rec["id"], corner, rec["id"]))
        dut_text = (run_dir / "circuit.sp").read_text(errors="replace") if (run_dir / "circuit.sp").exists() else ""
        orig = (ctx.get("circuit") or {}).get("path")   # relative model files of the netlist are next to the user's original
        techmod.check_record_devices(rec, dut_text, [run_dir] + ([os.path.dirname(orig)] if orig else []))
        vdd, vdd_source = techmod.default_vdd(rec, dut_text, _num(tech.get("vdd")))
        vss = techmod.vss_of(rec, tech.get("vss"))   # R1: the user's VSS, else the technology record's (0 is valid)
    except techmod.TechError as e:
        raise CardError(str(e))
    wd = run_dir / "work" / "autocard"
    wd.mkdir(parents=True, exist_ok=True)
    cl = _param(ctx, "cl")
    ub = (pin_map or {}).get("bias") or {}       # values the user typed next to the pin map
    ibias = _ibias_user(pin_map) or _param(ctx, "ibias")   # uA; None -> cardgen searches it
    vbias_user = _vbias_user(pin_map)
    temp_user = user_temp(pin_map, job_temp)
    lg.info("autocard: reading pin roles from the netlist and checking them in HSPICE (1-2 min)", stage="spec")
    roles = user_roles(pin_map, (ctx.get("circuit") or {}).get("ports") or [])
    if roles:
        (run_dir / "pin_map.json").write_text(json.dumps(pin_map, ensure_ascii=False, indent=1))
        lg.info("autocard: pin roles from the user's pin map (pin_map.json), checked in HSPICE", stage="spec")
    dec = None
    vcm_state = {}
    tb_state = {}
    try:
        if os.environ.get("TMAGE_DECISIONS") == "1" or (ctx.get("llm") or {}).get("decisions"):   # off: the module is not even imported
            import decisions
            dec = decisions.for_ctx(ctx, run_dir, lg, card={"roles": roles or {}, "bias_source": {}})
        if dec is not None:   # decision field D2: the LLM may pick among the script's bias candidates for pins the user did not give
            cardgen.BIAS_DECIDER = decisions.bias_decider(dec, lg)
            if not roles:   # N1 (docs/71): only when the user gave no pin map
                cardgen.N1_DECIDER = decisions.n1_decider(dec, lg)
        cardgen.VCM_ASKER = vcm_asker(lg, vcm_state, vss, vdd)
        if job_files and user_vcm(pin_map, job_vcm) is None:   # priority: user_given > testbench > script_icmr_*
            cardgen.VCM_FROM_TB = tb_vcm_reader(job_files, tb_state, lg, vss, vdd, run_dir, ctx)
        card = cardgen.generate_card(str(run_dir / "circuit.sp"), subckt=(ctx.get("circuit") or {}).get("subckt"), user_roles=roles,
                                 vdd=vdd, vss=vss, tech_rec=rec, corner=corner, pdk=tech.get("pdk") or None, cl=cl * 1e-12 if cl else 1e-12,
                                     ibias=ibias * 1e-6 if ibias else None, card_id="AUTO", work=str(wd), out_dir=str(wd),
                                     vbias_user=vbias_user, vcm_user=user_vcm(pin_map, job_vcm), temp=temp_user)
    except ValueError as e:
        raise CardError(str(e))
    finally:
        cardgen.BIAS_DECIDER = None
        cardgen.N1_DECIDER = None
        cardgen.VCM_ASKER = None
        cardgen.VCM_FROM_TB = None
    if vcm_state.get("skipped"):
        card["vcm_prompt_skipped"] = True
    if card.get("vcm_source") == "user_given" and (pin_map or {}).get("vcm_from") == "testbench" and str((pin_map or {}).get("vcm_v") or "").strip():
        card["vcm_source"] = "testbench"
    if tb_state.get("hit") and card.get("vcm_source") == "user_given":
        card["vcm_source"] = "testbench"
        card["vcm_tb"] = tb_state["hit"]
    card["vss_ground"] = vss_is_ground(card)   # M-13
    card["vdd_source"] = vdd_source   # R1: where VDD came from (report input table)
    devs = (card.get("auto") or {}).get("devices") or []
    for pin, role in card["roles"].items():
        if role == "bias_current":
            d = [x for x in devs if x["g"] == pin.lower() and x["d"] == pin.lower()]
            if d:  # an NMOS diode needs the current pushed into the pin, a PMOS diode needs it pulled out
                card["bias_current_dir"] = "source" if d[0]["type"] == "n" else "sink"
            if card.get("bias_current_dirs", {}).get(pin):   # M-22: per-pin direction from the card search (pins behind a series resistor, several current pins)
                card["bias_current_dir"] = card["bias_current_dirs"][pin]
    accept_unsat = str((pin_map or {}).get("accept_unsaturated", "")).strip().lower() in ("1", "true", "yes")
    why = reject_reasons(card, accept_unsat)
    if card.get("vcm_unsaturated_warning"):
        lg.warn("autocard: WARNING " + card["vcm_unsaturated_warning"] + "; the numbers are for a bias point outside the normal operating region", stage="spec")
    if card.get("unsaturated_warning"):
        lg.warn("autocard: continuing at the best VCM although " + card["unsaturated_warning"] + " (the user chose accept_unsaturated)", stage="spec")
    summary = "roles " + ", ".join(f"{p}={r}" for p, r in card["roles"].items()) + f"; ICMR {card.get('icmr')}, VCM {card['bias'].get('vcm')} ({(card.get('auto') or {}).get('vcm_source')})"
    bsrc = card.get("bias_source") or {}
    if bsrc:
        b = card["bias"]
        summary += "; bias " + ", ".join(f"{p}={'%g uA' % (M.ibias_of(card, p) * 1e6) if card['roles'].get(p) == 'bias_current' and isinstance(M.ibias_of(card, p), float) else b.get('vbias')} ({src})"
                                       for p, src in bsrc.items())
    if why:
        raise CardError("autocard: " + missing_models_note(wd) + "the netlist could not be understood reliably, nothing was measured. " + " | ".join(why[:4]) + " | found: " + summary)
    t = textbook_roles(card) if str(card["topology"]).startswith("auto:single_stage") else None
    if t:
        card["textbook"] = t
    card["agent"] = True
    card["metrics"] = {}
    lg.info(f"autocard: {card['topology']} · {summary} · textbook check: {'one-stage formulas' if t else 'none for this topology'}", stage="spec")
    return card
