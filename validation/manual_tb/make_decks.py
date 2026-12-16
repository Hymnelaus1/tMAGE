#!/usr/bin/env python3
"""Independent manual HSPICE reference decks for the V3 DA matrix (written by hand, NOT using engine/methods.py).

For each circuit: open-loop differential AC (gain, -3 dB BW, UGF, phase margin), CMRR and PSRR+ at 10 Hz, unity-gain follower
offset, static power (whole subckt incl. internal reference), follower slew (rising, 20-80 % average slope and peak dV/dt).
Usage: source config/env.sh; python3 validation/manual_tb/make_decks.py [circuit ...]   -> validation/manual_tb/<circuit>/ + results.json
"""
import json, re, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
LIB = ".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
# order: subckt pin order expressed with logical names P(+in) N(-in) O VDD VSS B(vbias) I(ibias pin)
# bias = what the generated card (autocard) used in the matrix runs; results_variantcard_bias.json has the old variant-card bias
C = {
 "DA90_golden":  dict(f="knowledge/golden90/01_DA/dut.inc", sub="diffamp_basic", pins="B VDD N P O VSS", vcm=0.9, vb=0.5, icmr=(0.65, 1.15)),
 "DA90_half":    dict(f="validation/manual_tb/DA90_half.inc", sub="diffamp_basic", pins="B VDD N P O VSS", vcm=0.9, vb=0.5, icmr=(0.65, 1.15)),
 "DA90_small":   dict(f="validation/manual_tb/DA90_small.inc", sub="diffamp_basic", pins="B VDD N P O VSS", vcm=0.9, vb=0.5, icmr=(0.65, 1.15)),
 "DAX90":        dict(f="knowledge/da_variants/da_swapped.inc", sub="da_swapped", pins="B N VDD O VSS P", vcm=0.9, vb=0.5, icmr=(0.64, 1.16)),
 "DAP90":        dict(f="knowledge/da_variants/da_pmos.inc", sub="da_pmos", pins="VDD VSS P N O B", vcm=0.33, vb=0.8, icmr=(0.03, 0.63)),
 "DAI90":        dict(f="knowledge/da_variants/da_ibias.inc", sub="da_ibias", pins="O N P I VSS VDD", vcm=0.9, ib=80e-6, icmr=(0.64, 1.16)),
 "da5_nmos_ref": dict(f="circuits/da5/da5_nmos_ref.inc", sub="da5_nmos_ref", pins="VDD VSS P N O", vcm=0.88, icmr=(0.58, 1.18)),
 "da5_pmos_ref": dict(f="circuits/da5/da5_pmos_ref.inc", sub="da5_pmos_ref", pins="O N P VSS VDD", vcm=0.31, icmr=(0.12, 0.49)),
 "da5_nmos_res": dict(f="circuits/da5/da5_nmos_res.inc", sub="da5_nmos_res", pins="VDD VSS P N O", vcm=0.87, icmr=(0.67, 1.08)),
}
# NOTE DAX90: pin 'inn' (6th) is the non-inverting input and 'inp' (2nd) the inverting one (see da_swapped.inc header).

def inst(c, name, p, n, o, vdd, extra=""):
    m = {"P": p, "N": n, "O": o, "VDD": vdd, "VSS": "0", "B": "nb", "I": f"nib{name}"}
    x = f"x{name} " + " ".join(m[k] for k in c["pins"].split()) + f" {c['sub']}{extra}"
    if "I" in c["pins"].split():   # every DUT copy gets its own bias current source (a shared diode node would split the current)
        x = f"ib{name} vdd nib{name} {c['ib']}\n" + x
    return x

def head(c, title):
    s = [f"* {title}", LIB, ".include '%s'" % (ROOT / c["f"]), ".option post=0 numdgt=7 ingold=2", ".temp 25"]
    if "B" in c["pins"].split(): s.append(f"vb nb 0 {c['vb']}")
    return s

