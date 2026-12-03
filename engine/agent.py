"""Agent loop for the measurement methods of engine/methods.py (detdecks mode "agent").

The model decides which method and which parameters to use for each test (cmrr, psrr, tran_slew, offset); the script
builds the deck, simulates it and reports what happened back to the model: the measured values, the validator verdicts
and observations (open-loop gain, DC output, devices outside saturation). The model may then revise its parameters.
Up to ROUNDS rounds; tests that still fail use the suggested parameters and are tagged `agent_default`, so a default is
never counted as a model decision.

One LLM call per round covers all tests, so the loop costs 1-3 calls in total, not one per test.
"""
import json
import re
from pathlib import Path

import llm
import methods as M
import plan_schema
import sim
import textbook as TB

ROUNDS = 3
MAX_PARSE_RETRIES = 2   # a malformed reply is asked again without using up a planning round
PROBED = ("cmrr", "psrr", "ac_loop", "power_area")   # tests whose servo decision depends on the plain open-loop gain
METRIC = {"cmrr": ["cmrr"], "psrr": ["psrr"], "tran_slew": ["slewrate"], "offset": ["vos"],
          "ac_loop": ["gain", "bw", "ugf", "phase_margin"], "power_area": ["power"]}
SYSTEM = (
    "You are the measurement-planning agent of tMAGE. For each test you choose a measurement METHOD and its PARAMETERS; "
    "a script builds the HSPICE deck from your choice, simulates it and shows you the result. You never write netlists. "
    "Use only the methods and parameter ranges you are given; the circuit card is the only source of pin roles, bias and input range. "
    "Reply with exactly ONE compact JSON object: {\"plans\": {\"<test_id>\": {\"method\": \"<method>\", \"params\": {...}, \"why\": \"<one short sentence>\"}}}. "
    "When you revise a plan after an observation, change only the parameters the observation points to and say why in one sentence.")


def _card_view(card):
    return {"subckt": card["subckt"], "pins_roles": {p: card["roles"].get(p) for p in card["pins"]},
            "bias": card.get("bias"), "icmr": card.get("icmr"), "notes": card.get("notes", [])[:3]}


def first_messages(card, tests):
    user = {"circuit_card": _card_view(card), "methods": M.describe(card), "tests": tests,
            "task": "Plan every test in 'tests'. params you leave out take the suggested value."}
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(user, ensure_ascii=False, separators=(",", ":"))}]


def _round(x):
    return float("%.5g" % x) if isinstance(x, (int, float)) else x


def observation(tid, plan, res):
    o = {"test": tid, "params_used": {k: _round(v) for k, v in res["p"].items() if k != "vdd"}, "measured": {k: _round(v) for k, v in res["vals"].items()},
         "verdict": "ok" if not res["problems"] else res["problems"]}
    for k in ("ad_plain", "dc_out_plain"):
        if res["obs"].get(k) is not None:
            o[k] = _round(res["obs"][k])
    if res["obs"].get("textbook") not in (None, [], "not applicable"):
        o["textbook"] = res["obs"]["textbook"]
    if res["obs"].get("not_saturated"):
        o["devices_not_saturated"] = res["obs"]["not_saturated"]
    return o


def revise_messages(card, tests, prev_reply, observations):
    msg = {"observations": observations, "task": "Revise only the plans of the failing tests (verdict is not ok). Reply with the same JSON shape containing only those tests."}
    return [{"role": "assistant", "content": prev_reply}, {"role": "user", "content": json.dumps(msg, ensure_ascii=False, separators=(",", ":"))}]


