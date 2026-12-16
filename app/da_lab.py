#!/usr/bin/env python3
"""DA lab: interactive one-stage differential amplifier (diffamp_basic) on SAED90 + HSPICE.

Separate from the main tMAGE UI (app/server.py, port 8765). Standard library only, Python 3.9 compatible.
Serves app/static/da_lab.html and a small JSON API on 127.0.0.1:8766:
  POST /api/sim      {"params": {...}, "seq": n, "client": "id"}  -> metrics, op table, bode curve, hints
  POST /api/sim_netlist {"devices": {"m0": {"w": um, "l": um}, ... m2 m4 m5 m6}, "bias": {...}, "seq", "client"}
                     -> same result JSON; strict validation (only those 5 devices, only numeric W/L in range)
  POST /api/llm_check {devices, bias, llm:{model,host,config,candidates}} -> starts the tMAGE LLM run in the background
  GET  /api/llm_status?id=&since=  /  GET /api/llm_hosts   -> progress + comparison result / Ollama host reachability
  POST /api/waves {"kind":"lab","run_dir"} | {"kind":"llm","lab_dir","cand"} -> waveforms of COPIES of those decks
  GET  /api/golden                                                -> golden parameter set + limits
  GET  /api/decks?p=<json>                                        -> DUT + decks as text (no simulation)
  GET  /api/zip?p=<json>                                          -> the same as a zip file
Engine modules are imported read-only (engine/sim.py for the HSPICE environment, scripts/score_golden.py for the
.lis operating-point parser).
"""
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import zipfile
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim  # noqa: E402  (read-only use: hspice_env, parse_measure_file)
import score_golden as sg  # noqa: E402  (read-only use: parse_op, pick, num)
import da_lab_llm as llm  # noqa: E402  (LLM testbench check, helper module in app/)
import da_lab_wave as wave  # noqa: E402  (waveforms of re-simulated deck copies, helper module in app/)

STATIC = Path(__file__).resolve().parent / "static"
HOST = os.environ.get("DA_LAB_HOST", "127.0.0.1")
PORT = int(os.environ.get("DA_LAB_PORT", "8866"))
RUNS = Path(os.environ.get("DA_LAB_RUNS", str(ROOT / "work" / "da_lab_runs")))
MAX_PAR = 4                      # at most 4 HSPICE processes at once
KEEP_DIRS = 30                   # run directories kept
KEEP_WAVE_DIRS = 10              # waveform re-simulation directories kept (counted separately)
KEEP_AGE_S = 3600
PDK_LINE = ".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
GOLD_DIR = ROOT / "knowledge" / "golden90"

# ---------------------------------------------------------------- parameters
GOLDEN = OrderedDict([
    ("w_in", 4.0), ("l_in", 0.3), ("nf_in", 2),          # m0 (and m6 when matched), W/L in um
    ("unmatch", False), ("w_in6", 4.0), ("l_in6", 0.3),  # m6 values used only when unmatch is on
    ("w_mir", 8.0), ("l_mir", 0.3), ("nf_mir", 2),       # m4 (and m5 when matched)
    ("split_mir", False), ("w_mir5", 8.0), ("l_mir5", 0.3),  # m5 values used only when split_mir is on
    ("w_tail", 8.0), ("l_tail", 0.3), ("nf_tail", 2),    # m2
    ("vbias", 0.5), ("vcm", 0.9), ("vdd", 1.2), ("cl_pf", 1.0),
])
LIMITS = {
    "w_in": (0.2, 100.0), "w_in6": (0.2, 100.0), "w_mir": (0.2, 100.0), "w_mir5": (0.2, 100.0), "w_tail": (0.2, 100.0),
    "l_in": (0.1, 2.0), "l_in6": (0.1, 2.0), "l_mir": (0.1, 2.0), "l_mir5": (0.1, 2.0), "l_tail": (0.1, 2.0),
    "nf_in": (1, 20), "nf_mir": (1, 20), "nf_tail": (1, 20),
    "vbias": (0.0, 1.4), "vcm": (0.0, 1.4), "vdd": (0.8, 1.4), "cl_pf": (0.05, 100.0),
}
DEVICES = OrderedDict([("m2", "n"), ("m6", "n"), ("m0", "n"), ("m4", "p"), ("m5", "p")])
MIN_FINGER_UM = 0.12


def clean_params(raw):
    """Clamp/convert the request parameters; unknown keys are dropped, missing keys take golden values."""
    p = OrderedDict()
    raw = raw if isinstance(raw, dict) else {}
    for k, g in GOLDEN.items():
        v = raw.get(k, g)
        if k in ("unmatch", "split_mir"):
            p[k] = bool(v)
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = float(g)
        if v != v or v in (float("inf"), float("-inf")):
            v = float(g)
        lo, hi = LIMITS[k]
        v = min(max(v, lo), hi)
        p[k] = int(round(v)) if k.startswith("nf_") else v
    if not p["unmatch"]:
        p["w_in6"], p["l_in6"] = p["w_in"], p["l_in"]
    if not p["split_mir"]:
        p["w_mir5"], p["l_mir5"] = p["w_mir"], p["l_mir"]
    return p


def um(v):
    return "%gu" % float("%.5g" % v)


def dut_text(p):
    """DUT with literal W/L/nf per device (same layout as knowledge/golden90/01_DA/dut.inc)."""
    w6, l6 = (p["w_in6"], p["l_in6"]) if p["unmatch"] else (p["w_in"], p["l_in"])
    w5, l5 = (p["w_mir5"], p["l_mir5"]) if p["split_mir"] else (p["w_mir"], p["l_mir"])
    lines = netlist_lines(p, w6, l6, w5, l5)
    if "iref_ua" in p:
        # vbias is now a local mirror-gate node, shared by Mref and M2.
        lines = ["* DA Lab V5: 1:1 NMOS tail mirror",
                 ".subckt diffamp_basic vdd vinn vinp vout vss",
                 "Iref vdd vbias %gu" % p["iref_ua"],
                 "Mref vbias vbias vss vss n12 w=%s l=%s nf=%d m=1" %
                 (um(p["w_tail"]), um(p["l_tail"]), p["nf_tail"])] + lines[4:]
    return "\n".join(lines)


