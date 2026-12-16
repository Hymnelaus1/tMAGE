#!/usr/bin/env python3
"""Slew method check without an LLM: build the slew deck with the script suggestion for each card, simulate, print the values
and the physical checks (docs/47). Usage: source config/env.sh; python3 scripts/slew_direct_check.py <workdir> card.json ..."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import methods as M, sim  # noqa: E402
LIB = ".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
wd = Path(sys.argv[1]); wd.mkdir(parents=True, exist_ok=True)
for cf in sys.argv[2:]:
    card = json.load(open(cf))
    name = Path(cf).parent.name if Path(cf).name == "card.json" else Path(cf).stem
    dutf = card["dut_file"] if Path(card["dut_file"]).is_absolute() else str(ROOT / card["dut_file"])
    if not Path(dutf).exists():
        dutf = str(Path(cf).parent / "circuit.sp")
    dut = "\n".join(l for l in Path(dutf).read_text().splitlines() if not l.strip().lower().startswith(".lib"))
    p = M.resolve("tran_slew", {}, card)
    (body, meas), p = M.build("tran_slew", card, card["subckt"], p)
    tag = name[:40].replace(":", "-")
    (wd / f"{tag}.sp").write_text(f"* slew check {name}\n{LIB}\n{dut}\n{body}\n{meas}\n.end\n")
    sim.run_hspice(wd, f"{tag}.sp")
    v = sim.read_measures(wd, tag)
    probs = M.validate("tran_slew", v, p, card)
    f = lambda k, s=1e-6: ("%.4g" % (v[k] * s)) if v.get(k) is not None else "-"
    print(f"{name[:34]:34s} step {p['vl']:.2f}->{p['vh']:.2f}  SR {f('slewrate')} (rise {f('sr_rise')}, fall {f('sr_fall')}, peak {f('sr_peak')}) V/us  "
          f"itail {f('itail', 1e6)} uA  I/CL {f('sr_limit')}  ratio {('%.2f' % (v['slewrate']/v['sr_limit'])) if v.get('sr_limit') and v.get('slewrate') else '-'}  "
          f"avg {f('sr_avg')}  steer {f('pair_steer', 1)}  problems: {probs or 'none'}", flush=True)
