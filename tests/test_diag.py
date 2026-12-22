"""engine/diagnose.py (layer 1, no HSPICE, no LLM server): menus and observations from recorded results, every rejection rule, the re-ask and the
fallback, the no-LLM path, the report hook. The LLM is mocked by an `ask` function."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import common  # noqa: F401
import diagnose as D

FIX = common.FIX / "diag"
load = lambda n: json.loads((FIX / n).read_text())


def ctx_of(name, **kw):
    c = load(name)
    return dict(c, run_errors=[], measured=True, **kw)


def block(ctx, group):
    return next(b for b in D.build_menus(ctx) if b["group"] == group)


def good_reply(b, cid=None):
    cid = cid or b["ranking"][0]
    ch = next(c for c in b["menu"] if c["id"] == cid)
    return {"cause_id": cid, "ranking": [cid] + [i for i in b["ranking"] if i != cid], "evidence_used": [next(iter(ch["evidence"]))], "explanation_tr": ch["text_tr"]}


def sat_synth(margin=-300.0, how="none", best=-120.0, vcm=0.5, best_vcm=0.5, probe=None, n_bad=1):
    t = {"errors": [f"device m1 margin {margin:g} mV < 50 mV (|Vds|-|Vdsat| at this DC point; the device is not safely saturated)"], "warnings": [], "measures": {},
         "obs": {"margin_all": dict({"m%d" % (i + 1): margin for i in range(n_bad)}, m9=400.0), "vcm_probe": probe or []}}
    card = {"bias": {"vdd": 1.2, "vss": 0.0, "vcm": vcm, "ibias": 2e-5}, "bias_source": {"ib": "user"}, "icmr": [0.3, 0.9],
            "auto": {"margin_vcm": {"how": how, "best_worst_margin_mV": best, "best_vcm": best_vcm}, "bias_saturation": {"devices": {"m1": {"cls": "signal", "margin_mV": margin}}}}}
    return {"tests": {"ac_loop": t}, "card": card, "run_errors": [], "measured": True}


class MenuTests(unittest.TestCase):
    def test_warn_menu_from_recorded_run(self):
        b = block(ctx_of("dax90_warn.json"), "sat")
        self.assertEqual(b["kind"], "warn")
        ids = [c["id"] for c in b["menu"]]
        self.assertEqual(len(ids) , 5)                                   # 4 candidate causes + the fallback
        self.assertEqual(ids[-1], "other")
        self.assertIn("sat_thin_margin", ids)
        self.assertEqual(b["ranking"][0], "sat_thin_margin")
        ev = next(c for c in b["menu"] if c["id"] == "sat_thin_margin")["evidence"]
        self.assertEqual((ev["device"], ev["margin_mV"], ev["warn_mV"]), ("mlo", 53.0, 100.0))
        self.assertIn("p.483", next(c for c in b["menu"] if c["id"] == "sat_thin_margin")["source"])

    def test_fail_menu_jku5t(self):
        bs = {b["group"]: b for b in D.build_menus(ctx_of("jku5t_fail.json"))}
        self.assertEqual(set(bs), {"sat", "slew"})
        self.assertEqual(bs["sat"]["kind"], "fail")
        self.assertEqual(set(bs["sat"]["tests"]), {"ac_loop", "cmrr", "psrr", "power_area"})   # identical diagnoses merged over the tests
        self.assertEqual(bs["sat"]["ranking"][0], "other")                                     # nothing eligible: honest answer
        s = bs["slew"]
        self.assertEqual(s["ranking"][0], "slew_feedthrough")
        el = {c["id"]: c["eligible"] for c in s["menu"]}
        self.assertTrue(el["slew_feedthrough"] and el["slew_window_small"] and not el["slew_not_current_limited"])
        self.assertGreater(next(c for c in s["menu"] if c["id"] == "slew_feedthrough")["evidence"]["sr_ratio_max"], 100)

    def test_menu_size_and_content(self):
        for ctx in (ctx_of("dax90_warn.json"), ctx_of("jku5t_fail.json")):
            for b in D.build_menus(ctx):
                real = [c for c in b["menu"] if c["id"] != "other"]
                self.assertTrue(2 <= len(real) <= 4, b["group"])
                for c in b["menu"]:
                    self.assertTrue(2 <= len(c["remedies"]) <= 4)
                    self.assertTrue(c["source"])

    def test_sat_causes_by_evidence(self):
        a = block(sat_synth(margin=-300, how="none", best=-120, n_bad=4), "sat")  # many devices out, no VCM helps, bias is given -> bias
        self.assertEqual(a["ranking"][0], "sat_wrong_bias")
        a1 = block(sat_synth(margin=-300, how="none", best=-120, n_bad=1), "sat")  # one device out, the rest >= 100 mV -> that device's sizing / mirror ratio
        self.assertEqual(a1["ranking"][0], "sat_device_sizing")
        b = block(sat_synth(margin=20, how="none", best=20, best_vcm=0.5), "sat")  # saturated but thin everywhere -> headroom limit
        self.assertEqual(b["ranking"][0], "sat_headroom_limit")
        c = block(sat_synth(margin=-10, how="kept", best=180, vcm=0.45, best_vcm=0.6), "sat")   # another VCM has 180 mV -> wrong vcm
        self.assertEqual(c["ranking"][0], "sat_wrong_vcm")

    def test_slew_not_current_limited(self):
        t = {"errors": ["rise slew rate 2.1e+07 V/s is only 0.84x fold balance = 2.5e+07 V/s: the step is not current-limited (make the step larger)"], "warnings": [],
             "measures": {"sr_ratio_rise": 0.84, "sr_ratio_fall": 0.9, "slewrate": 2.1e7, "vout_hi": 0.9, "vout_lo": 0.2}}
        b = block({"tests": {"tran_slew": t}, "card": {"icmr": [0.1, 1.0], "bias": {"vdd": 1.2}}}, "slew")
        self.assertEqual(b["ranking"][0], "slew_not_current_limited")

    def test_slew_ratio_from_message_when_edges_missing(self):
        t = {"errors": ["slew rate 1.98e+07 V/s is only 0.57x I_tail/C_out,tot = 3.48e+07 V/s: the step is not current-limited (make the step larger)"], "warnings": [],
             "measures": {"slewrate": 1.98e7, "vout_hi": 0.9, "vout_lo": 0.03}}
        b = block({"tests": {"tran_slew": t}, "card": {"icmr": [0.1, 1.0], "bias": {"vdd": 1.2}}}, "slew")
        self.assertEqual(b["ranking"][0], "slew_not_current_limited")
        self.assertEqual(next(c for c in b["menu"] if c["id"] == "slew_not_current_limited")["evidence"]["sr_ratio_min"], 0.57)

    def test_rail_and_ac(self):
        card = {"bias": {"vdd": 1.2, "vss": 0.0}, "auto": {"ac_sign_check": {"verdict": "flip"}}}
        off = {"errors": [], "warnings": [], "measures": {"vout_dc": 1.19}, "obs": {}}
        b = block({"tests": {"offset": off}, "card": card}, "rail")
        self.assertEqual(b["ranking"][0], "ac_polarity_swapped")
        card2 = {"bias": {"vdd": 1.2, "vss": 0.0}}
        pa = {"errors": ["without servo the DC output sits at 1.19 V, at a supply rail: the open loop is saturated, use servo=true"], "warnings": [],
              "measures": {"vout_dc": 1.19}, "obs": {"ad_plain": 90.0, "dc_out_plain": 1.19}}
        b = block({"tests": {"power_area": pa}, "card": card2}, "rail")
        self.assertEqual(b["ranking"][0], "servo_missing")
        ac = {"errors": [], "warnings": [], "measures": {"gain": 40.0, "phase_margin": 250.0, "ph": 70.0}}
        b = block({"tests": {"ac_loop": ac}, "card": card2}, "ac")
        self.assertEqual(b["ranking"][0], "ac_phase_wrap")

    def test_hspice_classes(self):
        def top(msg, **kw):
            t = {"errors": [msg], "warnings": [], "measures": {}}
            return block(dict({"tests": {"ac_loop": t}, "card": {}}, **kw), "hspice")["ranking"][0]
        self.assertEqual(top("HSPICE error: **error** unable to open file x.inc", missing_includes=["x.inc"]), "missing_include")
        self.assertEqual(top("HSPICE error: **error** syntax error near line 4"), "syntax_error")
        self.assertEqual(top("HSPICE error: Reference sky130_fd_pr__pfet_01v8__model not found, or instance width or length does not fit into the wmax/wmin or lmax/lmin range"), "model_out_of_range")
        self.assertEqual(top("HSPICE error: **error** no dc path to ground for node n5"), "floating_node")
        self.assertEqual(top("HSPICE error: no bias current value for pin ibias"), "missing_bias_source")
        self.assertEqual(top("HSPICE error: timestep too small, no convergence"), "nonconvergence")

    def test_run_level_error(self):
        b = block({"tests": {}, "card": {}, "run_errors": ["autocard: no usable input common-mode range"], "missing_includes": ["missing_models_f4.inc"], "measured": False}, "hspice")
        self.assertEqual(b["tests"], ["run"])
        self.assertEqual(b["ranking"][0], "missing_include")
        ev = next(c for c in b["menu"] if c["id"] == "missing_include")["evidence"]
        self.assertEqual(ev["missing_file"], "missing_models_f4.inc")

    def test_run_level_polarity_from_card_error(self):
        msg = ("autocard: the netlist could not be understood reliably, nothing was measured. open question: no VCM saturates all signal-path MOSFETs (output held at 0.60 V); "
               "VCM 0.93 V has the fewest non-saturated devices (4: m2, m4, m6, m7) | open question: AC sign check contradicts the pin mapping: the pin entered as non-inverting "
               "behaves as inverting (A: -192.0 dB/180 deg, B: 63.3 dB/-0 deg)")
        b = block({"tests": {}, "card": {}, "run_errors": [msg], "measured": False}, "hspice")
        self.assertEqual(b["ranking"][0], "ac_polarity_swapped")
        el = {c["id"]: c for c in b["menu"]}
        ev = el["ac_polarity_swapped"]["evidence"]
        self.assertEqual((ev["gain_A_dB"], ev["gain_B_dB"]), (-192.0, 63.3))
        d, o = D.render(D.analyze({"tests": {}, "card": {}, "run_errors": [msg], "measured": False}))
        self.assertIn("No observations (no measurement was made)", "\n".join(o))
        # without the sign conflict the same "no VCM" text is a no-valid-operating-point diagnosis
        b2 = block({"tests": {}, "card": {}, "run_errors": [msg.split(" | open question: AC")[0]], "measured": False}, "hspice")
        self.assertEqual(b2["ranking"][0], "no_valid_op")
        self.assertEqual(next(c for c in b2["menu"] if c["id"] == "no_valid_op")["evidence"]["nonsat_count"], 4)

    def test_small_vcm_shift_is_not_a_wrong_vcm(self):
        b = block(sat_synth(margin=-280, how="kept", best=180, vcm=0.78, best_vcm=0.80), "sat")      # 20 mV: inside the +-40 mV probe, cannot explain -280 mV
        self.assertNotEqual(b["ranking"][0], "sat_wrong_vcm")

    def test_servo_evidence_from_sibling_test(self):
        card = {"bias": {"vdd": 1.2, "vss": 0.0}}
        cm = {"errors": ["without servo the DC output sits at 0.0182 V, at a supply rail: the open loop is saturated, use servo=true"], "warnings": [], "measures": {}}
        al = {"errors": [], "warnings": [], "measures": {}, "obs": {"ad_plain": 88.0}}
        b = block({"tests": {"cmrr": cm, "ac_loop": al}, "card": card}, "rail")
        self.assertEqual(b["ranking"][0], "servo_missing")
        self.assertEqual(next(c for c in b["menu"] if c["id"] == "servo_missing")["evidence"]["ad_plain_dB"], 88.0)

    def test_unsupported_topology_run_error(self):
        b = block({"tests": {}, "card": {}, "measured": False, "run_errors": ["autocard: the netlist could not be understood reliably, nothing was measured. topology 'auto:OTA_NMOS_input' is not a single-ended differential amplifier (one stage, two stage or folded cascode)"]}, "hspice")
        self.assertEqual(b["ranking"][0], "unsupported_topology")

    def test_same_error_in_every_test_is_one_block(self):
        e = lambda t: {"errors": [f"HSPICE error: HSPICE exited with code 255: {t}_agent.sp"], "warnings": [], "measures": {}}
        bs = D.build_menus({"tests": {"ac_loop": e("ac"), "cmrr": e("cmrr"), "psrr": e("psrr")}, "card": {}, "missing_includes": ["x.inc"]})
        self.assertEqual(len(bs), 1)
        self.assertEqual(sorted(bs[0]["tests"]), ["ac_loop", "cmrr", "psrr"])
        self.assertEqual(bs[0]["ranking"][0], "missing_include")

    def test_clean_run_has_no_menu(self):
        c = ctx_of("dax90_warn.json")
        c["tests"] = {k: dict(v, warnings=[]) for k, v in c["tests"].items()}
        self.assertEqual(D.build_menus(c), [])


class ObservationTests(unittest.TestCase):
    def test_margin_observation(self):
        o = {x["id"]: x for x in D.observations(ctx_of("dax90_warn.json"))}
        x = o["obs_margin_mlo"]
        self.assertEqual((x["device"], x["value"], x["threshold"], x["unit"]), ("mlo", 53.0, 100.0, "mV"))
        self.assertIn("Gray", x["source"])

    def test_pm_levels(self):
        pm = lambda v: D.observations({"tests": {"ac_loop": {"measures": {"phase_margin": v}, "errors": [], "warnings": []}}, "card": {}})
        self.assertEqual([o["id"] for o in pm(40.0)], ["obs_phase_margin_low"])
        o = pm(53.3)[0]
        self.assertEqual((o["id"], o["value"], o["threshold"], o.get("info")), ("obs_phase_margin_pref", 53.3, 60.0, True))
        self.assertIn("Allen & Holberg 2e Sec. 6.2 p.255", o["source"])
        self.assertEqual([o["id"] for o in pm(95.0)], ["obs_phase_margin_high"])
        self.assertEqual(pm(75.0), [])
        self.assertFalse(hasattr(D, "ICMR_NARROW_FRAC"))

    def test_icmr_rules(self):
        base = lambda vcm, pts: {"tests": {"tran_slew": {"measures": {}, "errors": [], "warnings": [], "obs": {"margin_points": pts}}},
                                 "card": {"icmr": [0.3, 0.9], "bias": {"vcm": vcm, "vdd": 1.2}}}
        ok = {"vl": {"input_V": 0.4, "worst_mV": 200}, "vh": {"input_V": 0.8, "worst_mV": 200}}
        self.assertEqual([o["id"] for o in D.observations(base(0.6, ok))], ["obs_icmr_span"])          # info only, no % threshold
        self.assertEqual(D.observations(base(0.6, ok))[0]["threshold"], "info")
        self.assertEqual([o["id"] for o in D.observations(base(0.95, ok))], ["obs_icmr_vcm"])
        bad = dict(ok, vh={"input_V": 1.1, "worst_mV": 200})
        o = D.observations(base(0.6, bad))
        self.assertEqual([x["id"] for x in o], ["obs_icmr_step"])
        self.assertIn("limits the slew step", o[0]["text_tr"])

    def test_headroom_limit(self):
        c = sat_synth(margin=70, how="none", best=70, best_vcm=0.55)
        c["tests"]["ac_loop"]["errors"] = []
        o = {x["id"]: x for x in D.observations(c)}
        self.assertEqual(o["obs_headroom_limit"]["value"], 70.0)
        self.assertEqual(o["obs_margin_m1"]["value"], 70.0)

    def test_none_when_clean(self):
        c = {"tests": {"ac_loop": {"measures": {"phase_margin": 80.0}, "errors": [], "warnings": []}}, "card": {"icmr": [0.1, 1.0], "bias": {"vdd": 1.2},
             "auto": {"margin_vcm": {"how": "kept", "best_worst_margin_mV": 210.0}, "bias_saturation": {"devices": {"m1": {"cls": "signal", "margin_mV": 210.0}}}}}}
        self.assertEqual([x["id"] for x in D.observations(c)], ["obs_icmr_span"])    # info only
        self.assertEqual([x for x in D.observations(c) if not x.get("info")], [])
        c["card"].pop("icmr")
        d, o = D.render(D.analyze(dict(c, measured=True)))
        self.assertIn("No observations", "\n".join(o))

    def test_each_has_value_threshold_source(self):
        for x in D.observations(ctx_of("jku5t_fail.json")) + D.observations(ctx_of("dax90_warn.json")):
            for k in ("value", "threshold", "source", "unit"):
                self.assertIsNotNone(x[k], (x["id"], k))


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.b = block(ctx_of("jku5t_fail.json"), "slew")
        self.rep = good_reply(self.b)

    def bad(self, **ch):
        r = dict(copy.deepcopy(self.rep), **ch)
        ok, why = D.verify_reply(r, self.b)
        self.assertFalse(ok)
        return why

    def test_accepts_script_text(self):
        self.assertEqual(D.verify_reply(self.rep, self.b), (True, ""))

    def test_id_not_in_menu(self):
        self.assertIn("not in the menu", self.bad(cause_id="made_up"))

    def test_predicate_false(self):
        self.assertIn("required evidence predicate", self.bad(cause_id="slew_not_current_limited", ranking=["slew_not_current_limited", "slew_feedthrough", "slew_window_small", "other"]))

    def test_ranking_not_permutation(self):
        self.assertIn("ranking must list exactly", self.bad(ranking=["slew_feedthrough", "other"]))
        self.assertIn("ranking[0]", self.bad(ranking=["slew_window_small", "slew_feedthrough", "slew_not_current_limited", "other"]))

    def test_evidence_used(self):
        self.assertIn("evidence_used", self.bad(evidence_used=["not_a_key"]))
        self.assertIn("evidence_used", self.bad(evidence_used=[]))

    def test_number_not_in_evidence(self):
        why = self.bad(explanation_tr="SR oranı 1.7 ile çok hızlı.")
        self.assertIn("number not in the evidence", why)

    def test_rounding_tolerance(self):
        ratio = next(c for c in self.b["menu"] if c["id"] == "slew_feedthrough")["evidence"]["sr_ratio_max"]
        ok, _ = D.verify_reply(dict(self.rep, explanation_tr=f"SR oranı {round(ratio)} kat."), self.b)
        self.assertTrue(ok)                                                       # 161.0 written as 161
        ok, why = D.verify_reply(dict(self.rep, explanation_tr=f"SR oranı {ratio + 5:g} kat."), self.b)
        self.assertFalse(ok)                                                      # the LLM did arithmetic

    def test_identifier_digits_are_not_numbers(self):
        ok, _ = D.verify_reply(dict(self.rep, explanation_tr="xm4 aygıtı ve m15 etkili."), self.b)
        self.assertTrue(ok)

    def test_citation_not_in_menu(self):
        self.assertIn("citation", self.bad(explanation_tr="Bkz. Razavi p.999 sivri uç."))
        self.assertIn("citation", self.bad(citations=["Gray 4e p.1"]))
        ok, _ = D.verify_reply(dict(self.rep, citations=[self.b["menu"][0]["source"]], explanation_tr="Kaynak Allen & Holberg p.317 uyar."), self.b)
        self.assertTrue(ok)

    def test_not_an_object(self):
        self.assertFalse(D.verify_reply("hi", self.b)[0])


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.ctx = ctx_of("jku5t_fail.json")

    def run_flow(self, replies):
        calls = []

        def ask(url, model, system, user, hist=None):
            calls.append((system[:20], hist))
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r(json.loads(user)) if callable(r) else r, json.dumps(r(json.loads(user)) if callable(r) else r)
        return D.analyze(self.ctx, llm=("http://x", "m"), ask=ask), calls

    @staticmethod
    def accept(user):
        b = {"menu": [{"id": m["id"], "eligible": m["eligible"], "evidence": m["evidence"], "required": [], "source": m["source"], "remedies": m["options"], "title_tr": m["title"],
                       "text_tr": ""} for m in user["menu"]]}
        el = [m for m in user["menu"] if m["eligible"] and m["id"] != "other"] or [m for m in user["menu"] if m["id"] == "other"]
        pick = el[0]["id"]
        ids = [pick] + [m["id"] for m in user["menu"] if m["id"] != pick]
        return {"cause_id": pick, "ranking": ids, "evidence_used": list(el[0]["evidence"])[:1], "explanation_tr": "Seçildi."}

    def test_no_llm_path(self):
        r = D.analyze(self.ctx)
        for d in r["diagnoses"]:
            self.assertEqual(d["provenance"]["source"], "script_ranking")
            self.assertEqual(d["provenance"]["attempts"], 0)
            self.assertEqual(d["chosen"], d["script_top1"])
        self.assertEqual(r["obs_provenance"]["source"], "script_ranking")

    def test_llm_choice_accepted(self):
        r, calls = self.run_flow([self.accept, self.accept, lambda u: {"order": [o["id"] for o in reversed(u)], "notes_tr": {o["id"]: "Kısa not." for o in u}}])
        d = next(x for x in r["diagnoses"] if x["group"] == "slew")
        self.assertEqual(d["provenance"]["source"], "llm_choice")
        self.assertEqual(d["chosen"], "slew_window_small")                      # LLM picked another eligible cause than the script's top-1
        self.assertEqual(d["script_top1"], "slew_feedthrough")
        self.assertEqual(r["obs_provenance"]["source"], "llm_choice")
        self.assertEqual(r["observations"][0]["id"], D.observations(self.ctx)[-1]["id"])
        self.assertEqual(r["observations"][0]["text_tr"], "Kısa not.")

    def test_reject_then_reask_then_accept(self):
        bad = {"cause_id": "nope", "ranking": [], "evidence_used": [], "explanation_tr": "x"}
        r, calls = self.run_flow([bad, self.accept, bad, self.accept, bad, bad])
        d = next(x for x in r["diagnoses"] if x["group"] == "slew")
        self.assertEqual(d["provenance"]["source"], "llm_choice")
        self.assertEqual(d["provenance"]["attempts"], 2)
        self.assertIn("not in the menu", d["provenance"]["reasons"][0])
        self.assertIn("not in the menu", calls[1][1][1]["content"])                # the re-ask carries the reason

    def test_two_rejections_fall_back(self):
        bad = {"cause_id": "nope", "ranking": [], "evidence_used": [], "explanation_tr": "x"}
        r, calls = self.run_flow([bad] * 8)
        for d in r["diagnoses"]:
            self.assertEqual(d["provenance"]["source"], "llm_rejected")
            self.assertEqual(len(d["provenance"]["reasons"]), 2)
            self.assertEqual(d["chosen"], d["script_top1"])
            self.assertEqual(d["explanation_tr"], next(c for c in d["menu"] if c["id"] == d["chosen"])["text_tr"])   # Turkish template
        self.assertEqual(r["obs_provenance"]["source"], "llm_rejected")
        self.assertEqual(r["observations"][0]["text_tr"], D.observations(self.ctx)[0]["text_tr"])
        self.assertEqual(len(calls), 2 * (len(r["diagnoses"]) + 1))                 # exactly one re-ask each

    def test_transport_error_falls_back_quietly(self):
        r, calls = self.run_flow([OSError("refused")] * 4)
        for d in r["diagnoses"]:
            self.assertEqual(d["provenance"]["source"], "script_ranking")
            self.assertEqual(d["provenance"]["attempts"], 1)

    def test_observation_rules(self):
        obs = D.observations(self.ctx)
        ids = [o["id"] for o in obs]
        good = {"order": ids, "notes_tr": {i: "Kısa not." for i in ids}}
        self.assertTrue(D.verify_obs_reply(good, obs)[0])
        self.assertFalse(D.verify_obs_reply(dict(good, order=ids[:-1]), obs)[0])
        self.assertFalse(D.verify_obs_reply(dict(good, notes_tr={i: "x" for i in ids[:-1]}), obs)[0])
        n = dict(good["notes_tr"]); n[ids[0]] = "Değer 12345 mV."
        self.assertIn("number", D.verify_obs_reply(dict(good, notes_tr=n), obs)[1])
        n[ids[0]] = "Birinci cümle. İkinci cümle."
        self.assertIn("ONE", D.verify_obs_reply(dict(good, notes_tr=n), obs)[1])
        n[ids[0]] = f"Değer {obs[0]['value']:g} ve eşik {obs[0]['threshold']:g}."
        self.assertTrue(D.verify_obs_reply(dict(good, notes_tr=n), obs)[0])


class RenderAndHookTests(unittest.TestCase):
    def test_render_layout(self):
        d, o = D.render(D.analyze(ctx_of("jku5t_fail.json")))
        txt = "\n".join(d)
        for key in ("## Diagnosis", "**Problem:**", "**Cause (chosen):**", "**Ranking:**", "**Options (the user chooses):**", "**Source:**", "**Origin:**"):
            self.assertIn(key, txt)
        self.assertTrue(o[0].startswith("## Design observations"))

    def test_pipeline_hook_writes_report_parts(self):
        import pipeline
        with tempfile.TemporaryDirectory() as td:
            c = load("dax90_warn.json")
            win = {"tests": c["tests"]}
            fake = SimpleNamespace(card=c["card"], tech={"vdd": 1.2}, ctx={}, run=Path(td), lg=mock.Mock(), model_for=lambda s: "m")
            dg = pipeline.Pipeline.diagnose(fake, win)
            self.assertIn("## Diagnosis", "\n".join(dg[0]))
            self.assertTrue(dg[1][0].startswith("## Design observations"))
            saved = json.loads((Path(td) / "diagnosis.json").read_text())
            self.assertEqual(saved["diagnoses"][0]["provenance"]["source"], "script_ranking")   # no llm.url in ctx: no LLM call

    def test_pipeline_hook_never_raises(self):
        import pipeline
        fake = SimpleNamespace(card=None, tech={}, ctx={}, run=Path("/nonexistent/x"), lg=mock.Mock(), model_for=lambda s: "m")
        self.assertIsNone(pipeline.Pipeline.diagnose(fake, {"tests": {"a": 5}}))


if __name__ == "__main__":
    unittest.main()
