#!/usr/bin/env python3
"""Mechanics test of engine/agent.py with a FAKE model (no LLM): round 1 gives deliberately wrong plans, round 2 follows the
observations. Usage: source config/env.sh; python3 scripts/agent_selftest.py <workdir> DA90|TSO90|FCO90"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import agent, llm, methods as M  # noqa: E402
wd = Path(sys.argv[1]); wd.mkdir(parents=True, exist_ok=True)
name = sys.argv[2]
cf = ROOT / f"knowledge/golden90/circuits/{name}.json"
card = json.load(open(cf if cf.exists() else ROOT / f"knowledge/da_variants/{name}.json"))
dut = Path(ROOT / card["dut_file"]).read_text()
LIB = ".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
class Log:
    def info(self, m, **k): print("  [info]", m[:170])
    warn = error = info
    def sim_output(self, *a): pass
    def llm_call(self, *a): pass
class PL:
    card = card; circ = {"subckt": card["subckt"]}; url = "fake"; lg = Log()
    def assemble(self, tid, tb, meas):
        d = "\n".join(l for l in dut.splitlines() if not l.strip().lower().startswith(".lib"))
        return f"* {tid}\n{LIB}\n{d}\n{tb}\n{meas}\n.end\n"
calls = []
def fake_chat(url, model, msgs, **kw):
    calls.append(len(msgs))
    wrong = {"cmrr": {"method": "ac_rejection", "params": {"servo": name == "DA90"}, "why": "round 1 guess"},
             "psrr": {"method": "ac_rejection", "params": {"servo": name == "DA90"}, "why": "round 1 guess"},
             "tran_slew": {"method": "slew_follower", "params": {"vl": card["icmr"][0], "vh": card["icmr"][0] + 0.1}, "why": "small step"},
             "offset": {"method": "offset_follower", "params": {}, "why": "default"}}
    right = {"cmrr": {"method": "ac_rejection", "params": {"servo": name != "DA90"}, "why": "follow the observation"},
             "psrr": {"method": "ac_rejection", "params": {"servo": name != "DA90"}, "why": "follow the observation"},
             "tran_slew": {"method": "slew_follower", "params": {"vl": card["icmr"][0], "vh": round(card["icmr"][0] + 0.6 * (card["icmr"][1] - card["icmr"][0]), 3)}, "why": "larger step"}}
    plans = wrong if len(calls) == 1 else right
    return {"text": json.dumps({"plans": plans}), "ms": 1, "prompt_tokens": 0, "output_tokens": 0}
llm.chat = fake_chat
out = agent.Agent(PL()).run(0, wd, ["cmrr", "psrr", "tran_slew", "offset"], "fake")
for tid, R in out.items():
    v = R["final"]["vals"]; k = {"cmrr": "cmrr", "psrr": "psrr", "tran_slew": "slewrate", "offset": "vos"}[tid]
    g = (card["metrics"].get(k) or {}).get("golden")
    print(f"{tid:9s} source={R['source']} rounds={R['rounds']} value={float('%.5g' % v[k]) if k in v else None} golden={g if g is None else float('%.5g' % g)} problems={R['final']['problems']}")
