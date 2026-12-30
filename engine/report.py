"""Report (docs/67): report_data.json is built from the run state, report.md is rendered from it by a deterministic template.
Every number, unit, threshold, status, cause text, option and observation sentence comes from the script. The LLM only writes the comment fields
(section 10 and the 'LLM yorumu' column); each sentence passes the docs/62 (b) check 2 against report_data.json, failed sentences are dropped and counted.
Same data -> same bytes. Values are formatted with SI prefixes; raw values stay in report_data.json (full precision, SI base units)."""
import json
import re
from pathlib import Path

from timescale import SR_BOUND  # R24: one slew-ratio band (= methods.SR_BOUND)

SYSTEM_LABEL = "LLM not used"
TEST_ORDER = ("ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area")
STATUS_TR = {"not_run": "Not applied", "measured": "Measured", "failed": "Failed", "unmeasurable": "Unmeasurable (N)", "missing": "Missing", "measured_warn": "Measured-warning"}
MAIN_METRIC = {"ac_loop": "gain", "cmrr": "cmrr", "psrr": "psrr", "tran_slew": "slewrate", "offset": "vos", "power_area": "power"}
# (code, name, unit, method/source text). Order of section 4.
METRICS = (("gain", "Gain", "dB", "ac_loop; .ac, low-frequency gain"), ("ugf", "Unity-gain frequency", "Hz", "ac_loop; .ac, 0 dB crossing"),
           ("phase_margin", "Phase margin", "deg", "ac_loop; 180° - |phase| at UGF (A&H 2e Sec. 6.2 p.255: at least 45°, 60° preferred)"), ("bw", "Bandwidth", "Hz", "ac_loop; -3 dB point"),
           ("cmrr", "CMRR", "dB", "cmrr; common-mode / differential gain"), ("psrr", "PSRR", "dB", "psrr; supply / differential gain"),
           ("sr_rise", "Slew rate rising (SR+)", "V/s", "tran_slew; peak dV/dt in the 20%-80% window"), ("sr_fall", "Slew rate falling (SR-)", "V/s", "tran_slew; peak dV/dt in the 20%-80% window"),
           ("slewrate", "Slew rate (min edge)", "V/s", "tran_slew; the smaller of the two edges"), ("sr_ratio", "SR ratio (measured / I/C limit)", "", "tran_slew; band 0.90-1.20 (deneysel, docs/47); limit A&H 2e Sec. 5.2 p.193 Eq. 5.2-36"),
           ("vos", "Input offset", "V", "offset; DC output / gain"), ("power", "Power", "W", "power_area; VDD x current"),
           ("power_bias_ext", "Power, external bias sources", "W", "power_area; (VDD - VSS) x current of the ideal bias sources tMAGE added to the bench"),
           ("power_total", "Power, total", "W", "power_area; circuit + external bias sources"))
SYSTEMATIC = ("cmrr", "psrr", "vos")
POWER_NOTE = ("What the three power rows count. **Power, circuit**: only the current through the circuit's own supply pins, including bias branches that are part of your netlist. "
              "**Power, external bias sources**: the ideal current sources that tMAGE added to the test bench between the supply and a bias pin; they are not part of your circuit. "
              "**Power, total**: the sum of both. A power specification limit is compared with the circuit row, not with the total.")
# v5.7: second definitions, reported in their own table below the measurements (not graded, not part of the LLM prompt): (test, code, name, unit, definition and source)
SECOND = (("tran_slew", "sr_peak", "Slew rate, maximum dV/dt (min edge)", "V/s", "same number as the headline SR; book definition: maximum output-voltage rate (A&H 2e Sec. 5.2 p.193 Eq. 5.2-36, Sec. 6.6 p.317)"),
          ("tran_slew", "sr_1090", "Slew rate 10-90 % average (min edge)", "V/s", "vendor convention, TI AN-1516 (SNOA475F) Sec. 2.2 p.4; not a textbook definition"),
          ("tran_slew", "t_half_step", "Time to half step (slower edge)", "s", "input 50 % to output 50 % (Weste & Harris 4e p.141) at this run's input step; depends on the step size"),
          ("tran_slew", "sr_bench", "SR (bench definition), not book SR", "V/s", "option sr_bench_step: 0.5*step / time from the input edge to 50 % of the output step, small-step deck (designer bench definition)"),
          ("tran_slew", "sr_outp_rise", "Output + slew, rising", "V/s", "fully differential: peak dv/dt of this one output in the 20-80 % window of the differential output"),
          ("tran_slew", "sr_outp_fall", "Output + slew, falling", "V/s", "fully differential, per output"),
          ("tran_slew", "sr_outn_rise", "Output - slew, rising", "V/s", "fully differential, per output"),
          ("tran_slew", "sr_outn_fall", "Output - slew, falling", "V/s", "fully differential, per output"),
          ("tran_slew", "cm_min", "Output common mode during the step, minimum", "V", "fully differential: (v(outp)+v(outn))/2"),
          ("tran_slew", "cm_max", "Output common mode during the step, maximum", "V", "fully differential: (v(outp)+v(outn))/2"),
          ("psrr", "psrr_vdd_db", "PSRR+ (positive supply)", "dB", "same number as PSRR above; Ad / A+ (Gray-Hurst 4e p.422 Eqs. 6.49-6.51)"),
          ("psrr", "psrr_vss_db", "PSRR- (negative supply)", "dB", "Ad / A- with AC on the negative rail (Gray-Hurst 4e p.422 Eqs. 6.49-6.51; A&H 2e Sec. 6.4 pp.290-292); PSRR- bias referred to node 0, deneysel (v5.8 revisit)"),
          ("psrr", "psrr_worst_db", "PSRR, worse rail", "dB", "the smaller of PSRR+ and PSRR- (A&H 2e Sec. 6.4 p.292: the worse rail depends on the input pair)"))
CODE_TEST = {"gain": "ac_loop", "ugf": "ac_loop", "phase_margin": "ac_loop", "bw": "ac_loop", "cmrr": "cmrr", "psrr": "psrr", "sr_rise": "tran_slew", "sr_fall": "tran_slew",
             "slewrate": "tran_slew", "sr_ratio": "tran_slew", "vos": "offset", "power": "power_area", "power_bias_ext": "power_area", "power_total": "power_area"}
