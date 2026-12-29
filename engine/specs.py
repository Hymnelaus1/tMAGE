"""User specifications and the deterministic pass / fail check (v5.3 item 3).

The user gives limits as a flat dict {key: number}; the key names the metric, the display unit and the direction (`_min` = at least, `_max` = at most):
  gain_db_min, ugf_mhz_min, pm_deg_min, bw_khz_min, cmrr_db_min, psrr_db_min, sr_vus_min, vos_mv_max, power_uw_max,
  noise_1k_nv_max (input-referred density at 1 kHz, nV/sqrt(Hz)), noise_hf_nv_max (density at the high spot frequency), noise_int_uv_max (integrated 1 Hz..100 kHz, uV rms),
  swing_v_min (peak-to-peak output swing, V).
Where it enters: job.json "specs" -> context.json "specs" (handoff.build_context), env TMAGE_SPECS (a JSON object) as a fallback for the runners, the web UI job body.

evaluate() compares each limit with the measured value: status "pass" / "fail" / "not measured", with the margin (value - limit for _min, limit - value for _max; positive = inside).
Pure arithmetic: the LLM never decides pass or fail and cannot change a row. An unknown key or a non-number value is listed as "invalid" with the reason.
"""
import json
import os

# key -> (code, label, display unit, scale display->SI, direction, where the value comes from, raw SI unit for formatting)
DEFS = {
    "gain_db_min": ("gain", "Gain", "dB", 1.0, "min", ("metrics", "gain"), "dB"),
    "ugf_mhz_min": ("ugf", "Unity-gain frequency", "MHz", 1e6, "min", ("metrics", "ugf"), "Hz"),
    "pm_deg_min": ("phase_margin", "Phase margin", "deg", 1.0, "min", ("metrics", "phase_margin"), "deg"),
    "bw_khz_min": ("bw", "Bandwidth", "kHz", 1e3, "min", ("metrics", "bw"), "Hz"),
    "cmrr_db_min": ("cmrr", "CMRR", "dB", 1.0, "min", ("metrics", "cmrr"), "dB"),
    "psrr_db_min": ("psrr", "PSRR", "dB", 1.0, "min", ("metrics", "psrr"), "dB"),
    "sr_vus_min": ("slewrate", "Slew rate (min edge)", "V/us", 1e6, "min", ("metrics", "slewrate"), "V/s"),
    "vos_mv_max": ("vos", "Input offset |vos|", "mV", 1e-3, "max", ("metrics", "vos"), "V"),
    "power_uw_max": ("power", "Power", "uW", 1e-6, "max", ("metrics", "power"), "W"),
    "noise_1k_nv_max": ("noise_f1", "Input noise density at 1 kHz", "nV/rtHz", 1e-9, "max", ("noise", "noise_f1"), "V/√Hz"),
    "noise_hf_nv_max": ("noise_f2", "Input noise density at the high spot frequency", "nV/rtHz", 1e-9, "max", ("noise", "noise_f2"), "V/√Hz"),
    "noise_int_uv_max": ("noise_int", "Integrated input noise (rms)", "uV", 1e-6, "max", ("noise", "noise_int"), "V"),
    "swing_v_min": ("swing", "Output swing (peak to peak)", "V", 1.0, "min", ("swing", "swing"), "V"),
}
TEST_OF = {"gain": "ac_loop", "ugf": "ac_loop", "phase_margin": "ac_loop", "bw": "ac_loop", "cmrr": "cmrr", "psrr": "psrr", "slewrate": "tran_slew", "vos": "offset",
           "power": "power_area", "noise_f1": "noise", "noise_f2": "noise", "noise_int": "noise", "swing": "swing"}
# fix-table cause id of a failed spec (engine/recommend.py FIX_TABLE)
CAUSE = {"gain": "spec_gain_low", "ugf": "spec_ugf_low", "phase_margin": "spec_pm_low", "bw": "spec_ugf_low", "cmrr": "spec_cmrr_low", "psrr": "spec_psrr_low",
         "slewrate": "spec_sr_low", "vos": "spec_offset_high", "power": "spec_power_high", "noise_f1": "spec_noise_high", "noise_f2": "spec_noise_high",
         "noise_int": "spec_noise_high", "swing": "spec_swing_low"}


def load(ctx, job=None):
    """The user's specs: context.json "specs", else job.json "specs", else env TMAGE_SPECS (JSON). -> dict (possibly empty)."""
    for src in (ctx or {}, job or {}):
        s = src.get("specs")
        if isinstance(s, dict) and s:
            return dict(s)
    env = os.environ.get("TMAGE_SPECS")
    if env:
        try:
            s = json.loads(env)
            return dict(s) if isinstance(s, dict) else {}
        except ValueError:
            return {}
    return {}


def _value(src, key, metrics, extras):
    if src == "metrics":
        v = metrics.get(key)
        return abs(v) if key == "vos" and v is not None else v
    ex = (extras or {}).get(src) or {}
    if ex.get("status") != "measured":
        return None
    return (ex.get("measures") or {}).get(key)


def _why(src, key, tests, extras):
    if src in ("noise", "swing"):
        ex = (extras or {}).get(src)
        return (ex or {}).get("reason") or ("the test was not run" if ex is None else "no value")
    t = (tests or {}).get(TEST_OF[key])
    if t is None:
        return "the test was not run"
    return "; ".join(t.get("errors") or [])[:160] or "no value in the test result"


def evaluate(specs, metrics, tests=None, extras=None):
    """-> {"rows": [...], "pass": n, "fail": n, "not_measured": n, "invalid": n}. Rows keep the order of DEFS (stable), invalid keys last."""
    rows, bad = [], []
    specs = specs or {}
    for key, (code, label, unit, scale, dirn, (src, mkey), raw_unit) in DEFS.items():
        if key not in specs:
            continue
        try:
            lim_disp = float(specs[key])
        except (TypeError, ValueError):
            bad.append((key, f"value {specs[key]!r} is not a number"))
            continue
        lim = lim_disp * scale
        v = _value(src, mkey, metrics or {}, extras)
        row = {"key": key, "code": code, "name": label, "test": TEST_OF[code], "direction": dirn, "limit": lim, "limit_display": lim_disp, "unit": unit, "raw_unit": raw_unit,
               "value": v, "cause_id": CAUSE[code]}
        if v is None:
            row.update(status="not measured", margin=None, reason=_why(src, mkey, tests, extras))
        else:
            margin = v - lim if dirn == "min" else lim - v
            row.update(status="pass" if margin >= 0 else "fail", margin=margin, reason=None)
            row["margin_pct"] = (margin / abs(lim) * 100.0) if lim else None
        if code == "vos":
            row["note"] = "systematic offset (no mismatch); the limit would apply to the random offset"
        if code == "power" and v is not None and (metrics or {}).get("power_bias_ext"):
            row["note"] = (f"compared with the circuit power (current through its own supply pins), not with the total of {metrics['power_total'] * 1e6:.4g} uW "
                           "that includes the external bias sources")
        rows.append(row)
    for key in specs:
        if key not in DEFS:
            bad.append((key, "unknown spec key (known: " + ", ".join(DEFS) + ")"))
    for n, r in enumerate(rows, 1):
        r["id"] = f"SP{n}"
    inv = [{"key": k, "reason": w} for k, w in bad]
    return {"rows": rows, "invalid": inv, "pass": sum(r["status"] == "pass" for r in rows), "fail": sum(r["status"] == "fail" for r in rows),
            "not_measured": sum(r["status"] == "not measured" for r in rows)}
