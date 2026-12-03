"""Analysis sessions (detdecks mode "sessions"): one short LLM conversation per analysis instead of one call for all tests.

Order: ac (ac_loop) -> rej (cmrr, psrr) -> slew (tran_slew) -> offset -> power (power_area). Before the first session the script measures the
operating point, the DC gain, the input range and the output swing (handoff_0). Every session gets its own short prompt, the pitfalls of its
test and topology and the latest handoff; its measured facts and the shared operating point (vcm, servo) go into the next handoff file.
Measurement and validation reuse engine/agent.py (evaluate, probe, rail fallback); engine/agent.py itself (mode "agent", v7) is unchanged in prompt.

Measured check of deviations: when a plan that passes its validators differs from the suggestion in vcm/servo/flo/vl/vh, the script also
evaluates the suggestion (once per test, cached) and keeps the model's change only if it is measurably not worse (engine/devcheck.py).
Otherwise the suggestion is used (source "agent_reverted") and the model gets the measured numbers of both in the same session. The model's
"why" is only logged (plus an advisory why_check); it never decides acceptance.

Modes per session: "method" (the model picks the method parameters, the script builds the deck). "free" (the model writes deck sections) is not
implemented yet; run_session dispatches on the mode so it can be added.
"""
import json
import shutil
from pathlib import Path

import agent
import combined
import devcheck
import handoff2
import llm
import methods as M
import pitfalls
import plan_schema
import sim

SESSIONS = [("ac", ["ac_loop"]), ("rej", ["cmrr", "psrr"]), ("slew", ["tran_slew"]), ("offset", ["offset"]), ("power", ["power_area"])]
ROUNDS = 3
MAX_PARSE_RETRIES = 2
NUM_PREDICT = 500
HEAD = ("You are the measurement-planning agent of tMAGE, working on ONE analysis session. You choose the parameters of a measurement method; "
        "a script builds the HSPICE deck, simulates it and shows you the result. You never write netlists. "
        "'handoff' holds measured facts (value, unit, file); use them and never invent numbers. "
        "Reply with exactly ONE compact JSON object {\"plans\": {\"<test_id>\": {\"method\": \"<method>\", \"params\": {...}, \"why\": \"<one short sentence>\"}}} "
        "with only the tests of this session; set only parameters you want to change from 'suggested'. "
        "The script also measures the suggestion and keeps your change only if the measurement is not worse (balance of the operating point, devices in saturation, gain); "
        "your 'why' is only logged. ")
SESSION_SYSTEM = {
    "ac": HEAD + "Session ac: open-loop response (DC gain, -3 dB bandwidth, unity-gain frequency, phase margin) of one DUT copy. "
                 "Choose vcm inside the input range, flo well below the bandwidth, and servo. A high-gain open loop (handoff dc_gain_db above 60 dB) "
                 "needs servo=true, otherwise servo=false. Your vcm and servo become the shared operating point of the next sessions.",
    "rej": HEAD + "Session rej: CMRR and PSRR from three identical copies (D differential, C common mode, S supply) at the same DC point. "
                  "Use the shared vcm and servo of the handoff; the script keeps a change only if the measurement is not worse. "
                  "Both tests use method ac_rejection.",
    "slew": HEAD + "Session slew: slew rate of a unity-gain follower driven by a pulse vl -> vh. The output must follow the whole step: keep vl and vh inside "
                   "the allowed range (input range and measured output swing, see out_swing_lo and out_swing_hi), with vh - vl at least 0.25 V.",
    "offset": HEAD + "Session offset: input offset of a unity-gain follower, vos = v(out) - v(vin) at vcm. Use the shared vcm unless a handoff fact says the follower leaves its valid range there.",
    "power": HEAD + "Session power: static supply power of one DUT copy at the common-mode input. Use the shared vcm and servo of the handoff; "
                    "the script keeps a change only if the measurement is not worse.",
}
FACT_NAMES = {"ac_loop": {"gain": ("ac_gain_db", "dB"), "bw": ("ac_bw_hz", "Hz"), "ugf": ("ac_ugf_hz", "Hz"), "phase_margin": ("ac_pm_deg", "deg")},
              "cmrr": {"cmrr": ("cmrr_db", "dB"), "ad_db": ("ad_db", "dB"), "acm_db": ("acm_db", "dB")},
              "psrr": {"psrr": ("psrr_db", "dB"), "avdd_db": ("avdd_db", "dB")},
              "tran_slew": {"slewrate": ("slewrate_v_per_s", "V/s"), "vout_hi": ("slew_vout_hi", "V"), "vout_lo": ("slew_vout_lo", "V")},
              "offset": {"vos": ("vos_v", "V"), "vout_dc": ("offset_vout_dc", "V")},
              "power_area": {"power": ("power_w", "W"), "vout_dc": ("power_vout_dc", "V")}}


