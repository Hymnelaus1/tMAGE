"""Measured check of a model deviation from the script suggestion (sessions mode). Pure functions, no HSPICE.

When a plan that passes its own validators differs from the suggestion in a key parameter (vcm, servo, flo, vl, vh), the script also
evaluates the suggestion and compares the two measurements. The model's "why" is never used for acceptance.

Measurement dict of one deck (keys may be None when the deck cannot show them):
  imbalance  |v(out) - v(mirror diode node)| from the deck's own .op, in V. Reference definition: in a 5T OTA the output is balanced when its
             drain voltage equals the voltage of the mirror diode node (equal Vds of the mirror pair, no systematic offset). Both nodes are read
             from the same .op, so the servo/follower decks are judged at their own operating point. Needs card textbook.load_diode.
  unsat      devices of copy D in linear/cutoff/subthreshold (list)
  gain       open-loop gain in dB (ac_loop: gain, cmrr/psrr: ad_db)
  vos        input offset in V (offset test)
  follow     (vout_hi - vout_lo) / (vh - vl) of the slew follower

Criteria (all that can be evaluated must hold; no evaluable criterion = rejected, because nothing supports the change):
  a. imbalance(chosen) <= imbalance(suggested) + IMB_TOL
  b. unsat(chosen) is a subset of unsat(suggested)  (no extra device out of saturation)
  c. gain(chosen) >= gain(suggested) - GAIN_TOL_DB  (ac-type tests: ac_loop, cmrr, psrr)
  d. |vos(chosen)| <= |vos(suggested)| + VOS_TOL     (offset)
  e. follow(chosen) >= follow(suggested) - FOLLOW_TOL (tran_slew)
If the suggestion's own deck failed its checks, the deviation is accepted (the suggestion is not a usable reference).
Burden of proof (REQUIRE_IMPROVEMENT): "not worse" alone is not enough. A change that is only equal on every criterion has no measured benefit and the
suggestion (the script's value, which the golden reference also uses) is kept. The change is accepted only if at least one criterion is measurably
better: imbalance lower by more than IMB_TOL, fewer devices out of saturation, follow ratio higher by more than FOLLOW_TOL.
(Gain and |vos| are results, not quality criteria: they can only veto. A higher gain or a smaller offset at another vcm is a different
measurement point that drifts from the reference, not a better operating point.)
"""
import re

IMB_TOL = 1e-3          # V
GAIN_TOL_DB = 0.5
VOS_TOL = 5e-4          # V
FOLLOW_TOL = 0.02
GAIN_BETTER_DB = 0.5
REQUIRE_IMPROVEMENT = True
KEYS = ("vcm", "servo", "flo", "vl", "vh")
AC_TESTS = ("ac_loop", "cmrr", "psrr")