PREFIX = ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f"))


def _plain(x, digits=4):
    """Number text without an exponent (the report never shows 2.176e+07)."""
    t = f"{x:.{digits}g}"
    return f"{x:.0f}" if "e" in t else t


def si(v, unit, digits=4):
    """SI-prefixed text of a raw SI value: 2.176e7 V/s -> '21.76 V/µs', 4.153e7 Hz -> '41.53 MHz', 1.728e-5 V -> '17.28 µV'. dB, deg, ratios are plain."""
    if v is None or isinstance(v, bool):
        return "—"
    if isinstance(v, str):
        return v
    if unit == "dB":
        return f"{v:.2f} dB"
    if unit == "deg":
        return f"{v:.1f} °"
    if unit == "":
        return f"{v:.3f}"
    if v == 0:
        return f"0 {unit}"
    base, per = (unit, None)
    if unit == "V/s":   # slew is shown per microsecond
        return _plain(v / 1e6, digits) + " V/µs"
    a = abs(v)
    for f, p in PREFIX:
        if a >= f * 0.9995:
            return _plain(v / f, digits) + f" {p}{base}"
    return _plain(v / 1e-15, digits) + f" f{base}"


EXP = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?[eE][+-]?\d+)(?:(\s?)(V/s|Hz|F|A|W|V|s|Ω|ohm))?(?![\w.])")


USER_LABELS = (("sayfa kontrol edilecek", "page to be checked"), ("deneysel", "empirical"))


def user_labels(text):
    """User-facing boundary only: the source keeps the project labels `deneysel` / `sayfa kontrol edilecek`; the shown text says 'empirical' / 'page to be checked'."""
    for a, b in USER_LABELS:
        text = text.replace(a, b).replace(a.capitalize(), b.capitalize())
    return text


def deexp(text):
    """No exponent notation in the report (docs/67 rule 5): '3.7e+07 V/s' -> '37 V/µs', '5e-13 F' -> '500 fF'; a bare '5e-13' -> '0.0000000000005'."""
    from decimal import Decimal

    def f(m):
        v, unit = float(m.group(1)), m.group(3)
        if unit in ("V/s", "Hz", "F", "A", "W", "V", "s"):
            return si(v, unit)
        t = format(Decimal(m.group(1)), "f")
        return t + (m.group(2) + unit if unit else "")
    return EXP.sub(f, text)


def cell(s):
    return str(s).replace("|", "/").replace("\n", " ")


def _lim_text(u):
    return f"{si(u['limit'], u['raw_unit'])}"


def spec_view(sc, given):
    """Formatted rows of the spec-compliance table (docs/70). All text comes from the script; status is the script's pass / fail / not measured."""
    rows = []
    for r in sc["rows"]:
        r = dict(r)
        r["limit_text"] = si(r["limit"], r["raw_unit"])
        r["value_text"] = si(r["value"], r["raw_unit"]) if r["value"] is not None else "—"
        if r["margin"] is not None:
            m = r["margin"]
            r["margin_text"] = ("+" if m >= 0 else "-") + si(abs(m), "dB" if r["raw_unit"] == "dB" else r["raw_unit"]) + (f" ({r['margin_pct']:+.1f} %)" if r.get("margin_pct") is not None else "")
        else:
            r["margin_text"] = "—"
        rows.append(r)
    return {"given": given, "rows": rows, "pass": sc["pass"], "fail": sc["fail"], "not_measured": sc["not_measured"], "invalid": sc["invalid"]}


