#!/usr/bin/env python3
"""Offline unit tests for the v2 sessions mode (no HSPICE, no LLM): python3 scripts/sessions_selftest.py"""
import json, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import detdecks, handoff2, methods as M, pitfalls, plan_schema as S, sessions  # noqa: E402

card = json.load(open(ROOT / "knowledge/golden90/circuits/DA90.json"))
H = {"n": 1, "facts": {"dc_gain_db": {"value": 40.0, "unit": "dB", "source": "work/cand0/op0.lis", "how": "x"},
                       "out_swing_lo": {"value": 0.30, "unit": "V", "source": "work/cand0/op0_swing.lis", "how": "x"},
                       "out_swing_hi": {"value": 0.82, "unit": "V", "source": "work/cand0/op0_swing.lis", "how": "x"}},
     "shared": {"vcm": 0.9, "servo": False, "cl": 1e-12, "set_by": "ac"}, "sessions": []}

# 1. parse_plans: the v1 reply with the extra closing brace, trailing comma, fence, hopeless text
V1 = ('{"plans": {"ac_loop": {"method": "ac_response", "params": {"vcm": 0.9, "cl": 1e-12, "flo": 10.0, "servo": false}, "why": "a"}, '
      '"offset": {"method": "offset_follower", "params": {"vcm": 0.9}}, "why": "Centered at balanced CM point.", '
      '"power_area": {"method": "supply_power", "params": {"vcm": 0.9, "servo": false}, "why": "b"}}}}')
plans, err = S.parse_plans(V1)
assert err is None and set(plans) == {"ac_loop", "offset", "power_area"}, (plans, err)   # the string-valued "why" entry is dropped
plans, err = S.parse_plans('```json\n{"plans": {"cmrr": {"method": "ac_rejection", "params": {"servo": true,}, "why": "x"},}}\n```')
assert err is None and plans["cmrr"]["params"]["servo"] is True
plans, err = S.parse_plans('{"plans": {"cmrr": {"method": "ac_rejection" "params": {}}}}')
assert plans == {} and "not valid JSON" in err and "char" in err and "line" in err, err
plans, err = S.parse_plans('{"plans": {"cmrr": {"method": "ac_rejection", "params": {}')   # cut off: missing braces are closed
assert err is None and "cmrr" in plans
plans, err = S.parse_plans('{"x": 1}')
assert plans == {} and "no 'plans'" in err

# 2. schema
sc = S.schema_for(["tran_slew", "cmrr"], card, H)
json.dumps(sc)
pr = sc["properties"]["plans"]["properties"]
assert pr["cmrr"]["properties"]["method"]["enum"] == ["ac_rejection"] and pr["tran_slew"]["properties"]["method"]["enum"] == ["slew_follower"]
assert set(pr["tran_slew"]["properties"]["params"]["properties"]) == {"vl", "vh"} and "cl" not in pr["cmrr"]["properties"]["params"]["properties"]
vh = pr["tran_slew"]["properties"]["params"]["properties"]["vh"]
assert vh["type"] == "number" and vh["minimum"] < vh["maximum"]
assert pr["cmrr"]["properties"]["params"]["properties"]["servo"] == {"type": "boolean"}
assert sc["properties"]["plans"]["required"] == ["tran_slew", "cmrr"]

# 3. check_params: vh outside the swing is rejected with the source; cl is not a model key
H2 = {"facts": dict(H["facts"], out_swing_hi={"value": 1.0, "unit": "V", "source": "work/cand0/op0_swing.lis", "how": "x"}, out_swing_lo={"value": 0.5, "unit": "V", "source": "s", "how": "x"})}
io = M.io_range(card, H2)
assert io["both"] == (0.65, 1.0) and not io["narrow"], io
e = M.check_params("tran_slew", {"vl": 0.65, "vh": 1.1}, card, H2)
assert e and "output swing" in e[0] and "op0_swing.lis" in e[0], e
assert not M.check_params("tran_slew", {"vl": 0.65, "vh": 0.95}, card, H2)
assert M.check_params("tran_slew", {"vl": 0.65, "vh": 1.1}, card) == []            # v7 path (no handoff) unchanged
assert "cl" not in M.MODEL_KEYS["cmrr"] and "cl" not in M.describe_session(card, "cmrr")["ac_rejection"]["params"]
sg = M.suggestions(card, H2)
assert 0.65 <= sg["vl"] < sg["vh"] <= 1.0 and sg["vh"] - sg["vl"] >= 0.25 - 1e-9
S2 = sessions.Sessions.__new__(sessions.Sessions)
assert S2.clean("cmrr", {"cl": 5e-12, "servo": "false", "vcm": 0.9, "foo": 1}) == ({"servo": False, "vcm": 0.9}, ["cl", "foo"])