def netlist_lines(p, w6, l6, w5, l5):
    return [
        "* DA lab : diffamp_basic, 5T NMOS-input pair, PMOS mirror load, NMOS tail (SAED90 n12/p12, TT_12)",
        "* Same topology/pins as knowledge/golden90/01_DA/dut.inc",
        "* PINS: vbias vdd vinn vinp vout vss",
        ".subckt diffamp_basic vbias vdd vinn vinp vout vss",
        "m2 net34 vbias vss vss n12 w=%s l=%s nf=%d m=1" % (um(p["w_tail"]), um(p["l_tail"]), p["nf_tail"]),
        "m6 vout vinn net34 vss n12 w=%s l=%s nf=%d m=1" % (um(w6), um(l6), p["nf_in"]),
        "m0 net37 vinp net34 vss n12 w=%s l=%s nf=%d m=1" % (um(p["w_in"]), um(p["l_in"]), p["nf_in"]),
        "m4 vout net37 vdd vdd p12 w=%s l=%s nf=%d m=1" % (um(p["w_mir"]), um(p["l_mir"]), p["nf_mir"]),
        "m5 net37 net37 vdd vdd p12 w=%s l=%s nf=%d m=1" % (um(w5), um(l5), p["nf_mir"]),
        ".ends diffamp_basic", ""]


def g(x):
    return "%.6g" % x


def deck_head(title, p):
    return ["* DA lab " + title, ".option post=2 ingold=2 measdgt=7", ".temp 25", PDK_LINE, ".include 'dut.inc'"]


def supplies(p):
    return ["vdd vdd 0 " + g(p["vdd"]), "vss vss 0 0", "vbias vbias 0 " + g(p["vbias"])]


def make_decks(p):
    """Golden-method decks (tb_ac_loop/tb_op/tb_power_area, tb_cmrr, tb_psrr, tb_tran_slew/tb_offset) with the user's
    bias values. The op and power single-point .dc live in the ac_loop deck, the offset follower in the tran deck."""
    vcm, cl = g(p["vcm"]), g(p["cl_pf"] * 1e-12)
    tail_current = "abs(i(vdd))"
    if "iref_ua" in p:
        tail_current += "-" + g(p["iref_ua"] * 1e-6)
    # ac_loop + op table + power
    ac = deck_head("ac_loop + op + power: balanced +-0.5 V drive (1 V differential) at VCM", p) + supplies(p) + [
        "vcm cm 0 " + vcm,
        "vinp vinp cm dc 0 ac 0.5", "vinn vinn cm dc 0 ac -0.5",
        "xi0 vbias vdd vinn vinp vout vss diffamp_basic", "cl vout 0 " + cl,
        ".op", ".dc vcm %s %s 0.1" % (vcm, vcm), ".ac dec 20 10 10g",
        ".meas dc vout_v find v(vout) at=" + vcm,
        ".meas dc net34_v find v(xi0.net34) at=" + vcm,
        ".meas dc net37_v find v(xi0.net37) at=" + vcm,
        ".meas dc itail_a find par('%s') at=%s" % (tail_current, vcm),
        ".meas dc p_w find par('abs(v(vdd)*i(vdd))') at=" + vcm,
        ".meas ac ad_db find vdb(vout) at=10",
        ".meas ac ad_v_v find par('vm(vout)/vm(vinp,vinn)') at=10",
        ".meas ac bw3db_hz when vdb(vout)='ad_db-3.0103' cross=1",
        ".meas ac ugf_hz when vdb(vout)=0 cross=1",
        ".meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 cross=1",
        ".meas ac pm_deg param='180+phase_ugf_deg'",
        ".print ac vdb(vout) vp(vout)", ".end", ""]
    cmrr = deck_head("cmrr: xi0 common-mode drive, xi1 differential drive (identical twin); CMRR = Ad - Acm", p) + supplies(p) + [
        "vcm cm 0 dc %s ac 1" % vcm, "vinp vinp cm dc 0", "vinn vinn cm dc 0",
        "xi0 vbias vdd vinn vinp vout vss diffamp_basic", "cl vout 0 " + cl,
        "vcm2 cm2 0 " + vcm, "vinp2 vinp2 cm2 dc 0 ac 0.5", "vinn2 vinn2 cm2 dc 0 ac -0.5",
        "xi1 vbias vdd vinn2 vinp2 vout2 vss diffamp_basic", "cl2 vout2 0 " + cl,
        ".op", ".ac dec 20 10 1g",
        ".meas ac ad_db find vdb(vout2) at=10", ".meas ac acm_10hz_db find vdb(vout) at=10",
        ".meas ac cmrr_10hz_db param='ad_db-acm_10hz_db'", ".end", ""]
    psrr = deck_head("psrr: xi0 supply carries AC 1, xi1 on a quiet supply gives Ad; PSRR = Ad - Avdd", p) + supplies(p) + [
        "vcm cm 0 " + vcm, "vinp vinp cm dc 0", "vinn vinn cm dc 0",
        "vddn vddn 0 dc %s ac 1" % g(p["vdd"]),
        "xi0 vbias vddn vinn vinp vout vss diffamp_basic", "cl vout 0 " + cl,
        "vcm2 cm2 0 " + vcm, "vinp2 vinp2 cm2 dc 0 ac 0.5", "vinn2 vinn2 cm2 dc 0 ac -0.5",
        "xi1 vbias vdd vinn2 vinp2 vout2 vss diffamp_basic", "cl2 vout2 0 " + cl,
        ".op", ".ac dec 20 10 1g",
        ".meas ac ad_db find vdb(vout2) at=10", ".meas ac avdd_10hz_db find vdb(vout) at=10",
        ".meas ac psrr_10hz_db param='ad_db-avdd_10hz_db'", ".end", ""]
    pulse = llm.slew_pulse(p["vcm"], p["vdd"])
    tran = deck_head("tran_slew + offset: follower step (max dV/dt) and DC follower offset at VCM", p) + supplies(p) + [
        "vin vinp 0 pulse " + pulse,
        "xi0 vbias vdd vout vinp vout vss diffamp_basic", "cl vout 0 " + cl,
        "* 1 fF derivative sensor: i(vder) = 1f * dVout/dt",
        "cder vout dsn 1e-15", "vder dsn 0 0",
        "* offset follower (DC), Vos = Vout - Vin at VCM",
        "vin2 vinp2 0 dc " + vcm, "xi2 vbias vdd vout2 vinp2 vout2 vss diffamp_basic", "cl2 vout2 0 " + cl,
        ".op", ".dc vin2 %s %s 0.1" % (vcm, vcm), ".tran 5p 350n",
        ".meas dc vos_v find par('v(vout2)-v(vinp2)') at=" + vcm,
        ".meas tran sr_pos_raw max par('i(vder)/1e-15') from=20n to=100n",
        ".meas tran sr_pos_vus param='sr_pos_raw*1e-6'",
        ".meas tran sr_neg_raw min par('i(vder)/1e-15') from=170n to=250n",
        ".meas tran sr_neg_vus param='abs(sr_neg_raw)*1e-6'", ".end", ""]
    if "iref_ua" in p:
        for deck in (ac, cmrr, psrr, tran):
            deck[:] = [re.sub(r"^(xi\d+) vbias ", r"\1 ", line) for line in deck
                       if not line.startswith("vbias vbias ")]
    from deckformat import render_deck
    decks = OrderedDict()
    pins = ["vdd", "vinn", "vinp", "vout", "vss"] if "iref_ua" in p else ["vbias", "vdd", "vinn", "vinp", "vout", "vss"]
    for tid, lines in (("ac_loop", ac), ("cmrr", cmrr), ("psrr", psrr), ("tran_slew", tran)):
        body = "\n".join(line for line in lines[1:] if line.strip().lower() != ".end")
        decks[f"tb_{tid}.sp"] = render_deck(tid, "TT", "", "", body, "", pin_order=pins,
                                            provenance={"source": "DA Lab golden method", "DUT": "dut.inc"}).text
    return decks