def extra_rows(ex):
    """Measurement rows of the extra op-amp tests (noise, swing) for section 4; a test that was not measured gets one row that says why."""
    out = []
    if not ex:
        return out
    n = ex.get("noise") or {}
    if "noise" not in ex:   # v5.8: a loop-only run has no noise / swing test
        pass
    elif n.get("status") == "measured":
        m = n["measures"]
        src = "noise; HSPICE .noise, input-referred (onoise / gain from the input source)"
        out += [{"code": "noise_f1", "name": f"Input noise density at {si(m['noise_f1_hz'], 'Hz')}", "raw": m["noise_f1"], "text": si(m["noise_f1"], "V/√Hz"), "unit": "V/√Hz", "limit": "—", "status": "info", "method": src, "test": "noise"},
                {"code": "noise_f2", "name": f"Input noise density at {si(m['noise_f2_hz'], 'Hz')}", "raw": m["noise_f2"], "text": si(m["noise_f2"], "V/√Hz"), "unit": "V/√Hz", "limit": "—", "status": "info", "method": src, "test": "noise"},
                {"code": "noise_int", "name": f"Integrated input noise {si(m['noise_band_lo_hz'], 'Hz')} to {si(m['noise_band_hi_hz'], 'Hz')} (rms)", "raw": m["noise_int"], "text": si(m["noise_int"], "V"), "unit": "V", "limit": "—", "status": "info",
                 "method": "noise; HSPICE .meas integ of inoise^2 over the band, square root (band as in A&H 2e Example 7.5-1 p.407-408)", "test": "noise"}]
        if "noise_floor" in m:
            lim, st = "—", "info"
            if "noise_thermal_est" in m:
                from extras import THERMAL_BAND
                ok = THERMAL_BAND[0] <= m["noise_thermal_ratio"] <= THERMAL_BAND[1]
                lim, st = f"book estimate {si(m['noise_thermal_est'], 'V/√Hz')} (A&H 2e Eq. 5.2-39); ratio {m['noise_thermal_ratio']:.2f}, accepted {THERMAL_BAND[0]} to {THERMAL_BAND[1]} (deneysel)", "ok" if ok else "out of band"
            out.append({"code": "noise_floor", "name": "Thermal noise floor", "raw": m["noise_floor"], "text": si(m["noise_floor"], "V/√Hz"), "unit": "V/√Hz", "limit": lim, "status": st,
                        "method": f"noise; minimum of the density between 1 kHz and the UGF (at {si(m['noise_floor_f_hz'], 'Hz')}); A&H 2e Sec. 5.2 Eq. 5.2-41 p.194", "test": "noise"})
        if "noise_corner_hz" in m:
            out.append({"code": "noise_corner", "name": "1/f corner frequency", "raw": m["noise_corner_hz"], "text": si(m["noise_corner_hz"], "Hz"), "unit": "Hz", "limit": "—", "status": "info",
                        "method": "noise; where the density squared is twice the thermal floor squared (A&H 2e Eq. 7.5-12 p.406 defines the corner as thermal = 1/f)", "test": "noise"})
    else:
        out.append({"code": "noise", "name": "Input-referred noise", "raw": None, "text": "not measured", "unit": "", "limit": "—", "status": "not measured", "method": "noise; " + (n.get("reason") or "not run"), "test": "noise"})
    w = ex.get("swing") or {}
    if "swing" not in ex:
        pass
    elif w.get("status") == "measured":
        m = w["measures"]
        how = f"swing; inverting gain -1 DC sweep, range where the closed-loop gain stays within {m['tol'] * 100:g} % of its mid value (A&H 2e Sec. 6.6 p.315 Fig. 6.6-11; the 10 % is deneysel)"
        out.append({"code": "swing", "name": "Output swing (peak to peak)", "raw": m["swing"], "text": si(m["swing"], "V"), "unit": "V", "limit": "—", "status": "info", "method": how, "test": "swing"})
        for side, code, nm in (("lo", "out_lo", "Output range, low end"), ("hi", "out_hi", "Output range, high end")):
            if "est_" + side in m:
                ok = abs(m["est_" + side + "_diff"]) <= 0.15
                lim = f"book estimate {si(m['est_' + side], 'V')} from the .op Vdsat of {', '.join(m['est_' + side + '_devs'])}; difference {m['est_' + side + '_diff'] * 1e3:+.0f} mV, accepted +-150 mV (deneysel); A&H 2e Sec. 5.2 Eq. 5.2-13 p.185"
                st = "ok" if ok else "out of band"
            else:
                lim, st = "—", "info"
            out.append({"code": code, "name": nm, "raw": m[code], "text": si(m[code], "V"), "unit": "V", "limit": lim, "status": st, "method": "swing; output at the ends of the linear region", "test": "swing"})
    else:
        out.append({"code": "swing", "name": "Output swing", "raw": None, "text": "not measured", "unit": "", "limit": "—", "status": "not measured", "method": "swing; " + (w.get("reason") or "not run"), "test": "swing"})
    s = ex.get("stb_loop")   # v5.7 WP08b: loop gain, informational only (never graded)
    if s and s.get("status") == "measured":
        m = s["measures"]
        vout = f", follower output {m['vout_dc']:.3f} V at VCM {m['vcm']:.3f} V" if "vout_dc" in m else ""
        how = f"stb_loop; HSPICE .lstb, unity follower (includes input loading){vout}; User Guide X-2025.06 pp.297-299, Middlebrook 1975, Tian et al. 2001"
        for code, name, unit in (("loop_t0_db", "Loop gain at low frequency T(0)", "dB"), ("loop_ugf", "Loop unity-gain frequency", "Hz"), ("loop_pm", "Loop phase margin", "deg")):
            if code in m:
                out.append({"code": code, "name": name, "raw": m[code], "text": si(m[code], unit), "unit": unit, "limit": "info, not graded", "status": "info", "method": how, "test": "stb_loop"})
    return out


LOOP = (("loop_t0_db", "Loop gain at low frequency T(0)", "dB"), ("loop_ugf", "Loop unity-gain frequency", "Hz"), ("loop_pm", "Loop phase margin", "deg"))


def loop_missing(ex, rows, stopped):
    """v5.8 (WP10): every report carries the three loop_* rows; the ones without a value say why. Informational, no verdict or headline uses them."""
    have = {r["code"] for r in rows}
    s = (ex or {}).get("stb_loop") or {}
    if s.get("status") == "measured":
        why = "failed .meas in the stb_loop deck"
    elif s:
        why = s.get("reason") or "not run"
    else:
        why = "the run stopped before the measurement" if stopped else "not run (the extra tests are switched off or no candidate produced a result)"
    return [{"code": c, "name": n, "raw": None, "text": "not measured", "unit": u, "limit": "info, not graded", "status": "not measured", "method": "stb_loop; " + why, "test": "stb_loop"}
            for c, n, u in LOOP if c not in have]


def extra_checks(ex):
    rows = []
    for t in ("noise", "swing"):
        for c in ((ex or {}).get(t) or {}).get("checks") or []:
            rows.append({"test": t, "name": c["name"], "text": c["text"], "status": "ok" if c.get("ok") else ("not checked" if c.get("ok") is None else "out of band"), "source": c["source"]})
    return rows


def extra_summary(ex, stopped):
    rows = []
    if not ex:
        return rows
    for t, lab, key, unit in (("noise", "Input-referred noise", "noise_f1", "V/√Hz"), ("swing", "Output swing", "swing", "V")):
        x = ex.get(t) or {}
        if t not in ex:
            continue
        if x.get("status") == "measured":
            rows.append({"test": t, "status": "Measured", "main": f"{lab} = {si(x['measures'][key], unit)}" + (" at 1 kHz" if t == "noise" else ""), "note": "—"})
        else:
            rows.append({"test": t, "status": "Not measured", "main": "—", "note": (x.get("reason") or "not run")[:160]})
    s = ex.get("stb_loop")
    if s and s.get("status") == "measured":
        m = s["measures"]
        main = f"Loop phase margin = {si(m['loop_pm'], 'deg')}" if "loop_pm" in m else f"Loop gain T(0) = {si(m.get('loop_t0_db'), 'dB')}"
        rows.append({"test": "stb_loop", "status": "Measured", "main": main, "note": "informational, not graded"})
    elif s:
        rows.append({"test": "stb_loop", "status": "Not measured", "main": "—", "note": (s.get("reason") or "not run")[:160]})
    return rows


VCM_PICK = {"script_icmr_mid": "ICMR midpoint", "script_icmr_adjusted": "script pick in the ICMR (tracking sweep or active-margin move, Section 3), not the plain midpoint"}
VCM_NOTE = ("A&H 2e p.311 Fig. 6.6-2 sets VCM from the bench; "
                "Golden90 study runs/v57/vcm_study: designer VCM 27/27 vs midpoint 19/27")