# 4. diff_vs_suggestion
s = M.suggestions(card)
assert S.diff_vs_suggestion("cmrr", {"vcm": s["vcm"], "servo": False, "flo": 10.0}, card) == {}
d = S.diff_vs_suggestion("cmrr", {"vcm": 0.8, "servo": True}, card)
assert set(d) == {"vcm", "servo"} and d["vcm"]["suggested"] == s["vcm"] and d["servo"]["chosen"] is True

# 5. pitfalls
pf = pitfalls.pitfalls_for(["cmrr", "psrr"], card)
assert pf and len(pf) <= 6
for x in pf:
    assert set(x["test"]) & {"cmrr", "psrr", "all"} and set(x["topology"]) & {"5T", "any"}, x["id"]
    assert x["id"] not in pitfalls.METHOD_MODE_IRRELEVANT
assert pitfalls.topo_tags(card) == {"5T"}

# 6. handoff2: sequential files, facts carried forward, nothing edited
tmp = ROOT / "work" / "selftest" / "handoff"
shutil.rmtree(tmp, ignore_errors=True)
h0 = {"n": 0, "after": "init", "facts": {"dc_gain_db": handoff2.fact(40.0, "dB", "work/cand0/op0.lis", "x")}, "shared": {}, "sessions": [], "notes": []}
handoff2.write(tmp, h0)
h1 = handoff2.append(tmp, h0, "ac", {"ac_gain_db": handoff2.fact(36.5, "dB", "work/cand0/ac_loop_agent.lis", "x")},
                     {"vcm": 0.9, "servo": False, "cl": 1e-12, "set_by": "ac"}, {"id": "ac", "status": "ok"})
h2 = handoff2.append(tmp, h1, "rej", {"cmrr_db": handoff2.fact(74.5, "dB", "work/cand0/cmrr_agent.lis", "x")}, None, {"id": "rej", "status": "ok"})
assert [f.name for f in sorted(tmp.glob("handoff_*.json"))] == ["handoff_0.json", "handoff_1.json", "handoff_2.json"]
assert json.loads((tmp / "handoff_0.json").read_text()) == h0 and "ac_gain_db" not in h0["facts"]
assert set(h2["facts"]) == {"dc_gain_db", "ac_gain_db", "cmrr_db"} and h2["shared"]["vcm"] == 0.9 and len(h2["sessions"]) == 2
v = handoff2.view(h2)
assert v["facts"]["cmrr_db"] == {"value": 74.5, "unit": "dB", "from": "cmrr_agent.lis"}
shutil.rmtree(ROOT / "work" / "selftest", ignore_errors=True)

# 7. measured check of a deviation (pure accept/revert decision on two measurement dicts)
import devcheck as D  # noqa: E402
def mm(**k):
    return dict({"imbalance": None, "unsat": None, "gain": None, "vos": None, "follow": None}, **k)
