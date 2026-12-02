#!/usr/bin/env python3
"""Self-test of engine/detdecks.py without any LLM: builds the cmrr/psrr/tran_slew skeleton decks, runs HSPICE and applies
the validators. Usage: source config/env.sh; python3 scripts/detdecks_selftest.py <workdir> [--dut file] [--vcm V --vbias V --cl F]"""
import argparse, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import detdecks, sim  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("workdir")
ap.add_argument("--dut", default=str(ROOT / "knowledge/golden90/01_DA/dut.inc"))
ap.add_argument("--vcm", type=float); ap.add_argument("--vbias", type=float); ap.add_argument("--cl", type=float)
a = ap.parse_args()
wd = Path(a.workdir); wd.mkdir(parents=True, exist_ok=True)
card = json.load(open(ROOT / "knowledge/golden90/circuits/DA90.json"))
dut = re.search(r"(?is)\.subckt.*?\.ends[^\n]*", Path(a.dut).read_text()).group(0)
s = detdecks.defaults(card)
for k in ("vcm", "vbias", "cl"):
    if getattr(a, k) is not None:
        s[k] = getattr(a, k)
out = {}
for tid in detdecks.DET_TESTS:
    body, meas = detdecks.build(tid, card, card["subckt"], s)
    (wd / f"{tid}.sp").write_text(f"* selftest {tid}\n.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12\n{dut}\n{body}\n{meas}\n.end\n")
    r = sim.run_hspice(wd, f"{tid}.sp")
    vals, failed = sim.read_measures(wd, tid, with_failed=True)
    prob = sim.lis_problems(wd, tid)
    bad = list(prob["errors"]) + detdecks.validate(tid, vals, s)
    out[tid] = {"vals": vals, "problems": bad}
    print(tid, "OK" if not bad and vals else "REJECT", {k: round(v, 4) if abs(v) < 1e5 else float("%.4g" % v) for k, v in vals.items()}, bad)
sr = out["tran_slew"]["vals"].get("slewrate")
if sr:
    print(f"slew rate {sr/1e6:.2f} V/us (rise), fall {abs(out['tran_slew']['vals'].get('slewrate_fall', 0))/1e6:.2f} V/us")