def op_levels(lis_text):
    """{(level, node): volts} of the first node-voltage block; level 0 = top-level nodes, 1.. = DUT instances in instantiation order."""
    i = lis_text.find("operating point information")
    if i < 0:
        return {}
    block = "\n".join(lis_text[i:i + 6000].split("\n\n")[0:3])
    unit = {"t": 1e12, "g": 1e9, "x": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
    return {(int(lv), name.lower()): float(v) * unit.get(suf.lower(), 1.0)
            for lv, name, v, suf in re.findall(r"(\d+):(\w+)\s*=\s*([-+]?\d*\.?\d+(?:e[-+]?\d+)?)([a-z]?)", block, re.I)}


def imbalance(lis_text, out_nodes, diode):
    """|v(out) - v(diode)| from the deck's .op: out node by name (level 0), diode node of the first DUT copy (level 1)."""
    lv = op_levels(lis_text)
    if not diode:
        return None
    d = lv.get((1, diode.lower()))
    o = next((lv[(0, n)] for n in out_nodes if (0, n) in lv), None)
    return None if d is None or o is None else abs(o - d)


def measurement(tid, res, lis_text, diode, unsat=None):
    """Measurement dict of an evaluated deck (res from Agent.evaluate)."""
    v = res.get("vals") or {}
    p = res.get("p") or {}
    m = {"imbalance": imbalance(lis_text or "", ("out_d", "out"), diode), "unsat": unsat, "gain": None, "vos": None, "follow": None}
    if tid == "ac_loop":
        m["gain"] = v.get("gain")
    elif tid in ("cmrr", "psrr"):
        m["gain"] = v.get("ad_db")
    elif tid == "offset":
        m["vos"] = v.get("vos")
    elif tid == "tran_slew" and v.get("vout_hi") is not None and v.get("vout_lo") is not None and p.get("vh") is not None and p["vh"] > p["vl"]:
        m["follow"] = (v["vout_hi"] - v["vout_lo"]) / (p["vh"] - p["vl"])
    return m


def decide(tid, chosen, sugg, sugg_ok=True):
    """-> {"accept": bool, "reasons": [str], "checks": {name: {"chosen","suggested","ok"}}}. chosen/sugg: measurement dicts."""
    if not sugg_ok or sugg is None:
        return {"accept": True, "reasons": ["the suggestion deck failed its own checks, so it is no reference"], "checks": {}}
    checks = {}

    better = []

    def add(name, c, s, ok, improved=False):
        checks[name] = {"chosen": c, "suggested": s, "ok": bool(ok), "better": bool(improved)}
        if improved and ok:
            better.append(name)

    c, s = chosen.get("imbalance"), sugg.get("imbalance")
    if c is not None and s is not None:
        add("imbalance_v", c, s, c <= s + IMB_TOL, c < s - IMB_TOL)
    c, s = chosen.get("unsat"), sugg.get("unsat")
    if c is not None and s is not None:
        add("unsaturated", sorted(c), sorted(s), set(c) <= set(s), set(c) < set(s))
    c, s = chosen.get("gain"), sugg.get("gain")
    if tid in AC_TESTS and c is not None and s is not None:
        add("gain_db", c, s, c >= s - GAIN_TOL_DB, False)   # gain is a veto only: a higher gain at another vcm is a different result, not a better operating point
    c, s = chosen.get("vos"), sugg.get("vos")
    if tid == "offset" and c is not None and s is not None:
        add("abs_vos_v", abs(c), abs(s), abs(c) <= abs(s) + VOS_TOL)
    c, s = chosen.get("follow"), sugg.get("follow")
    if tid == "tran_slew" and c is not None and s is not None:
        add("follow_ratio", c, s, c >= s - FOLLOW_TOL, c > s + FOLLOW_TOL)
    if not checks:
        return {"accept": False, "reasons": ["no measurable criterion supports the change"], "checks": checks}
    bad = [k for k, x in checks.items() if not x["ok"]]
    if not bad and REQUIRE_IMPROVEMENT and not better:
        return {"accept": False, "reasons": ["not worse, but nothing is measurably better than the suggestion (" + ", ".join(checks) + ")"], "checks": checks, "tie": True}
    return {"accept": not bad, "reasons": [f"{k}: chosen {_f(checks[k]['chosen'])} vs suggested {_f(checks[k]['suggested'])}" for k in bad], "checks": checks}


def _f(x):
    return f"{x:.5g}" if isinstance(x, float) else str(x)


def why_check(why, chosen, sugg):
    """Advisory only: does the measurement agree with what the model's 'why' claims? -> list of {claim, verdict, detail}."""
    w = (why or "").lower()
    out = []
    if re.search(r"(high|more|increas|maxim|improv|boost|better|larger|rais|enhanc)\w*\s+(the\s+)?(dc\s+|open[- ]loop\s+)?gain|gain\s+(increas|improv|boost)", w):
        c, s = chosen.get("gain"), sugg.get("gain")
        if c is None or s is None:
            out.append({"claim": "higher gain", "verdict": "not measurable", "detail": "no gain in one of the decks"})
        else:
            v = "agrees" if c > s + 0.1 else ("no measurable difference" if abs(c - s) <= 0.1 else "disagrees")
            out.append({"claim": "higher gain", "verdict": v, "detail": f"gain chosen {c:.4g} dB vs suggested {s:.4g} dB"})
    if "balanc" in w:
        c, s = chosen.get("imbalance"), sugg.get("imbalance")
        if c is None or s is None:
            out.append({"claim": "balanced", "verdict": "not measurable", "detail": "no mirror node in one of the decks"})
        else:
            v = "agrees" if c < s - IMB_TOL else ("no measurable difference" if abs(c - s) <= IMB_TOL else "disagrees")
            out.append({"claim": "balanced", "verdict": v, "detail": f"|out - mirror node| chosen {c:.3g} V vs suggested {s:.3g} V (tolerance {IMB_TOL:g} V)"})
    if re.search(r"saturat|triode", w):
        c, s = chosen.get("unsat"), sugg.get("unsat")
        if c is None or s is None:
            out.append({"claim": "saturation", "verdict": "not measurable", "detail": "no region table"})
        else:
            v = "agrees" if len(c) < len(s) else ("no measurable difference" if sorted(c) == sorted(s) else "disagrees")
            out.append({"claim": "saturation", "verdict": v, "detail": f"not saturated chosen {sorted(c)} vs suggested {sorted(s)}"})
    return out
