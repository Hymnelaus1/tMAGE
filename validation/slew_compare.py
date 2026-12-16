#!/usr/bin/env python3
"""Slew runs (--tag) vs the independent manual deck with the same definition (docs/47): follower, input step = the run's own step,
peak dV/dt inside 20-80 % of the output swing reached, both edges, SR = min; I_tail and C_tot from the manual deck's .op.
Usage: source config/env.sh; python3 validation/slew_compare.py _slewpk"""
import glob, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "manual_tb"), str(HERE.parent / "scripts")]
import make_decks as K, slew_manual as SM  # noqa: E402
from score_golden import parse_op  # noqa: E402
SM.K.C["DAI90"].update(ib=80e-6, vcm=0.9, icmr=(0.64, 1.16))
OUT = {"DA90_golden": ("m6", "m4"), "DA90_half": ("m6", "m4"), "DA90_small": ("m6", "m4"), "DAX90": ("mb", "mlo"), "DAP90": ("m2", "m4"),
       "DAI90": ("m2", "m4"), "da5_nmos_ref": ("m2", "m4"), "da5_pmos_ref": ("m2", "m4"), "da5_nmos_res": ("m2", "m4")}
cache = {}

def manual(n, lo, hi):
    key = (n, round(lo, 4), round(hi, 4))
    if key in cache:
        return cache[key]
    c = K.C[n]; wd = HERE / "manual_tb" / n / "slew_runstep"; wd.mkdir(parents=True, exist_ok=True)
    tag = f"s{int(lo*1e4)}_{int(hi*1e4)}"
    l1 = SM.run(wd, tag + "_sw", "\n".join(K.head(c, "swing") + ["vdd vdd 0 1.2", f"vin in 0 pulse({lo} {hi} 5n 10p 10p 20n 50n)",
         K.inst(c, "f", "in", "out", "out", "vdd"), "cl out 0 1p", ".tran 5p 50n", ".meas tran vhi find v(out) at=24n", ".meas tran vlo find v(out) at=49n", ".end", ""]))
    g = {k.lower(): float(v) for k, v in re.findall(r"^\s*(vhi|vlo)\s*=\s*([-+0-9.eE]+)", l1, re.M | re.I)}
    a, b = g["vlo"] + 0.2 * (g["vhi"] - g["vlo"]), g["vlo"] + 0.8 * (g["vhi"] - g["vlo"])
    lis = SM.run(wd, tag, "\n".join(K.head(c, "manual slew") + ["vdd vdd 0 1.2", f"vin in 0 pulse({lo} {hi} 5n 10p 10p 20n 50n)",
          K.inst(c, "f", "in", "out", "out", "vdd"), "cl out 0 1p", "cder out dsn 1f", "vder dsn 0 0", ".op", ".tran 1p 50n",
          f".meas tran itail find par('abs(i1(xf.{SM.TAIL[n]}))') at=4n", f".meas tran t20 when v(out)={a:.5f} rise=1", f".meas tran t80 when v(out)={b:.5f} rise=1",
          f".meas tran f80 when v(out)={b:.5f} fall=1", f".meas tran f20 when v(out)={a:.5f} fall=1",
          ".meas tran pk_r max par('i(vder)/1f') from='t20' to='t80'", ".meas tran pk_f min par('i(vder)/1f') from='f80' to='f20'", ".end", ""]))
    m = {k.lower(): float(v) for k, v in re.findall(r"^\s*(itail|pk_r|pk_f)\s*=\s*([-+0-9.eE]+)", lis, re.M | re.I)}
    dev = {str(k[1]).lower(): v for k, v in parse_op(lis).items() if str(k[0]).lower() == "xf"}
    ctot = 1e-12 + sum(dev[d].get("cdtot", 0) for d in OUT[n] if d in dev)
    cache[key] = (min(m["pk_r"], abs(m["pk_f"])), m["itail"] / ctot)
    return cache[key]

tagname = sys.argv[1] if len(sys.argv) > 1 else "_slewpk"
rows = []
for run in sorted(glob.glob(f"/home/hym/tmagev3/runs/v3m_*{tagname}_*")):
    mm = re.search(rf"v3m_\d+_\d+_(.+?){tagname}_(.+)_r(\d)", run)
    circ, model, rep = mm.groups()
    md = Path(run, "report.md").read_text(errors="replace") if Path(run, "report.md").exists() else ""
    src = re.search(r"^\|\s*tran_slew\s*\|\s*([a-z_]+)\s*\|\s*(\d+)", md, re.M)
    vf = Path(run, "stages/05_verify.json")
    sr = json.loads(vf.read_text())["data"]["runs"][0]["metrics"].get("slewrate") if vf.exists() else None
    sp = sorted(glob.glob(run + "/work/cand0/tran_slew_agent.sp"))
    step = None
    if sp:
        pl = [l for l in open(sp[-1]) if l.lower().startswith("vin ") and "pulse" in l.lower()]
        x = re.findall(r"[-+0-9.eE]+", pl[0].split("pulse", 1)[1]); step = (float(x[0]), float(x[1]))
    man, lim = manual(circ, *step) if step else (None, None)
    llm_ok = "LLM call failed" not in Path(run, "logs/run.log").read_text(errors="replace")
    r = dict(run=Path(run).name, circuit=circ, model=model, rep=rep, llm=llm_ok, src=src.group(1) if src else "?", rounds=src.group(2) if src else "?", step=step,
             sr=sr, manual=man, diff_pct=(sr / man - 1) * 100 if sr and man else None, ratio=sr / lim if sr and lim else None)
    rows.append(r)
    print(f"{circ:13s} {model:18s} r{rep} llm={'ok ' if llm_ok else 'NO '} {r['src']:18s} rounds {r['rounds']}  step {step}  run {sr/1e6 if sr else 0:6.1f}  "
          f"manual {man/1e6 if man else 0:6.1f} V/us  diff {('%+.2f%%' % r['diff_pct']) if r['diff_pct'] is not None else '-':>8s}  "
          f"SR/(I/Ctot) {('%.2f' % r['ratio']) if r['ratio'] else '-'}", flush=True)
json.dump(rows, open(HERE / f"slew_compare{tagname}.json", "w"), indent=1)
ok = [r for r in rows if r["ratio"]]
if ok:
    print(f"\n{len(rows)} runs; diff to manual max {max(abs(r['diff_pct']) for r in ok):.2f} %; ratio min {min(r['ratio'] for r in ok):.2f} max {max(r['ratio'] for r in ok):.2f}; "
          f">= 0.90: {sum(r['ratio'] >= 0.9 for r in ok)}/{len(ok)}")
