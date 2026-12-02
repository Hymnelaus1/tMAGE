#!/usr/bin/env python3
"""LLM-free check of engine/methods.py on several Golden90 circuits: builds each method deck from the card alone,
runs HSPICE, applies the validators and prints the result next to the card's golden value (judging only).
Usage: source config/env.sh; python3 scripts/methods_smoke.py <workdir> [DA90 TSO90 FCO90]"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import methods as M, sim  # noqa: E402
wd = Path(sys.argv[1]); wd.mkdir(parents=True, exist_ok=True)
names = sys.argv[2:] or ["DA90", "TSO90", "FCO90"]
LIB = ".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
KEY = {"cmrr": "cmrr", "psrr": "psrr", "tran_slew": "slewrate", "offset": "vos"}
for name in names:
    cf = ROOT / f"knowledge/golden90/circuits/{name}.json"
    card = json.load(open(cf if cf.exists() else ROOT / f"knowledge/da_variants/{name}.json"))
    ok, why = M.applicable(card)
    print(f"=== {name}: applicable={ok} {why}")
    if not ok:
        continue
    dut = Path(ROOT / card["dut_file"]).read_text()
    dut = "\n".join(l for l in dut.splitlines() if not l.strip().lower().startswith((".lib", ".end ")) or l.strip().lower().startswith(".ends"))
    for tid in ("cmrr", "psrr", "tran_slew", "offset"):
        for servo in ((False, True) if tid in ("cmrr", "psrr") else (False,)):
            (body, meas), p = M.build(tid, card, card["subckt"], {"servo": servo})
            f = f"{name}_{tid}_{'servo' if servo else 'plain'}"
            (wd / f"{f}.sp").write_text(f"* {f}\n{LIB}\n{dut}\n{body}\n{meas}\n.end\n")
            sim.run_hspice(wd, f"{f}.sp")
            prob, vals = sim.lis_problems(wd, f), sim.read_measures(wd, f)
            obs = {}
            if tid in ("cmrr", "psrr"):  # DC output of the plain (no servo) copy D
                pb, pm = M.build_probe(card, card["subckt"], p)
                pf = f"{name}_{tid}_probe"
                (wd / f"{pf}.sp").write_text(f"* probe\n{LIB}\n{dut}\n{pb}\n{pm}\n.end\n")
                sim.run_hspice(wd, f"{pf}.sp")
                obs["dc_out_plain"] = M.op_nodes((wd / f"{pf}.lis").read_text(errors="replace")).get("out_d")
                obs["ad_plain"] = sim.read_measures(wd, pf).get("ad_plain")
            bad = list(prob["errors"][:1]) + (M.validate(tid, vals, p, card, obs) if vals else ["no measures"])
            g = (card["metrics"].get(KEY[tid]) or {}).get("golden")
            v = vals.get(KEY[tid])
            print(f"  {tid:9s} servo={int(servo)} value={v if v is None else float('%.5g' % v)} golden={g if g is None else float('%.5g' % g)}  ad_plain={obs.get('ad_plain') if obs.get('ad_plain') is None else round(obs['ad_plain'], 1)}  {'OK' if not bad else 'REJECT: ' + '; '.join(bad)[:170]}")
