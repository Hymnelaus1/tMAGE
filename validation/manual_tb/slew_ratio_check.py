#!/usr/bin/env python3
"""Manual check of slew definitions against the textbook limit (engine not used).
Per circuit: follower step inside input range and follower output range, 10 ps edges, C_L = 1 pF.
Peak dV/dt inside the 20-80 % window (both edges), 20-80 % average slope, I_tail from .op, C_tot = C_L + Cdtot of the two
output-node devices (textbook 5T, Sedra/Razavi), ratios to I_tail/C_L and I_tail/C_tot."""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "scripts")]
import make_decks as K, slew_manual as SM  # noqa: E402
from score_golden import parse_op  # noqa: E402
SM.K.C["DAI90"].update(ib=80e-6, vcm=0.9, icmr=(0.64, 1.16))
OUTDEV = {"DA90_golden": ("m6", "m4"), "DA90_half": ("m6", "m4"), "DA90_small": ("m6", "m4"), "DAX90": ("mb", "mlo"), "DAP90": ("m2", "m4"),
          "DAI90": ("m2", "m4"), "da5_nmos_ref": ("m2", "m4"), "da5_pmos_ref": ("m2", "m4"), "da5_nmos_res": ("m2", "m4")}
res = {}
for n in OUTDEV:
    c = K.C[n]; wd = HERE / n / "slew_ratio"; wd.mkdir(parents=True, exist_ok=True)
    fr = SM.follow_range(c, wd)
    lo, hi = max(c["icmr"][0], fr[0] + 0.03), min(c["icmr"][1], fr[1] - 0.03)
    a, b = lo + 0.2 * (hi - lo), lo + 0.8 * (hi - lo)
    lis = SM.run(wd, "slew", "\n".join(K.head(c, "slew ratio check") + ["vdd vdd 0 1.2",
          f"vin in 0 pulse({lo:.4f} {hi:.4f} 5n 10p 10p 20n 50n)", K.inst(c, "f", "in", "out", "out", "vdd"), "cl out 0 1p",
          "cder out dsn 1f", "vder dsn 0 0", ".op", ".tran 1p 50n",
          f".meas tran itail find par('abs(i1(xf.{SM.TAIL[n]}))') at=4n",
          f".meas tran t20 when v(out)={a:.5f} rise=1", f".meas tran t80 when v(out)={b:.5f} rise=1",
          f".meas tran f80 when v(out)={b:.5f} fall=1", f".meas tran f20 when v(out)={a:.5f} fall=1",
          ".meas tran pk_r max par('i(vder)/1f') from='t20' to='t80'", ".meas tran pk_f min par('i(vder)/1f') from='f80' to='f20'", ".end", ""]))
    m = {k.lower(): float(v) for k, v in re.findall(r"^\s*(itail|t20|t80|f80|f20|pk_r|pk_f)\s*=\s*([-+0-9.eE]+)", lis, re.M | re.I)}
    op = parse_op(lis)
    dev = {str(k[1]).lower(): v for k, v in op.items() if str(k[0]).lower() == "xf"}
    cpar = sum(dev[d].get("cdtot", 0.0) for d in OUTDEV[n] if d in dev)
    ctot = 1e-12 + cpar
    avg = min((b - a) / (m["t80"] - m["t20"]), (b - a) / (m["f20"] - m["f80"]))
    pk = min(m["pk_r"], abs(m["pk_f"]))
    lcl, ltot = m["itail"] / 1e-12, m["itail"] / ctot
    r = dict(step=(round(lo, 3), round(hi, 3)), itail_ua=m["itail"] * 1e6, cpar_ff=cpar * 1e15, peak=pk / 1e6, avg2080=avg / 1e6,
             lim_cl=lcl / 1e6, lim_ctot=ltot / 1e6, peak_ratio_ctot=pk / ltot, avg_ratio_ctot=avg / ltot, peak_ratio_cl=pk / lcl)
    res[n] = r
    print(f"{n:13s} step {lo:.3f}->{hi:.3f} ({hi-lo:.3f} V)  Cpar {r['cpar_ff']:5.0f} fF  I/CL {r['lim_cl']:6.1f}  I/Ctot {r['lim_ctot']:6.1f}  "
          f"peak {r['peak']:6.1f} ({r['peak_ratio_ctot']:.2f}x I/Ctot)  20-80% {r['avg2080']:6.1f} ({r['avg_ratio_ctot']:.2f}x)", flush=True)
(HERE / "slew_ratio_check.json").write_text(json.dumps(res, indent=1))