# ---------------------------------------------------------------- golden numbers / tolerances
def load_golden():
    card = json.loads((GOLD_DIR / "circuits" / "DA90.json").read_text())
    gj = json.loads((GOLD_DIR / "01_DA" / "golden.json").read_text())
    return card, gj


CARD, GOLDJ = load_golden()
M = CARD["metrics"]
# key, label, unit, golden, tolerance dict ({"abs":x} or {"rel":x} or None), display note
METRIC_DEFS = [
    ("ad_db", "Gain Ad", "dB", M["gain"]["golden"], M["gain"]["tol"]),
    ("bw3db_hz", "BW 3 dB", "Hz", M["bw"]["golden"], M["bw"]["tol"]),
    ("ugf_hz", "UGF", "Hz", M["ugf"]["golden"], M["ugf"]["tol"]),
    ("pm_deg", "Phase margin (open loop)", "deg", M["phase_margin"]["golden"], M["phase_margin"]["tol"]),
    ("cmrr_db", "CMRR (10 Hz)", "dB", M["cmrr"]["golden"], M["cmrr"]["tol"]),
    ("psrr_db", "PSRR+ (10 Hz)", "dB", M["psrr"]["golden"], M["psrr"]["tol"]),
    ("sr_pos", "Slew rate +", "V/us", M["slewrate"]["golden"], M["slewrate"]["tol"]),
    ("sr_neg", "Slew rate -", "V/us", GOLDJ["sr_neg_vus"]["value"], {"rel": 0.05}),
    ("vos_v", "Offset Vos (follower)", "V", M["vos"]["golden"], M["vos"]["tol"]),
    ("p_w", "Power", "W", M["power"]["golden"], M["power"]["tol"]),
    ("area_um2", "Gate area (sum W*L)", "um2", GOLDJ["gate_area_um2"]["value"], None),
]


def gate_area(p):
    w6, l6 = (p["w_in6"], p["l_in6"]) if p["unmatch"] else (p["w_in"], p["l_in"])
    w5, l5 = (p["w_mir5"], p["l_mir5"]) if p["split_mir"] else (p["w_mir"], p["l_mir"])
    return (2 if "iref_ua" in p else 1) * p["w_tail"] * p["l_tail"] + p["w_in"] * p["l_in"] + w6 * l6 + p["w_mir"] * p["l_mir"] + w5 * l5


def within(val, golden, tol):
    if val is None or tol is None:
        return None
    if "abs" in tol:
        return abs(val - golden) <= tol["abs"]
    return abs(val - golden) <= tol["rel"] * abs(golden)


# ---------------------------------------------------------------- HSPICE running
SEM = threading.Semaphore(MAX_PAR)
POOL = ThreadPoolExecutor(max_workers=12)
LATEST = {}                      # client id -> highest seq seen
LATEST_LOCK = threading.Lock()
RUN_COUNTER = [0]
CACHE = OrderedDict()
CACHE_LOCK = threading.Lock()
CACHE_MAX = 60


def is_stale(client, seq):
    with LATEST_LOCK:
        return client is not None and LATEST.get(client, 0) > seq


