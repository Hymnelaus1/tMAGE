#!/usr/bin/env python3
"""Mechanics test of engine/agent.py with a FAKE model (no LLM): round 1 gives deliberately wrong plans, round 2 follows the
observations. Usage: source config/env.sh; python3 scripts/agent_selftest.py <workdir> DA90|TSO90|FCO90 [--sessions]
--sessions: tests engine/sessions.py (analysis sessions, handoff files, tb_all.sp): the fake model first sends malformed JSON, then plans that
follow the suggestions; the slew session first asks for a vh outside the allowed range."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import agent, llm, methods as M  # noqa: E402
wd = Path(sys.argv[1]); wd.mkdir(parents=True, exist_ok=True)
name = sys.argv[2]
SESS = "--sessions" in sys.argv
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
    run = wd.parent.parent if wd.parent.name == "work" else wd; ctx = {"rag": {"detdecks": "sessions"}}; job = {"name": "selftest"}
    def deck_parts(self):
        return LIB, "\n".join(l for l in dut.splitlines() if not l.strip().lower().startswith(".lib"))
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
seen = {"bad": False, "slew_bad": False}
def fake_sessions_chat(url, model, msgs, **kw):
    user = json.loads(next(m["content"] for m in msgs if m["role"] == "user"))
    tests = [t["id"] for t in user["tests"]]
    assert kw.get("schema") and set(kw["schema"]["properties"]["plans"]["required"]) == set(tests)
    if not seen["bad"]:
        seen["bad"] = True
        return {"text": '{"plans": {"ac_loop": {"method": "ac_response" "params": {}}}}', "ms": 1, "prompt_tokens": 0, "output_tokens": 0, "format_used": "schema"}
    plans = {t: {"method": M.METHODS[t], "params": dict(user["suggested"][t]), "why": "follow the suggestion"} for t in tests}
    last = json.loads(msgs[-1]["content"]) if len(msgs) > 2 else {}
    if "tran_slew" in tests and not seen["slew_bad"]:
        seen["slew_bad"] = True
        plans["tran_slew"]["params"]["vh"] = 1.19
    return {"text": json.dumps({"plans": plans}), "ms": 1, "prompt_tokens": 0, "output_tokens": 0, "format_used": "schema"}
if SESS:
    import sessions
    llm.chat = fake_sessions_chat
    out = sessions.Sessions(PL()).run(0, wd, ["ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area"], "fake")
    for tid, R in out.items():
        print(f"{tid:10s} session={R['session']} source={R['source']} rounds={R['rounds']} parse_errors={R['parse_errors']} changed={R['changed']} problems={R['final']['problems']}")
    hd = PL.run / "handoff"
    print("handoff files:", sorted(f.name for f in hd.glob("*.json")), " tb_all.sp:", (PL.run / "tb_all.sp").exists())
    print(json.dumps(json.load(open(hd / "handoff_0.json"))["facts"], indent=0)[:900])
    sys.exit(0)
llm.chat = fake_chat
out = agent.Agent(PL()).run(0, wd, ["cmrr", "psrr", "tran_slew", "offset"], "fake")
for tid, R in out.items():
    v = R["final"]["vals"]; k = {"cmrr": "cmrr", "psrr": "psrr", "tran_slew": "slewrate", "offset": "vos"}[tid]
    g = (card["metrics"].get(k) or {}).get("golden")
    print(f"{tid:9s} source={R['source']} rounds={R['rounds']} value={float('%.5g' % v[k]) if k in v else None} golden={g if g is None else float('%.5g' % g)} problems={R['final']['problems']}")