def vcm_row_source(card, text):
    """v5.7: the source column of the VCM input row. text: the source wording so far; card["vcm_source"] adds where the value came from."""
    src = card.get("vcm_source")
    tb = card.get("vcm_tb")
    if src == "testbench" and tb:
        return "VCM given: testbench (script read %s %s, %s: %s)" % (tb["field"], tb["file"], tb["how"], str(tb["text"]).replace("|", "/")[:200])
    if src == "testbench":
        return "VCM given: testbench (condition read from the designer's testbench/document, confirmed by the user)"
    if src == "user_given":
        return "VCM given: user (user_given)"
    if src in VCM_PICK:
        return "VCM not given (fallback): " + text + "; " + src + ", deneysel: " + VCM_PICK[src] + "; " + VCM_NOTE
    return text


def _warn_note(wr):
    """v5.9 P6: the summary note counts warnings and thin-margin information apart (the test status is not changed)."""
    import guards
    info = sum(guards.thin_positive(w) for w in wr)
    return ", ".join(([f"{len(wr) - info} warning(s)"] if len(wr) > info else []) + ([f"{info} information note(s) on thin margins"] if info else [])) or "—"


def _withheld_slew(d, tests):
    """v5.9 P6: when the slew current-limit verdict is withheld (the test carries the slew note), the SR ratio keeps its number but gets no band and no status."""
    import methods as M
    note = next((str(w) for w in (tests.get("tran_slew") or {}).get("warnings") or [] if str(w).startswith("no slew current-limit verdict") or w == M.NO_LIMIT_NOTE), None)
    if note is None:
        return
    wid = next((w["id"] for w in d["warnings"] if w["text"] == "tran_slew: " + note), None)
    said = "information, no verdict" + (f", see {wid}" if wid else "")
    for row in d["measurements"]:
        if row["code"] == "sr_ratio" and row.get("raw") is not None:
            row.update(status=said, limit="—", method=row["method"].replace("band 0.90-1.20 (deneysel, docs/47); ", ""))
    slew = d["checks"].get("slew")
    if slew:
        slew["lines"] = [(k, said if k == "Band" else v) for k, v in slew["lines"]]


