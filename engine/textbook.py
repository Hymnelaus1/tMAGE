"""Textbook check (Sedra/Smith, Razavi) of a measured result, from the candidate's OWN .op table.

The first-order formulas of the one-stage mirror-load OTA ("5T") are evaluated with gm, gds, gmb, Id and capacitances read
from the .lis operating-point table of the deck that produced the number, and compared with the measured value. No golden
number is used, so the check also works for circuits that have no golden reference.

A card enables it with a `textbook` entry that names the four roles of the 5T (device names inside the subckt):
    "textbook": {"type": "ota5t", "pair_out": "m6", "load_out": "m4", "load_diode": "m5", "tail": "m2"}
`pair_out` is the input device on the output side, `load_out` the mirror device on the output side, `load_diode` the
diode-connected mirror device, `tail` the tail current source. `psrr_equals_ad: true` states that Avdd is about 0 dB (NMOS input + PMOS
mirror load); without it the PSRR formula is not applied. Cards without the entry are not checked (verdict None).

Bands (same as docs/33 section 3.1 and the DA lab): gain/CMRR/PSRR within 1.5 dB, slew rate and power within 15 %.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from score_golden import parse_op  # noqa: E402  (read-only use: the .lis operating-point parser)
import mospath  # noqa: E402  (device key of a table entry, S2)
from timescale import SR_BOUND  # noqa: E402  (R24: one slew-ratio band)

DB_BAND, REL_BAND = 1.5, 0.15


def has_textbook(card):
    t = (card or {}).get("textbook")
    return bool(t) and t.get("type") == "ota5t"


def _copy(devs, names, prefer=("xd", "xdut", "x0", "xi0")):
    """The device table of one DUT instance: the preferred copy name, else the first instance that holds every device.
    """
    insts = {}
    for (inst, name), d in devs.items():
        insts.setdefault(str(inst).lower(), {})[str(name).lower()] = d
    for p in prefer:
        if p in insts and all(n in insts[p] for n in names):
            return insts[p]
    for dd in insts.values():
        if all(n in dd for n in names):
            return dd
    return None


def predict(card, lis_text, cl, vdd=None):
    """First-order predictions from the op table of the first complete DUT copy; {} if the table or the card is missing."""
    if not has_textbook(card) or not lis_text:
        return {}
    t = card["textbook"]
    roles = (t["pair_out"], t["load_out"], t["load_diode"], t["tail"])
    mp = card.get("mos_paths")
    if mp:   # wrapper technologies: one wrapper instance per transistor (xdut.xm2): group by DUT copy, key by the DUT-level device name
        devs = {}
        for copy, key, d in mospath.keyed(lis_text, mp):
            devs[(copy, key)] = d
    else:
        devs = parse_op(lis_text)
    op = _copy(devs, roles)
    if not op:
        return {}
    try:
        pair, lo, ld, tail = (op[r.lower()] for r in roles)
        gm1 = pair["gm"]
        rout = 1.0 / (pair["gds"] + lo["gds"])
        ctot = cl + pair["cdtot"] + lo["cdtot"]
        ad = gm1 * rout
        rss = 1.0 / tail["gds"]
        ropar = 1.0 / (pair["gds"] + ld["gds"])
        # Sedra 9.139 with the body-effect factor of the pair (bulk at the negative supply), see knowledge/golden90/01_DA/book_check.json
        cmrr = 20 * math.log10(2 * gm1 * rss * ld["gm"] * ropar) - 20 * math.log10(gm1 / (gm1 + pair.get("gmb", 0.0)))
        f3 = 1.0 / (2 * math.pi * rout * ctot)
        fu = gm1 / (2 * math.pi * ctot)
        fp = ld["gm"] / (2 * math.pi * (ld["cgs"] + lo["cgs"]))
        pm = 180 - math.degrees(math.atan(fu / f3)) - math.degrees(math.atan(fu / fp)) + math.degrees(math.atan(fu / (2 * fp)))
        itail = abs(tail["id"])
        res = {"ad_db": 20 * math.log10(ad), "cmrr_db": cmrr, "bw_hz": f3, "ugf_hz": fu, "pm_deg": pm,
               "sr_vus": itail / ctot / 1e6, "itail_a": itail, "ctot_f": ctot, "gm1_s": gm1, "rout_ohm": rout}
        if t.get("psrr_equals_ad"):  # Avdd ~ 0 dB only for NMOS input + PMOS mirror load (output follows VDD); not for the PMOS-input version
            res["psrr_db"] = res["ad_db"]
        if vdd:
            res["ref_branch"] = bool(t.get("ref_branch"))   # the estimate then includes the reference current, wherever its source sits
            res["power_w"] = (vdd - float((card.get("bias") or {}).get("vss") or 0.0)) * (itail + (float((card.get("bias") or {}).get("ibias") or 0.0) if t.get("ref_branch") else 0.0))
        return res
    except (KeyError, ZeroDivisionError, ValueError):
        return {}


# measured metric -> (prediction key, unit conversion of the measured value to the prediction's unit, band kind)
CHECKS = {"gain": ("ad_db", 1.0, "db"), "bw": ("bw_hz", 1.0, "rel"), "ugf": ("ugf_hz", 1.0, "rel"), "phase_margin": ("pm_deg", 1.0, "deg"),
          "ad_db": ("ad_db", 1.0, "db"), "cmrr": ("cmrr_db", 1.0, "db"), "psrr": ("psrr_db", 1.0, "db"),
          "slewrate": ("sr_vus", 1e-6, "slew"), "power": ("power_w", 1.0, "rel")}
SLEW_BAND = SR_BOUND  # 20-80 % slew vs I_tail/C_tot: methods.SR_BOUND (docs/47), defined once in timescale.py


def compare(pred, vals):
    """List of dicts {metric, measured, predicted, ok, formula note} for every metric present in both."""
    out = []
    for metric, (pk, k, band) in CHECKS.items():
        if pk not in pred or metric not in vals:
            continue
        total = metric == "power" and pred.get("ref_branch") and vals.get("power_total") is not None
        m, p = vals["power_total" if total else metric] * k, pred[pk]
        if band == "slew":
            ok = bool(p) and SLEW_BAND[0] <= m / p <= SLEW_BAND[1]
        else:
            ok = abs(m - p) <= DB_BAND if band == "db" else abs(m - p) <= 5.0 if band == "deg" else (abs(m - p) <= REL_BAND * abs(p) if p else False)
        out.append({"metric": metric, "measured": m, "predicted": p, "ok": ok,
                    "band": f"{DB_BAND} dB" if band == "db" else "5 deg" if band == "deg" else
                    f"{SLEW_BAND[0]:g}-{SLEW_BAND[1]:g} x I_tail/C" if band == "slew" else f"{int(REL_BAND * 100)} %"})
    return out


def problems(card, lis_text, cl, vals, vdd=None):
    """(comparison rows, problem strings for the model). Empty lists when the card has no textbook entry or no op table."""
    pred = predict(card, lis_text, cl, vdd)
    if not pred:
        return [], []
    rows = compare(pred, vals)
    bad = [f"textbook check: {r['metric']} measured {r['measured']:.4g}, first-order estimate from this deck's own .op is {r['predicted']:.4g} "
           f"(allowed band {r['band']}); the deck probably does not measure what it claims (drive, bias, node or normalisation)"
           for r in rows if not r["ok"]]
    return rows, bad
