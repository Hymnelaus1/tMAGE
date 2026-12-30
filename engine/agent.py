"""Agent loop for the measurement methods of engine/methods.py (detdecks mode "agent").

The model decides which method and which parameters to use for each test (cmrr, psrr, tran_slew, offset); the script
builds the deck, simulates it and reports what happened back to the model: the measured values, the validator verdicts
and observations (open-loop gain, DC output, devices outside saturation). The model may then revise its parameters.
Up to ROUNDS rounds; tests that still fail use the suggested parameters and are tagged `agent_default`, so a default is
never counted as a model decision.

One LLM call per round covers all tests, so the loop costs 1-3 calls in total, not one per test.
"""
import json
import math
import re
from pathlib import Path

import llm
import methods as M
import plan_schema
import sim
import textbook as TB
import timescale as TS
import guards as G

ROUNDS = 3
# W21 item 6: tests whose follower-deck margin problems REJECT the plan. Empty on purpose: measured and logged only (obs margin / margin_points).
# At the follower's DC points 14 of 15 tran_slew V0 plans (5/6 tso-fco, 9/9 DA) and 3 DA offset plans fail 50 mV (validation/w21/NOTES.md): open decision,
# the limit is not tuned. Put "offset" and/or "tran_slew" here to make the guard blocking.
FOLLOWER_MARGIN_BLOCKS = ()
TEL_H_STEP = 0.05   # V: grid of the half-step search for the telescopic follower (Agent.slew_tel); 0.05 V = quarter of the hand testbench's +-0.2 V step (validation/unseen_1218/hand.py, deneysel: no book value)
SETTLE_TRIES, SETTLE_GROW, SETTLE_CAP = 3, 4, 1000   # M-131 (deneysel): longer-pulse retries of an unsettled slew deck, growth and cap (x first pulse)
MAX_PARSE_RETRIES = 2   # unreadable/cut replies asked again inside the same planning round, no deck is run for them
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


def _read_measures(wd, name):
    """(vals, failed) of an agent deck; the optional second slew measures never make a result fail (methods.clean_optional)."""
    return M.clean_optional(*sim.read_measures(wd, name, with_failed=True))


def _round(x):
    return float("%.5g" % x) if isinstance(x, (int, float)) else x


def observation(tid, plan, res):
    o = {"test": tid, "params_used": {k: _round(v) for k, v in res["p"].items() if k != "vdd"}, "measured": {k: _round(v) for k, v in res["vals"].items() if k not in M.OPTIONAL_MEAS},
         "verdict": "ok" if not res["problems"] else res["problems"]}
    for k in ("ad_plain", "dc_out_plain"):
        if res["obs"].get(k) is not None:
            o[k] = _round(res["obs"][k])
    if tid == "power_area" and res["vals"].get("vout_dc") is not None:   # operating point the power was measured at, shown next to the verdict
        o["vout_dc"] = _round(res["vals"]["vout_dc"])
    if res.get("feedback"):
        o["feedback"] = res["feedback"]
    if res["obs"].get("textbook") not in (None, [], "not applicable"):
        o["textbook"] = res["obs"]["textbook"]
    if res["obs"].get("not_saturated"):
        o["devices_not_saturated"] = res["obs"]["not_saturated"]
    if isinstance(res["obs"].get("margin"), dict):
        o["worst_saturation_margin"] = res["obs"]["margin"]
    if res["obs"].get("vcm_probe"):
        o["vcm_probe"] = res["obs"]["vcm_probe"]
    return o


def revise_messages(card, tests, prev_reply, observations):
    msg = {"observations": observations, "task": "Revise only the plans of the failing tests (verdict is not ok). Reply with the same JSON shape containing only those tests."}
    return [{"role": "assistant", "content": prev_reply}, {"role": "user", "content": json.dumps(msg, ensure_ascii=False, separators=(",", ":"))}]