# ================================================================== data
def build(inp):
    """inp: plain dict from the pipeline (see Pipeline.report_inputs). -> report_data dict (JSON-serialisable, deterministic)."""
    tests = inp.get("tests") or {}
    metrics = inp.get("metrics") or {}
    analyses = {r["test_id"]: r for r in (inp.get("analyses") or [])}
    rules = inp.get("rules") or {}
    spec = {x["name"]: x for x in (inp.get("spec") or [])}
    d = {"schema_version": 1, "meta": inp["meta"], "inputs": inp.get("inputs") or [], "card": inp.get("card") or {}, "decisions": inp.get("decisions") or [],
         "warnings": [], "diagnosis": inp.get("diagnosis") or [], "observations": inp.get("observations") or [], "files": inp.get("files") or [], "checks": inp.get("checks") or {},
         "second_run": inp.get("second_run"), "comments": None, "stopped": inp.get("stopped")}
    # measurements
    rows = []
    for code, name, unit, how in METRICS:
        raw = None
        if code in ("sr_rise", "sr_fall", "sr_ratio"):
            ts = (tests.get("tran_slew") or {}).get("measures") or {}
            raw = ts.get(code if code != "sr_ratio" else "sr_ratio")
            if code == "sr_ratio" and raw is None and ts.get("sr_ratio_rise") is not None:
                raw = min(ts["sr_ratio_rise"], ts.get("sr_ratio_fall", ts["sr_ratio_rise"]))
        else:
            raw = metrics.get(code)
        if raw is None:
            continue
        rng = rules.get(code)
        status = "info" if code in SYSTEMATIC else ("—" if rng is None and code != "sr_ratio" else None)
        if code == "sr_ratio":
            status = "ok" if SR_BOUND[0] <= raw <= SR_BOUND[1] else "out of band"
            lim = "%.2f … %.2f" % SR_BOUND
        elif code in SYSTEMATIC:
            lim = "info, not graded (no mismatch, " + inp["meta"].get("systematic_label", "") + ")"
        elif rng:
            status = "ok" if rng[0] <= raw <= rng[1] else "out of range"
            lim = f"{si(rng[0], unit) if unit else rng[0]} … {si(rng[1], unit) if unit else rng[1]} (plausible range)"
        else:
            lim = "—"
        sp = next((x for x in spec.values() if code in x["name"].lower()), None)
        if sp:
            lim += f"; user specification: {sp['detail']}"
        if code == "power" and metrics.get("power_bias_ext"):
            name, how = "Power, circuit", "power_area; (VDD - VSS) x current through the circuit's own supply pins"
        rows.append({"code": code, "name": name, "raw": raw, "text": si(raw, unit), "unit": unit, "limit": lim, "status": status, "method": how, "test": CODE_TEST[code]})
    for code, name, unit, how in METRICS:   # v5.2: metrics dropped alone by the per-metric sanity rule are listed, not hidden
        why = (inp.get("rejected") or {}).get(code)
        if why:
            rows.append({"code": code, "name": name, "raw": None, "text": "not measured", "unit": unit, "limit": why, "status": "not measured", "method": how, "test": CODE_TEST[code]})
    ex = inp.get("extras")
    rows += extra_rows(ex)
    rows += loop_missing(ex, rows, inp.get("stopped"))
    import specs as SPEC   # v5.3: the user's limits against the measured values, pure arithmetic (engine/specs.py)
    sc = SPEC.evaluate(inp.get("user_specs"), metrics, tests, ex)
    d["spec_compliance"] = spec_view(sc, bool(inp.get("user_specs")))
    byc = {r["code"]: r for r in d["spec_compliance"]["rows"]}
    for r in rows:
        if r["code"] in byc:
            u = byc[r["code"]]
            txt = f"user specification: {'>=' if u['direction'] == 'min' else '<='} {u['limit_text']}"
            r["limit"] = txt if r["limit"] == "—" else r["limit"] + "; " + txt
    d["measurements"] = rows
    second = []
    for t, code, name, unit, how in SECOND:
        ms = (tests.get(t) or {}).get("measures") or {}
        if isinstance(ms.get(code), (int, float)):
            second.append({"code": code, "name": name, "raw": ms[code], "text": si(ms[code], unit), "unit": unit, "test": t, "method": how})
        elif code == "sr_bench" and ((tests.get(t) or {}).get("sr_bench") or {}).get("reason"):
            second.append({"code": code, "name": name, "raw": None, "text": "not measured: " + tests[t]["sr_bench"]["reason"], "unit": unit, "test": t, "method": how})
        elif code == "psrr_vss_db" and (tests.get(t) or {}).get("psrr_vss"):
            second.append({"code": code, "name": name, "raw": None, "text": "not measured: " + tests[t]["psrr_vss"]["reason"], "unit": unit, "test": t, "method": how})
    if second:
        d["second_measures"] = second
    d["extras"] = ex
    if inp.get("more"):   # v5.9a: present only when the user asked for additional analyses
        d["more"] = inp["more"]
    d["checks"]["extras"] = extra_checks(ex)
    # summary rows
    summ = []
    nm = nw = nf = 0
    for t in TEST_ORDER:
        a = analyses.get(t) or {}
        stt = a.get("status") or ("measured" if (tests.get(t) or {}).get("measures") else "missing")
        wr = (tests.get(t) or {}).get("warnings") or []
        key = "measured_warn" if stt == "measured" and wr else stt
        m = MAIN_METRIC[t]
        mv = (tests.get(t) or {}).get("measures", {}).get(m)
        if mv is None:
            mv = metrics.get(m)
        unit = next((u for c, _, u, _ in METRICS if c == m), "")
        if d["stopped"]:
            key = "not_run"
        na = (tests.get(t) or {}).get("not_applied")   # v5.8 WP1 (fully differential)
        main = f"{dict((c, n) for c, n, _, _ in METRICS).get(m, m)} = {si(mv, unit)}" if mv is not None else "—"
        ms = (tests.get(t) or {}).get("measures", {})
        if m == "power" and ms.get("power_bias_ext"):
            main = f"Power: circuit {si(mv, unit)}, external bias {si(ms['power_bias_ext'], unit)}, total {si(ms['power_total'], unit)}"
        summ.append({"test": t, "status": STATUS_TR.get(key, key), "main": main,
                     "note": "run stopped" if d["stopped"] else na if na else ("; ".join((tests.get(t) or {}).get("errors") or [])[:120] or _warn_note(wr))})
        nm += stt == "measured"
        nw += bool(wr and stt == "measured")
        nf += stt == "failed"
    xs = extra_summary(ex, bool(d["stopped"]))
    d["summary"] = {"rows": summ, "measured": nm, "warned": nw, "failed": nf, "line": f"Of 6 tests, {nm} measured, {nw} with warnings, {nf} failed." if not d["stopped"] else "The run stopped before any measurement: none of the 6 tests was applied.",
                    "extra_rows": xs, "extra_line": (f"Extra op-amp tests ({'noise, swing' if 'noise' in (ex or {}) else 'loop gain'}): {sum(r['status'] == 'Measured' for r in xs)} of {len(xs)} measured; a test that was not measured says why in the table." if xs else None)}
    # warnings: script, never hidden
    W = []
    for f in inp.get("flags") or []:
        W.append({"text": f, "source": "script (verifier)"})
    for line in inp.get("vcm_lines") or []:
        W.append({"text": line.lstrip("- ").strip(), "source": "script (M-20, A&H 2e Sec. 5.2 p.186)"})
    import methods as MT   # v5.9a: CMRR / PSRR of a numerically zero response
    second_db = {"psrr_vss_db": ((tests.get("psrr") or {}).get("measures") or {}).get("psrr_vss_db")}
    for t in MT.numerical_zero_notes(dict(second_db, cmrr=metrics.get("cmrr"), psrr=metrics.get("psrr"))):
        W.append({"text": t, "source": "script (plausible range, deneysel)"})
    seen = set()
    for t in TEST_ORDER:
        for w in (tests.get(t) or {}).get("warnings") or []:
            key = re.sub(r"\d+(\.\d+)? mV", "# mV", w)
            if key not in seen:
                seen.add(key)
                W.append({"text": f"{t}: {w}", "source": "script (guards.py)"})
    for r in d["decisions"]:
        if r.get("provenance") in ("llm_rejected", "llm_ask_user"):
            W.append({"text": f"Decision {r['decision']}: {r['provenance']} ({str(r.get('reason') or '')[:120]})", "source": "script (decisions.json)"})
    if inp.get("vcm_band"):   # v5.8: VCM sensitivity band
        d["vcm_band"] = inp["vcm_band"]
        W += [{"text": t, "source": "script (VCM band, A&H 2e Sec. 5.2 p.186, Sec. 6.6 p.311; span empirical)"} for t in inp["vcm_band"]["warnings"]]
    import guards
    for n, w in enumerate(W, 1):
        w["id"] = f"W{n}"
        if guards.thin_positive(w["text"]):
            w["level"] = "information"   # v5.9 P6: saturated, thin margin
    d["warnings"] = W
    _withheld_slew(d, tests)
    for n, o in enumerate(d["observations"], 1):
        o["id"] = f"O{n}"
    for n, g in enumerate(d["diagnosis"], 1):
        g["id"] = f"G{n}"
    if d.get("second_run"):
        d["second_run_id"] = "V1"
    import recommend as REC   # docs/68 Part A: the script default list; the pipeline replaces it with the checked LLM picks when the decision field is on
    d["recommendations"] = REC.script_section(REC.build_menu(d, inp.get("card_full")), "the LLM was not used")
    return d