def decks(c):
    vcm, (lo, hi) = c["vcm"], c["icmr"]
    d = {}
    # 1) open loop, balanced 1 V differential AC (no servo; DC output checked in the .op)
    d["ac"] = head(c, "open-loop AC") + ["vdd vdd 0 1.2", f"vcm cm 0 {vcm}", "vp p cm dc 0 ac 0.5", "vn n cm dc 0 ac -0.5",
        inst(c, "d", "p", "n", "out", "vdd"), "cl out 0 1p", ".op", ".ac dec 50 1 10g",
        ".meas ac gain find vdb(out) at=10", ".meas ac bw when vdb(out)='gain-3' fall=1", ".meas ac ugf when vdb(out)=0 fall=1",
        ".meas ac ph find vp(out) at=ugf", ".meas ac pm param='180+ph'"]
    # 2) CMRR and PSRR+: three copies at the same DC point
    d["rej"] = head(c, "CMRR / PSRR") + ["vdd vdd 0 1.2", "vdds vdds 0 1.2 ac 1", f"vcm cm 0 {vcm}",
        "vp p cm dc 0 ac 0.5", "vn n cm dc 0 ac -0.5", f"vc cc 0 {vcm} ac 1",
        inst(c, "d", "p", "n", "od", "vdd"), inst(c, "c", "cc", "cc", "oc", "vdd"), inst(c, "s", "cm", "cm", "os", "vdds"),
        "cld od 0 1p", "clc oc 0 1p", "cls os 0 1p", ".ac dec 10 1 1meg",
        ".meas ac ad find vdb(od) at=10", ".meas ac acm find vdb(oc) at=10", ".meas ac avdd find vdb(os) at=10",
        ".meas ac cmrr param='ad-acm'", ".meas ac psrr param='ad-avdd'"]
    # 3) offset, unity-gain follower at vcm
    d["off"] = head(c, "offset follower") + ["vdd vdd 0 1.2", f"vin in 0 {vcm}", inst(c, "f", "in", "out", "out", "vdd"),
        "cl out 0 1p", ".op", ".dc vin %g %g 0.001" % (vcm - 0.01, vcm + 0.01), f".meas dc vos find par('v(out)-v(in)') at={vcm}",
        f".meas dc pwr find par('-1.2*i(vdd)') at={vcm}"]
    # 4) slew: follower, step inside the ICMR
    span = min(0.4, hi - lo - 0.1); vl = round(lo + 0.05, 3); vh = round(vl + span, 3)
    a, b = vl + 0.2 * (vh - vl), vl + 0.8 * (vh - vl)
    d["slew"] = head(c, f"slew follower {vl}->{vh}") + ["vdd vdd 0 1.2", f"vin in 0 pulse({vl} {vh} 20n 10p 10p 200n 400n)",
        inst(c, "f", "in", "out", "out", "vdd"), "cl out 0 1p", ".tran 1p 120n",
        f".meas tran t20 when v(out)={a} rise=1 td=19n", f".meas tran t80 when v(out)={b} rise=1 td=19n",
        f".meas tran sr2080 param='{b - a}/(t80-t20)'", ".meas tran srpk max deriv('v(out)') from=19n to=60n",
        ".meas tran vhi find v(out) at=100n"]
    return {k: "\n".join(v + [".end", ""]) for k, v in d.items()}, (vl, vh)

def meas(lis):
    out = {}
    for m in re.finditer(r"^\s*(\w+)\s*=\s*([-+0-9.eE]+)", lis, re.M):
        k = m.group(1).lower()
        if k in ("gain", "bw", "ugf", "pm", "ad", "acm", "avdd", "cmrr", "psrr", "vos", "pwr", "t20", "t80", "sr2080", "srpk", "vhi"):
            out[k] = float(m.group(2))
    if "failed" in lis.lower():
        out["_failed"] = re.findall(r"^.*failed.*$", lis, re.M | re.I)[:3]
    return out

def main():
    names = sys.argv[1:] or list(C)
    res = {}
    for n in names:
        wd = HERE / n; wd.mkdir(exist_ok=True)
        dd, step = decks(C[n])
        r = {"vcm": C[n]["vcm"], "slew_step": step}
        for k, txt in dd.items():
            (wd / f"{k}.sp").write_text(txt)
            subprocess.run(["hspice", "-i", f"{k}.sp", "-o", k], cwd=wd, capture_output=True, timeout=300)
            r.update(meas((wd / f"{k}.lis").read_text(errors="replace")) if (wd / f"{k}.lis").exists() else {f"{k}_error": "no lis"})
        res[n] = r
        print(n, {k: (float("%.4g" % v) if isinstance(v, float) else v) for k, v in r.items()}, flush=True)
    old = json.loads((HERE / "results.json").read_text()) if (HERE / "results.json").exists() else {}
    old.update(res)
    (HERE / "results.json").write_text(json.dumps(old, indent=1))

if __name__ == "__main__":
    main()