class Agent:
    """pl = the Pipeline instance (card, circ, assemble, lg, url, model_for)."""
    forced = None    # decision field (engine/decisions.py): {test id: params} the script fixed after D3/D5; None (unused) in every run without decisions
    decider = None

    def __init__(self, pl):
        self.pl = pl
        self.card = pl.card
        self.subckt = pl.circ["subckt"]
        self.pred = {}           # textbook prediction from the plain (no servo) operating point, reused for the slew-rate check
        self._ts_why = {}        # S3fix: why a level has no derived time scales (shown in the report, not only in the log)
        self._ts = {}            # S3a: circuit time/frequency scales per input level (timescale.predict), see scales()

    def scales(self, wd, vm):
        """S3a (B10): circuit numbers for the time scales of the method decks: one .op of the follower with the input frozen at vm (the S0c C_out,tot probe deck),
        read with timescale.predict (SR_pred, UGF_pred, C_out,tot). None if it cannot be measured: then the old constants are used and a warning is logged (never silent)."""
        if M.is_fd(self.card):   # v5.8 WP1: the probe is a single-ended follower; the default time/frequency constants are used
            return None
        key = round(float(vm), 4)
        if key in self._ts:
            return self._ts[key]
        pl, ts = self.pl, None
        try:
            (body, meas), p0 = M.build("tran_slew", self.card, self.subckt, {"vl": vm, "vh": vm})
            name = "timescale_op"
            (wd / f"{name}.sp").write_text(M.cout_probe_deck(pl.assemble("tran_slew", body, meas), p0))
            r = sim.run_hspice(wd, f"{name}.sp")
            if "Unable to checkout" in r["stdout"]:
                raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
            got = TS.predict(self.card, (wd / f"{name}.lis").read_text(errors="replace"), float(p0["cl"]))
            if got.get("why"):
                pl.lg.warn(f"agent time scales: not derived ({got['why']}); the old constants are used", stage="agent")
                self._ts_why[key] = f"time scales not derived ({got['why']}); the old pulse/edge/AC constants were used"
            else:
                ts = got
        except RuntimeError:
            raise
        except Exception as e:
            pl.lg.warn(f"agent time scales: probe failed ({e}); the old constants are used", stage="agent")
            self._ts_why[key] = f"time scales not derived (probe failed: {e}); the old pulse/edge/AC constants were used"
        self._ts[key] = ts
        return ts

    # ---- one test, one parameter set -> deck, HSPICE, validators, observations
    def evaluate(self, wd, tid, params):
        pl = self.pl
        if M.not_applied(self.card, tid):
            return self.na_result(tid, M.not_applied(self.card, tid))
        if tid == "tran_slew" and M.is_fd(self.card):   # v5.9 P4: script-only bench, no model parameters
            return self.fd_slew(wd)
        if tid == "tran_slew" and not self.pred and TB.has_textbook(self.card):
            self.probe(wd, "cmrr", M.resolve("cmrr", {}, self.card))
        if tid == "tran_slew":
            self.measure_out_range(wd)   # S3b: the follower's output range bounds the step (card["out_range"])
        if self.forced and self.forced.get(tid):   # decision field: the step / VCM of D3 / D5 (script menu ids), never a number from the model
            params = dict(params or {}, **self.forced[tid])
        errs = M.check_params(tid, params, self.card)
        uv = M.user_vcm(self.card)
        if uv is not None and "vcm" in (params or {}) and tid not in M.FIXED_VCM:   # LLM-8: script check overrides the model back to the user value
            try:
                changed = abs(float(params["vcm"]) - uv) > 1e-9
            except (TypeError, ValueError):
                changed = True
            if changed:
                pl.lg.warn(f"agent {tid}: model proposed vcm={params['vcm']!r}, the user gave {uv:g} V; the user value is used", stage="agent", test=tid)
                self._vcm_override = getattr(self, "_vcm_override", []) + [{"test": tid, "proposed": params["vcm"], "user": uv}]
            params = dict(params, vcm=uv)
        if tid in ("cmrr", "psrr") and getattr(self, "_flo_dc", None) is not None and self._flo_dc != M.FLO_DEFAULT:
            params = dict(params or {}, flo_script=self._flo_dc)   # v5.6: the gain frequency the ac_loop test needed (lowered when the response was not flat at 1 mHz) is used by the ratios too
        p0 = M.resolve(tid, params, self.card)
        ts = self.scales(wd, 0.5 * (p0["vl"] + p0["vh"]) if tid == "tran_slew" else p0["vcm"]) if tid in ("tran_slew", "ac_loop", "cmrr", "psrr") else None
        (body, meas), p = M.build(tid, self.card, self.subckt, params, ts=ts)
        res = {"p": p, "vals": {}, "problems": list(errs), "obs": {}}
        if not ts and tid in ("tran_slew", "ac_loop", "cmrr", "psrr"):   # S3fix: the fallback is part of the result, not only of the log
            lvl = round(float(0.5 * (p0["vl"] + p0["vh"]) if tid == "tran_slew" else p0["vcm"]), 4)
            if self._ts_why.get(lvl):
                res["obs"]["scale_warning"] = self._ts_why[lvl]
        if ts:
            res["obs"]["timescale"] = {k: ts[k] for k in ("sr", "ugf", "c_out", "i_tail", "gm_in")} | {"variant": TS.VARIANT}
        name = f"{tid}_agent"
        (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
        r = sim.run_hspice(wd, f"{name}.sp")
        pl.lg.sim_output(f"{wd.name}_{name}", r["stdout"])
        prob = sim.lis_problems(wd, name)
        if "Unable to checkout" in r["stdout"]:
            raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
        vals, failed = _read_measures(wd, name)
        # v5.5 (deneysel, no book source): no derived time scales (the card has no input pair / tail, e.g. a complementary composite pair) and the old SAED90-sized
        # pulse (20-100 ns) never lets the edge of a slow circuit complete (the 20 %/80 % crossings fail): retry with a pulse 10, 100, 1000 times longer, at most three
        # times. The synthetic scales only set the window (t_slew = pw/2, settling = pw/2, timescale.derived); the pass below that replaces the predicted SR by the
        # measured one then refines it as for any other circuit. The result carries the note.
        if tid == "tran_slew" and not ts and failed and {"t20", "t80", "f20", "f80"} & set(failed) and not prob["errors"]:
            dv_ = abs(p["vh"] - p["vl"])
            pw0 = TS.pulse_pw(body) or TS.OLD["pw_slew"]
            for mult in (10, 100, 1000):
                pw_try = pw0 * mult
                ts_try = TS.window_ts(dv_, pw_try)
                (body, meas), p = M.build(tid, self.card, self.subckt, params, ts=ts_try)
                (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
                r = sim.run_hspice(wd, f"{name}.sp")
                prob = sim.lis_problems(wd, name)
                vals, failed = _read_measures(wd, name)
                res["p"] = p
                res["obs"].setdefault("timescale_retry", []).append({"pulse_width_s": pw_try, "failed": list(failed)})
                if not failed or prob["errors"]:
                    ts = ts_try
                    res["obs"]["scale_warning"] = (res["obs"].get("scale_warning", "") + "; " if res["obs"].get("scale_warning") else "") + \
                        f"pulse width searched upwards from the old constant to {pw_try:.3g} s (the old pulse was too short for this circuit)"
                    break
        # v5.6 (reviewer spec R53; A&H 2e Sec. 6.1 p.247 Eq. 6.1-6): the gain is the low-frequency gain A_v(0), read at the first point of a sweep that starts at 1 mHz.
        # Script check: gain at f0 and 10 f0 within M.FLAT_DB (deneysel). Rolling off (dominant pole at or below f0): f0 a decade lower (floor M.FLO_MIN). Rising (the DC servo's
        # high-pass zone, seen on 100 dB amplifiers): f0 a decade higher (ceiling M.FLO_UP_MAX). Each f0 is tried once. The LLM cannot move the point up.
        if tid == "ac_loop" and vals and not prob["errors"]:
            seen = {p["flo"]}
            for _k in range(10):
                sl = M.flo_slope(vals.get("gain"), vals.get("gain_x10"))
                nf = M.next_flo(p["flo"], sl)
                if nf is None or nf in seen:
                    break
                seen.add(nf)
                params = dict(params or {}, flo_script=nf)
                (body, meas), p = M.build(tid, self.card, self.subckt, params, ts=ts)
                res["p"] = p
                res["obs"].setdefault("flo_retry", []).append({"flo_hz": p["flo"], "gain_prev_dB": _round(vals.get("gain")), "gain_x10_prev_dB": _round(vals.get("gain_x10"))})
                (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
                r = sim.run_hspice(wd, f"{name}.sp")
                prob = sim.lis_problems(wd, name)
                vals, failed = _read_measures(wd, name)
                if not vals or prob["errors"]:
                    break
            _ws = []
            if vals and M.flo_slope(vals.get("gain"), vals.get("gain_x10")) != 0:
                _ws.append("the gain is not flat at the read frequency %.3g Hz (gain %.4g dB, 10x higher %.4g dB): it may not be the low-frequency gain A_v(0)" % (
                    p["flo"], vals.get("gain"), vals.get("gain_x10")))
            _w = M.bw_warning(p["flo"], vals.get("bw")) if vals else None
            if _w:
                _ws.append(_w)
            if _ws:
                res["obs"]["scale_warning"] = (res["obs"].get("scale_warning", "") + "; " if res["obs"].get("scale_warning") else "") + "; ".join(_ws)
        if tid == "ac_loop" and res["p"].get("flo") is not None:
            self._flo_dc = res["p"]["flo"]
        for _pass in range(2):   # S3a: pulse shorter than dv/SR_measured + settling -> the measured slope replaces the predicted SR, deck rebuilt (at most twice)
            if not (tid == "tran_slew" and ts and vals and not failed and not prob["errors"] and TS.too_short(ts, vals, abs(p["vh"] - p["vl"]), TS.pulse_pw(body))):
                break
            ts = TS.with_measured_sr(ts, vals)
            (body, meas), p = M.build(tid, self.card, self.subckt, params, ts=ts)
            res["p"] = p
            res["obs"].setdefault("timescale_passes", []).append({"sr_V_per_s": ts["sr"], "pw_s": TS.pulse_pw(body)})
            (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
            r = sim.run_hspice(wd, f"{name}.sp")
            prob = sim.lis_problems(wd, name)
            vals, failed = _read_measures(wd, name)
        unsettled = None
        if tid == "tran_slew":   # M-131: an output still moving at the end of a level (no oscillation) -> longer pulse, from the measured slope, capped
            pw0, tries = TS.pulse_pw(body), 0
            while vals and not failed and not prob["errors"]:
                _osc, unsettled = M.slew_ripple(dict(vals), p, M.ripple_ends(meas))
                pw = TS.pulse_pw(body)
                if not unsettled or not pw or not pw0 or tries >= SETTLE_TRIES:
                    break
                dv_ = abs(p["vh"] - p["vl"])
                slopes = [vals[k] for k in ("sr_avg", "sr_avg_f") if (vals.get(k) or 0) > 0] or [vals[k] for k in ("slewrate",) if (vals.get(k) or 0) > 0]
                pw_new = min(max(SETTLE_GROW * pw, 2 * dv_ / min(slopes) if slopes else 0), SETTLE_CAP * pw0)
                if pw_new <= pw * 1.001:
                    break
                tries += 1
                ts = TS.window_ts(dv_, pw_new)
                (body, meas), p = M.build(tid, self.card, self.subckt, params, ts=ts)
                res["p"] = p
                res["obs"].setdefault("settle_retry", []).append({"pulse_width_s": TS.pulse_pw(body), "why": unsettled})
                (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
                r = sim.run_hspice(wd, f"{name}.sp")
                prob = sim.lis_problems(wd, name)
                vals, failed = _read_measures(wd, name)
            if tries:
                res["obs"]["scale_warning"] = (res["obs"].get("scale_warning", "") + "; " if res["obs"].get("scale_warning") else "") + \
                    f"pulse lengthened {tries} time(s) to {TS.pulse_pw(body):.3g} s: the output had not settled"
            if unsettled:
                unsettled = f"the output has not settled ({unsettled}; pulse {TS.pulse_pw(body):.3g} s, {tries} longer pulse(s) tried): the slew value may be incomplete"
        if tid == "tran_slew" and ts and vals and not failed and TS.too_short(ts, vals, abs(p["vh"] - p["vl"]), TS.pulse_pw(body)):
            res["problems"].append("pulse width %.3g s is still shorter than the measured slew time plus settling: the edge may not be complete" % TS.pulse_pw(body))
        res["vals"] = vals
        if tid == "tran_slew":
            res["obs"]["osc_checked"] = M.ripple_checked(vals)
        ripple = M.slew_ripple(vals, p, M.ripple_ends(meas))[0] if tid == "tran_slew" else None
        if tid in ("cmrr", "psrr") and M.is_fd(self.card):   # v5.8 WP1: no PSRR number from the numerical zero of matched halves
            vdd0, vss0 = M.fd_residue(vals, "vdd"), M.fd_residue(vals, "vss")
            for k in (["psrr", "psrr_vdd_db", "psrr_worst_db"] if vdd0 else []) + (["psrr_vss_db", "psrr_worst_db"] if vss0 else []):
                vals.pop(k, None)
            if (vdd0 or vss0) and tid == "psrr":
                res["obs"]["fd_note"] = M.FD_PSRR_NOTE
                if vdd0:
                    res["obs"]["not_applied"] = M.FD_PSRR_NOTE
        if tid in ("cmrr", "psrr") and vals and vals.get("psrr_vss_db") is None:   # v5.7 WP06: never a silent hole
            res["obs"]["psrr_vss_reason"] = M.VSS_NO_PIN if not M.vss_is_pin(self.card) else M.FD_PSRR_NOTE if res["obs"].get("fd_note") else "the negative-rail .meas gave no value"
        if vals and tid == "ac_loop":
            M.normalise_phase(vals, res["obs"])   # v5.2: PM in the physical range before any check
        if prob["errors"]:
            res["problems"].append("HSPICE error: " + " | ".join(prob["errors"][:2]))
        if failed:
            res["problems"].append("failed .meas: " + ", ".join(failed))
            if tid == "tran_slew" and "t80" in failed and vals.get("vout_hi") is not None:
                res["problems"].append(f"the follower output only reached {vals['vout_hi']:.3g} V for vh={p['vh']:.3g} V, so the 80% level is never crossed: "
                                       f"the output swing ends below the input range; choose vh below {vals['vout_hi'] - 0.03:.3g} V (keep vh - vl >= 0.25 V by lowering vl if the input range allows)")
        if tid in PROBED and not prob["errors"]:
            res["obs"].update(self.probe(wd, tid, p))
            try:
                from score_golden import parse_op
                lis = (wd / f"{name}.lis").read_text(errors="replace")
                import mospath
                res["obs"]["not_saturated"] = sorted({f"{mospath.dev_key(k[0], k[1], self.card.get('mos_paths'))}:{d.get('region')}" for k, d in parse_op(lis).items()
                                                     if str(k[0]).lower().endswith("xd") and str(d.get("region", "")).lower().startswith(("linear", "cutoff", "subth"))})[:6]
            except Exception:
                pass
            res["problems"] += self.guard_margin(wd, tid, name, p, res)   # R1 (a): |Vds|-|Vdsat| >= 50 mV for every MOS at this DC point
        if tid in ("tran_slew", "offset") and not prob["errors"]:
            res["problems"] += self.guard_margin_follower(wd, tid, name, p, res)   # W21 item 6: same guard (a) at the follower's DC point(s)
        if tid == "tran_slew" and vals and not prob["errors"] and not failed:
            self.measure_cout(wd, name, p, res)   # S0c: total output-node capacitance for the slew limit (Allen & Holberg 2e Eq. 5.2-36)
        if vals and not prob["errors"] and not failed:
            res["problems"] += M.validate(tid, vals, p, self.card, res["obs"])
            if tid == "ac_loop" and M._topo_type(self.card) in __import__("topo").WINDOW_TYPES:   # R1 (b): gain plateau around the planned vcm (not DA)
                res["problems"] += self.guard_plateau(wd, p, res)
            res["obs"]["textbook"] = self.textbook(wd, name, tid, vals, p, res)
        elif not vals and not prob["errors"] and not failed:
            res["problems"].append("no measurement produced")
        if ripple and not prob["errors"]:
            self.mark_unstable(res, ripple)
        elif unsettled and not prob["errors"]:
            res["problems"].append(unsettled)
        return res

    def fd_slew(self, wd):
        """v5.9 P4: slew rate of a fully differential circuit (methods.build_fd_slew; design: runs/v59_fd/DESIGN.md). Script only. Declines: no CMFB (not applied);
        output common mode at a rail, unstable loop, output not following, pair not switched by the largest step, no room for a step (status N)."""
        card, pl, tid = self.card, self.pl, "tran_slew"
        if not ((card.get("auto") or {}).get("fd") or {}).get("sense"):
            return self.na_result(tid, M.FD_SLEW_NO_CMFB)
        vcm, a0, src = M.fd_slew_step(card)
        cap, last = M.fd_amplitude_cap(card, vcm), None
        for mult in M.FD_STEP_MULT:
            a = round(min(a0 * mult, cap), 4)
            if last is not None and a <= last["p"]["vh"]:
                break
            if a <= 0 or (a < a0 * mult - 1e-4 and 2 * a < M.min_step(card)):   # only a step CLIPPED by the rails can be too small
                return self.fd_decline({"vl": -a, "vh": a}, "the input range leaves no room for a step (VCM %.3g V, amplitude %.3g V)" % (vcm, a))
            res = self.fd_slew_run(wd, vcm, a, src)
            if res["obs"].get("slew_unmeasurable") or (res["vals"].get("pair_steer") or 0) <= M.STEER_MAX:
                return res
            last = res
        st = last["vals"]["pair_steer"]
        return self.fd_decline(last["p"], "the largest step (+-%.3g V) does not switch the input pair fully (the off side keeps %.0f %% of I_tail)" % (last["p"]["vh"], 100 * st), obs=last["obs"])

    def fd_decline(self, p, why, kind=None, obs=None):
        reason = "slew cannot be measured: " + why
        self.pl.lg.warn(f"agent tran_slew: {reason}", stage="agent", test="tran_slew")
        obs = dict(obs or {})
        obs["slew_unmeasurable"] = {"reason": reason, "window_V": round(p["vh"] - p["vl"], 3), "offside_pct": None, "vl": p["vl"], "vh": p["vh"], "why": why, "tried": [],
                                    "source": "Razavi 2e Sec. 9.9 p.394 / Sec. 10.1; limits deneysel (runs/v59_fd/DESIGN.md)", **({"kind": kind} if kind else {})}
        return {"p": p, "vals": {}, "problems": [reason], "obs": obs}

    def fd_slew_run(self, wd, vcm, a, src):
        """One amplitude: .op at zero differential input (pulse width from I_tail / C_out), the transient (longer pulse while unsettled), checks."""
        card, pl, tid = self.card, self.pl, "tran_slew"
        name = "tran_slew_agent"
        (body, meas), p = M.build(tid, card, self.subckt, {"vcm": vcm, "vl": -a, "vh": a})
        p.update(vl=-a, vh=a)
        res = {"p": p, "vals": {}, "problems": [], "obs": {"fd_slew": {"amplitude_V": a, "amplitude_rule": src, "definition": M.FD_SLEW_DEFINITION}}}
        deck = M.cout_probe_deck(pl.assemble(tid, body, meas), p)
        (wd / "tran_slew_op_mid.sp").write_text(deck)
        r = sim.run_hspice(wd, "tran_slew_op_mid.sp")
        if "Unable to checkout" in r["stdout"]:
            raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
        lis = (wd / "tran_slew_op_mid.lis").read_text(errors="replace")
        caps = [M.parse_cout(lis, n) for n in ("outp", "outn")]
        cout = sum(caps) / 2 if all(caps) else None
        import topo as T
        sd, t = M.slew_devices(card), T.classify_for_limit(card)
        sr_pred = None
        if sd and sd.get("tail"):
            try:   # only to size the pulse: a deep DUT hierarchy has no per-device .op table (then the default width and the longer-pulse retry)
                devs = T.merge_op(TS.op_devices(card, lis), sd.get("parallel"))
                ids = [TS._dev(devs, x) for x in sd.get("tail_into") or [sd["tail"]]]
                c = (t or {}).get("cc") or cout or float(p["cl"])
                if all(x and x.get("id") is not None for x in ids) and c:
                    sr_pred = sum(abs(float(x["id"])) for x in ids) / c
            except Exception as e:
                pl.lg.warn(f"agent tran_slew: tail current not read from the .op table ({e}); default pulse width", stage="agent", test=tid)
        pw = max(M.PW_SLEW, 6 * 2 * a / sr_pred) if sr_pred else M.PW_SLEW
        unsettled, ripple, cmo, cmm, vals, failed = None, None, None, None, {}, []
        for k in range(4):
            w = {"pw": pw, "td": max(M.TD, pw / 10), "te": max(M.TE_SLEW, pw / 2000), "step": pw / 4000}
            body, meas = M.build_fd_slew(card, self.subckt, p, ts=w)
            (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
            r = sim.run_hspice(wd, f"{name}.sp")
            pl.lg.sim_output(f"{wd.name}_{name}", r["stdout"])
            prob = sim.lis_problems(wd, name)
            vals, failed = _read_measures(wd, name)
            ripple, unsettled = M.slew_ripple(vals, p, M.ripple_ends(meas))
            cmo, cmm = M.fd_cm_ripple(vals, p, M.ripple_ends(meas))
            res["obs"]["fd_slew"]["pulse_width_s"] = pw
            if prob["errors"] or ripple or cmo or not (unsettled or cmm or set(failed) & {"t20", "t80", "f20", "f80"}):
                break
            pw *= 4
        res["vals"] = vals
        if prob["errors"]:
            res["problems"].append("HSPICE error: " + " | ".join(prob["errors"][:2]))
            return res
        if ripple or cmo:
            return self.fd_decline(p, "unstable (%s)" % (ripple or cmo), kind="unstable", obs=res["obs"])
        rail = M.fd_cm_at_rail(card, vals)
        if rail:
            return self.fd_decline(p, rail, obs=res["obs"])
        swing = None if vals.get("vout_hi") is None or vals.get("vout_lo") is None else vals["vout_hi"] - vals["vout_lo"]
        if swing is None or swing < M.FD_FOLLOW_MIN * 2 * a:
            return self.fd_decline(p, "the differential output does not follow the step (%s V for a commanded %.3g V)" % ("?" if swing is None else "%.3g" % swing, 2 * a), obs=res["obs"])
        if failed:
            res["problems"].append("failed .meas: " + ", ".join(failed))
        if unsettled or cmm:
            res["problems"].append(f"the output has not settled ({unsettled or cmm}; pulse {pw:.3g} s): the slew value may be incomplete")
        res["obs"]["osc_checked"] = True
        res["problems"] += self.guard_margin_follower(wd, tid, name, p, res)
        if cout:
            vals["cout_tot"] = cout
            res["obs"]["cout"] = {"C_out_tot_F": cout, "C_L_F": float(p["cl"]), "C_par_F": cout - float(p["cl"]), "basis": "HSPICE captab, mean of outp and outn, .op at zero differential input"}
        res["obs"]["fd_slew"]["output_cm_V"] = {k: vals.get(k) for k in ("cm0", "cm_hi", "cm_lo", "cm_min", "cm_max")}
        if not failed:
            res["problems"] += M.fd_slew_limit(card, vals, t, res["obs"])
            if vals.get("sr_limit"):
                res["obs"]["textbook"] = [{"metric": "slewrate", "measured": vals["slewrate"] * 1e-6, "predicted": vals["sr_limit"] * 1e-6,
                                           "band": "0.90-1.2 x differential current limit of this deck", "ok": not any("limit" in x or "current limited" in x for x in res["problems"])}]
            elif res["obs"].get("slew_note"):
                res["obs"]["textbook"] = res["obs"]["slew_note"]
        return res

    def measure_out_range(self, wd):
        """S3b (audit B1): the follower's own output range, from one DC sweep of the unity-gain follower over the rails (methods.follower_range_deck): the input levels at
        which |(vout - vin) - offset at vcm| <= OUT_TOL_FRAC*VDD. The slew step must lie inside both the input range and this range (a follower has input = output; on LPCAS
        the old step 0.67..3.3 V was outside the 0.42..3.21 V output range). Stored on the card as card["out_range"] (V) with card["out_range_basis"]; tso/fco only (the
        DA rule is unchanged). If it cannot be measured, card["out_range_status"] says why, a warning is logged and slew_bounds uses the fractions-of-VDD fallback."""
        card = self.card
        if M.is_fd(card) or "out_range" in card or card.get("out_range_status") or M._topo_type(card) not in __import__("topo").WINDOW_TYPES:
            return
        why, rng = None, None
        try:
            b = card.get("bias") or {}
            vdd, vss = M.card_vdd(self.card), float(b.get("vss", 0.0))
            vcm = float(b.get("vcm", 0.5 * (vdd + vss)))
            (body, meas), p0 = M.build("tran_slew", card, self.subckt, {"vl": vcm, "vh": vcm})
            name = "out_range_sweep"
            (wd / f"{name}.sp").write_text(M.follower_range_deck(self.pl.assemble("tran_slew", body, meas), vss, vdd))
            r = sim.run_hspice(wd, f"{name}.sp")
            if "Unable to checkout" in r["stdout"]:
                raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
            rng = M.parse_follower_range((wd / f"{name}.lis").read_text(errors="replace"), vcm, M.OUT_TOL_FRAC * vdd)
            if rng is None:
                why = "no tracking range in the follower DC sweep"
            elif rng[1] - rng[0] < M.min_step(vdd):
                why, rng = f"tracking range {rng[0]:.3g}..{rng[1]:.3g} V is narrower than the smallest step {M.min_step(vdd):g} V", None
        except RuntimeError:
            raise
        except Exception as e:
            why = f"follower DC sweep failed ({e})"
        if rng:
            card["out_range"] = [round(rng[0], 4), round(rng[1], 4)]
            card["out_range_basis"] = (f"follower DC sweep over the rails, {M.OUT_SWEEP_N} points, |(vout-vin) - offset at vcm| <= {M.OUT_TOL_FRAC:g}*VDD = "
                                       f"{M.OUT_TOL_FRAC * vdd:.3g} V (engine, Agent.measure_out_range)")
            self.pl.lg.info(f"agent tran_slew: follower output range {card['out_range'][0]}..{card['out_range'][1]} V", stage="agent", test="tran_slew")
        else:
            card["out_range_status"] = f"not measured: {why}"
            self.pl.lg.warn(f"agent tran_slew: follower output range not measured ({why}); step uses the fractions-of-VDD fallback", stage="agent", test="tran_slew")

    def measure_cout(self, wd, name, p, res):
        """S0c: C_out,tot, the total capacitance at the follower output at mid swing (input 0.5*(vl+vh)), from HSPICE .option captab (includes C_L and every
        device capacitance on the node, Cc for a Miller stage). Sets res["vals"]["cout_tot"] (F) and res["obs"]["cout"]. If it cannot be measured the slew
        check falls back to C_L and the observation says "C_L only (parasitics not measured)": never silent (warning logged too)."""
        cl, why, cout = float(p.get("cl") or 0), None, None
        try:
            deck = M.cout_probe_deck((wd / f"{name}.sp").read_text(), p)
            pname = "tran_slew_op_mid"
            (wd / f"{pname}.sp").write_text(deck)
            sim.run_hspice(wd, f"{pname}.sp")
            lis_mid = (wd / f"{pname}.lis").read_text(errors="replace")
            cout = M.parse_cout(lis_mid)
            try:   # S3b: DC current of the output-node carrier of each edge from the same .op (topo carriers; per-edge limit bound)
                import topo as T
                car = M.carrier_currents(self.card, T.classify(self.card), lis_mid)
                for e in ("rise", "fall"):
                    if car[e] is not None:
                        res["vals"]["car_i_" + e] = car[e]
            except Exception as e:
                self.pl.lg.warn(f"agent tran_slew: carrier currents not read ({e}); per-edge limit without the carrier bound", stage="agent", test="tran_slew")
            if cout is None:
                why = "no captab entry for node out in the mid-swing .op listing"
            elif cl and cout < cl * 0.999:
                why, cout = f"captab C_out {cout:.4g} F is below C_L {cl:.4g} F", None
        except Exception as e:
            why, cout = f"mid-swing capacitance probe failed ({e})", None
        if cout:
            res["vals"]["cout_tot"] = cout
            res["obs"]["cout"] = {"C_out_tot_F": cout, "C_L_F": cl, "C_par_F": cout - cl, "basis": "HSPICE captab nodal capacitance of out, .op at input 0.5*(vl+vh) (includes C_L, Cc)"}
        else:
            res["obs"]["cout"] = {"status": "C_L only (parasitics not measured)", "reason": why, "C_L_F": cl}
            self.pl.lg.warn(f"agent tran_slew: C_out,tot not measured ({why}); slew limit uses C_L only (parasitics not measured)", stage="agent", test="tran_slew")

    def _margins(self, lis_text):
        """S3d-a: margins of the signal-path devices only; bias-chain and dummy devices go to self._other (information, never blocking)."""
        sw = {str(x).lower() for x in ((self.card.get("auto") or {}).get("devices_swapped_drain_source") or [])}
        marg = G.margins(lis_text, self.card.get("mos_paths"), sw or None, (self.card.get("auto") or {}).get("stacks"))
        classes = (self.card.get("auto") or {}).get("device_classes")
        sig, self._other = G.split_by_class(marg, classes)
        return sig

    def _other_info(self, res, merged_other=None):
        classes = (self.card.get("auto") or {}).get("device_classes")
        oth = merged_other if merged_other is not None else getattr(self, "_other", {})
        if oth:
            res["obs"]["margin_other"] = G.other_report(oth, classes)

    def _warn100(self, res, tid, marg):
        """S3d-b: signal devices between the active 50 mV and Gray 4e p.483's 100 mV get a WARN line (log + obs), never a failure."""
        w = G.margin_warnings(marg)
        if w:
            res["obs"]["margin_warn_100mV"] = w
            self.pl.lg.warn(f"agent {tid}: " + "; ".join(w[:2]) + (f" (+{len(w) - 2} more)" if len(w) > 2 else ""), stage="agent", test=tid)

    def _relax(self):
        return G.relax_record(self.card.get("auto"))

    def _warn_relaxed(self, res, tid, marg):
        """S3d-c: signal devices under 50 mV but saturated, when the card says no VCM reaches 50 mV: WARN (log + obs), not a failure."""
        w = G.margin_relaxed_warnings(marg, self._relax())
        if w:
            res["obs"]["margin_relaxed"] = w
            self.pl.lg.warn(f"agent {tid}: " + "; ".join(w[:2]) + (f" (+{len(w) - 2} more)" if len(w) > 2 else ""), stage="agent", test=tid)

    def guard_margin(self, wd, tid, name, p, res):
        """R1 (a): saturation by margin from the deck's own .op table (Vds, Vdsat), not from the HSPICE region flag.
        power_area has no .op in its deck (.dc only): the same deck with the sweep replaced by .op at the planned vcm is run for it."""
        try:
            lis_name = name
            if tid == "power_area":
                txt = [l for l in (wd / f"{name}.sp").read_text().splitlines() if not re.match(r"\s*\.(dc|meas|measure|end)\b", l, re.I)]
                lis_name = f"{tid}_op"
                (wd / f"{lis_name}.sp").write_text("\n".join(txt + [".op", ".end", ""]))
                sim.run_hspice(wd, f"{lis_name}.sp")
            marg = self._margins((wd / f"{lis_name}.lis").read_text(errors="replace"))
        except Exception as e:
            marg = {}
            self.pl.lg.warn(f"agent {tid}: saturation margin unavailable ({e})", stage="agent", test=tid)
        if not marg:
            res["obs"]["margin"] = "unavailable (no .op table)"
            return []
        dev, m = G.worst(marg)
        res["obs"]["margin"] = {"worst_device": dev, "worst_mV": round(m * 1e3, 1), "devices": len(marg)}
        res["obs"]["margin_all"] = {k: round(v * 1e3, 1) for k, v in sorted(marg.items())}
        res["obs"]["margin_gray100_below"] = G.gray_below(marg)   # signal devices under 100 mV (Gray 4e p.483), information; the active rule stays 50 mV
        self._other_info(res)
        self._warn100(res, tid, marg)
        self._warn_relaxed(res, tid, marg)
        return G.margin_problems(marg, self._relax())

    def guard_margin_follower(self, wd, tid, name, p, res):
        """W21 item 6: guard (a) for the follower decks. The deck itself has no .op (.tran / .dc only): copies with the stimulus frozen at a DC level and
        .op instead of the analysis are run. tran_slew: the initial input level vl, and vh when vh lies inside the card's ICMR (a step end outside the
        input range is not a point where the pair has to be saturated). offset: the deck's own DC point (vcm). Same G.margins / G.margin_problems / MARGIN_MIN."""
        levels = []
        try:
            txt = (wd / f"{name}.sp").read_text().splitlines()
            keep = [l for l in txt if not re.match(r"\s*\.(dc|tran|meas|measure|end)\b", l, re.I)]
            if tid == "tran_slew":
                lo, hi = self.card.get("icmr") or (None, None)
                levels = [("vl", p["vl"])]
                if (lo is not None and lo - 1e-9 <= p["vh"] <= hi + 1e-9) or M._topo_type(self.card) == "tel":   # tel (M-23): the step may leave the narrow ICMR, so vh is always checked
                    levels.append(("vh", p["vh"]))
            else:
                levels = [("vcm", p["vcm"])]
            allm = {}
            for tag, v in levels:
                deck = [re.sub(r"^(\s*vin\s+vin\s+0\s+).*$", lambda m: f"{m.group(1)}{M._g(v)}", l, flags=re.I) if re.match(r"\s*vin\s+vin\s+0\b", l, re.I) else l for l in keep]
                lis_name = f"{tid}_op_{tag}"
                (wd / f"{lis_name}.sp").write_text("\n".join(deck + [".op", ".end", ""]))
                sim.run_hspice(wd, f"{lis_name}.sp")
                marg = self._margins((wd / f"{lis_name}.lis").read_text(errors="replace"))
                if not marg:
                    raise RuntimeError(f"no .op table at {tag}={v:g} V")
                allm[tag] = (v, marg)
        except Exception as e:
            self.pl.lg.warn(f"agent {tid}: saturation margin unavailable ({e})", stage="agent", test=tid)
            res["obs"]["margin"] = "unavailable (no .op table)"
            return []
        merged, per = {}, {}
        for tag, (v, marg) in allm.items():
            dev, m = G.worst(marg)
            per[tag] = {"input_V": round(v, 4), "worst_device": dev, "worst_mV": round(m * 1e3, 1)}
            for k, m_ in marg.items():
                merged[k] = min(merged.get(k, m_), m_)
        dev, m = G.worst(merged)
        res["obs"]["margin"] = {"worst_device": dev, "worst_mV": round(m * 1e3, 1), "devices": len(merged)}
        res["obs"]["margin_points"] = per
        res["obs"]["margin_all"] = {k: round(v * 1e3, 1) for k, v in sorted(merged.items())}
        res["obs"]["margin_gray100_below"] = G.gray_below(merged)
        self._other_info(res)
        self._warn100(res, tid, merged)
        self._warn_relaxed(res, tid, merged)
        probs = G.margin_problems(merged, self._relax())
        if tid == "tran_slew" and tid not in FOLLOWER_MARGIN_BLOCKS:
            w = G.margin_step_warnings(allm, self._relax())
            if w:   # v5.7: the non-blocking step-level finding also reaches the report warnings
                res["obs"]["margin_step_warn"] = w
        if probs and tid not in FOLLOWER_MARGIN_BLOCKS:
            self.pl.lg.warn(f"agent {tid}: margin guard (not blocking) " + "; ".join(probs[:2]), stage="agent", test=tid)
            res["obs"]["margin_not_blocking"] = probs
            return []
        return probs

    def guard_plateau(self, wd, p, res):
        """R1 (b): 5-point vcm probe (planned vcm +-20, +-40 mV, clipped to the saturated tracking range); the planned point is the test itself."""
        probe, plan_v = [], round(p["vcm"], 4)
        for k, v in enumerate(G.probe_points(p["vcm"], self.card)):
            if v == plan_v:
                m = (res["obs"].get("margin") or {}).get("worst_mV") if isinstance(res["obs"].get("margin"), dict) else None
                probe.append({"vcm": v, "gain": res["vals"].get("gain"), "margin_mV": m, "saturated": m is not None and m >= G.MARGIN_MIN * 1e3, "planned": True})
                continue
            name = f"ac_loop_vcm{k}"
            gain, m = None, None
            try:
                (body, meas), q = M.build("ac_loop", self.card, self.subckt, {"vcm": v, "flo_script": p["flo"], "servo": p["servo"]}, ts=self.scales(wd, v))
                (wd / f"{name}.sp").write_text(self.pl.assemble("ac_loop", body, meas))
                sim.run_hspice(wd, f"{name}.sp")
                gain = sim.read_measures(wd, name).get("gain")
                marg = self._margins((wd / f"{name}.lis").read_text(errors="replace"))
                m = G.worst(marg)[1]
            except Exception as e:
                self.pl.lg.warn(f"agent ac_loop: vcm probe point {v} failed ({e})", stage="agent", test="ac_loop")
            probe.append({"vcm": v, "gain": gain, "margin_mV": None if m is None else round(m * 1e3, 1), "saturated": m is not None and m >= G.MARGIN_MIN, "planned": False})
        probe = [dict(x, gain=_round(x["gain"])) for x in probe]
        res["obs"]["vcm_probe"] = probe
        prob, best = G.plateau_problem(probe, p["vcm"])
        return [prob] if prob else []

    def textbook(self, wd, name, tid, vals, p, res):
        """First-order textbook estimate from this deck's own .op (slew: from the plain-copy probe); a disagreement is a problem for the model."""
        if not TB.has_textbook(self.card):
            return "n/a (no textbook formulas for this circuit)"
        if tid in ("ac_loop", "power_area"):
            rows, bad = [], []
            pred = self.pred if tid == "power_area" else TB.predict(self.card, (wd / f"{name}.lis").read_text(errors="replace"), p["cl"], p["vdd"])
            want = {k: vals[k] for k in METRIC[tid] + (["power_total"] if tid == "power_area" else []) if vals.get(k) is not None}
            if pred and want:
                rows = TB.compare(pred, want)
                bad = [f"textbook check: {r['metric']} measured {r['measured']:.4g}, first-order estimate from this deck's own operating point is {r['predicted']:.4g} (allowed band {r['band']})" for r in rows if not r["ok"]]
        elif tid in ("cmrr", "psrr"):
            lis = (wd / f"{name}.lis").read_text(errors="replace")
            want = {"ad_db": vals.get("ad_db"), tid: vals.get(tid)}
            rows, bad = TB.problems(self.card, lis, p["cl"], {k: v for k, v in want.items() if v is not None}, p["vdd"])
        elif tid == "tran_slew":
            rows, bad = [], []
            if res["obs"].get("slew_note"):
                return res["obs"]["slew_note"]
            if vals.get("itail") is not None:   # E8: checked against the slew deck's own I_tail/C_L (methods.slew_limit_problems); the probe's
                return [{"metric": "slewrate", "measured": vals["slewrate"] * 1e-6 if vals.get("slewrate") else None,   # I_tail is at another input level
                         "predicted": vals.get("sr_limit", 0) * 1e-6,
                         "band": "0.90-1.2 x " + ((("max I_tail in the slew window" if vals.get("itail_max_r") else "I_tail") + "/C_out,tot of this deck" if vals.get("cout_tot") else "I_tail/C_L of this deck (C_L only, parasitics not measured)")),
                         "ok": not any("tail-current limit" in x or "not current-limited" in x or "not fully current limited" in x or "parasitic limited" in x for x in res["problems"])}]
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
            body, meas = M.build_slew_rail(self.card, self.subckt, p, levels, ts=self.scales(wd, 0.5 * (p["vl"] + p["vh"])))
            (wd / f"{name}.sp").write_text(pl.assemble("tran_slew", body, meas))
            sim.run_hspice(wd, f"{name}.sp")
            got = M.clean_optional(sim.read_measures(wd, name), [])[0]
            vals.update(got)
            if levels is None:
                lo, hi = got.get("vout_lo"), got.get("vout_hi")
                if lo is None or hi is None or hi - lo < 0.2:
                    return None
                levels = (lo, hi)
        if not vals.get("slewrate") or vals["slewrate"] <= 0:
            return None
        out = {"p": dict(p, vl=0.0, vh=p["vdd"]), "vals": vals, "problems": [], "obs": {"step": "0 -> VDD, 20-80 % of the output swing, SR = min(rise, fall)"}}
        if res["vals"].get("itail") is not None:  # tail current from the in-range deck (same bias, input inside the range)
            vals["itail"] = res["vals"]["itail"]
        if res["vals"].get("cout_tot") is not None:   # S0c: C_out,tot from the in-range deck's mid-swing point (same circuit and C_L; the rail swing midpoint differs)
            vals["cout_tot"] = res["vals"]["cout_tot"]
            out["obs"]["cout"] = dict(res["obs"].get("cout") or {}, note="measured at the in-range step's mid swing, reused for the rail step")
        out["obs"]["osc_checked"] = res["obs"].get("osc_checked", False)   # M-109: the oscillation check belongs to the in-range deck
        import topo as T
        M.carry_limit(vals, res["vals"], T.classify_for_limit(self.card))
        out["problems"] += M.slew_limit_problems({k: v for k, v in vals.items() if k != "pair_steer"}, p, T.classify_for_limit(self.card), out["obs"], at_max=True)
        if out["problems"]:
            out["obs"]["not_slew_limited"] = True
        if self.pred:
            rows = TB.compare(self.pred, {"slewrate": vals["slewrate"]})
            out["obs"]["textbook"] = [{k: (float("%.6g" % v) if isinstance(v, float) else v) for k, v in r.items()} for r in rows]
            out["problems"] += [f"textbook check: slew rate (rail step) {r['measured']:.4g} V/us vs {r['predicted']:.4g} V/us (band {r['band']})" for r in rows if not r["ok"]]
        return out

    # ---- helpers for the skills of engine/skills.py (decision field); the measurement paths above and below do not call them
    def vcm_scan(self, wd, vcm, flo=M.FLO_DEFAULT, servo=False):
        """D5 evidence: the 5-point ac_loop probe of guards.probe_points(vcm) INCLUDING the planned point, each with gain, worst signal margin (mV) and saturated
        (>= 50 mV). Same decks and margin rule as guard_plateau. -> [{vcm, gain, margin_mV, saturated}]. Cached by the caller."""
        out = []
        for k, v in enumerate(G.probe_points(vcm, self.card)):
            name = f"vcmscan_{k}"
            gain, m = None, None
            try:
                (body, meas), q = M.build("ac_loop", self.card, self.subckt, {"vcm": v, "flo_script": flo, "servo": servo}, ts=self.scales(wd, v))
                (wd / f"{name}.sp").write_text(self.pl.assemble("ac_loop", body, meas))
                sim.run_hspice(wd, f"{name}.sp")
                gain = sim.read_measures(wd, name).get("gain")
                marg = self._margins((wd / f"{name}.lis").read_text(errors="replace"))
                m = G.worst(marg)[1]
            except Exception as e:
                self.pl.lg.warn(f"agent vcm_scan: point {v} failed ({e})", stage="agent", test="ac_loop")
            out.append({"vcm": v, "gain": None if gain is None else _round(gain), "margin_mV": None if m is None else round(m * 1e3, 1),
                        "saturated": m is not None and m >= G.MARGIN_MIN})
        return out

    def step_check(self, wd, vl, vh):
        """D3 check: the whole tran_slew evaluation (guards, per-edge limit ratio, pair_steer) at the step vl..vh. -> summary dict; ok = no problem and both ratios inside the band."""
        res = self.evaluate(wd, "tran_slew", {"vl": vl, "vh": vh})
        v, mg = res["vals"], (res["obs"].get("margin") if isinstance(res["obs"].get("margin"), dict) else {})
        q = [v.get("sr_ratio_rise"), v.get("sr_ratio_fall")]
        band = bool(res["obs"].get("slew_note")) or all(x is not None and M.SR_BOUND[0] <= x <= M.SR_BOUND[1] for x in q)   # M-109: no limit check for a resistor load
        return {"vl_V": vl, "vh_V": vh, "worst_margin_mV": mg.get("worst_mV"), "worst_device": mg.get("worst_device"), "pair_steer": v.get("pair_steer"),
                "ratio_rise": q[0], "ratio_fall": q[1], "ratio_in_band": band, "problems": [x[:160] for x in res["problems"][:3]],
                "ok": (not res["problems"]) and band}

    def start_decisions(self, wd, test_ids, model):
        """Decision field (docs/62): D3 slew step and D5 VCM, only when the field is on (ctx llm.decisions or TMAGE_DECISIONS=1) and the user gave no value.
        The picked ids become script-owned parameters in self.forced; a failed script check keeps the default (decisions.json says llm_rejected)."""
        import decisions as DC
        ctx = getattr(self.pl, "ctx", {})
        self.decider = DC.for_ctx(ctx, self.pl.run, self.pl.lg, card=self.card, agent=self, wd=wd, user_given=None)
        if self.decider is None:
            return
        self.forced = {}
        self.decider.model = model or self.decider.model
        dec = self.decider
        if "tran_slew" in test_ids:
            r = DC.decide_slew_step(dec)
            row = (dec.env.cands.get("D3") or {}).get(r.get("final_id"))
            if row:
                self.forced["tran_slew"] = {"vl": row["vl"], "vh": row["vh"]}
        vt = [t for t in ("ac_loop", "power_area") if t in test_ids]
        if vt and M.user_vcm(self.card) is None:
            r = DC.decide_vcm(dec)
            row = (dec.env.cands.get("D5") or {}).get(r.get("final_id"))
            if row:
                v = row["vcm"] if __import__("provenance").is_llm_choice(r) else float(M.suggestions(self.card)["vcm"])
                for t in vt:
                    self.forced[t] = {"vcm": v}

    def sr_bench(self, wd, res):
        """v5.7 L2 (option sr_bench_step, off by default): a second follower deck with the bench's small step; the script computes sr_bench by the bench definition
        (methods.SR_BENCH_DEF). Adds sr_bench / sr_bench_step beside the headline slewrate, never changes it; a failure is recorded with its reason."""
        opt = M.sr_bench_option(getattr(self.pl, "ctx", {}))
        if opt is None or not res:
            return
        info = {"label": M.SR_BENCH_LABEL, "definition": M.SR_BENCH_DEF, "sr_bench": None}
        res["obs"]["sr_bench"] = info
        try:
            p = res["p"]
            lo, hi, why = M.sr_bench_levels(opt, self.card, p)
            if why is None:
                info.update(vl=round(lo, 4), vh=round(hi, 4), step_v=round(hi - lo, 6))
                body, meas = M.build_sr_bench(self.card, self.subckt, p, lo, hi, ts=self.scales(wd, 0.5 * (lo + hi)))
                name = "tran_slew_bench"
                (wd / f"{name}.sp").write_text(self.pl.assemble("tran_slew", body, meas))
                r = sim.run_hspice(wd, f"{name}.sp")
                if "Unable to checkout" in r["stdout"]:
                    raise RuntimeError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
                errs = sim.lis_problems(wd, name)["errors"]
                if errs:
                    why = "HSPICE error: " + " | ".join(errs[:2])
                else:
                    rate, th, why = M.sr_bench_rate(sim.read_measures(wd, name), hi - lo)
                    if why is None:
                        info.update(sr_bench=rate, t_half_s=th)
                        if res["vals"]:
                            res["vals"].update(sr_bench=rate, sr_bench_step=info["step_v"])
        except RuntimeError:
            raise
        except Exception as e:
            why = f"small-step deck failed ({e})"
        if why:
            info["reason"] = why
            self.pl.lg.warn(f"agent tran_slew: {M.SR_BENCH_LABEL} not measured ({why})", stage="agent", test="tran_slew")

    def decide_failure(self, tid, res, rnd):
        """D4 for one failing test of the planning loop: the class of the failed check and the fallback (decisions.decide_failed_check)."""
        import decisions as DC
        msg = "; ".join(res["problems"])[:600]
        ev = {"round": rnd, "rounds_max": ROUNDS, "worst_margin": res["obs"].get("margin") if isinstance(res["obs"].get("margin"), dict) else None,
              "measured": {k: _round(v) for k, v in [x for x in res["vals"].items() if x[0] not in M.OPTIONAL_MEAS][:6]}}
        return DC.decide_failed_check(self.decider, tid, msg, ev)

    def probe(self, wd, tid, p):
        """Plain (no servo) copy D: open-loop gain and DC output, the observation behind the servo decision."""
        pl, name = self.pl, f"{tid}_probe"
        body, meas = M.build_probe(self.card, self.subckt, p, ts=self.scales(wd, p["vcm"]))
        (wd / f"{name}.sp").write_text(pl.assemble(tid, body, meas))
        sim.run_hspice(wd, f"{name}.sp")
        vals = sim.read_measures(wd, name)
        lis = (wd / f"{name}.lis").read_text(errors="replace")
        nodes = M.op_nodes(lis)
        if not self.pred:
            self.pred = TB.predict(self.card, lis, p["cl"], p["vdd"])
        return {"ad_plain": vals.get("ad_plain"), "dc_out_plain": nodes.get("out_d")}

    def slew_default(self, wd, params):
        """Script default for tran_slew (no model): evaluate the suggested step, clip it to the output swing that was just observed when a .meas is missing, and
        run the rail-step fallback as a SAFETY NET (S3b, user decision item 7): it runs when the in-range step fails its follow / steer / limit checks
        (methods.rail_trigger_problems), and the result carries the reason. Returns (result, source)."""
        pl, tid = self.pl, "tran_slew"
        res = self.evaluate(wd, tid, params)
        if res["obs"].get("slew_unstable"):
            return res, "agent_default"   # M-109: unstable circuit, no other step can give a slew rate
        for _ in range(2):  # clip the step to the output swing that was just observed
            hi, lo = res["vals"].get("vout_hi"), res["vals"].get("vout_lo")
            txt = " ".join(res["problems"])
            if not res["problems"] or hi is None or lo is None or "measurement missing" not in txt:
                break
            vh = round(min(res["p"]["vh"], hi - 0.03), 3)
            vl = round(max(res["p"]["vl"], lo + 0.03), 3)
            if vh - vl < M.min_step(self.card):
                break
            params = {"vh": vh, "vl": vl}
            pl.lg.info(f"agent tran_slew default: step clipped to the measured output swing {vl}..{vh} V", stage="agent", test=tid)
            res = self.evaluate(wd, tid, params)
        why = M.rail_trigger_problems(res["problems"]) + ([] if res["vals"].get("slewrate") else ["no slew rate measured"])
        if not why:
            return res, "agent_default"
        if M._topo_type(self.card) == "tel":   # M-23: telescopic follower: search the step up to the size that switches the pair (Razavi 2e Sec. 9.2 p.350-351)
            res = self.slew_tel(wd, res)
            if res["obs"].get("slew_unmeasurable") or not (M.rail_trigger_problems(res["problems"]) or not res["vals"].get("slewrate")):
                return res, "agent_default"   # N, or a clean step found; else the rail-step safety net below runs as for every circuit
        if res["obs"].get("slew_unstable"):
            return res, "agent_default"
        rail = self.rail_slew(wd, res)
        if not rail:
            res["obs"]["rail_fallback"] = {"tried": True, "result": "no valid rail-step value", "reason": why}
            return self.window_limited(res), "agent_default"
        if len(rail["problems"]) >= len(res["problems"]) and res["vals"].get("slewrate"):   # the net is not better than the in-range step: keep the in-range result and say so
            res["obs"]["rail_fallback"] = {"tried": True, "result": "rail step is not better (%d vs %d problems), in-range result kept" % (len(rail["problems"]), len(res["problems"])), "reason": why}
            return self.window_limited(res), "agent_default"
        rail["obs"]["rail_fallback"] = {"tried": True, "reason": why,
                                        "text": "in-range step %.4g..%.4g V failed its checks (%s); rail-step fallback used" % (res["p"]["vl"], res["p"]["vh"], "; ".join(w[:90] for w in why[:3]))}
        pl.lg.info("agent tran_slew: " + rail["obs"]["rail_fallback"]["text"], stage="agent", test=tid)
        return rail, "agent_default_rail"

    def slew_tel(self, wd, res):
        """M-23 (telescopic OTA): the ICMR window step does not switch the pair. A unity-gain follower only has to hold DC with every signal device saturated at both
        step levels, so the half-step h around VCM grows in TEL_H_STEP steps up to the legal bounds (output range ^ rails, methods.slew_bounds) until the slew
        result has no follow / steer / limit problem. A step is legal while the worst margin at both levels is >= 50 mV (guards.MARGIN_MIN, guard_margin_follower);
        the first illegal step stops the search (a larger step only gets worse). No such step: the best legal result is marked unmeasurable (status N), with the
        step window and the off-side current of the largest legal step. Razavi Design of Analog CMOS ICs 2e Sec. 9.2 p.350-351 Fig. 9.9 (narrow unity-feedback output range)."""
        sb = M.slew_bounds(self.card)
        vcm, lo, hi = sb["vcm"], sb["vl_min"], sb["vh_max"]
        # v5.8: obs["margin"] is a text when the .op table cannot be read per device (deep hierarchy): then no step is proven legal
        legal = lambda r: isinstance(r["obs"].get("margin"), dict) and r["obs"]["margin"].get("worst_mV") is not None and r["obs"]["margin"]["worst_mV"] >= G.MARGIN_MIN * 1e3 - 1e-9
        best = res if legal(res) or not isinstance(res["obs"].get("margin"), dict) else None   # largest legal result so far
        prev = (round(res["p"]["vl"], 3), round(res["p"]["vh"], 3))
        if best is None:   # the suggested step already leaves saturation: a larger one cannot help
            mg = res["obs"].get("margin") if isinstance(res["obs"].get("margin"), dict) else {}
            return self.mark_unmeasurable(res, why="the suggested step already leaves a signal device below %g mV at a step level (worst %s mV, %s): no larger step can be legal" % (
                G.MARGIN_MIN * 1e3, mg.get("worst_mV"), mg.get("worst_device"))) if self.pair_not_switched(res) else res
        h = max(vcm - prev[0], prev[1] - vcm)
        tried = [{"vl": prev[0], "vh": prev[1], "steer": res["vals"].get("pair_steer"), "worst_mV": (res["obs"].get("margin") or {}).get("worst_mV") if isinstance(res["obs"].get("margin"), dict) else None}]
        while True:
            h = (math.floor(h / TEL_H_STEP + 1e-9) + 1) * TEL_H_STEP
            cand = (round(max(lo, vcm - h), 3), round(min(hi, vcm + h), 3))
            if cand == prev or cand[1] - cand[0] < M.min_step(self.card) - 1e-9:
                if cand == prev:
                    break
                continue
            prev = cand
            r = self.evaluate(wd, "tran_slew", {"vl": cand[0], "vh": cand[1]})
            mg = r["obs"].get("margin") if isinstance(r["obs"].get("margin"), dict) else {}
            tried.append({"vl": cand[0], "vh": cand[1], "steer": r["vals"].get("pair_steer"), "worst_mV": mg.get("worst_mV")})
            self.pl.lg.info(f"agent tran_slew tel: step {cand[0]}..{cand[1]} V, off-side {r['vals'].get('pair_steer')}, worst margin {mg.get('worst_mV')} mV, problems {len(r['problems'])}", stage="agent", test="tran_slew")
            if not legal(r):
                break
            best = r
            if not M.rail_trigger_problems(r["problems"]) and r["vals"].get("slewrate"):
                r["obs"]["tel_step_search"] = {"tried": tried, "grid_V": TEL_H_STEP}
                return r
        return self.mark_unmeasurable(best, tried) if self.pair_not_switched(best) else best   # other problems (limit ratio, follow) stay a failure, not N

    def window_limited(self, res):
        """M-23, any window topology (tso/fco): the in-range step already spans the whole legal window (vl_min..vh_max within 2 mV), the pair is still not fully switched
        and the rail step did not help: slew is not measurable (status N), not a failure. A result that does not meet all three conditions is returned unchanged."""
        sb = M.slew_bounds(self.card)
        if sb is not None and self.pair_not_switched(res) and res["p"]["vl"] <= sb["vl_min"] + 2e-3 and res["p"]["vh"] >= sb["vh_max"] - 2e-3:
            return self.mark_unmeasurable(res)
        return res

    @staticmethod
    def pair_not_switched(res):
        """True when the result's own steer check says the pair is not fully switched (off-side current > STEER_MAX of I_tail) and nothing else is wrong with the follower."""
        st = res["vals"].get("pair_steer")
        return st is not None and st > M.STEER_MAX and any("not fully switched" in x for x in res["problems"]) and bool(res["vals"].get("slewrate"))

    @staticmethod
    def mark_unmeasurable(res, tried=None, why="step search up to the largest legal step (every device >= 50 mV at both levels)"):
        """Status N (M-23): the largest legal step does not switch the pair fully, so the slew rate cannot be measured by this follower test. The result is kept for the
        record (res["obs"]["slew_unmeasurable"]); the report and the status string show N, not F and not M."""
        v, p = res["vals"], res["p"]
        st = v.get("pair_steer")
        win = round(p["vh"] - p["vl"], 3)
        reason = ("slew cannot be measured: the input window (%g V) does not switch the pair fully (the off side keeps %.0f %% of I_tail)" % (win, 100 * st)) if st is not None else \
                 ("slew cannot be measured: the input window (%g V) does not switch the pair fully" % win)
        res["obs"]["slew_unmeasurable"] = {"reason": reason, "window_V": win, "offside_pct": None if st is None else round(100 * st, 1), "vl": p["vl"], "vh": p["vh"],
                                           "steer_max_pct": 100 * M.STEER_MAX, "why": why, "tried": tried or [],
                                           "source": "Razavi 2e Sec. 9.2 p.350-351 Fig. 9.9; steer limit methods.STEER_MAX"}
        return res

    @staticmethod
    def na_result(tid, reason):
        """v5.8 WP1: a test that does not apply to this circuit: no value, no failure, the reason."""
        return {"p": {}, "vals": {}, "problems": [], "obs": {"not_applied": reason}}

    @staticmethod
    def mark_unstable(res, why):
        """M-109: an unstable follower has no slew rate. Status N ("not measurable: unstable"); the report gives no slew number."""
        p = res["p"]
        reason = f"slew not measurable: unstable ({why})"
        res["obs"]["slew_unstable"] = why
        res["obs"]["slew_unmeasurable"] = {"kind": "unstable", "reason": reason, "window_V": round(p["vh"] - p["vl"], 3), "offside_pct": None, "vl": p["vl"], "vh": p["vh"],
                                           "why": why, "tried": [], "source": "Razavi 2e Sec. 10.1 (unity-feedback stability); oscillation thresholds deneysel"}
        if reason not in res["problems"]:
            res["problems"].append(reason)
        return res

    @staticmethod
    def rail_needed(res):
        """True when the in-range slew result would make the safety-net rail step run (same rule as slew_default)."""
        return bool(M.rail_trigger_problems(res["problems"]) or not res["vals"].get("slewrate"))

    def default_one(self, wd, tid):
        """The script default of one test (suggested parameters, deterministic servo rule): (result, source). Used for the tests the model never got right and by run_defaults."""
        params = {}
        if M.not_applied(self.card, tid):
            return self.evaluate(wd, tid, params), "agent_default"
        if tid == "tran_slew" and M.is_fd(self.card):
            return self.fd_slew(wd), "agent_default"
        seen = None
        if tid in PROBED:
            seen = self.probe(wd, tid, M.resolve(tid, {}, self.card))
            params["servo"] = M.default_servo(seen, self.card)   # M-22: plain output at a rail -> servo=true
        if tid == "tran_slew":
            return self.slew_default(wd, params)
        res = self.evaluate(wd, tid, params)
        if seen is not None:
            res["obs"]["bench"] = self.bench_record(wd, tid, res, seen)
        return res, "agent_default"

    def bench_record(self, wd, tid, res, seen):
        """v5.8 WP3: which open-loop bench was used, why, and at which DC output; for CMRR/PSRR of a single-ended circuit whose plain output is not at
        a rail also the other bench (information: the two hold the output at different points). Never raises for the comparison run."""
        servo, why = bool(res["p"].get("servo")), M.bench_choice(seen, self.card)[1]
        target = (self.card.get("bias") or {}).get("out_target")
        vout = (res["p"]["vcm"] if target is None else target) if servo else seen.get("dc_out_plain")
        rec = {"bench": "servo" if servo else "plain", "why": why, "vout_dc_V": vout}
        have = [t for t in ("cmrr", "psrr") if t in getattr(self, "_tests", ("cmrr", "psrr"))]
        if M.is_fd(self.card) or tid != (have[0] if have else "cmrr") or M.plain_at_rail(seen, self.card):
            return rec
        flo_dc = getattr(self, "_flo_dc", None)
        try:
            sub = wd / "bench_other"
            sub.mkdir(exist_ok=True)
            ac = self.evaluate(sub, "ac_loop", {"servo": not servo})   # finds the flat gain frequency of that bench (servo high-pass zone)
            self._flo_dc = None
            oth = self.evaluate(sub, tid, {"servo": not servo, "flo_script": ac["p"]["flo"]})
            v = oth["vals"]
            rec["other"] = {"bench": "plain" if servo else "servo", "vout_dc_V": seen.get("dc_out_plain") if servo else (res["p"]["vcm"] if target is None else target),
                            "cmrr": v.get("cmrr"), "psrr": v.get("psrr"), "gain": ac["vals"].get("gain")}   # v5.9 P6: already measured, now stored
        except (RuntimeError, OSError, KeyError, ValueError) as e:
            if "Unable to checkout" in str(e) or "license" in str(e):
                raise
            self.pl.lg.warn(f"{tid}: the comparison bench was not measured: {e}", test=tid)
        finally:
            self._flo_dc = flo_dc
        return rec

    def run_defaults(self, wd, test_ids):
        """M-20: every test with the script defaults only, no model call: {tid: {"final", "source", "plan": None, "rounds": 0, "history": []}}. Same result in the LLM and the no-LLM path."""
        ok, why = M.applicable(self.card)
        if not ok:
            self.pl.lg.warn(f"agent: methods not applicable ({why})")
            return None
        if "tran_slew" in test_ids:
            self.measure_out_range(wd)
        out = {}
        self._tests = tuple(test_ids)
        for tid in test_ids:
            res, source = self.default_one(wd, tid)
            if tid == "tran_slew" and not M.not_applied(self.card, tid) and not M.is_fd(self.card):
                self.sr_bench(wd, res)
            out[tid] = {"final": res, "source": source, "plan": None, "rounds": 0, "history": []}
        return out

    # ---- the loop
    def run(self, ci, wd, test_ids, model):
        pl = self.pl
        ok, why = M.applicable(self.card)
        if not ok:
            pl.lg.warn(f"agent: methods not applicable ({why})")
            return None
        skipped = {t: {"final": self.na_result(t, M.not_applied(self.card, t)), "source": "agent_default", "plan": None, "rounds": 0, "history": []}
                   for t in test_ids if M.not_applied(self.card, t)}   # v5.8 WP1: nothing to plan for these
        if "tran_slew" in test_ids and M.is_fd(self.card):   # v5.9 P4: script-only bench, nothing to plan
            skipped["tran_slew"] = {"final": self.fd_slew(wd), "source": "agent_default", "plan": None, "rounds": 0, "history": []}
        test_ids = [t for t in test_ids if t not in skipped]
        if not test_ids:
            return skipped
        tests = [{"id": t, "metrics": METRIC[t], "method": M.METHODS[t]} for t in test_ids]
        if "tran_slew" in test_ids:
            self.measure_out_range(wd)   # S3b: the step window depends on it, and the model prompt shows the window
        self.start_decisions(wd, test_ids, model)
        msgs = first_messages(self.card, tests)
        results = {t: {"rounds": 0, "plan": None, "final": None, "history": [], "parse_errors": 0} for t in test_ids}
        pending, reply, parse_errors = list(test_ids), "", 0
        abandoned = {}   # D4: tests whose class forbids another revision round -> script default at the end
        num_ctx = int((getattr(pl, 'ctx', {}).get('rag') or {}).get('num_ctx', 8192))
        rnd, attempt = 0, 0
        while rnd < ROUNDS:
            rnd += 1
            attempt += 1
            need = plan_schema.output_need(pending)
            send = msgs
            retry_note = None
            while True:  # same planning round; a reply that cannot be read is asked again here, no deck is run for it
                estimated = math.ceil(sum(len(m['content']) for m in send) / 3.5)
                room = num_ctx - estimated - 300
                if room < need:  # context budget: refuse before the call instead of receiving a cut JSON
                    pl.lg.error(f"E_CONTEXT_LENGTH: agent prompt estimate={estimated} tokens, plan reply needs ~{need}, num_ctx={num_ctx}; "
                                f"select fewer tests or raise num_ctx", stage="agent")
                    reply, plans = "", None
                    break
                num_predict = min(max(need * 2, 600), room)
                pl.lg.info(f"LLM call: agent_plan round {rnd} attempt {attempt} model={model} tests={pending} "
                           f"(prompt ~{estimated} tok, num_predict {num_predict}, num_ctx {num_ctx})", stage="agent", model=model, attempt=attempt)
                try:
                    r = llm.chat(pl.url, model, send, temperature=0.2 + 0.1 * (rnd - 1), timeout=600, json_mode=True,
                                 schema=plan_schema.schema_for(pending, self.card), num_predict=num_predict, num_ctx=num_ctx)
                except Exception as e:  # network/timeouts: stop asking, the rest uses the suggestions
                    pl.lg.error(f"agent LLM call failed: {e}", stage="agent")
                    reply, plans = "", None
                    break
                reply = r["text"]
                plans, err, repaired = plan_schema.parse_plans(reply)
                if r.get("done_reason") == "length":
                    err = f"E_OUTPUT_TRUNCATED: reply stopped at num_predict={num_predict} ({r['output_tokens']} tokens)" + (f"; {err}" if err else "")
                pl.lg.llm_call(f"agent_plan_c{ci}_r{rnd}_a{attempt}", {"stage": "agent", "model": model, "attempt": attempt, "ms": r["ms"],
                               "prompt_tokens": r["prompt_tokens"], "prompt_tokens_estimated": estimated, "output_tokens": r["output_tokens"],
                               "num_predict": num_predict, "num_ctx": num_ctx, "done_reason": r.get("done_reason"),
                               "errors": [err] if err else [], "diagnostics": {"repaired_json": repaired}, "messages": send, "response": reply})
                if not err:
                    if repaired:
                        pl.lg.warn(f"agent_plan round {rnd}: reply JSON repaired by script (bracket/comma), plans kept as sent", stage="agent")
                    break
                parse_errors += 1
                pl.lg.warn(f"agent_plan round {rnd}: {err[:200]}", stage="agent")
                if parse_errors > MAX_PARSE_RETRIES:
                    plans = None
                    break
                attempt += 1
                if err.startswith("E_OUTPUT_TRUNCATED"):
                    need = min(room, need * 2)   # budget problem, not a model mistake: same prompt, more output room
                    send = msgs
                else:  # bounded retry: base prompt + one short note, the broken reply is not echoed back (context stays flat)
                    retry_note = {"role": "user", "content": json.dumps({"parse_error": err[:plan_schema.ERR_MAX],
                                  "task": "Re-send the plans for all tests as valid JSON only."}, ensure_ascii=False)}
                    send = msgs + [retry_note]
            if plans is None:
                break
            pl.lg.info(f"LLM reply: agent_plan round {rnd} {r['ms']} ms, {r['output_tokens']} output tokens, plans for {sorted(plans)}", stage="agent")
            observations = []
            for tid in list(pending):
                results[tid]["parse_errors"] = parse_errors
                pj = plans.get(tid)
                if pj is None:  # missing from a readable reply: say so, do not simulate and do not blame the method
                    msg = f"test {tid} missing from your plans"
                    results[tid]["rounds"] = rnd
                    results[tid]["history"].append({"round": rnd, "params": {}, "problems": [msg]})
                    observations.append({"test": tid, "verdict": [msg]})
                    pl.lg.info(f"agent {tid} round {rnd}: {msg}", stage="agent", test=tid)
                    continue
                method = pj.get("method")
                params = pj.get("params") if isinstance(pj.get("params"), dict) else {}
                res = self.evaluate(wd, tid, params)
                if isinstance(method, str) and method and method != M.METHODS[tid]:
                    res["problems"].insert(0, f"method must be {M.METHODS[tid]} for test {tid} (got {method!r})")
                R = results[tid]
                R["rounds"] = rnd
                R["plan"] = {"method": method, "params": params, "why": str(pj.get("why", ""))[:160]}
                fb = M.why_number_check(self.card, R["plan"]["why"]) if tid == "tran_slew" else None   # layer 3 (tso/fco): non-blocking feedback
                if fb:
                    pl.lg.warn(f"agent {tid} round {rnd}: layer-3 feedback: {fb}", stage="agent", test=tid)
                    R.setdefault("feedback", []).append({"round": rnd, "text": fb})
                    res["feedback"] = fb
                R["history"].append({"round": rnd, "params": params, "problems": res["problems"]})
                R["final"] = res
                if not res["problems"]:
                    pending.remove(tid)
                    R['source'] = 'agent_plan'
                    callback = getattr(pl, '_agent_result_callback', None)
                    if callback:
                        callback(tid, R)
                else:
                    observations.append(observation(tid, pj, res))
                pl.lg.info(f"agent {tid} round {rnd}: {'ok' if not res['problems'] else '; '.join(res['problems'])[:200]}", stage="agent", test=tid)
            if not pending:
                break
            if self.decider is not None and rnd < ROUNDS:   # D4: a structural class forbids the next 35 s revision round for that test (docs/62 D4)
                for tid in list(pending):
                    res = results[tid]["final"]
                    if res is None or not res["problems"]:
                        continue
                    out4 = self.decide_failure(tid, res, rnd)
                    results[tid]["decision_d4"] = {"class": out4["class"], "fallback": out4["fallback"], "provenance": [r["provenance"] for r in out4["records"]]}
                    if not out4["retry_allowed"]:
                        pending.remove(tid)
                        abandoned[tid] = out4
                        pl.lg.info(f"agent {tid}: D4 class {out4['class']}, fallback {out4['fallback']}: no further revision round, script default is used", stage="agent", test=tid)
                if not pending:
                    break
            pending_tests = [test for test in tests if test['id'] in pending]
            msgs = first_messages(self.card, pending_tests)
            msgs += revise_messages(self.card, pending_tests, '', observations)[1:]
        out = {}
        for tid in test_ids:
            R = results[tid]
            if tid in abandoned:
                R["abandoned_by_d4"] = abandoned[tid]["fallback"]
            if tid in pending or tid in abandoned:  # never passed: suggestions plus the deterministic servo rule are used and tagged as defaults
                res, source = self.default_one(wd, tid)
                R["final"], R["source"] = res, source
            else:
                R["source"] = "agent_plan"
            if tid == "tran_slew":
                self.sr_bench(wd, R["final"])
            out[tid] = R
            callback = getattr(pl, '_agent_result_callback', None)
            if callback:
                callback(tid, R)
        out.update(skipped)
        return out