# ================================================================== render
def render(d):
    m = d["meta"]
    L = [f"# tMAGE report: {m['name']}", "", f"- Date: {m['time']}", f"- tMAGE version: {m['version']}", f"- Run folder: {m['run']}", f"- LLM: {m['llm']}", ""]
    if d.get("stopped"):
        L += [f"## 0. Run stopped: {d['stopped']['kind']}", "", d["stopped"]["text"], ""]
    L += ["## 1. Summary", "", "| Test | Status | Main result | Note |", "|---|---|---|---|"]
    L += [f"| {r['test']} | {r['status']} | {cell(r['main'])} | {cell(r['note'])} |" for r in d["summary"]["rows"] + (d["summary"].get("extra_rows") or [])] + ["", d["summary"]["line"]]
    if d["summary"].get("extra_line"):
        L.append(d["summary"]["extra_line"])
    L.append("")
    L += ["## 2. Inputs and their sources", "", "| Parameter | Value | Source |", "|---|---|---|"] + [f"| {cell(i['name'])} | {cell(i['value'])} | {cell(i['source'])} |" for i in d["inputs"]] + [""]
    c = d["card"]
    L += ["## 3. Circuit card (script)", ""]
    for k, v in (c.get("lines") or []):
        L.append(f"- {k}: {v}")
    if not c.get("lines"):
        L.append("Not applied: the circuit card was not built.")
    L.append("")
    if d.get("techbrief_md"):
        L += [d["techbrief_md"], ""]
    L += ["## 4. Measurements", ""]
    if all(r.get("test") == "stb_loop" and r.get("raw") is None for r in d["measurements"]):   # only the informational loop_* rows
        L += ["Not applied: no measurement" + (" (run stopped)." if d.get("stopped") else "."), ""]
    L += ["| Measurement | Value | Unit | Expected / limit | Status | Method and source | LLM comments (written by the model, checked by the script) |", "|---|---|---|---|---|---|---|"]
    com = (d.get("comments") or {}).get("testler") or {}
    shown = set()
    for r in d["measurements"]:
        cm = com.get(r["test"], "") if r["test"] not in shown else ""
        shown.add(r["test"])
        if r.get("raw") is None:
            L.append(f"| {r['name']} ({r['code']}) | not measured | — | {cell(r['limit'])} | {r['status']} | {cell(r['method'])} | |")
            continue
        L.append(f"| {r['name']} ({r['code']}) | {r['text'].split(' ')[0]} | {' '.join(r['text'].split(' ')[1:]) or '—'} | {cell(r['limit'])} | {r['status']} | {cell(r['method'])} | {cell(cm)} |")
    L.append("")
    if any(r["code"] == "power_bias_ext" for r in d["measurements"]):
        L += [POWER_NOTE, ""]
    bn = d.get("bench") or {}
    if bn.get("rows"):
        L += ["### Open-loop benches: DC output level", "", "| Test | Bench | DC output | Why this bench |", "|---|---|---|---|"]
        L += ["| " + " | ".join(cell(x) for x in r) + " |" for r in bn["rows"]] + [""]
        if bn.get("notes"):
            L += [f"- {x}" for x in bn["notes"]] + [""]
    if d.get("second_measures"):
        L += ["### Second definitions (information, not graded)", "", "| Measurement | Value | Definition and source |", "|---|---|---|"]
        L += [f"| {r['name']} ({r['code']}) | {r['text']} | {cell(r['method'])} |" for r in d["second_measures"]] + [""]
    if d.get("second_run"):
        L += ["### V1: Second measurement at the safe VCM (info)", ""] + [f"- {x}" for x in d["second_run"]] + [""]
    vb = d.get("vcm_band")
    if vb:
        L += ["### VCM sensitivity (VCM not given: fallback)", "", vb["intro"], "", "| Measurement | Value at VCM | Range over ±50 mV | Tolerance | VCM-sensitive |", "|---|---|---|---|---|"]
        L += ["| " + " | ".join(r) + " |" for r in vb["rows"]] + [""]
    sc = d.get("spec_compliance") or {}
    if sc.get("given"):
        L += ["## 4b. Spec compliance (script)", "", "The specification limits were given by the user. The script compares each limit with the measured value: pass, fail or not measured, with the margin "
              "(margin = value - limit for a minimum, limit - value for a maximum; positive = inside). The LLM does not decide pass or fail.", "",
              "| # | Specification | Limit | Measured | Margin | Status | Test |", "|---|---|---|---|---|---|---|"]
        for r in sc["rows"]:
            L.append(f"| {r['id']} | {cell(r['name'])} ({r['code']}) | {'>=' if r['direction'] == 'min' else '<='} {cell(r['limit_text'])} | {cell(r['value_text'])} | {cell(r['margin_text'])} | {r['status']} | {r['test']} |")
        for r in sc["rows"]:
            if r["status"] == "not measured":
                L.append(f"- {r['id']} not measured: {r['reason']}")
            if r.get("note"):
                L.append(f"- {r['id']}: {r['note']}")
        for x in sc["invalid"]:
            L.append(f"- Specification {x['key']} ignored: {x['reason']}")
        L += ["", f"Result: {sc['pass']} pass, {sc['fail']} fail, {sc['not_measured']} not measured" + (f", {len(sc['invalid'])} ignored" if sc["invalid"] else "") + "." + (" Failed specifications are open items in the recommendations (Section 7b)." if sc["fail"] else ""), ""]
    if d.get("more"):
        import moreana
        L += moreana.report_lines(d["more"])
    L += ["## 5. Checks (script)", ""]
    ck = d.get("checks") or {}
    if ck.get("margins"):
        L += ["Saturation margin VDS−VDSAT: below 50 mV a test FAILs (deneysel; a warning instead when no VCM reaches 50 mV, the device still saturated); a saturated device below 100 mV (Gray, Hurst, Lewis, Meyer 4e p.483) is information about robustness, not a fault. Signal-path devices only, the worst 3.", "",
              "| Device | VDS−VDSAT (mV) | Status | Where |", "|---|---|---|---|"] + [f"| {x['device']} | {x['mV']:g} | {'information' if x['status'] == 'WARN' else x['status']} | {x['where']} |" for x in ck["margins"]] + [""]
    if ck.get("slew"):
        s = ck["slew"]
        L += ["Slew check: " + s["formula"], ""] + [f"- {k}: {v}" for k, v in s["lines"]] + [""]
    for t in ck.get("other") or []:
        L.append(f"- {t}")
    if ck.get("extras"):
        L += ["Noise and swing checks against the textbook estimate:", "", "| Test | Check | Result | Status | Source |", "|---|---|---|---|---|"] + [f"| {x['test']} | {cell(x['name'])} | {cell(x['text'])} | {x['status']} | {cell(x['source'])} |" for x in ck["extras"]] + [""]
    if not (ck.get("margins") or ck.get("slew") or ck.get("other") or ck.get("extras")):
        L.append("Not applied: no check was made" + (" (run stopped)." if d.get("stopped") else " (no data)."))
    L.append("")
    L += ["## 6. Warnings (script, cannot be hidden)", ""]
    if any(w.get("level") == "information" for w in d["warnings"]):
        L += ["A line marked (information) is not a fault: the device is saturated and the value is measured, but its margin is thin.", ""]
    for w in d["warnings"]:
        info = w.get("level") == "information"
        text = w["text"].replace("WARN device", "device").replace("(warning only)", "(information only)") if info else w["text"]
        L.append(f"- {w['id']}{' (information)' if info else ''}: {text} (source: {w['source']})")
    L += ([] if d["warnings"] else ["No warnings."]) + [""]
    L += ["## 7. Failed and unmeasurable tests: diagnosis", ""]
    if not d["diagnosis"]:
        L += ["No failed or unmeasurable test.", ""]
    for g in d["diagnosis"]:
        info = g["kind"] == "information"
        plain = lambda t: t.replace("WARN device", "device").replace("(warning only)", "(information only)")
        L += [f"### {g['id']}: {g['title']} ({', '.join(g['tests'])}; {g['kind']})", ""]
        if info:
            L += [f"- **Information (not a fault):** {plain(g['problem'])}", f"- **What it means:** {g['cause']}", "- **Options (nothing has to be done):**"]
        else:
            L += [f"- **Problem:** {g['problem']}"] if g["problem"] else []
            L += [f"- **Also, information (not a fault):** {plain(g['information'])}"] if g.get("information") else []
            L += [f"- **Cause (script ranking):** {g['cause']}", "- **Options:**"]
        L += [f"  {n}. {x}" for n, x in enumerate(g["options"], 1)]
        L += [f"- **Source:** {g['source']}", f"- **Evidence:** {g['evidence']}"]
        if g.get("llm_choice"):
            L.append(f"- LLM choice: {g['llm_choice']}")
        L.append("")
    import recommend as REC
    L += REC.render_lines(d)
    L += ["## 8. Decisions", ""]
    if d.get("script_mode"):
        L += [f"**Script mode:** {d['script_mode']}. The decision field, the technology brief and the LLM comments were switched off; every value is the script default.", ""]
    if not d["decisions"]:
        L += ["The decision field is off or there is no decision.", ""]
    else:
        L += ["| Decision | Question | Script default | Chosen | Origin | Skills called | Reason (LLM, written by the model, checked by the script) |", "|---|---|---|---|---|---|---|"]
        for r in d["decisions"]:
            why = r.get("why") if r.get("provenance") in ("llm_pick", "llm_agree", "llm_ask_user", "vote_majority", "vote_unanimous") else None
            L.append(f"| {r['decision']} | {cell(str(r.get('question'))[:80])} | {r.get('default_id') or '—'} | {r.get('final_id') or '—'} | {r['provenance']}{' (LLM not asked)' if r['provenance'] == 'user_given' else ''} | "
                     f"{', '.join(c['name'] for c in r.get('skill_calls') or []) or '—'} | {cell(why or '—')} |")
        L.append("")
    L += ["## 9. Design observations (script)", "", "If the measurement is right, a weak design is the designer's problem; these are not FAILs.", ""]
    if not d["observations"]:
        L += ["No observations.", ""]
    else:
        L += ["| # | Observation (fixed script text) | Value | Threshold | Source |", "|---|---|---|---|---|"]
        L += [f"| {o['id']} | {cell(o['text'])} | {cell(o['value'])} | {cell(o['threshold'])} | {cell(o['source'])} |" for n, o in enumerate(d["observations"], 1)] + [""]
    L += ["## 10. LLM comments (written by the model, checked by the script)", "", "The LLM wrote this section. The numbers come from the tables above; the script checked every sentence. It is not a measurement or a decision.", ""]
    cm = d.get("comments")
    if not cm:
        L += [SYSTEM_LABEL + ".", ""]
    else:
        if cm.get("genel"):
            L += [cm["genel"], ""]
        for t, x in (cm.get("testler") or {}).items():
            L.append(f"- {t}: {x}")
        if cm.get("gozlemler"):
            L += ["", cm["gozlemler"]]
        for q in cm.get("kullaniciya_sorular") or []:
            L.append(f"- Question to the user: {q}")
        by = cm.get("dropped_by") or {}
        import commentcheck as CC
        detail = "; ".join(f"{CC.REASONS.get(k, k)}: {v}" for k, v in sorted(by.items()))
        L += ["", f"{cm['dropped']} sentence(s) failed the check and were dropped" + (f" ({detail})" if detail else "") + ". The item-id and cause/consequence checks are deneysel (engine/commentcheck.py).", ""]
    L += ["## 11. Files", ""] + [f"- {f}" for f in d["files"]] + [""]
    L += ["_This report was produced by the script; the numbers are taken directly from the HSPICE output. The LLM wrote only Section 10 and the 'LLM comments'/'Reason' fields._", ""]
    return user_labels(deexp("\n".join(L)))