def _plain(v):
    return float("%.5g" % v) if isinstance(v, float) else v


def _bool(v):
    return bool(v) if not isinstance(v, str) else v.lower() in ("1", "true", "yes", "on")


class Sessions:
    def __init__(self, pl):
        self.pl = pl
        self.card = pl.card
        self.ag = agent.Agent(pl)
        self.structured = bool((pl.ctx.get("rag") or {}).get("structured", True))
        self.formats = set()
        self.sugg_cache = {}   # (test, suggested params) -> evaluated suggestion deck (run at most once)
        self.diode = None

    # ---- suggestions: script values derived from the card and the measured facts
    def suggested(self, tid, h):
        s = M.suggestions(self.card, h)
        g = (h.get("facts", {}).get("dc_gain_db") or {}).get("value")
        if g is not None:
            s["servo"] = bool(g > M.HIGH_GAIN_DB)
        sh = h.get("shared") or {}
        if sh and tid != "ac_loop":
            s["vcm"], s["servo"] = sh["vcm"], sh["servo"]
        return s

    def prompt(self, sid, tests, h):
        sugg = {t: {k: v for k, v in self.suggested(t, h).items() if k in M.MODEL_KEYS[t]} for t in tests}
        method = {}
        for t in tests:
            method.update(M.describe_session(self.card, t, h))
        user = {"circuit_card": agent._card_view(self.card), "session": sid,
                "tests": [{"id": t, "metrics": agent.METRIC[t], "method": M.METHODS[t]} for t in tests],
                "methods": method, "suggested": sugg, "handoff": handoff2.view(h),
                "pitfalls": [e["rule"] for e in pitfalls.pitfalls_for(tests, self.card)],
                "task": "Plan every test of this session. Parameters you leave out take the suggested value."}
        return [{"role": "system", "content": SESSION_SYSTEM[sid]}, {"role": "user", "content": json.dumps(user, ensure_ascii=False, separators=(",", ":"))}]

    def clean(self, tid, params):
        """Only the parameters the model may set (cl and unknown keys are dropped); returns (params, dropped keys)."""
        keep = M.MODEL_KEYS[tid]
        out = {k: (_bool(v) if k == "servo" else v) for k, v in (params or {}).items() if k in keep}
        return out, sorted(k for k in (params or {}) if k not in keep)

    # ---- measured check of deviations
    def _unsat(self, wd, name):
        try:
            from score_golden import parse_op
            lis = (Path(wd) / f"{name}.lis").read_text(errors="replace")
            return sorted({f"{k[1]}:{d.get('region')}" for k, d in parse_op(lis).items()
                           if str(k[0]).lower().endswith(("xd", "xdut")) and str(d.get("region", "")).lower().startswith(("linear", "cutoff", "subth"))})
        except Exception:
            return None

    def meas(self, wd, tid, res):
        try:
            lis = (Path(wd) / f"{res['name']}.lis").read_text(errors="replace")
        except (KeyError, OSError):
            lis = ""
        return devcheck.measurement(tid, res, lis, self.diode, self._unsat(wd, res.get("name", "")) if lis else None)

    def suggestion(self, wd, tid, sparams):
        """Evaluated suggestion deck {tid}_sugg (cached: at most one HSPICE evaluation per test and parameter set)."""
        key = (tid, json.dumps(sparams, sort_keys=True))
        if key not in self.sugg_cache:
            res = self.ag.evaluate(Path(wd), tid, sparams, tag="sugg")
            self.sugg_cache[key] = {"res": res, "meas": self.meas(wd, tid, res)}
        return self.sugg_cache[key]

    @staticmethod
    def _r(m):
        return {k: ([x for x in v] if isinstance(v, list) else (float("%.5g" % v) if isinstance(v, float) else v)) for k, v in (m or {}).items() if v is not None}

    def _use_suggestion_files(self, wd, tid):
        """Reverted: the model's last deck becomes {tid}_model.*, the suggestion deck takes the {tid}_agent.* names (so reports and the lab find it)."""
        wd = Path(wd)
        for f in list(wd.glob(f"{tid}_agent.*")):
            f.rename(f.with_name(f"{tid}_model" + f.suffix))
        for f in list(wd.glob(f"{tid}_sugg.*")):
            shutil.copy(f, f.with_name(f"{tid}_agent" + f.suffix))

    # ---- one session
    def run_session(self, sid, tests, mode, ci, wd, model, h):
        if mode != "method":
            raise NotImplementedError(f"session mode {mode!r} (free deck sections) is not implemented yet")
        pl, ag = self.pl, self.ag
        ag.handoff = h
        R = {t: {"rounds": 0, "plan": None, "final": None, "history": [], "parse_errors": 0, "session": sid, "checks": [], "fallback": None} for t in tests}
        for tid in [t for t in tests if not M.MODEL_KEYS[t]]:   # no model parameters (offset, power_area): the shared operating point is used, no LLM call
            sugg = self.suggested(tid, h)
            res = ag.evaluate(wd, tid, {k: sugg[k] for k in ("vcm", "servo")})
            R[tid].update(final=res, source="script_shared", deviation={}, changed=[], rounds=0,
                          plan={"method": M.METHODS[tid], "params": {}, "why": "script: shared operating point of the ac session (vcm, servo), not a model parameter"})
            pl.lg.info(f"session {sid} {tid}: script_shared (vcm={res['p']['vcm']:g}, servo={res['p']['servo']})" + ("; findings: " + "; ".join(res["problems"])[:160] if res["problems"] else ""), stage="agent", test=tid)
        tests = [t for t in tests if M.MODEL_KEYS[t]]
        if not tests:
            return R, 0
        schema = plan_schema.schema_for(tests, self.card, h) if self.structured else None
        msgs = self.prompt(sid, tests, h)
        pending, reply, parse_errors, rnd = list(tests), "", 0, 0
        while rnd < ROUNDS:
            rnd += 1
            pl.lg.info(f"LLM call: session {sid} round {rnd} model={model} tests={pending}", stage="agent", model=model, attempt=rnd)
            try:
                r = llm.chat(pl.url, model, msgs, temperature=0.2 + 0.1 * (rnd - 1), timeout=600, json_mode=True, schema=schema, num_predict=NUM_PREDICT)
            except Exception as e:
                pl.lg.error(f"session {sid} LLM call failed: {e}", stage="agent")
                break
            reply = r["text"]
            self.formats.add(r.get("format_used") or "n/a")
            pl.lg.llm_call(f"session_{sid}_c{ci}_r{rnd}", {"stage": "agent", "model": model, "attempt": rnd, "ms": r["ms"], "prompt_tokens": r["prompt_tokens"],
                                                           "output_tokens": r["output_tokens"], "format_used": r.get("format_used"), "errors": [], "diagnostics": {},
                                                           "messages": msgs, "response": reply})
            plans, err = plan_schema.parse_plans(reply)
            if err:
                parse_errors += 1
                pl.lg.warn(f"session {sid} round {rnd}: {err[:200]}", stage="agent")
                if parse_errors > MAX_PARSE_RETRIES:
                    break
                rnd -= 1
                msgs = msgs + [{"role": "assistant", "content": reply}, {"role": "user", "content": json.dumps({"parse_error": err, "task": "Re-send the same plans as valid JSON only."}, ensure_ascii=False)}]
                continue
            pl.lg.info(f"LLM reply: session {sid} round {rnd} {r['ms']} ms, {r['output_tokens']} output tokens, format={r.get('format_used')}, plans for {sorted(plans)}", stage="agent")
            observations = []
            for tid in list(pending):
                X = R[tid]
                X["parse_errors"] = parse_errors
                X["rounds"] = rnd
                pj = plans.get(tid)
                if pj is None:
                    msg = f"test {tid} missing from your plans"
                    X["history"].append({"round": rnd, "params": {}, "problems": [msg]})
                    observations.append({"test": tid, "verdict": [msg]})
                    continue
                method = pj.get("method")
                if isinstance(method, str) and method and method != M.METHODS[tid]:
                    msg = f"method must be {M.METHODS[tid]} for test {tid} (got {method!r})"
                    X["history"].append({"round": rnd, "params": {}, "problems": [msg]})
                    observations.append({"test": tid, "verdict": [msg]})
                    continue
                given, dropped = self.clean(tid, pj.get("params") if isinstance(pj.get("params"), dict) else {})
                sugg = self.suggested(tid, h)
                merged = {k: sugg[k] for k in M.MODEL_KEYS[tid]}
                merged.update(given)
                res = ag.evaluate(wd, tid, merged)
                if dropped:
                    pl.lg.info(f"session {sid} {tid}: ignored parameters {dropped} (fixed by the spec or not settable)", stage="agent", test=tid)
                X["plan"] = {"method": M.METHODS[tid], "params": given, "why": str(pj.get("why", ""))[:160]}
                X["history"].append({"round": rnd, "params": given, "problems": list(res["problems"])})
                if X["fallback"] is None:
                    X["final"] = res
                if res["problems"]:
                    observations.append(agent.observation(tid, pj, res))
                    pl.lg.info(f"session {sid} {tid} round {rnd}: " + "; ".join(res["problems"])[:200], stage="agent", test=tid)
                    continue
                dev = plan_schema.diff_vs_suggestion(tid, merged, self.card, sugg)
                if not dev:
                    pending.remove(tid)
                    X.update(final=res, deviation={}, changed=[], source="agent_accepted", fallback=None)
                    pl.lg.info(f"session {sid} {tid} round {rnd}: ok (suggestion accepted)", stage="agent", test=tid)
                    continue
                # a deviation: measure the suggestion too and compare (script-side criteria only)
                S = self.suggestion(wd, tid, {k: sugg[k] for k in M.MODEL_KEYS[tid]})
                mc = self.meas(wd, tid, res)
                dec = devcheck.decide(tid, mc, S["meas"], sugg_ok=not S["res"]["problems"])
                chk = {"round": rnd, "deviation": dev, "decision": "verified" if dec["accept"] else "reverted", "checks": dec["checks"], "reasons": dec["reasons"],
                       "chosen": self._r(mc), "suggested": self._r(S["meas"]), "why": str(pj.get("why", ""))[:160],
                       "why_check": devcheck.why_check(pj.get("why"), mc, S["meas"]), "chosen_params": {k: res["p"].get(k) for k in dev},
                       "suggested_problems": list(S["res"]["problems"])}
                X["checks"].append(chk)
                pl.lg.info(f"session {sid} {tid} round {rnd}: deviation {sorted(dev)} {chk['decision']}" + ("" if dec["accept"] else " (" + "; ".join(dec["reasons"])[:160] + ")"), stage="agent", test=tid)
                if dec["accept"]:
                    pending.remove(tid)
                    X.update(final=res, deviation=dev, changed=sorted(dev), source="agent_changed_verified", fallback=None)
                else:
                    X["fallback"], X["final"] = S, S["res"]
                    X["deviation"], X["changed"] = dev, sorted(dev)
                    observations.append({"test": tid, "verdict": [f"the measured check rejected your change of {', '.join(sorted(dev))}: " + "; ".join(dec["reasons"])],
                                         "your_params": {k: _plain(v["chosen"]) for k, v in dev.items()}, "suggested_params": {k: _plain(v["suggested"]) for k, v in dev.items()},
                                         "measured_with_your_params": self._r(mc), "measured_with_suggested_params": self._r(S["meas"]),
                                         "hint": "the suggestion measured better on the criteria above; resend the suggested values, or a plan that measures at least as well"})
            if not pending:
                break
            msgs = msgs + agent.revise_messages(self.card, [], reply, observations)
        for tid in tests:  # never passed: a rejected deviation falls back to the measured suggestion, otherwise script defaults (never a model decision)
            X = R[tid]
            X["parse_errors"] = parse_errors
            if tid in pending and X.get("fallback") is not None:
                X["final"], X["source"] = X["fallback"]["res"], "agent_reverted"
                self._use_suggestion_files(wd, tid)
                X["final"] = dict(X["final"], name=f"{tid}_agent")
            elif tid in pending:
                sugg = self.suggested(tid, h)
                X["final"], X["source"] = ag.default_result(wd, tid, {k: sugg[k] for k in M.MODEL_KEYS[tid]})
                X["deviation"], X["changed"] = {}, []
        return R, parse_errors

    # ---- facts, shared values, tb_all
    def _rel(self, wd, name):
        try:
            return str((Path(wd) / name).relative_to(self.pl.run))
        except ValueError:
            return f"{Path(wd).name}/{name}"

    def facts_of(self, wd, tid, X):
        deck = {"agent_default_rail": "tran_slew_rail"}.get(X["source"], f"{tid}_agent")
        src = self._rel(wd, deck + ".lis")
        vals = X["final"]["vals"] if X.get("final") else {}
        out = {}
        for k, (name, unit) in FACT_NAMES[tid].items():
            if vals.get(k) is not None:
                out[name] = handoff2.fact(vals[k], unit, src, f".meas {k} of {deck}.sp (session {X['session']}, {X['source']})")
        ad = ((X.get("final") or {}).get("obs") or {}).get("ad_plain")
        if ad is not None and tid in ("cmrr",):
            out["cmrr_probe_ad_plain_db"] = handoff2.fact(ad, "dB", self._rel(wd, "cmrr_probe.lis"), ".meas ad_plain of the plain copy")
        return out

    def check_facts(self, wd, tid, X):
        """Both measurements of the last deviation check as handoff facts (sources: the chosen deck {tid}_model/_agent.lis and {tid}_sugg.lis)."""
        if not X.get("checks") or X["source"] not in ("agent_changed_verified", "agent_reverted"):
            return {}
        c = X["checks"][-1]
        mine = self._rel(wd, f"{tid}_" + ("model" if X["source"] == "agent_reverted" else "agent") + ".lis")
        sugg = self._rel(wd, f"{tid}_sugg.lis")
        unit = {"imbalance_v": "V", "gain_db": "dB", "abs_vos_v": "V", "follow_ratio": "", "unsaturated": ""}
        out = {f"{tid}_check_decision": handoff2.fact(c["decision"], "", mine, "measured check of the model's deviation " + ", ".join(sorted(c["deviation"])) + f" (suggestion deck {sugg})")}
        for name, x in c["checks"].items():
            out[f"{tid}_check_{name}_model"] = handoff2.fact(x["chosen"], unit.get(name, ""), mine, f"{name} of the model's plan, from its .op/.meas")
            out[f"{tid}_check_{name}_suggested"] = handoff2.fact(x["suggested"], unit.get(name, ""), sugg, f"{name} of the script suggestion, from its .op/.meas")
        return out

    def run(self, ci, wd, test_ids, model):
        pl, card = self.pl, self.card
        ok, why = M.applicable(card)
        if not ok:
            pl.lg.warn(f"sessions: methods not applicable ({why})")
            return None
        wd = Path(wd)
        hdir = pl.run / "handoff" / (f"c{ci}" if ci else "")
        h = handoff2.init(pl, wd, hdir)
        pl.lg.info("handoff_0: " + ", ".join(f"{k}={v['value']}" for k, v in h["facts"].items() if k in ("dc_gain_db", "dc_out_v", "out_swing_lo", "out_swing_hi")), stage="agent")
        try:
            self.diode = M.mirror_node(card, pl.deck_parts()[1])
        except Exception:
            self.diode = None
        out = {}
        for sid, tests in SESSIONS:
            tests = [t for t in tests if t in test_ids]
            if not tests:
                continue
            R, perr = self.run_session(sid, tests, "method", ci, wd, model, h)
            facts, shared = {}, None
            for tid in tests:
                facts.update(self.facts_of(wd, tid, R[tid]))
                facts.update(self.check_facts(wd, tid, R[tid]))
            if sid == "ac":
                X = R["ac_loop"]
                p = (X["final"] or {}).get("p") or {}
                dflt = X["source"].startswith("agent_default")
                shared = {"vcm": p.get("vcm"), "servo": p.get("servo"), "cl": p.get("cl"),
                          "set_by": "script_default" if dflt else ("ac (model change rejected by the measured check: suggestion)" if X["source"] == "agent_reverted" else "ac"),
                          "source": self._rel(wd, "ac_loop_agent.lis")}
            kind = {"script_shared": "ok", "agent_accepted": "ok", "agent_changed_verified": "ok", "agent_reverted": "reverted"}
            statuses = {kind.get(R[t]["source"], "default") for t in tests}
            rec = {"id": sid, "mode": "method", "tests": tests, "status": "ok" if statuses == {"ok"} else ("default" if "default" in statuses else "reverted"),
                   "rounds": max(R[t]["rounds"] for t in tests), "parse_errors": perr, "sources": {t: R[t]["source"] for t in tests},
                   "deviation": {t: R[t].get("deviation") or {} for t in tests},
                   "measured_check": {t: R[t]["checks"] for t in tests if R[t]["checks"]}}
            h = handoff2.append(hdir, h, sid, facts, shared, rec)
            out.update(R)
            pl.lg.info(f"session {sid} done -> handoff_{h['n']}.json: " + ", ".join(f"{t}={R[t]['source']}" for t in tests), stage="agent")
        if not out:
            return None
        for X in out.values():
            X["handoff_n"] = h["n"]
        self.handoff = h
        try:
            self.write_tb_all(ci, wd, h, out)
        except Exception as e:  # the combined deck is an extra; a failure must not lose the measured results
            pl.lg.warn(f"tb_all.sp not written: {e}", stage="agent")
        return out

    def write_tb_all(self, ci, wd, h, out):
        """Phase 6: one combined testbench with the shared vcm/servo, the slew levels and flo of the sessions."""
        pl = self.pl
        sh = h.get("shared") or {}
        params = {k: sh[k] for k in ("vcm", "servo") if sh.get(k) is not None}
        s = out.get("tran_slew")
        if s and s.get("final") and s["source"] in ("script_shared", "agent_accepted", "agent_changed_verified", "agent_reverted", "agent_default"):
            params.update({k: s["final"]["p"][k] for k in ("vl", "vh")})
        ac = out.get("ac_loop")
        if ac and ac.get("final"):
            params["flo"] = ac["final"]["p"]["flo"]
        lib, dut = pl.deck_parts()
        text = combined.render(self.card, pl.circ["subckt"], lib, dut, params, title=str(pl.job.get("name")))
        name = "tb_all.sp" if not ci else f"tb_all_c{ci}.sp"
        (pl.run / name).write_text(text)
        pl.lg.info(f"{name} written (shared vcm={sh.get('vcm')}, servo={sh.get('servo')})", stage="agent")
        if (pl.ctx.get("rag") or {}).get("tb_all_run"):  # optional single HSPICE cross-check (off by default: shared HSPICE)
            (wd / "tb_all.sp").write_text(text)
            sim.run_hspice(wd, "tb_all.sp")
            vals = sim.read_measures(wd, "tb_all")
            f = handoff2.fact
            src = self._rel(wd, "tb_all.lis")
            final = dict(h, n="final", after="tb_all", sessions=h["sessions"],
                         facts=dict(h["facts"], **{f"tb_all_{k}": f(v, "", src, "tb_all.sp .meas") for k, v in vals.items()}))
            handoff2.write(pl.run / "handoff" / (f"c{ci}" if ci else ""), final)