def run_deck(workdir, name, client, seq, timeout=120):
    """Runs one deck. Returns (rc_or_none, ms, cancelled). Kills the process when a newer request supersedes it."""
    t0 = time.time()
    base = name[:-3]
    with SEM:
        if is_stale(client, seq):
            return None, 0, True
        try:
            proc = subprocess.Popen(["hspice", "-i", name, "-o", base], cwd=str(workdir), env=sim.hspice_env(),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return -2, 0, False
        while proc.poll() is None:
            if is_stale(client, seq):
                proc.kill()
                proc.wait()
                return None, int((time.time() - t0) * 1000), True
            if time.time() - t0 > timeout:
                proc.kill()
                proc.wait()
                return -1, int((time.time() - t0) * 1000), False
            time.sleep(0.02)
        return proc.returncode, int((time.time() - t0) * 1000), False


def read_meas(workdir, base):
    res, bad = {}, []
    for ext in ("ma0", "ms0", "mt0"):
        f = Path(workdir) / (base + "." + ext)
        if f.exists():
            gd, bd = sim.parse_measure_file(f)
            res.update(gd)
            bad += bd
    return res, bad


def lis_errors(workdir, base):
    f = Path(workdir) / (base + ".lis")
    if not f.exists():
        return ["no .lis produced (HSPICE failed to start; license/VPN?)"]
    errs = []
    for ln in f.read_text(errors="replace").splitlines():
        low = ln.lower()
        if "**error**" in low or "fatal" in low or "no license" in low:
            errs.append(ln.strip()[:200])
    return errs[:4]


def parse_ac_print(lis_text):
    """[(f, mag_db, phase_deg)] from the '.print ac vdb(vout) vp(vout)' table of the ac_loop deck."""
    pts, on = [], False
    for ln in lis_text.splitlines():
        if not on:
            if ln.strip().startswith("freq") and "volt db" in ln:
                on = True
            continue
        t = ln.split()
        if len(t) == 3:
            try:
                pts.append((float(t[0]), float(t[1]), float(t[2])))
                continue
            except ValueError:
                pass
        if pts and not t:
            break
        if pts and len(t) != 3:
            break
    return pts


def curve_cross(pts, level):
    """First downward crossing of `level` dB (log-f interpolation) -> (f, phase) or None."""
    for a, b in zip(pts, pts[1:]):
        if a[1] >= level > b[1]:
            t = (a[1] - level) / (a[1] - b[1]) if a[1] != b[1] else 0.0
            lf = math.log10(a[0]) + t * (math.log10(b[0]) - math.log10(a[0]))
            return 10 ** lf, a[2] + t * (b[2] - a[2])
    return None


def op_table(lis_text):
    D = sg.parse_op(lis_text)
    dd = sg.pick(D, ["m0", "m2", "m4", "m5", "m6"])
    if dd is None:
        return None
    out = OrderedDict()
    for name, typ in DEVICES.items():
        d = dd[name]
        vds, vdsat, vod = d.get("vds"), d.get("vdsat"), d.get("vod")
        hs = (d.get("region") or "").lower()
        sgn = 1.0 if typ == "n" else -1.0
        if hs.startswith("cut") or (vod is not None and sgn * vod <= 0):
            region = "cutoff"
        elif vds is not None and vdsat is not None and abs(vds) >= abs(vdsat) * 0.999:
            region = "saturation"
        else:
            region = "triode"
        out[name] = {"type": typ, "region": region, "region_hspice": hs, "id": d.get("id"), "gm": d.get("gm"),
                     "gds": d.get("gds"), "gmb": d.get("gmb"), "vgs": d.get("vgs"), "vds": vds, "vth": d.get("vth"),
                     "vdsat": vdsat, "vov": vod, "cgs": d.get("cgs"), "cdtot": d.get("cdtot"),
                     "margin": (abs(vds) - abs(vdsat)) if (vds is not None and vdsat is not None) else None}
    return out


def book_check(op, p, curve_m):
    """First-order textbook predictions from the op table (formulas of knowledge/golden90/01_DA/book_check.json)."""
    if not op:
        return {}
    try:
        gm1, gds6, gds4 = op["m6"]["gm"], op["m6"]["gds"], op["m4"]["gds"]
        rout = 1.0 / (gds6 + gds4)
        ctot = p["cl_pf"] * 1e-12 + op["m6"]["cdtot"] + op["m4"]["cdtot"]
        ad = gm1 * rout
        f3 = 1.0 / (2 * math.pi * rout * ctot)
        fu = gm1 / (2 * math.pi * ctot)
        res = {"ad_db": 20 * math.log10(ad), "bw3db_hz": f3, "ugf_hz": fu}
        cm = op["m5"]["cgs"] + op["m4"]["cgs"]
        fp = op["m5"]["gm"] / (2 * math.pi * cm)
        res["pm_deg"] = 180 - math.degrees(math.atan(fu / f3)) - math.degrees(math.atan(fu / fp)) + math.degrees(math.atan(fu / (2 * fp)))
        rss = 1.0 / op["m2"]["gds"]
        ro, ro3 = 1.0 / gds6, 1.0 / op["m5"]["gds"]
        ropar = ro * ro3 / (ro + ro3)
        # Sedra 9.139 plus the body-effect factor (bulk at VSS: gm/(gm+gmb) of the pair reduces Acm), see book_check.json
        res["cmrr_db"] = 20 * math.log10(2 * gm1 * rss * op["m5"]["gm"] * ropar) - 20 * math.log10(gm1 / (gm1 + op["m6"]["gmb"]))
        res["psrr_db"] = res["ad_db"]                  # A_vdd ~ 0 dB for the mirror-load 5T: PSRR+ = Ad
        itail = abs(op["m2"]["id"])
        res["sr_pos"] = itail / ctot / 1e6
        res["sr_neg"] = itail / ctot / 1e6
        res["p_w"] = p["vdd"] * (itail + p.get("iref_ua", 0) * 1e-6)
        res["area_um2"] = gate_area(p)
        return res
    except (KeyError, TypeError, ZeroDivisionError, ValueError):
        return {}


def book_agree(key, pred, val):
    if pred is None or val is None:
        return None
    if key in ("ad_db", "cmrr_db", "psrr_db"):
        return abs(pred - val) <= 1.5
    if key == "pm_deg":
        return abs(pred - val) <= 5.0
    if key == "area_um2":
        return abs(pred - val) < 1e-9
    return abs(pred - val) <= 0.15 * abs(val) if val else None


def fmt_si(v, unit):
    if v is None:
        return "?"
    for s, f in (("G", 1e9), ("M", 1e6), ("k", 1e3), ("", 1.0), ("m", 1e-3), ("u", 1e-6), ("n", 1e-9)):
        if abs(v) >= f:
            return "%.3g %s%s" % (v / f, s, unit)
    return "%.3g %s" % (v, unit)


def make_hints(p, op, m, errors):
    h = []

    def add(level, text):
        h.append({"level": level, "text": text})

    for e in errors:
        add("bad", "HSPICE: " + e)
    if op:
        o = op
        if o["m2"]["region"] == "cutoff":
            add("bad", "Tail m2 is cut off (Vgs = VBIAS = %.2f V is below Vth %.2f V): no bias current, nothing works. Raise VBIAS." % (p["vbias"], o["m2"]["vth"] or 0))
        elif o["m2"]["region"] == "triode":
            add("bad", "Tail m2 in triode (Vds %s < Vdsat %s): its output resistance collapses (Rss -> 1/gds), so CMRR drops while the gain still looks fine. Raise VCM or lower VBIAS / the tail W/L." % (fmt_si(o["m2"]["vds"], "V"), fmt_si(o["m2"]["vdsat"], "V")))
        for n in ("m0", "m6"):
            if o[n]["region"] == "triode":
                add("bad", "%s in triode (Vds %s < Vdsat %s): its drain sits too close to the tail node. Lower VCM, widen the mirror m4/m5 (smaller |Vgs|), raise VDD or reduce the tail current." % (n, fmt_si(o[n]["vds"], "V"), fmt_si(o[n]["vdsat"], "V")))
            elif o[n]["region"] == "cutoff":
                add("bad", "%s is cut off: VCM is too low for the input pair (needs about Vth + Vov above the tail node)." % n)
        if o["m5"]["region"] != "saturation":
            add("bad", "m5 (diode) is not saturated: tail current or mirror sizing is out of range.")
        if o["m4"]["region"] == "triode":
            add("warn", "m4 in triode (|Vds| %s < |Vdsat| %s): the output is pinned near VDD, typically from mirror/input-pair imbalance (m4 vs m5 or unmatched m0/m6) or a large VCM. Gain collapses and the open-loop output rails." % (fmt_si(abs(o["m4"]["vds"] or 0), "V"), fmt_si(abs(o["m4"]["vdsat"] or 0), "V")))
        elif o["m4"]["region"] == "cutoff":
            add("bad", "m4 is cut off.")
        # near-boundary warning
        for n, d in o.items():
            if d["region"] == "saturation" and d["margin"] is not None and d["margin"] < 0.03:
                add("info", "%s is only %s above its saturation edge: small changes will push it into triode." % (n, fmt_si(d["margin"], "V")))
        if p["unmatch"] and (p["w_in"] != p["w_in6"] or p["l_in"] != p["l_in6"]):
            add("info", "m0/m6 are unmatched: the open-loop balance shifts, see the follower offset Vos and the vout operating point.")
        if p["split_mir"] and (p["w_mir"] != p["w_mir5"] or p["l_mir"] != p["l_mir5"]):
            add("info", "m4/m5 are unmatched: the mirror ratio is no longer 1:1, which shifts the output operating point and the offset.")
    vout = m.get("vout_v")
    if vout is not None and (vout < 0.05 or vout > p["vdd"] - 0.05):
        add("warn", "Open-loop vout = %.3f V sits at a rail: the balanced-drive Ad is measured there, so gain/BW/UGF are not meaningful. Use the follower numbers (Vos, SR) and fix the imbalance." % vout)
    ad = m.get("ad_db")
    if ad is not None and ad < 20:
        add("warn", "Low gain (%.1f dB): increase L of m6/m4 (higher ro), raise gm (W of m0/m6) or check saturation of every device." % ad)
    if m.get("pm_deg") is not None and m["pm_deg"] < 45:
        add("warn", "Phase margin %.0f deg: the mirror pole/zero or a large input pair load limits stability. Try smaller W/L on m4/m5." % m["pm_deg"])
    w6 = p["w_in6"] if p["unmatch"] else p["w_in"]
    w5 = p["w_mir5"] if p["split_mir"] else p["w_mir"]
    for nm, w, nf in (("m0", p["w_in"], p["nf_in"]), ("m6", w6, p["nf_in"]), ("m4", p["w_mir"], p["nf_mir"]), ("m5", w5, p["nf_mir"]), ("m2", p["w_tail"], p["nf_tail"])):
        if w / nf < MIN_FINGER_UM:
            add("warn", "%s finger width W/nf = %.3g um is below the PDK minimum (~%.2f um): lower nf or raise W." % (nm, w / nf, MIN_FINGER_UM))
    if not h:
        add("ok", "All five devices are in saturation: the amplifier is in its designed operating region.")
    return h


# ---------------------------------------------------------------- one simulation request
def new_workdir():
    RUNS.mkdir(parents=True, exist_ok=True)
    RUN_COUNTER[0] += 1
    d = RUNS / ("%s_%03d" % (time.strftime("%H%M%S"), RUN_COUNTER[0] % 1000))
    d.mkdir(parents=True, exist_ok=True)
    return d


def clean_runs():
    try:
        dirs = sorted([d for d in RUNS.iterdir() if d.is_dir()], key=lambda d: d.stat().st_mtime)
    except OSError:
        return
    now = time.time()
    for group, keep in (([d for d in dirs if not d.name.startswith("wave_")], KEEP_DIRS),
                        ([d for d in dirs if d.name.startswith("wave_")], KEEP_WAVE_DIRS)):
        for i, d in enumerate(group):
            if i < len(group) - keep or now - d.stat().st_mtime > KEEP_AGE_S:
                shutil.rmtree(str(d), ignore_errors=True)


def simulate(params, client=None, seq=0):
    return simulate_p(clean_params(params), client, seq)


def simulate_p(p, client=None, seq=0):
    """Runs the four golden-method decks for an already cleaned/validated parameter dict."""
    key = json.dumps(p, sort_keys=True)
    with CACHE_LOCK:
        if key in CACHE and Path(CACHE[key]["run_dir"]).is_dir():   # the page re-reads the decks of run_dir
            hit = dict(CACHE[key])
            hit["cached"] = True
            hit["seq"] = seq
            hit["total_ms"] = 0
            return hit
    t0 = time.time()
    clean_runs()
    wd = new_workdir()
    (wd / "dut.inc").write_text(dut_text(p))
    decks = make_decks(p)
    for n, txt in decks.items():
        (wd / n).write_text(txt)
    futs = {n: POOL.submit(run_deck, wd, n, client, seq) for n in decks}
    times, cancelled = {}, False
    for n, f in futs.items():
        rc, ms, canc = f.result()
        times[n] = ms
        cancelled = cancelled or canc
    if cancelled:
        return {"ok": False, "cancelled": True, "seq": seq}
    errors, failed = [], []
    meas = {}
    for n in decks:
        b = n[:-3]
        mm, bad = read_meas(wd, b)
        meas[b] = mm
        failed += [x for x in bad]
        if not mm and not bad:
            errors += lis_errors(wd, b)[:2]
    acm, cm, ps, tr = meas["tb_ac_loop"], meas["tb_cmrr"], meas["tb_psrr"], meas["tb_tran_slew"]
    lis = (wd / "tb_ac_loop.lis").read_text(errors="replace") if (wd / "tb_ac_loop.lis").exists() else ""
    curve = parse_ac_print(lis)
    op = op_table(lis)
    m = {"ad_db": acm.get("ad_db"), "bw3db_hz": acm.get("bw3db_hz"), "ugf_hz": acm.get("ugf_hz"),
         "pm_deg": acm.get("pm_deg"), "p_w": acm.get("p_w"), "vout_v": acm.get("vout_v"),
         "net34_v": acm.get("net34_v"), "net37_v": acm.get("net37_v"), "itail_a": acm.get("itail_a"),
         "cmrr_db": cm.get("cmrr_10hz_db"), "psrr_db": ps.get("psrr_10hz_db"),
         "sr_pos": tr.get("sr_pos_vus"), "sr_neg": tr.get("sr_neg_vus"), "vos_v": tr.get("vos_v"),
         "area_um2": gate_area(p)}
    # fall back to the curve when a .meas failed (e.g. no 0 dB crossing = None)
    if curve and m["ad_db"] is None:
        m["ad_db"] = curve[0][1]
    if curve and m["ugf_hz"] is None:
        c = curve_cross(curve, 0.0)
        if c:
            m["ugf_hz"], m["pm_deg"] = c[0], 180.0 + c[1]
    if curve and m["bw3db_hz"] is None and m["ad_db"] is not None:
        c = curve_cross(curve, m["ad_db"] - 3.0103)
        if c:
            m["bw3db_hz"] = c[0]
    book = book_check(op, p, m)
    rows = []
    for k, label, unit, gold, tol in METRIC_DEFS:
        v = m.get(k)
        rows.append({"key": k, "label": label, "unit": unit, "value": v, "golden": gold, "tol": tol,
                     "delta": (v - gold) if v is not None else None,
                     "delta_pct": ((v - gold) / abs(gold) * 100.0) if (v is not None and gold) else None,
                     "ok": within(v, gold, tol), "book": book.get(k), "book_ok": book_agree(k, book.get(k), v)})
    if failed:
        errors.append("measures failed: " + ", ".join(sorted(set(failed))))
    bad_open = lis_errors(wd, "tb_ac_loop") if not curve else []
    errors = (bad_open + errors)[:6]
    out = {"ok": True, "seq": seq, "params": p, "metrics": m, "rows": rows, "op": op,
           "curve": [[round(a, 4), round(b, 3), round(c, 2)] for a, b, c in curve],
           "hints": make_hints(p, op, m, errors), "errors": errors,
           "deck_ms": times, "total_ms": int((time.time() - t0) * 1000), "run_dir": str(wd), "cached": False,
           "how": golden_how(decks, meas, m, rows), "dut": dut_text(p)}
    if not errors and op:
        with CACHE_LOCK:
            CACHE[key] = out
            while len(CACHE) > CACHE_MAX:
                CACHE.popitem(last=False)
    return out


# ---------------------------------------------------------------- how a golden-method value was obtained
# metric key -> (deck, .meas names used for it)
GOLD_HOW = OrderedDict([
    ("ad_db", ("tb_ac_loop.sp", ("ad_db",))), ("bw3db_hz", ("tb_ac_loop.sp", ("ad_db", "bw3db_hz"))),
    ("ugf_hz", ("tb_ac_loop.sp", ("ugf_hz",))), ("pm_deg", ("tb_ac_loop.sp", ("ugf_hz", "phase_ugf_deg", "pm_deg"))),
    ("cmrr_db", ("tb_cmrr.sp", ("ad_db", "acm_10hz_db", "cmrr_10hz_db"))),
    ("psrr_db", ("tb_psrr.sp", ("ad_db", "avdd_10hz_db", "psrr_10hz_db"))),
    ("sr_pos", ("tb_tran_slew.sp", ("sr_pos_raw", "sr_pos_vus"))), ("sr_neg", ("tb_tran_slew.sp", ("sr_neg_raw", "sr_neg_vus"))),
    ("vos_v", ("tb_tran_slew.sp", ("vos_v",))), ("p_w", ("tb_ac_loop.sp", ("p_w",))), ("area_um2", (None, ())),
])


def golden_how(decks, meas, m, rows):
    """One entry per lab metric: deck, its .meas lines, the measured value and the comparison already in `rows`."""
    out = []
    for row in rows:
        deck, names = GOLD_HOW[row["key"]]
        lines, note, raw = [], None, OrderedDict()
        if deck:
            for ln in wave.meas_lines(decks[deck]):
                x = wave.parse_meas(ln)
                if x and x["name"] in names:
                    lines.append(ln)
            got = meas.get(deck[:-3]) or {}
            raw = OrderedDict((n, got.get(n)) for n in names)
            if m.get(row["key"]) is not None and got.get(names[-1]) is None:
                note = ".meas %s failed: the value was taken from the printed AC curve" % names[-1]
        else:
            note = "no simulation: sum of W*L of the devices"
        out.append({"key": row["key"], "label": row["label"], "unit": row["unit"], "deck": deck,
                    "method": "golden method" if deck else "computed", "title": decks[deck].split("\n")[0] if deck else None,
                    "meas_lines": lines, "meas": raw, "note": note, "measured": row["value"], "golden": row["golden"],
                    "dev": row["delta"], "dev_pct": row["delta_pct"], "ok": row["ok"], "tol": row["tol"], "textbook": row["book"],
                    "textbook_ok": row["book_ok"], "deck_text": decks[deck] if deck else None})
    return out


# ---------------------------------------------------------------- waveforms (copies are re-simulated, sources only read)
GOLD_DECKS = ("tb_ac_loop.sp", "tb_cmrr.sp", "tb_psrr.sp", "tb_tran_slew.sp")
GOLD_TEST = {"tb_ac_loop.sp": "ac_loop", "tb_cmrr.sp": "cmrr", "tb_psrr.sp": "psrr", "tb_tran_slew.sp": "tran_slew"}
TEST_ORDER = ("ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area")


def wave_run(wd, name):
    return run_deck(wd, name, None, 0, timeout=120)[0]


def wave_dirs():
    return [RUNS, llm.TMAGE_RUNS]


def read_json(path):
    try:
        d = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def golden_sources(base):
    """Golden decks of the schematic an LLM check ran on, rebuilt from its circuit card (bias) and DUT -> files or None."""
    card, dut = read_json(base / "card.json"), None
    if card and (base / "dut.inc").is_file():
        dut = (base / "dut.inc").read_text()
    else:
        job = read_json(base / "job.json")
        card, dut = job.get("golden_card") or {}, job.get("netlist_text")
    b = card.get("bias") or {}
    try:
        p = {"vdd": float(b["vdd"]), "vcm": float(b["vcm"]), "cl_pf": float(b["cl"]) * 1e12}
        if "tail_mirror_ua" in card:
            p["iref_ua"], p["vbias"] = float(card["tail_mirror_ua"]), 0.0
        else:
            p["vbias"] = float(b["vbias"])
    except (KeyError, TypeError, ValueError):
        return None
    if not dut:
        return None
    files = OrderedDict(make_decks(p))
    files["dut.inc"] = dut
    return files


def waves(req):
    """-> (json, http code)."""
    try:
        kind = req.get("kind")
        if kind == "lab":
            src = wave.safe_dir(req.get("run_dir"), wave_dirs())
            names = [n for n in GOLD_DECKS if (src / n).is_file()]
            if not names:
                raise ValueError("no golden-method decks in %s" % src)
            clean_runs()
            decks, wd = wave.run_waves(src, names, RUNS, wave_run)
            for n, d in decks.items():
                d["test"] = GOLD_TEST[n]
            return {"ok": True, "kind": kind, "source_dir": str(src), "wave_dir": wd, "decks": decks}, 200
        if kind != "llm":
            raise ValueError("kind must be 'lab' or 'llm'")
        cand = req.get("cand")
        if isinstance(cand, bool) or not isinstance(cand, int) or not 0 <= cand < 100:
            raise ValueError("cand must be a candidate number")
        try:
            base = wave.safe_dir(req.get("lab_dir"), wave_dirs())
        except ValueError as e:
            if "no longer exists" not in str(e) or not req.get("run_dir"):
                raise
            base = wave.safe_dir(req.get("run_dir"), [llm.TMAGE_RUNS])     # lab copy cleaned up: read the original run
        sub = "cand%d" % cand
        work = next((w for w in (base / "tmage_run" / "work" / sub, base / "work" / sub) if w.is_dir()), None)
        if work is None:
            orig = read_json(base / "result.json").get("run_dir")
            if not orig:
                raise ValueError("no work/%s below %s" % (sub, base))
            work = wave.safe_dir(orig, [llm.TMAGE_RUNS]) / "work" / sub
        work = wave.safe_dir(str(work), wave_dirs())
        tests = read_json(work / "result.json").get("tests") or {}
        used = OrderedDict()
        for tid in TEST_ORDER:
            if tid not in tests:
                continue
            name = llm.deck_used(tid, tests[tid])
            if name == "tran_slew_rail.sp":
                used["tran_slew_rail_swing.sp"] = tid
            used[name] = tid
        names = [n for n in used if (work / n).is_file()]
        if not names:
            raise ValueError("no testbench decks in %s" % work)
        clean_runs()
        decks, wd = wave.run_waves(work, names, RUNS, wave_run)
        for n, d in decks.items():
            t = tests[used[n]]
            d["test"], d["source"] = used[n], t.get("source")
            d["params"] = (t.get("plan") or {}).get("params")
        golden, files = None, golden_sources(base)
        if files:
            src = wave.copy_source(RUNS, files)
            try:
                golden, _ = wave.run_waves(src, list(GOLD_DECKS), RUNS, wave_run)
            finally:
                wave.remove(src)
            for n, d in golden.items():
                d["test"] = GOLD_TEST[n]
        return {"ok": True, "kind": kind, "cand": cand, "source_dir": str(work), "wave_dir": wd, "decks": decks,
                "missing": [n for n in used if n not in names], "golden": golden}, 200
    except ValueError as e:
        return {"ok": False, "invalid": True, "error": str(e)}, 400


# ---------------------------------------------------------------- netlist editor (strict validation)
NL_DEVICES = ("m0", "m2", "m4", "m5", "m6")
NUM_RE = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


class NetlistError(ValueError):
    pass


def strict_num(v, what, lo, hi, unit):
    """Accepts a JSON number or a plain decimal string; anything else (text, bool, nan, inf, SPICE suffixes) is rejected."""
    if isinstance(v, bool) or v is None:
        raise NetlistError("%s: a number is required" % what)
    if isinstance(v, str):
        if not NUM_RE.match(v.strip()):
            raise NetlistError("%s: '%s' is not a number (plain digits only, value in %s)" % (what, v[:20], unit))
        v = float(v.strip())
    elif isinstance(v, (int, float)):
        v = float(v)
    else:
        raise NetlistError("%s: a number is required" % what)
    if v != v or v in (float("inf"), float("-inf")):
        raise NetlistError("%s: not a finite number" % what)
    if not (lo <= v <= hi):
        raise NetlistError("%s = %g %s is outside the allowed range %g to %g %s" % (what, v, unit, lo, hi, unit))
    return v


def netlist_params(req):
    """Builds the parameter dict from {"devices": {m0..m6: {"w": um, "l": um}}, "bias": {...}}. Client text is never
    used in a deck: only the validated numbers are formatted by dut_text()."""
    dev = req.get("devices")
    if not isinstance(dev, dict):
        raise NetlistError("devices: an object with m0, m2, m4, m5, m6 is required")
    for n in dev:
        if n not in NL_DEVICES:
            raise NetlistError("unknown device '%s' (allowed: %s)" % (str(n)[:20], ", ".join(NL_DEVICES)))
    for n in NL_DEVICES:
        if n not in dev:
            raise NetlistError("device %s is missing" % n)
    wl = {}
    for n in NL_DEVICES:
        d = dev[n]
        if not isinstance(d, dict) or set(d.keys()) != {"w", "l"}:
            raise NetlistError("%s: expected exactly {w, l} (only W and L can be edited)" % n)
        wl[n] = (strict_num(d["w"], n + " W", 0.2, 100.0, "um"), strict_num(d["l"], n + " L", 0.1, LIMITS["l_in"][1], "um"))
    raw = OrderedDict()
    fingers = req.get("fingers", {})
    if not isinstance(fingers, dict):
        raise NetlistError("fingers: an object is required")
    for key, value in fingers.items():
        if key not in ("nf_in", "nf_mir", "nf_tail"):
            raise NetlistError("unknown finger group")
        count = strict_num(value, key, *LIMITS[key], "fingers")
        if not count.is_integer():
            raise NetlistError("%s must be an integer" % key)
        raw[key] = int(count)
    bias = req.get("bias") or {}
    if not isinstance(bias, dict):
        raise NetlistError("bias: an object is required")
    for k, v in bias.items():
        if k not in ("vbias", "vcm", "vdd", "cl_pf"):
            raise NetlistError("unknown bias field '%s'" % str(k)[:20])
        raw[k] = strict_num(v, k, LIMITS[k][0], LIMITS[k][1], "pF" if k == "cl_pf" else "V")
    raw["w_tail"], raw["l_tail"] = wl["m2"]
    raw["w_in"], raw["l_in"] = wl["m0"]
    raw["w_in6"], raw["l_in6"] = wl["m6"]
    raw["unmatch"] = wl["m6"] != wl["m0"]
    raw["w_mir"], raw["l_mir"] = wl["m4"]
    raw["w_mir5"], raw["l_mir5"] = wl["m5"]
    raw["split_mir"] = wl["m5"] != wl["m4"]
    return clean_params(raw)


# ---------------------------------------------------------------- LLM testbench check
def llm_check(req):
    """Validates like /api/sim_netlist (numbers only), then starts the background check. Returns (json, http code)."""
    try:
        p = netlist_params(req)
        opts = llm.validate_options(req.get("llm"))
        if opts["config"] == "v5_mirror":
            p["iref_ua"] = strict_num(req.get("iref_ua", 160), "IREF", 1, 1000, "uA")
    except (NetlistError, llm.OptionError) as e:
        return {"ok": False, "invalid": True, "error": str(e)}, 400
    bias = {"vbias": p["vbias"], "vcm": p["vcm"], "vdd": p["vdd"], "cl": p["cl_pf"] * 1e-12}

    if "iref_ua" in p:
        bias["iref_ua"] = p["iref_ua"]

    def lab_fn():
        r = simulate_p(p)
        if "iref_ua" in p:
            baseline = simulate_p({k: v for k, v in p.items() if k != "iref_ua"})
            r = dict(r, metrics=dict(r["metrics"], voltage_sr=baseline["metrics"]["sr_pos"]))
        return r.get("metrics") or {}, {x["key"]: x["book"] for x in r.get("rows", []) if x.get("book") is not None}

    RUNS.mkdir(parents=True, exist_ok=True)
    wd = new_workdir()
    try:
        cid = llm.start(bias, dut_text(p), opts, wd, lab_fn)
    except llm.OptionError as e:
        return {"ok": False, "busy": True, "error": str(e)}, 409
    return {"ok": True, "id": cid, "lab_dir": str(wd), "options": opts}, 200


# ---------------------------------------------------------------- export
def export_files(p):
    p = clean_params(p)
    files = OrderedDict([("dut.inc", dut_text(p))])
    files.update(make_decks(p))
    files["README.txt"] = ("DA lab export. Run e.g.: hspice -i tb_ac_loop.sp -o tb_ac_loop\n"
                           "Decks use the SAED90 TT_12 corner line below; edit the .lib path if your PDK lives elsewhere.\n"
                           + PDK_LINE + "\n\nParameters:\n" + json.dumps(p, indent=1) + "\n")
    return files


def export_zip(p):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, t in export_files(p).items():
            z.writestr("da_lab/" + n, t)
    return buf.getvalue()


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        pass

    def send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def jsend(self, obj, code=200):
        self.send(code, json.dumps(obj, allow_nan=False, default=str))

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html", "/da_lab.html"):
                self.send(200, (STATIC / "da_lab.html").read_bytes(), "text/html; charset=utf-8")
            elif u.path == "/api/_sleep":      # test helper: delays the page load event so headless screenshots see results
                time.sleep(min(float(q.get("ms", ["0"])[0]), 15000) / 1000.0)
                self.send(200, b"GIF89a\x01\x00\x01\x00\x00\x00\x00;", "image/gif")
            elif u.path == "/api/golden":
                self.jsend({"golden": GOLDEN, "limits": LIMITS, "pdk_line": PDK_LINE,
                            "metrics": [{"key": k, "label": l, "unit": un, "golden": gv, "tol": t} for k, l, un, gv, t in METRIC_DEFS]})
            elif u.path == "/api/llm_hosts":
                self.jsend(llm.host_status())
            elif u.path == "/api/llm_status":
                st = llm.status(q.get("id", [""])[0], int(q.get("since", ["0"])[0]))
                self.jsend(st if st else {"ok": False, "error": "unknown check id"}, 200 if st else 404)
            elif u.path in ("/api/decks", "/api/zip"):
                p = json.loads(q.get("p", ["{}"])[0])
                if u.path == "/api/decks":
                    self.jsend(export_files(p))
                else:
                    self.send(200, export_zip(p), "application/zip", {"Content-Disposition": "attachment; filename=da_lab_decks.zip"})
            else:
                self.send(404, "not found", "text/plain")
        except Exception as e:  # noqa: BLE001
            self.jsend({"ok": False, "error": str(e)}, 500)

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/llm_cancel":
                ok = llm.cancel(req.get("id"))
                self.jsend({"ok": ok}, 200 if ok else 404)
                return
            if self.path == "/api/waves":
                obj, code = waves(req if isinstance(req, dict) else {})
                self.jsend(obj, code)
                return
            if self.path == "/api/llm_check":
                obj, code = llm_check(req)
                self.jsend(obj, code)
                return
            if self.path not in ("/api/sim", "/api/sim_netlist"):
                self.send(404, "not found", "text/plain")
                return
            client = str(req.get("client") or "anon")
            seq = int(req.get("seq") or 0)
            if self.path == "/api/sim_netlist":
                try:
                    p = netlist_params(req)
                except NetlistError as e:
                    self.jsend({"ok": False, "invalid": True, "error": str(e)}, 400)
                    return
            with LATEST_LOCK:
                LATEST[client] = max(LATEST.get(client, 0), seq)
            self.jsend(simulate_p(p, client, seq) if self.path == "/api/sim_netlist" else simulate(req.get("params"), client, seq))
        except Exception as e:  # noqa: BLE001
            self.jsend({"ok": False, "error": "%s: %s" % (type(e).__name__, e)}, 500)


def main():
    RUNS.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer((HOST, PORT), H)
    srv.daemon_threads = True
    print("DA lab on http://%s:%d  (runs in %s)" % (HOST, PORT, RUNS), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