# ================================================================== LLM comments (only role of the LLM in the report)
COMMENT_SCHEMA = {"type": "object", "properties": {"genel": {"type": "string", "maxLength": 600}, "testler": {"type": "object", "additionalProperties": {"type": "string", "maxLength": 300}},
                                                   "gozlemler": {"type": "string", "maxLength": 450}, "kullaniciya_sorular": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 200}}},
                  "required": ["genel", "testler", "gozlemler", "kullaniciya_sorular"]}
LIMITS = {"genel": 4, "testler": 2, "gozlemler": 3}


def items(d):
    """The items a comment may refer to (Task 2 rule a): {id: set of tests it touches ('*' = all tests)}. Ids: warnings W#, observations O#, diagnosis blocks G#, the VCM second run V1,
    a failed or unmeasurable test (its test id), a tech-brief check that is not ok (c#, tests from techbrief.CHECK_TESTS)."""
    import techbrief as TB
    out = {}
    for w in d.get("warnings") or []:
        m = re.match(r"(\w+):", w["text"])
        out[w["id"]] = {m.group(1)} if m and m.group(1) in TEST_ORDER else {"*"}
    for o in d.get("observations") or []:
        out[o["id"]] = {"*"}
    for g in d.get("diagnosis") or []:
        out[g["id"]] = set(g.get("tests") or []) or {"*"}
    if d.get("second_run"):
        out["V1"] = {"*"}
    for r in (d.get("spec_compliance") or {}).get("rows") or []:
        if r["status"] == "fail":
            out[r["id"]] = {r["test"]}
    for r in d["summary"]["rows"]:
        if r["status"] in (STATUS_TR["failed"], STATUS_TR["unmeasurable"]):
            out[r["test"]] = {r["test"]}
    for c in d.get("techbrief_checks") or []:
        if c.get("status") != "ok":
            out[c["id"]] = set(TB.CHECK_TESTS.get(c["id"], TEST_ORDER))
    return out


