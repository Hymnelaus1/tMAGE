#!/usr/bin/env python3
"""Independent manual slew reference (does not import engine/methods.py). Definition (docs/47):
unity-gain follower, C_L = 1 pF, input step = input range intersected with the follower's own output range (DC sweep, |vout-vin| < 10 mV),
10 ps edges, SR+ and SR- = 20-80 % average slope, SR = min(SR+, SR-); tail current from the .op before the step; hand bound I_tail / C_L.
Usage: source config/env.sh; python3 validation/manual_tb/slew_manual.py [circuit ...]"""
import json, re, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_decks as K   # only the hand-written pin orders, bias and instance helper
# operating point of the latest full run (card search): DAI90 80 uA, DAP90 vbias 0.8 V, DAX90 vbias 0.5 V
K.C["DAI90"].update(ib=80e-6, vcm=0.9, icmr=(0.64, 1.16))
TAIL = {"DA90_golden": "m2", "DA90_half": "m2", "DA90_small": "m2", "DAX90": "mtail", "DAP90": "mt", "DAI90": "mt", "da5_nmos_ref": "mt", "da5_pmos_ref": "mt", "da5_nmos_res": "mt"}

def run(wd, name, text):
    (wd / f"{name}.sp").write_text(text)
    subprocess.run(["hspice", "-i", f"{name}.sp", "-o", name], cwd=wd, capture_output=True, timeout=300)
    return (wd / f"{name}.lis").read_text(errors="replace")

def follow_range(c, wd):
    """Input levels where the follower output tracks the input within 10 mV."""
    lis = run(wd, "follow", "\n".join(K.head(c, "follower DC range") + ["vdd vdd 0 1.2", "vin in 0 0.6", K.inst(c, "f", "in", "out", "out", "vdd"),
          ".dc vin 0 1.2 0.005", ".print dc v(in) v(out)", ".end", ""]))
    pts = [(float(a), float(b)) for a, b in re.findall(r"^\s*([0-9.]+[mu]?)\s+([-0-9.]+[mu]?)\s*$", lis.replace("m ", "e-3 "), re.M)
           if True] if False else []
    # robust parse of the .print table (values may carry SI suffixes)
    si = {"m": 1e-3, "u": 1e-6, "n": 1e-9, "": 1.0}
    rows = []
    for l in lis.splitlines():
        t = l.split()
        if len(t) == 3:
            try:
                rows.append(tuple(float(x[:-1]) * si[x[-1]] if x[-1] in "mun" else float(x) for x in t[1:]))
            except ValueError:
                pass
    ok = [vi for vi, vo in rows if abs(vo - vi) < 0.01]
    return (min(ok), max(ok)) if ok else None

def main():
    names = sys.argv[1:] or list(TAIL)
    out = {}
    for n in names:
        c = K.C[n]; wd = HERE / n / "slew_v47"; wd.mkdir(parents=True, exist_ok=True)
        fr = follow_range(c, wd)
        lo, hi = max(c["icmr"][0], fr[0] + 0.03), min(c["icmr"][1], fr[1] - 0.03)
        a, b = lo + 0.2 * (hi - lo), lo + 0.8 * (hi - lo)
        x = "xf"
        lis = run(wd, "slew", "\n".join(K.head(c, f"manual slew {lo:.3f}->{hi:.3f}") + ["vdd vdd 0 1.2",
              f"vin in 0 pulse({lo:.4f} {hi:.4f} 5n 10p 10p 20n 50n)", K.inst(c, "f", "in", "out", "out", "vdd"), "cl out 0 1p",
              ".tran 2p 50n", f".meas tran itail find par('abs(i1({x}.{TAIL[n]}))') at=4n",
              f".meas tran t20 when v(out)={a:.5f} rise=1", f".meas tran t80 when v(out)={b:.5f} rise=1",
              f".meas tran f80 when v(out)={b:.5f} fall=1", f".meas tran f20 when v(out)={a:.5f} fall=1", ".end", ""]))
        m = {k.lower(): float(v) for k, v in re.findall(r"^\s*(itail|t20|t80|f80|f20)\s*=\s*([-+0-9.eE]+)", lis, re.M | re.I)}
        srp = (b - a) / (m["t80"] - m["t20"]); srn = (b - a) / (m["f20"] - m["f80"])
        r = dict(follow=fr, step=(round(lo, 4), round(hi, 4)), sr_rise=srp, sr_fall=srn, sr=min(srp, srn), itail=m["itail"], limit=m["itail"] / 1e-12)
        r["ratio"] = r["sr"] / r["limit"]
        out[n] = r
        print(f"{n:13s} follow {fr[0]:.3f}..{fr[1]:.3f}  step {lo:.3f}->{hi:.3f}  SR+ {srp/1e6:6.1f}  SR- {srn/1e6:6.1f}  SR {r['sr']/1e6:6.1f} V/us   "
              f"I_tail {m['itail']*1e6:6.1f} uA -> I/CL {r['limit']/1e6:6.1f} V/us  ratio {r['ratio']:.2f}", flush=True)
    old = json.loads((HERE / "slew_v47.json").read_text()) if (HERE / "slew_v47.json").exists() else {}
    old.update(out); (HERE / "slew_v47.json").write_text(json.dumps(old, indent=1))

if __name__ == "__main__":
    main()
