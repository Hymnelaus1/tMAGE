"""Measured-facts handoff between the analysis sessions (engine/sessions.py): run/handoff/handoff_<n>.json.

Only numbers parsed from HSPICE output (or values from the circuit card) are stored, each with the file it came from.
The model's own text never enters a handoff. Files are written once and never edited; every session appends a new one.
"""
import json
import time
from pathlib import Path

import methods as M
import sim


def fact(value, unit, source, how):
    if isinstance(value, float):
        value = float("%.6g" % value)
    return {"value": value, "unit": unit, "source": source, "how": how}


def _rel(wd, run, name):
    try:
        return str((Path(wd) / name).relative_to(run))
    except ValueError:
        return f"{Path(wd).name}/{name}"


def write(hdir, h):
    hdir = Path(hdir)
    hdir.mkdir(parents=True, exist_ok=True)
    f = hdir / f"handoff_{h['n']}.json"
    f.write_text(json.dumps(h, ensure_ascii=False, indent=1))
    return f


def init(pl, wd, hdir):
    """handoff_0: operating point, DC gain, input range and output swing, measured once before the sessions start."""
    card, subckt, run = pl.card, pl.circ["subckt"], pl.run
    p = M.resolve("ac_loop", {}, card)
    facts = {"icmr_lo": fact(card["icmr"][0], "V", "card.json", "input common-mode range of the circuit card"),
             "icmr_hi": fact(card["icmr"][1], "V", "card.json", "input common-mode range of the circuit card"),
             "vdd": fact(p["vdd"], "V", "card.json", "supply of the circuit card"),
             "cl": fact(p["cl"], "F", "card.json", "load capacitance of the spec (fixed, not model-controlled)")}
    notes = []
    try:  # operating point of one plain (no servo) copy
        body, meas = M.build_probe(card, subckt, p)
        (wd / "op0.sp").write_text(pl.assemble("ac_loop", body, meas))
        sim.run_hspice(wd, "op0.sp")
        vals = sim.read_measures(wd, "op0")
        lis = (wd / "op0.lis").read_text(errors="replace")
        src = _rel(wd, run, "op0.lis")
        if vals.get("ad_plain") is not None:
            facts["dc_gain_db"] = fact(vals["ad_plain"], "dB", src, ".meas ad_plain: vdb(out_d) at flo, plain copy without servo")
        out = M.op_nodes(lis).get("out_d")
        if out is not None:
            facts["dc_out_v"] = fact(out, "V", src, ".op node voltage out_d of the plain copy")
        try:
            from score_golden import parse_op
            ns = sorted({f"{k[1]}:{d.get('region')}" for k, d in parse_op(lis).items()
                         if str(k[0]).lower().endswith("xd") and str(d.get("region", "")).lower().startswith(("linear", "cutoff", "subth"))})[:6]
            facts["devices_not_saturated"] = fact(ns, "", src, "**** mosfets region column, copy xd")
        except Exception as e:  # the region table is a nice-to-have
            notes.append(f"region table not read: {e}")
    except Exception as e:
        notes.append(f"op0 failed: {e}")
    try:  # best-saturated operating point: vcm with the largest minimum (|vds| - |vdsat|) over all devices (small .dc sweep of vcm over the input range)
        devs = M.mos_devices(pl.deck_parts()[1])
        if devs:
            body, meas = M.build_sat_sweep(card, subckt, p, devs)
            (wd / "op0_sat.sp").write_text(pl.assemble("ac_loop", body, meas))
            sim.run_hspice(wd, "op0_sat.sp")
            vals = sim.read_measures(wd, "op0_sat")
            src = _rel(wd, run, "op0_sat.lis")
            crit = f"min over {len(devs)} devices of |vds| - |vdsat| (lv10) of the plain copy while vcm is swept {card['icmr'][0]}..{card['icmr'][1]} V in 0.01 V steps"
            if vals.get("vcm_sat") is not None and vals.get("mmax") is not None:
                facts["vcm_sat_best"] = fact(vals["vcm_sat"], "V", src, ".meas vcm_sat: vcm of the largest saturation margin; " + crit + ". Only a measured fact: the gain there is not measured, the suggested vcm stays the default")
                facts["sat_margin_best_v"] = fact(vals["mmax"], "V", src, ".meas mmax: largest minimum saturation margin; " + crit)
            if vals.get("m_card") is not None:
                facts["sat_margin_at_suggested_vcm_v"] = fact(vals["m_card"], "V", src, f".meas m_card: the same margin at the suggested vcm {p['vcm']:g} V")
            if vals.get("mmin") is not None:
                facts["sat_margin_worst_v"] = fact(vals["mmin"], "V", src, ".meas mmin: smallest margin over the swept range")
            if "vcm_sat_best" not in facts:
                notes.append("saturation sweep gave no vcm_sat_best (op0_sat.lis)")
        else:
            notes.append("no MOSFET lines found in the DUT: saturation sweep skipped")
    except Exception as e:
        notes.append(f"saturation sweep failed: {e}")
    try:  # output swing of the unity-gain follower for a 0 -> VDD input step
        body, meas = M.build_slew_rail(card, subckt, p, None)
        (wd / "op0_swing.sp").write_text(pl.assemble("tran_slew", body, meas))
        sim.run_hspice(wd, "op0_swing.sp")
        vals = sim.read_measures(wd, "op0_swing")
        src = _rel(wd, run, "op0_swing.lis")
        if vals.get("vout_lo") is not None and vals.get("vout_hi") is not None:
            facts["out_swing_lo"] = fact(vals["vout_lo"], "V", src, ".meas vout_lo: follower output for input 0 V")
            facts["out_swing_hi"] = fact(vals["vout_hi"], "V", src, ".meas vout_hi: follower output for input VDD")
    except Exception as e:
        notes.append(f"swing failed: {e}")
    h = {"n": 0, "after": "init", "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "facts": facts, "shared": {}, "sessions": [], "notes": notes}
    write(hdir, h)
    return h


def append(hdir, prev, session_id, facts, shared, session_rec):
    """handoff_<n+1>.json: the previous facts plus the new ones (new keys win), the shared values and the session record."""
    h = {"n": prev["n"] + 1, "after": session_id, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
         "facts": dict(prev.get("facts") or {}, **(facts or {})), "shared": shared if shared else dict(prev.get("shared") or {}),
         "sessions": list(prev.get("sessions") or []) + [session_rec], "notes": list(prev.get("notes") or [])}
    write(hdir, h)
    return h


def view(h):
    """Compact form for the prompt: value + unit (+ short source), shared values, which sessions ended on defaults."""
    out = {"facts": {k: {"value": v["value"], "unit": v["unit"], "from": Path(v["source"]).name} for k, v in (h.get("facts") or {}).items()}}
    if h.get("shared"):
        out["shared"] = {k: v for k, v in h["shared"].items() if k in ("vcm", "servo", "cl", "set_by")}
    out["sessions"] = [{"id": s["id"], "status": s["status"]} for s in h.get("sessions") or []]
    return out