def compact(d):
    """The part of report_data.json the LLM sees (about 1.5k tokens): summary, measurements as shown, the citable items with ids, decisions."""
    it = items(d)
    return {"ozet": [{k: r[k] for k in ("test", "status", "main")} for r in d["summary"]["rows"]],
            "olcumler": [{"kod": r["code"], "deger": r["text"], "durum": r["status"]} for r in d["measurements"]],
            "maddeler": ([{"id": w["id"], "tur": "uyari", "metin": w["text"][:200]} for w in d["warnings"][:8]] + [{"id": o["id"], "tur": "gozlem", "metin": o["text"]} for o in d["observations"][:6]] +
                         [{"id": g["id"], "tur": "teshis", "testler": g["tests"], "problem": g["problem"][:160]} for g in d["diagnosis"][:4]] +
                         ([{"id": "V1", "tur": "ikinci_olcum", "metin": "; ".join(d["second_run"])[:200]}] if d.get("second_run") else []) +
                         [{"id": c["id"], "tur": "teknoloji_kontrolu", "durum": c["status"], "ayrinti": str(c.get("detail"))[:120]} for c in d.get("techbrief_checks") or [] if c.get("status") != "ok"]),
            "atif_yapilabilir_kimlikler": sorted(it),
            "kararlar": [{"karar": r["decision"], "koken": r["provenance"], "secilen": r.get("final_id")} for r in d["decisions"][:8]]}


def _sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s.strip()]


def validate_comments(rep, d):
    """docs/62 (b) check 2 plus the Task 2 rules (engine/commentcheck.py, heuristics deneysel). Order of checks per sentence: number/identifier in the data, cites an item id
    (a comment under a test must cite an item that touches that test: a comment on a plain ok metric has none and is dropped), cause or consequence word (not for questions).
    Sentences beyond the limit are dropped. -> {"genel","testler","gozlemler","kullaniciya_sorular","dropped","dropped_by": {reason: n}}."""
    import diagnose as D
    import commentcheck as CC
    nums = []
    D._flat(d, nums)
    blob = json.dumps(d, ensure_ascii=False)
    it = items(d)
    by = {}

    def drop(reason):
        by[reason] = by.get(reason, 0) + 1

    def why_not(s, test=None, question=False):
        good, _ = D.numbers_ok(s, nums)
        if not good:
            return "number"
        for ident in re.findall(r"\b[A-Za-z_][A-Za-z0-9_.]*[0-9_][A-Za-z0-9_.]*\b", s):
            if ident not in blob:
                return "number"
        ids = CC.cited_ids(s, it)
        if not ids:
            return "no_item"
        if test is not None and not any("*" in it[i] or test in it[i] for i in ids):
            return "item_not_for_test"
        if not question and not CC.has_cause(s):
            return "restates_value"
        return None

    def keep(text, limit, test=None):
        out = []
        for s in _sentences(text if isinstance(text, str) else ""):
            if len(out) >= limit:
                drop("limit")
                continue
            r = why_not(s, test)
            if r:
                drop(r)
            else:
                out.append(s)
        return " ".join(out)

    rep = rep if isinstance(rep, dict) else {}
    res = {"genel": keep(rep.get("genel"), LIMITS["genel"]), "testler": {}, "gozlemler": keep(rep.get("gozlemler"), LIMITS["gozlemler"]), "kullaniciya_sorular": []}
    for t, x in (rep.get("testler") or {}).items() if isinstance(rep.get("testler"), dict) else []:
        if t in TEST_ORDER:
            k = keep(x, LIMITS["testler"], test=t)
            if k:
                res["testler"][t] = k
    for q in (rep.get("kullaniciya_sorular") or [])[:3]:
        r = why_not(q, question=True) if isinstance(q, str) else "number"
        if r:
            drop(r)
        else:
            res["kullaniciya_sorular"].append(q)
    res["dropped"] = sum(by.values())
    res["dropped_by"] = by
    return res


def llm_comments(d, url, model, chat=None):
    """-> comments dict or None (LLM absent / unreachable / unreadable: the report says 'LLM not used')."""
    import llm
    import decisions as DC
    sysm = DC.FLOW + (" In the report your ONLY role is the comment fields: write short ENGLISH comments as JSON {\"genel\": <=4 sentences, \"testler\": {test id: <=2 sentences}, \"gozlemler\": <=3 sentences, \"kullaniciya_sorular\": [...]}. "
                      "A comment is allowed only about one item of data.maddeler (a warning, observation, diagnosis, the second VCM run, a technology check that is not ok) or a failed test, and the sentence must name that item's id (W1, O2, G1, V1, c4 or the test id) "
                      "and say its cause or consequence (why it matters, what it does to the result). Do NOT comment on metrics that are ok; do not restate a value. If there is no item, return empty strings. "
                      "Use only numbers and names that appear in the data; no derived numbers, no advice to change the PDK or user values.")
    user = json.dumps(compact(d), ensure_ascii=False, separators=(",", ":"))
    try:
        r = (chat or llm.chat_message)(url, model, [{"role": "system", "content": sysm}, {"role": "user", "content": user}], tools=None, fmt=COMMENT_SCHEMA, num_predict=700)
        return validate_comments(llm.parse_json(r["text"]), d)
    except Exception:
        return None