# the real case of run 20261203_170035 (ac, vcm 0.9 -> 0.95): equally balanced, gain 36.50 -> 35.49 dB: reverted
d = D.decide("ac_loop", mm(imbalance=1e-7, unsat=[], gain=35.49), mm(imbalance=3e-7, unsat=[], gain=36.50))
assert not d["accept"] and "gain_db" in d["reasons"][0] and d["checks"]["imbalance_v"]["ok"] and d["checks"]["unsaturated"]["ok"], d
d = D.decide("ac_loop", mm(imbalance=1e-7, unsat=[], gain=36.2), mm(imbalance=3e-7, unsat=[], gain=36.50))                      # -0.3 dB: not worse, but no benefit
assert not d["accept"] and d.get("tie") and "nothing is measurably better" in d["reasons"][0]
d = D.decide("ac_loop", mm(imbalance=1e-7, unsat=[], gain=37.2), mm(imbalance=3e-7, unsat=[], gain=36.50))                      # higher gain alone is no benefit
assert not d["accept"] and d.get("tie")
assert D.decide("ac_loop", mm(imbalance=1e-7, unsat=[], gain=36.2), mm(imbalance=0.05, unsat=[], gain=36.50))["accept"]       # 50 mV better balance, gain within 0.5 dB
assert D.decide("cmrr", mm(imbalance=0.0, unsat=[], gain=36.5), mm(imbalance=0.0, unsat=["m2:Linear"], gain=36.5))["accept"]  # fewer devices out of saturation
d = D.decide("cmrr", mm(imbalance=0.05, unsat=[], gain=36.5), mm(imbalance=0.0, unsat=[], gain=36.5))                         # less balanced by 50 mV
assert not d["accept"] and "imbalance_v" in d["reasons"][0]
d = D.decide("cmrr", mm(imbalance=0.0, unsat=["m2:Linear"], gain=36.5), mm(imbalance=0.0, unsat=[], gain=36.5))                # extra device out of saturation
assert not d["accept"] and "unsaturated" in d["reasons"][0]
assert D.decide("cmrr", mm(imbalance=0.0, unsat=["m2:Linear"], gain=36.5), mm(imbalance=0.0, unsat=["m2:Linear", "m6:Cutoff"], gain=36.5))["accept"]  # one fewer
d = D.decide("power_area", mm(), mm())                                                   # nothing measurable: no support for the change
assert not d["accept"] and "no measurable criterion" in d["reasons"][0]
assert D.decide("power_area", mm(), None, sugg_ok=False)["accept"]                      # the suggestion deck itself failed its checks
assert not D.decide("tran_slew", mm(follow=0.97), mm(follow=0.97))["accept"] and not D.decide("tran_slew", mm(follow=0.7), mm(follow=0.97))["accept"]
assert D.decide("tran_slew", mm(follow=0.99), mm(follow=0.90))["accept"]
d = D.decide("offset", mm(imbalance=0.0, vos=-1e-3), mm(imbalance=0.0, vos=-4e-3))                                              # smaller |vos| at another vcm is no improvement
assert not d["accept"] and d.get("tie")
assert not D.decide("offset", mm(imbalance=0.0, vos=-9e-3), mm(imbalance=0.0, vos=-2e-3))["accept"]
assert D.decide("offset", mm(imbalance=0.0, vos=-1e-3, unsat=[]), mm(imbalance=0.0, vos=-2e-3, unsat=["m2:Linear"]))["accept"]
assert "gain_db" not in D.decide("power_area", mm(imbalance=0.0, gain=10.0), mm(imbalance=0.0, gain=40.0))["checks"]                             # gain only counts for ac-type tests
# why check is advisory: keyword claim vs measured direction
w = D.why_check("ensure balanced operation and high gain", mm(imbalance=1e-7, gain=35.49), mm(imbalance=3e-7, gain=36.50))
assert {x["claim"]: x["verdict"] for x in w} == {"higher gain": "disagrees", "balanced": "no measurable difference"}, w
assert D.why_check("raise the gain", mm(gain=37.0), mm(gain=36.0))[0]["verdict"] == "agrees"
assert D.why_check("keeps the default", mm(gain=37.0), mm(gain=36.0)) == []
# op point parsing: copy D of the first instance has level 1
lis = " ****** operating point information tnom=  25.000 temp=  25.000 ******\n x\n\n +0:out_d   = 674.0930m 0:vss     =   0.      1:net34   = 368.1406m\n +1:net37   = 674.0933m 2:net37   = 600.0m\n\n"
assert abs(D.imbalance(lis, ("out_d",), "net37") - 3e-7) < 1e-9 and D.imbalance(lis, ("out_d",), None) is None
assert M.mirror_node(card, "m5 net37 net37 vdd vdd p12 w=8u\nm4 vout net37 vdd") == "net37" and M.mirror_node({}, "m5 a b") is None
assert "justified" not in open(ROOT / "engine" / "sessions.py").read().split("def run_session")[1].split("def facts_of")[0].lower().replace("never counted", "")

# 7b. no model parameters for offset/power_area (shared operating point); saturation sweep deck
assert M.MODEL_KEYS["offset"] == () and M.MODEL_KEYS["power_area"] == () and "vcm" in M.MODEL_KEYS["cmrr"]
dut = "m2 net34 vbias vss vss n12 w=8u\nm6 vout vinn net34 vss n12 w=4u\nm4 vout net37 vdd vdd p12 w=8u"
devs = M.mos_devices(dut)
assert devs == [("m2", "net34", "vss"), ("m6", "vout", "net34"), ("m4", "vout", "vdd")], devs
body, meas = M.build_sat_sweep(card, "diffamp_basic", M.resolve("ac_loop", {}, card), devs)
assert ".dc vcm_d 0.65 1.15 0.01" in body and "lv10(xd.m6)" in meas and "min(" in meas and "vcm_sat when" in meas and "m_card" in meas

# 8. modes
assert detdecks.mode_of({"rag": {"detdecks": "sessions"}}) == "sessions" and detdecks.owned("sessions")
assert detdecks.agent_tests(card, "sessions") == detdecks.AGENT_TESTS
print("sessions_selftest: all checks passed")