class Agent:
    """pl = the Pipeline instance (card, circ, assemble, lg, url, model_for)."""

    def __init__(self, pl):
        self.pl = pl
        self.card = pl.card
        self.subckt = pl.circ["subckt"]
        self.handoff = None      # sessions mode: the latest handoff (limits vl/vh to the measured output swing)
        self.pred = {}           # textbook prediction from the plain (no servo) operating point, reused for the slew-rate check

    # ---- one test, one parameter set -> deck, HSPICE, validators, observations
    def evaluate(self, wd, tid, params, tag="agent"):
        """tag names the deck files ({tid}_{tag}.sp/.lis); the measured check of sessions mode evaluates the script suggestion as tag "sugg"."""
        pl = self.pl
        if tid == "tran_slew" and not self.pred and TB.has_textbook(self.card):
            self.probe(wd, "cmrr", M.resolve("cmrr", {}, self.card))
        errs = M.check_params(tid, params, self.card, self.handoff)
        (body, meas), p = M.build(tid, self.card, self.subckt, params)
        res = {"p": p, "vals": {}, "problems": list(errs), "obs": {}, "name": f"{tid}_{tag}"}
        name = res["name"]
        if self.handoff is not None and tid in ("offset", "power_area"):   # sessions mode: operating point of these decks for the measured check
            body += "\n.op"
        (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
        r = sim.run_hspice(wd, f"{name}.sp")
        pl.lg.sim_output(f"{wd.name}_{name}", r["stdout"])
        prob = sim.lis_problems(wd, name)
        if "Unable to checkout" in r["stdout"]:
            raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
        vals, failed = sim.read_measures(wd, name, with_failed=True)
        res["vals"] = vals
        if prob["errors"]:
            res["problems"].append("HSPICE error: " + " | ".join(prob["errors"][:2]))
        if failed:
            res["problems"].append("failed .meas: " + ", ".join(failed))
            if tid == "tran_slew" and "t80" in failed and vals.get("vout_hi") is not None:
                res["problems"].append(f"the follower output only reached {vals['vout_hi']:.3g} V for vh={p['vh']:.3g} V, so the 80% level is never crossed: "
                                       f"the output swing ends below the input range; choose vh below {vals['vout_hi'] - 0.03:.3g} V (keep vh - vl >= 0.25 V by lowering vl if the input range allows)")
        if tid in PROBED and not prob["errors"]:
            res["obs"].update(self.probe(wd, tid, p, "" if tag == "agent" else "_" + tag))
            try:
                from score_golden import parse_op
                lis = (wd / f"{name}.lis").read_text(errors="replace")
                res["obs"]["not_saturated"] = sorted({f"{k[1]}:{d.get('region')}" for k, d in parse_op(lis).items()
                                                     if str(k[0]).lower().endswith("xd") and str(d.get("region", "")).lower().startswith(("linear", "cutoff", "subth"))})[:6]
            except Exception:
                pass
        if vals and not prob["errors"] and not failed:
            res["problems"] += M.validate(tid, vals, p, self.card, res["obs"])
            res["obs"]["textbook"] = self.textbook(wd, name, tid, vals, p, res)
        elif not vals and not prob["errors"] and not failed:
            res["problems"].append("no measurement produced")
        return res

    def textbook(self, wd, name, tid, vals, p, res):
        """First-order textbook estimate from this deck's own .op (slew: from the plain-copy probe); a disagreement is a problem for the model."""
        if not TB.has_textbook(self.card):
            return "n/a (no textbook formulas for this circuit)"
        if tid in ("ac_loop", "power_area"):
            rows, bad = [], []
            pred = self.pred if tid == "power_area" else TB.predict(self.card, (wd / f"{name}.lis").read_text(errors="replace"), p["cl"], p["vdd"])
            want = {k: vals[k] for k in METRIC[tid] if vals.get(k) is not None}
            if pred and want:
                rows = TB.compare(pred, want)
                bad = [f"textbook check: {r['metric']} measured {r['measured']:.4g}, first-order estimate from this deck's own operating point is {r['predicted']:.4g} (allowed band {r['band']})" for r in rows if not r["ok"]]
        elif tid in ("cmrr", "psrr"):
            lis = (wd / f"{name}.lis").read_text(errors="replace")
            want = {"ad_db": vals.get("ad_db"), tid: vals.get(tid)}
            rows, bad = TB.problems(self.card, lis, p["cl"], {k: v for k, v in want.items() if v is not None}, p["vdd"])
        elif tid == "tran_slew":
            rows, bad = [], []
            if self.pred and vals.get("slewrate") is not None:
                rows = TB.compare(self.pred, {"slewrate": vals["slewrate"]})
                bad = [f"textbook check: slew rate measured {r['measured']:.4g} V/us, Itail/Ctot from the operating point is {r['predicted']:.4g} V/us "
                       f"(allowed band {r['band']}): the output is not slewing as the tail current allows (pulse levels? output clipped?)" for r in rows if not r["ok"]]
        else:
            return "not applicable"
        res["problems"] += bad
        return [{k: (float("%.6g" % v) if isinstance(v, float) else v) for k, v in r.items()} for r in rows]

    def rail_slew(self, wd, res):
        """Fixed fallback (not chosen by the model, not chosen by closeness to the textbook): used only when the in-range step gives no valid slew rate."""
        pl, p, levels, vals = self.pl, res["p"], None, {}
        for name in ("tran_slew_rail_swing", "tran_slew_rail"):
            body, meas = M.build_slew_rail(self.card, self.subckt, p, levels)
            (wd / f"{name}.sp").write_text(pl.assemble("tran_slew", body, meas))
            sim.run_hspice(wd, f"{name}.sp")
            got = sim.read_measures(wd, name)
            vals.update(got)
            if levels is None:
                lo, hi = got.get("vout_lo"), got.get("vout_hi")
                if lo is None or hi is None or hi - lo < 0.2:
                    return None
                levels = (lo, hi)
        if not vals.get("slewrate") or vals["slewrate"] <= 0:
            return None
        out = {"p": dict(p, vl=0.0, vh=p["vdd"]), "vals": vals, "problems": [], "obs": {"step": "0 -> VDD, slope between 40 % and 60 % of the output swing"}}
        if self.pred:
            rows = TB.compare(self.pred, {"slewrate": vals["slewrate"]})
            out["obs"]["textbook"] = [{k: (float("%.6g" % v) if isinstance(v, float) else v) for k, v in r.items()} for r in rows]
            out["problems"] = [f"textbook check: slew rate (rail step) {r['measured']:.4g} V/us vs {r['predicted']:.4g} V/us (band {r['band']})" for r in rows if not r["ok"]]
        return out

    def probe(self, wd, tid, p, suffix=""):
        """Plain (no servo) copy D: open-loop gain and DC output, the observation behind the servo decision."""
        pl, name = self.pl, f"{tid}_probe{suffix}"
        body, meas = M.build_probe(self.card, self.subckt, p)
        (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
        sim.run_hspice(wd, f"{name}.sp")
        vals = sim.read_measures(wd, name)
        lis = (wd / f"{name}.lis").read_text(errors="replace")
        nodes = M.op_nodes(lis)
        if not self.pred:
            self.pred = TB.predict(self.card, lis, p["cl"], p["vdd"])
        return {"ad_plain": vals.get("ad_plain"), "dc_out_plain": nodes.get("out_d")}

    def default_result(self, wd, tid, params=None):
        """Script default for a test whose plans never passed: suggestions + the deterministic servo rule (+ slew follow-the-swing, rail fallback).
        Returns (result, source) with source agent_default or agent_default_rail."""
        pl = self.pl
        params = dict(params or {})
        if tid in PROBED and "servo" not in params:
            ad = self.probe(wd, tid, M.resolve(tid, {}, self.card)).get("ad_plain")
            params["servo"] = bool(ad is not None and ad > M.HIGH_GAIN_DB)
        res = self.evaluate(wd, tid, params)
        for _ in range(2):  # script default for the slew step: follow the output swing that was just observed
            hi = res["vals"].get("vout_hi")
            if tid != "tran_slew" or not res["problems"] or hi is None or "t80" not in " ".join(res["problems"]):
                break
            vh = round(hi - 0.04, 3)
            params = {"vh": vh, "vl": round(min(res["p"]["vl"], vh - 0.25), 3)}
            res = self.evaluate(wd, tid, params)
        src = "agent_default"
        # physical trigger only: no slew rate at all, or the validator rejected it as an edge spike
        if tid == "tran_slew" and (not res["vals"].get("slewrate") or any("edge spike" in x for x in res["problems"])):
            rail = self.rail_slew(wd, res)
            if rail:
                pl.lg.info("agent tran_slew: no valid slew rate inside the input range; rail-step fallback used", stage="agent", test=tid)
                res, src = rail, "agent_default_rail"
        return res, src

    # ---- the loop
    def run(self, ci, wd, test_ids, model):
        pl = self.pl
        ok, why = M.applicable(self.card)
        if not ok:
            pl.lg.warn(f"agent: methods not applicable ({why})")
            return None
        tests = [{"id": t, "metrics": METRIC[t], "method": M.METHODS[t]} for t in test_ids]
        msgs = first_messages(self.card, tests)
        results = {t: {"rounds": 0, "plan": None, "final": None, "history": [], "parse_errors": 0} for t in test_ids}
        pending, reply, parse_errors, rnd = list(test_ids), "", 0, 0
        while rnd < ROUNDS:
            rnd += 1
            pl.lg.info(f"LLM call: agent_plan round {rnd} model={model} tests={pending}", stage="agent", model=model, attempt=rnd)
            try:
                r = llm.chat(pl.url, model, msgs, temperature=0.2 + 0.1 * (rnd - 1), timeout=600, json_mode=True, num_predict=1200)
            except Exception as e:  # network/timeouts: stop asking, the rest uses the suggestions
                pl.lg.error(f"agent LLM call failed: {e}", stage="agent")
                break
            reply = r["text"]
            pl.lg.llm_call(f"agent_plan_c{ci}_r{rnd}", {"stage": "agent", "model": model, "attempt": rnd, "ms": r["ms"], "prompt_tokens": r["prompt_tokens"],
                                                         "output_tokens": r["output_tokens"], "errors": [], "diagnostics": {}, "messages": msgs, "response": reply})
            plans, err = plan_schema.parse_plans(reply)
            if err:  # not valid JSON: no deck is run, the planning round is not used up; ask for the same plans again
                parse_errors += 1
                pl.lg.warn(f"agent_plan round {rnd}: {err[:200]}", stage="agent")
                if parse_errors > MAX_PARSE_RETRIES:
                    break
                rnd -= 1
                msgs = msgs + [{"role": "assistant", "content": reply}, {"role": "user", "content": json.dumps({"parse_error": err, "task": "Re-send the same plans as valid JSON only."}, ensure_ascii=False)}]
                continue
            pl.lg.info(f"LLM reply: agent_plan round {rnd} {r['ms']} ms, {r['output_tokens']} output tokens, plans for {sorted(plans)}", stage="agent")
            observations = []
            for tid in list(pending):
                R = results[tid]
                R["parse_errors"] = parse_errors
                pj = plans.get(tid)
                if pj is None:  # the test is simply missing from a valid reply: say so, do not blame the method
                    R["rounds"] = rnd
                    msg = f"test {tid} missing from your plans"
                    R["history"].append({"round": rnd, "params": {}, "problems": [msg]})
                    observations.append({"test": tid, "verdict": [msg]})
                    pl.lg.info(f"agent {tid} round {rnd}: {msg}", stage="agent", test=tid)
                    continue
                method = pj.get("method")
                params = pj.get("params") if isinstance(pj.get("params"), dict) else {}
                res = self.evaluate(wd, tid, params)
                if isinstance(method, str) and method and method != M.METHODS[tid]:
                    res["problems"].insert(0, f"method must be {M.METHODS[tid]} for test {tid} (got {method!r})")
                R["rounds"] = rnd
                R["plan"] = {"method": method, "params": params, "why": str(pj.get("why", ""))[:160]}
                R["history"].append({"round": rnd, "params": params, "problems": res["problems"]})
                R["final"] = res
                if not res["problems"]:
                    pending.remove(tid)
                    R["deviation"] = plan_schema.diff_vs_suggestion(tid, params, self.card)
                else:
                    observations.append(observation(tid, pj, res))
                pl.lg.info(f"agent {tid} round {rnd}: {'ok' if not res['problems'] else '; '.join(res['problems'])[:200]}", stage="agent", test=tid)
            if not pending:
                break
            msgs = msgs + revise_messages(self.card, tests, reply, observations)
        out = {}
        for tid in test_ids:
            R = results[tid]
            if tid in pending:  # never passed: suggestions plus the deterministic servo rule are used and tagged as defaults
                R["final"], R["source"] = self.default_result(wd, tid)
            else:
                R["source"] = "agent_plan"   # v7 keeps this label (ablation); `deviation` tells whether the plan equals the suggestion
                R["changed"] = sorted(R.get("deviation") or {})
            out[tid] = R
        return out
