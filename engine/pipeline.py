#!/usr/bin/env python3
"""tMAGE boru hattı (v0): job -> ajanlar -> testbench -> HSPICE -> doğrulama -> rapor.

Kullanım: python3 engine/pipeline.py runs/<koşu klasörü>
Her adım logs/ altına kaydedilir (bkz. log.py).
"""
import inspect
import math
import json
import os
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import socket  # noqa: E402
from cardgen import parse_number
import handoff  # noqa: E402
import llm  # noqa: E402
import rag  # noqa: E402
import sim  # noqa: E402
from log import RunLogger  # noqa: E402

# Sağlamlık kuralları: bir ölçüm bu aralığın dışındaysa aday elenir (LLM gerekmez)
RULES = {"gain": (0, 140), "gainvv": (0, 140), "phase_margin": (0, 180), "cmrr": (0, 220), "psrr": (0, 220),
         "zpower": (1e-12, 1), "ugf": (1, 1e12), "power": (1e-9, 1), "bw": (1, 1e12), "gbw": (1, 1e12), "bw_3db": (1, 1e12), "ppm": (0, 1e4), "slewrate": (0, 1e12),
         "cl_gain": (-60, 60), "cl_gain_err": (0, 30), "cl_bw": (1, 1e12), "vos": (-0.3, 0.3), "vos_max": (-0.3, 0.3),
         "vos_min": (-0.3, 0.3), "vos_drift": (0, 1e5), "tsettle": (0, 1e-3)}
DEFAULT_URL = "http://100.113.87.120:11434"


def _fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def safe(name):
    return re.sub(r"[^\w\-]+", "_", str(name)).strip("_") or "t"


def extract_dut(text, subckt):
    """Netlistten yalnızca devreyi alır: .param, .inc ve .subckt ... .ends blokları."""
    keep, in_sub = [], False
    for ln in text.splitlines():
        low = ln.strip().lower()
        if low.startswith(".subckt"):
            in_sub = True
        if in_sub:
            keep.append(ln)
            if low.startswith(".ends"):
                in_sub = False
            continue
        if low.startswith(".param"):
            keep.append(ln)
        elif low.startswith((".inc", ".include")) and not re.search(r"130nm|nfet|pfet|pnp_", low):
            keep.append(ln)
    return "\n".join(keep)


def license_spec():
    """env.sh içindeki SNPSLMD_LICENSE_FILE='port@sunucu' değerinden 'sunucu:port' üretir."""
    lic = sim.hspice_env().get("SNPSLMD_LICENSE_FILE", "")
    m = re.match(r"(\d+)@(\S+)", lic)
    return f"{m.group(2)}:{m.group(1)}" if m else ""


def license_reachable(spec=None, timeout=4):
    spec = spec or license_spec()
    if not spec:
        return False
    host, port = spec.rsplit(":", 1)
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close()
        return True
    except OSError:
        return False


# section layout of every generated deck (after the lab template circuit_tb_template.txt); comments only, no value changes
TB_TITLES = {"ac_loop": "open loop gain, bandwidth, UGF and phase margin", "cmrr": "CMRR", "psrr": "PSRR (positive supply)",
             "tran_slew": "slew rate (unity-gain follower)", "offset": "input offset voltage", "power_area": "static supply power"}


def deck_layout(test_id, corner, lib, dut, tb, meas):
    title = TB_TITLES.get(test_id, test_id)
    return (f"* tMAGE test={test_id} corner={corner}\n\n** Library\n{lib.rstrip()}\n\n"
            f"** Subcircuit Definition start\n{dut.strip()}\n** Subcircuit Definition end\n\n"
            f"*** TB Definitions start\n*** {title} measurement\n{tb.strip()}\n*** TB Definitions end\n\n"
            f"*** MEAS Commands start\n{meas.strip()}\n*** MEAS Commands end\n\n.end\n")


class LicenseError(RuntimeError):
    pass


class PrecheckError(RuntimeError):
    pass


class Pipeline:
    def __init__(self, run_dir):
        self.run = Path(run_dir).resolve()
        self.lg = RunLogger(self.run)
        self.job = json.loads((self.run / "job.json").read_text())
        self.ctx = json.loads((self.run / "context.json").read_text())
        self.url = (self.ctx.get("llm") or {}).get("url") or DEFAULT_URL
        self.agents = (self.ctx.get("llm") or {}).get("agents") or {}
        self.circ = self.ctx["circuit"]
        self.tech = self.ctx["technology"]
        self.corner = (self.tech.get("corners") or ["TT"])[0]
        self.analyses = {a["id"]: a for a in self.ctx.get("analyses", [])}
        ver = self.ctx.get("verification") or {}
        self.n_cand = int(ver.get("n", 1))
        self.voters = [v for v in ((self.ctx.get("llm") or {}).get("voters") or []) if v]
        self.cand_model = None
        self.filled = {}
        self.tol = float(ver.get("tolerance_pct", 5)) / 100.0
        # golden circuits: the card/rag switches travel in job.json; use them if the context does not carry them (yet)
        if self.job.get("golden_card") and not self.circ.get("card"):
            self.circ["card"] = self.job["golden_card"]
        if self.job.get("rag") and not self.ctx.get("rag"):
            self.ctx["rag"] = self.job["rag"]
        self.card = self.circ.get("card") or None
        if not self.card and self.job.get("pin_map"):  # without agent mode the user's pin map replaces the name-based port hints
            import autocard
            try:
                roles = autocard.user_roles(self.job["pin_map"], self.circ.get("ports") or [])
            except autocard.CardError as e:
                roles = None
                self.lg.warn(str(e))
            if roles:
                self.circ["port_hints"] = {p: ("reference" if roles[p.lower()].startswith("bias") else roles[p.lower()]) for p in self.circ["ports"]}
                self.ctx["circuit"] = self.circ
                (self.run / "context.json").write_text(json.dumps(self.ctx, ensure_ascii=False, indent=2))

    def ensure_card(self):
        """Agent mode on a user netlist: generate the circuit card (roles, bias, input range) and store it in the run context."""
        if self.card or str((self.ctx.get("rag") or {}).get("detdecks")) not in ("agent", "sessions"):
            return
        import autocard
        try:
            card = autocard.build(self.ctx, self.run, self.lg, self.job.get("pin_map"))
        except autocard.CardError as e:
            raise PrecheckError(str(e))
        self.card = card
        self.circ["card"] = card
        self.ctx["rag"] = dict(self.ctx.get("rag") or {}, prompt="v4")
        (self.run / "context.json").write_text(json.dumps(self.ctx, ensure_ascii=False, indent=2))
        (self.run / "card.json").write_text(json.dumps(card, ensure_ascii=False, indent=1))

    def role_of(self, pin):
        if self.card:
            return self.card["roles"].get(pin)
        return self.circ.get("port_hints", {}).get(pin)

    # ---------- LLM ----------
    def model_for(self, stage):
        if stage in ("stimulus", "measure") and getattr(self, "cand_model", None):
            return self.cand_model  # oylamada her aday kendi modeliyle üretilir
        m = self.agents.get(stage) or next((v for v in self.agents.values() if v), "")
        if not m:
            raise RuntimeError(f"No model selected for the '{stage}' agent.")
        return m

    def call_stage(self, stage, check, overrides=None, feedback=None, temperature=0.2, tag=""):
        base_msgs = handoff.build_messages(self.run, stage, overrides) + (feedback or [])
        msgs = base_msgs
        previous_reply = None
        model = self.model_for(stage)
        t_start, tok, ms_llm = time.time(), 0, 0
        self.last = {"attempts": 0, "ms_total": 0, "ms_llm": 0, "out_tokens": 0}
        for attempt in range(1, 4):
            self.lg.info(f"LLM call: {stage}{tag} model={model} attempt={attempt}", stage=stage, model=model, attempt=attempt)
            try:
                kw = {}
                if handoff.improved():
                    # Şema zorlaması yalnızca ilk denemede; bazı modellerde (HTTP 500 / yarıda kesilen dize) sorun çıkarıyor
                    kw = {"schema": handoff.schema_for(stage, self.ctx) if attempt == 1 else None, "num_predict": handoff.MAX_TOKENS.get(stage)}
                # 2. denemeden itibaren biçim kısıtı yok: bazı modeller (örn. mistral) kısıt altında satır sonlu dizeyi yarıda kesiyor
                free = handoff.improved() and attempt >= 2
                nc = int((self.ctx.get("rag") or {}).get("num_ctx", 8192) or 8192)
                if nc != 8192 and "num_ctx" in inspect.signature(llm.chat).parameters:
                    kw["num_ctx"] = nc
                if handoff.improved() and getattr(handoff, "v4_active", None) and handoff.v4_active(self.ctx) and stage in handoff.MAX_TOKENS_V4:
                    # v4: reply budget = what is left of the context after the prompt (chars/3.5 estimate), capped per stage
                    est = int(sum(len(m["content"]) for m in msgs) / 3.5)
                    kw["num_predict"] = max(1500, min(handoff.MAX_TOKENS_V4[stage], nc - est - 300))
                r = llm.chat(self.url, model, msgs, temperature=temperature, timeout=int(os.environ.get("TMAGE_LLM_TIMEOUT", "600")),
                             json_mode=not free, **kw)
            except llm.ContextLengthError as e:
                message = (f"E_CONTEXT_LENGTH: {stage}, num_ctx={nc}. Bağlam sınırı aşıldı. "
                           "Çok testli koşuda her analizi ayrı LLM çağrısında üretip test_id ile birleştirme "
                           "uygulanabilir. Tek testte RAG örneklerini ve retry geçmişini kısaltın.")
                self.lg.error(message, stage=stage, code="E_CONTEXT_LENGTH")
                raise RuntimeError(message) from e
            except Exception as e:  # ağ/zaman aşımı
                self.lg.error(f"LLM call failed: {e}", stage=stage)
                time.sleep(3)
                continue
            diagnostics = {}
            if r["text"] and r["text"] == previous_reply:
                diagnostics["identical_to_previous"] = True
                self.lg.warn(f"{stage} attempt {attempt}: reply identical to previous attempt", stage=stage, attempt=attempt)
            previous_reply = r["text"]
            errs, data = [], None
            try:
                if r.get("done_reason") == "length":
                    from retry2 import loop_info
                    loop = loop_info(r["text"], tail_slack=400)
                    seen = re.findall(r'"test_id"\s*:\s*"([\w.-]+)"', r["text"])
                    diagnostics.update(done_reason="length", seen_tests=seen, num_predict=kw.get("num_predict"), num_ctx=nc)
                    if loop:
                        before = re.findall(r'"test_id"\s*:\s*"([\w.-]+)"', r["text"][:loop["start"]])
                        tid = before[-1] if before else "unknown"
                        diagnostics.update(loop_test=tid, repetitions=loop["repeats"])
                        self.lg.warn(f"E_REPEAT_LOOP: {stage} attempt {attempt}, test={tid}, repeated blocks={loop['repeats']}",
                                     stage=stage, attempt=attempt, code="E_REPEAT_LOOP", test=tid)
                    self.lg.warn(f"E_JSON_CUT: {stage}, prompt={r.get('prompt_tokens')}, "
                                 f"output={r.get('output_tokens')}, num_ctx={nc}. Yanıt token sınırında kesildi. "
                                 "Tekrarlanırsa her analizi ayrı LLM çağrısında üretme uygulanabilir.",
                                 stage=stage, code="E_JSON_CUT")
                    raise ValueError("E_JSON_CUT: output was cut off at the token limit; answer with shorter, compact single-line JSON")
                data = self.post(stage, llm.parse_json(r["text"]))
                errs = handoff.validate(stage, data) + check(data)
            except ValueError as e:
                errs = [f"JSON could not be parsed: {e}"]
            tok += r["output_tokens"] or 0
            ms_llm += r["ms"]
            self.last = {"attempts": attempt, "ms_total": int((time.time() - t_start) * 1000), "ms_llm": ms_llm, "out_tokens": tok}
            name = self.lg.llm_call(stage + tag, {"stage": stage, "model": model, "attempt": attempt, "ms": r["ms"], "prompt_tokens": r["prompt_tokens"],
                                                  "output_tokens": r["output_tokens"], "errors": errs, "diagnostics": diagnostics, "messages": msgs, "response": r["text"]})
            self.lg.info(f"LLM reply: {stage}{tag} {r['ms']} ms, {r['output_tokens']} output tokens, errors={len(errs)}  [{name}]",
                         stage=stage, ms=r["ms"], tokens=r["output_tokens"], errors=errs)
            if not errs:
                return data
            if (stage == "stimulus" and self.card and self.card.get("id") == "DA90"
                    and handoff.v4_active(self.ctx) and r.get("done_reason") == "length"):
                # The truncated reply may end halfway through a SPICE block. Never feed it back.
                if attempt < 3:
                    msgs = base_msgs + [{"role": "user", "content":
                        "Previous JSON exceeded the output limit. Return a compact testbenches array. "
                        "Write each test once, with only the sources, DUT instances, load and analysis it needs. "
                        "Keep each netlist independent; never append one test's circuit to another."}]
                    continue
                repaired = self.recover_truncated_stimulus(r["text"], check)
                if repaired is not None:
                    return repaired
            if (attempt == 3 and stage == "stimulus" and isinstance(data, dict) and self.card
                    and self.card.get("id") == "DA90" and isinstance(data.get("testbenches"), list)):
                repaired = self.recover_stimulus_entries(data["testbenches"], check)
                if repaired is not None:
                    return repaired
            hint = ""
            if hasattr(handoff, "retry_hint"):
                try:
                    hint = handoff.retry_hint(self.run, stage) or ""
                except Exception:
                    hint = ""
            msgs = msgs + [{"role": "assistant", "content": r["text"]},
                           {"role": "user", "content": "Your output has problems: " + "; ".join(errs) + ". Reply with ONE corrected compact JSON object only." + (("\n" + hint) if hint else "")}]
        raise RuntimeError(f"Stage '{stage}' did not produce valid output in 3 attempts.")

    # ---------- aşamalar ----------
    def stage_spec(self):
        ports = self.circ["ports"]
        if self.card:  # golden circuit: roles come from the card, no LLM call
            roles = {p: ("reference" if r in ("bias_voltage", "bias_current") else r) for p, r in self.card["roles"].items()}
            data = {"port_roles": {p: roles.get(p, "unknown") for p in ports},
                    "circuit_summary": f"{self.ctx['topology'].get('label')} ({self.circ.get('subckt')}), {len(ports)} ports.",
                    "assumptions": ["Port roles come from the circuit card (no LLM call)."], "open_questions": []}
            handoff.save_stage(self.run, "spec", data, "script")
            self.lg.info("spec (card): " + json.dumps(data["port_roles"], ensure_ascii=False))
            return data

        hints = self.circ.get("port_hints", {})
        if handoff.improved() and ports and all(hints.get(p, "unknown") != "unknown" for p in ports):
            data = {"port_roles": {p: hints[p] for p in ports},
                    "circuit_summary": f"{self.ctx['topology'].get('label')} ({self.circ.get('subckt')}), {len(ports)} ports.",
                    "assumptions": ["Port roles were derived from port names by a script (no LLM call needed)."], "open_questions": []}
            handoff.save_stage(self.run, "spec", data, "script")
            self.lg.info("spec (script): " + json.dumps(data["port_roles"], ensure_ascii=False))
            return data

        def check(d):
            pr = d.get("port_roles")
            if not isinstance(pr, dict):
                return ["port_roles must be an object"]
            bad = [p for p in pr if p not in ports]
            return [f"unknown port: {', '.join(bad)}"] if bad else []
        data = self.call_stage("spec", check)
        handoff.save_stage(self.run, "spec", data, self.model_for("spec"))
        self.lg.info("spec done: " + json.dumps(data["port_roles"], ensure_ascii=False))
        return data

    def stage_scenario(self):
        ids = set(self.analyses)
        if handoff.improved() and self.analyses:
            data = {"tests": [{"id": a["id"], "analysis_id": a["id"], "purpose": a.get("label", a["id"]), "connections": {}, "sweep": a.get("params", {}),
                               "metrics": a.get("metrics", [])} for a in self.analyses.values()], "order": list(self.analyses)}
            handoff.save_stage(self.run, "scenario", data, "script")
            self.lg.info(f"scenario (script): {len(data['tests'])} tests: " + ", ".join(self.analyses))
            return data

        def check(d):
            t = d.get("tests")
            if not isinstance(t, list) or not t:
                return ["tests must not be empty"]
            return [f"invalid analysis_id: {x.get('analysis_id')}" for x in t if x.get("analysis_id") not in ids]
        data = self.call_stage("scenario", check)
        handoff.save_stage(self.run, "scenario", data, self.model_for("scenario"))
        self.lg.info(f"scenario done: {len(data['tests'])} tests: " + ", ".join(str(t.get("id")) for t in data["tests"]))
        return data

    def deck_parts(self):
        """(lib text, dut text) as every generated deck carries them."""
        lib = self.tech["lib_lines"].get(self.corner, "")
        if self.tech["id"] != "saed90" or not lib:
            raise RuntimeError("v0 runs SAED90 only.")
        path, sec = lib.rsplit(" ", 1)
        src = (self.run / "circuit.sp").read_text()
        extra = f".lib '{path}' BJT_12\n" if self.corner.upper() != "TT" and re.search(r"\b[VL]PNP\b", src) else ""
        return f".lib '{path}' {sec}\n{extra}", extract_dut(src, self.circ["subckt"])

    def assemble(self, test_id, tb, meas):
        lib, dut = self.deck_parts()
        tb = re.sub(r"(?im)^\s*\.(end|lib|inc|include|meas|measure)\b.*$", "", tb)
        return deck_layout(test_id, self.corner, lib, dut, tb, meas)

    def copy_includes(self, workdir):
        src_dir = Path(self.job.get("circuit", {}).get("path") or "").parent
        for inc in re.findall(r"(?im)^\s*\.inc(?:lude)?\s+['\"]?([^'\"\s]+)", (self.run / "circuit.sp").read_text()):
            f = src_dir / inc
            if f.exists():
                shutil.copy(f, workdir / Path(inc).name)
            elif not (workdir / inc).exists():
                self.lg.warn(f"include file not found: {inc}")

    def drafts(self):
        if not hasattr(self, "_dr"):
            self._dr = rag.drafts(self.ctx, handoff.load_stage(self.run, "spec"), handoff.load_stage(self.run, "scenario"))
        return self._dr

    def recover_truncated_stimulus(self, text, check):
        """Keep complete, validated tests and use marked drafts for the rest."""
        from retry2 import salvage_json, prepare_salvage
        tests = handoff.load_stage(self.run, "scenario")["tests"]
        ids = [t["id"] for t in tests]
        partial = salvage_json(text)
        entries = []
        if partial and isinstance(partial.get("testbenches"), list):
            clean, _ = prepare_salvage("stimulus", partial, ids, "")
            entries = clean["testbenches"]
        self.filled["stimulus"] = []  # salvaged entries come directly from the current reply
        return self.recover_stimulus_entries(entries, check)

    def recover_stimulus_entries(self, entries, check):
        ids = [t["id"] for t in handoff.load_stage(self.run, "scenario")["tests"]]
        usable, reasons = {}, {}
        for tb in entries:
            if not isinstance(tb, dict) or tb.get("test_id") not in ids:
                continue
            tid = tb["test_id"]
            errors = (check({"testbenches": [tb]}) if tb.get("file") and isinstance(tb.get("netlist_text"), str)
                      else ["missing file or netlist text"])
            if errors:
                reasons[tid] = errors
            else:
                usable[tid] = tb
        drafts = {tb["test_id"]: tb for tb in self.drafts()["draft_testbenches"]}
        missing = [tid for tid in ids if tid not in usable]
        if not ids or any(tid not in drafts for tid in missing):
            return None
        repaired = {"testbenches": [usable[tid] if tid in usable else drafts[tid] for tid in ids]}
        if handoff.validate("stimulus", repaired) or check(repaired):
            return None
        previously_filled = set(self.filled.get("stimulus", []))
        self.filled["stimulus"] = [tid for tid in ids if tid in missing or tid in previously_filled]
        for tid in missing:
            why = reasons.get(tid, ["no complete test entry available"])
            self.lg.warn(f"{tid}: draft_stimulus selected: " + " | ".join(why),
                         stage="stimulus", test=tid, source="draft_stimulus", reasons=why)
        self.lg.warn("stimulus recovery: script stimulus used for " + ", ".join(self.filled["stimulus"]))
        return repaired

    def post(self, stage, d):
        """Model çıktısını onarır: çift kaçışlı \\n, eksik test_id, eksik testlerin script taslağıyla tamamlanması (loga işaretlenir)."""
        if not isinstance(d, dict) or not handoff.improved():
            return d
        if stage == "stimulus" and isinstance(d.get("testbenches"), list):
            self.filled["stimulus"] = []
            tbs = [x for x in d["testbenches"] if isinstance(x, dict)]
            for x in tbs:
                if not x.get("test_id") and x.get("file"):
                    x["test_id"] = Path(str(x["file"])).stem
                n = x.get("netlist_text")
                if isinstance(n, str) and "\n" not in n and "\\n" in n:
                    x["netlist_text"] = n.replace("\\n", "\n")
            have = {x.get("test_id") for x in tbs}
            for t in self.drafts()["draft_testbenches"]:
                if t["test_id"] not in have:
                    tbs.append(dict(t))
                    self.filled.setdefault("stimulus", []).append(t["test_id"])
                    self.lg.warn(f"stimulus: testbench '{t['test_id']}' was missing from the model output; completed from the script draft")
            d["testbenches"] = tbs
        if stage == "measure" and isinstance(d.get("measurements"), list):
            ms = [x for x in d["measurements"] if isinstance(x, dict)]
            have = {x.get("test_id") for x in ms}
            for t in (getattr(self, "cur_stim", None) or {}).get("testbenches", []):
                tid = t.get("test_id")
                if tid not in have:
                    drs = [m for m in self.drafts()["draft_measurements"] if m["test_id"] == tid]
                    for m in drs:
                        ms.append({**m, "expect": {"min": -1e12, "max": 1e12, "unit": ""}})
                    if drs:
                        self.filled.setdefault("measure", []).append(tid)
                        self.lg.warn(f"measure: model wrote no measurements for '{tid}'; completed from the script draft")
            d["measurements"] = ms
        return d

    def fallback(self, wd, tid):
        """Model çıktısı çalışmadıysa scriptin doğrulanmış taslağını dener. Başarılıysa (değerler, lis sorunları) döner."""
        tb = next((x for x in self.drafts()["draft_testbenches"] if safe(x["test_id"]) == tid), None)
        ms = [m["statement"] for m in self.drafts()["draft_measurements"] if safe(m["test_id"]) == tid]
        if not tb or not ms:
            return None
        name = tid + "_taslak"
        (wd / f"{name}.sp").write_text(self.assemble(tid, tb["netlist_text"], "\n".join(ms)))
        r = sim.run_hspice(wd, f"{name}.sp")
        self.lg.sim_output(f"{wd.name}_{name}", r["stdout"])
        prob, vals = sim.lis_problems(wd, name), sim.read_measures(wd, name)
        return (vals, prob) if vals and not prob["errors"] else None

    def precheck(self):
        """Script taslağıyla devrenin çalışıp çalışmadığına bakar (LLM yok). Bozuk devre için LLM denemeleri boşa gider."""
        sc = handoff.load_stage(self.run, "scenario") or {}
        t = next((x for x in sc.get("tests", []) if x.get("analysis_id") == "ac_loop"), None)
        if not t:
            return
        tid = safe(t["id"])
        tb = next((x for x in self.drafts()["draft_testbenches"] if safe(x["test_id"]) == tid), None)
        ms = [m["statement"] for m in self.drafts()["draft_measurements"] if safe(m["test_id"]) == tid]
        if not tb or not ms:
            return
        wd = self.run / "work" / "precheck"
        wd.mkdir(parents=True, exist_ok=True)
        self.copy_includes(wd)
        (wd / "precheck.sp").write_text(self.assemble(tid, tb["netlist_text"], "\n".join(ms)))
        r = sim.run_hspice(wd, "precheck.sp")
        self.lg.sim_output("precheck", r["stdout"])
        prob, vals = sim.lis_problems(wd, "precheck"), sim.read_measures(wd, "precheck")
        gain = vals.get("gain")
        self.lg.info(f"DUT precheck (script draft, no LLM): gain={gain} dB, errors={len(prob['errors'])}  supply_hint={bool(self.circ.get('supply_hint'))}")
        if prob["errors"] or gain is None or gain <= 0:
            raise PrecheckError(f"DUT sanity precheck failed: the script's reference testbench gives open-loop gain {gain} dB "
                                f"(HSPICE errors: {prob['errors'][:1]}). The circuit itself is probably not biased correctly in this technology/supply, "
                                "so LLM retries would not help. Check bias sources, supplies and transistor sizes.")

    def run_tests(self, ci, stim, meas):
        if not license_reachable():
            raise LicenseError(f"License server ({license_spec() or 'SNPSLMD_LICENSE_FILE undefined'}) unreachable. Is the VPN up? (sudo openvpn --config ~/vpn/gtu.ovpn)")
        wd = self.run / "work" / f"cand{ci}"
        wd.mkdir(parents=True, exist_ok=True)
        self.copy_includes(wd)
        by_test = {}
        for m in meas["measurements"]:
            by_test.setdefault(safe(m["test_id"]), []).append(m["statement"].replace("\\n", "\n"))
        metrics, issues, tests = {}, [], {}
        det_mode = "off"
        self.phys = []
        import detdecks
        if detdecks.agent_ok(self.card):
            det_mode = detdecks.mode_of(self.ctx)
        det_done = set()
        for tb in stim["testbenches"]:
            tid = safe(tb["test_id"])
            if detdecks.scripted(det_mode) and tid in detdecks.DET_TESTS:
                det_done.add(tid)
                self.run_det_test(ci, wd, tid, tb.get("netlist_text"), det_mode, metrics, issues, tests)
                continue
            if det_mode in ("agent", "sessions") and tid in detdecks.agent_tests(self.card, det_mode):
                det_done.add(tid)  # planned and measured by the agent loop after this loop
                continue
            statements = by_test.get(tid)
            if not statements:
                issues.append(f"{tid}: no measurement statements")
                continue
            text = self.assemble(tid, tb["netlist_text"], "\n".join(statements))
            (wd / f"{tid}.sp").write_text(text)
            r = sim.run_hspice(wd, f"{tid}.sp")
            self.lg.sim_output(f"cand{ci}_{tid}", r["stdout"])
            prob = sim.lis_problems(wd, tid)
            if "Unable to checkout" in r["stdout"] or "Unable to checkout" in (wd / f"{tid}.lis").read_text(errors="replace"):
                raise LicenseError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
            vals, failed = sim.read_measures(wd, tid, with_failed=True)
            self.lg.info(f"HSPICE {tid}: rc={r['rc']} {r['ms']} ms, measures={len(vals)}, errors={len(prob['errors'])}  {prob['license']}",
                         test=tid, ms=r["ms"], measures=vals, errors=prob["errors"])
            used_fallback = False
            if (prob["errors"] or not vals or failed) and handoff.improved():
                fb = self.fallback(wd, tid)
                if fb:
                    reasons = list(prob["errors"])
                    if failed:
                        reasons.append("failed .meas: " + ", ".join(failed))
                    if not vals:
                        reasons.append("no measures")
                    reasons.extend(w for w in prob["warnings"] if re.search(r"undefined|ignored|omitted", w, re.I))
                    self.lg.warn(f"{tid}: draft_fallback selected: " + " | ".join(reasons),
                                 test=tid, source="draft_fallback", reasons=reasons)
                    vals, prob, used_fallback, failed = fb[0], fb[1], True, []
            for w in prob["warnings"][:3]:
                self.lg.warn(f"{tid}: {w}")
            if failed:
                issues.append(f"{tid}: measure(s) failed in HSPICE (no value): " + ", ".join(failed))
            if prob["errors"]:
                issues.append(f"{tid}: simulation error: " + " | ".join(prob["errors"][:3]))
            elif not vals:
                issues.append(f"{tid}: no measurement produced (.meas statements gave no result)")
            metrics.update(vals)
            if det_mode == "recipes" and tid in detdecks.DET_TESTS and vals and not used_fallback and not prob["errors"]:
                slots = detdecks.slots_from_model(tb.get("netlist_text"), tid, self.card)[0]
                self.phys += [f"{tid}: {p}" for p in detdecks.validate(tid, vals, slots)]
            filled = {k: {safe(x) for x in v} for k, v in self.filled.items()}
            fs, fm = tid in filled.get("stimulus", set()), tid in filled.get("measure", set())
            src = "draft_fallback" if used_fallback else ("draft_filled" if fs and fm else "draft_stimulus" if fs else "draft_measure" if fm else "model")
            tests[tid] = {"measures": vals, "errors": prob["errors"], "fallback": used_fallback, "source": src}
        if detdecks.scripted(det_mode):  # tests the model left out are still built by the script skeleton
            for tid in detdecks.DET_TESTS:
                if tid in self.analyses and tid not in det_done:
                    self.run_det_test(ci, wd, tid, None, det_mode, metrics, issues, tests)
        if det_mode in ("agent", "sessions"):
            self.run_agent_tests(ci, wd, metrics, issues, tests, det_mode)
        if "cmrr" not in metrics and "gain" in metrics and "gaincm" in metrics:  # CMRR iki testten türetilir (in-deck 'cmrr' wins)
            metrics["cmrr"] = metrics["gain"] - metrics["gaincm"]
        return metrics, issues, tests

    def det_skips(self, test_id):
        """True when the script skeleton builds this test, so the model's own deck/.meas for it is not validated."""
        import detdecks
        if not detdecks.agent_ok(self.card):
            return False
        mode = detdecks.mode_of(self.ctx)
        return detdecks.owned(mode) and safe(test_id) in detdecks.agent_tests(self.card, mode)

    def run_agent_tests(self, ci, wd, metrics, issues, tests, det_mode="agent"):
        """cmrr / psrr / tran_slew / offset by the agent loop (engine/agent.py): the model chooses method and parameters, the script builds,
        simulates, validates (physics + textbook) and feeds the observation back. The result of a candidate is computed once and cached."""
        import agent
        import detdecks
        ids = [t for t in detdecks.agent_tests(self.card, det_mode) if t in self.analyses]
        if not ids:
            return
        cache = self.__dict__.setdefault("_agent_cache", {})
        if ci not in cache:
            if det_mode == "sessions":
                import sessions
                cache[ci] = sessions.Sessions(self).run(ci, wd, ids, self.model_for("stimulus"))
            else:
                cache[ci] = agent.Agent(self).run(ci, wd, ids, self.model_for("stimulus"))
        out = cache[ci]
        if out is None:  # methods not applicable to this card: the script skeleton with defaults takes over
            for tid in ids:
                if tid in detdecks.DET_TESTS:
                    self.run_det_test(ci, wd, tid, None, "defaults", metrics, issues, tests)
            return
        for tid, R in out.items():
            fin = R["final"]
            vals, probs = fin["vals"], fin["problems"]
            hard = [p for p in probs if re.search(r"HSPICE error|measurement missing|failed \.meas|no measurement", p)]
            if not hard:
                metrics.update({k: vals[k] for k in agent.METRIC[tid] if k in vals})
            if hard:
                issues.append(f"{tid}: agent result unusable: " + " | ".join(hard[:2]))
            elif probs:
                self.lg.warn(f"{tid}: {R['source']} result kept with open findings: " + " | ".join(probs[:2]), test=tid, source=R["source"])
            tests[tid] = {"measures": vals, "errors": probs, "fallback": False, "source": R["source"], "plan": R["plan"], "rounds": R["rounds"],
                          "history": R["history"], "textbook": fin["obs"].get("textbook"), "deviation": R.get("deviation"),
                          "changed": R.get("changed"), "session": R.get("session"), "parse_errors": R.get("parse_errors", 0),
                          "checks": R.get("checks")}

    def run_det_test(self, ci, wd, tid, model_text, mode, metrics, issues, tests):
        """cmrr / psrr / tran_slew from the script skeleton (engine/detdecks.py); the model only supplies range-checked slots."""
        import detdecks
        if mode == "slots":
            slots, got = detdecks.slots_from_model(model_text, tid, self.card)
        else:
            slots, got = detdecks.defaults(self.card), set()
        tries = ([("skeleton_slots", slots)] if got else []) + [("skeleton_default", detdecks.defaults(self.card))]
        vals, prob, problems, src, used = {}, {"errors": [], "warnings": [], "license": ""}, [], "skeleton_default", slots
        for src, used in tries:
            body, meas = detdecks.build(tid, self.card, self.circ["subckt"], used)
            (wd / f"{tid}.sp").write_text(self.assemble(tid, body, meas))
            r = sim.run_hspice(wd, f"{tid}.sp")
            self.lg.sim_output(f"cand{ci}_{tid}", r["stdout"])
            prob = sim.lis_problems(wd, tid)
            if "Unable to checkout" in r["stdout"] or "Unable to checkout" in (wd / f"{tid}.lis").read_text(errors="replace"):
                raise LicenseError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
            vals, failed = sim.read_measures(wd, tid, with_failed=True)
            problems = list(prob["errors"]) + ([f"failed .meas: {', '.join(failed)}"] if failed else []) + detdecks.validate(tid, vals, used)
            self.lg.info(f"HSPICE {tid} ({src}): rc={r['rc']} {r['ms']} ms, measures={len(vals)}, problems={len(problems)}  {prob['license']}",
                         test=tid, ms=r["ms"], measures=vals, errors=problems, source=src)
            if not problems:
                break
            self.lg.warn(f"{tid}: {src} rejected: " + " | ".join(problems[:3]), test=tid, source=src, reasons=problems)
        if problems:
            issues.append(f"{tid}: skeleton deck rejected: " + " | ".join(problems[:3]))
        else:
            want = {"cmrr": "cmrr", "psrr": "psrr", "tran_slew": "slewrate", "offset": "vos"}[tid]
            if want in vals:
                metrics[want] = vals[want]
        tests[tid] = {"measures": vals, "errors": problems, "fallback": False, "source": src,
                      "slots": {k: used[k] for k in sorted(got)} if src == "skeleton_slots" else {}, "model_slots": sorted(got)}

    def rules_check(self, metrics):
        bad = []
        for k, v in metrics.items():
            lo_hi = RULES.get(k)
            if lo_hi and not (lo_hi[0] <= v <= lo_hi[1]):
                bad.append(f"{k}={v:g} is outside the plausible range {lo_hi}")
        if not metrics:
            bad.append("no measurements at all")
        bad += list(getattr(self, "phys", []))  # physical validators of engine/detdecks.py (mode "recipes")
        return bad

    def autofix_stimulus(self, tb):
        """Deterministic repairs (engine/autofix.py) before validation; every repair is logged."""
        if not (self.card and str(self.card.get("id", "")).upper() == "DA90"):
            return
        import autofix
        for x in tb:
            if isinstance(x, dict) and isinstance(x.get("netlist_text"), str):
                x["netlist_text"], notes = autofix.fix_stimulus(x["netlist_text"], x.get("test_id"), self.card, self.circ["subckt"])
                for n in notes:
                    self.lg.info(f"autofix {x.get('test_id')}: {n}", stage="stimulus", code="AUTOFIX")

    def check_stimulus(self, d):
        tb = d.get("testbenches")
        if not isinstance(tb, list) or not tb:
            return ["testbenches must not be empty"]
        errs = []
        bias_pin = None
        self.autofix_stimulus(tb)
        if self.card and str(self.card.get("id", "")).upper() == "DA90":
            bias_pin = next((i for i, pin in enumerate(self.card["pins"]) if pin.lower() == "vbias"), None)
        for x in tb:
            t, n = x.get("test_id"), str(x.get("netlist_text", ""))
            if self.det_skips(t):
                continue
            if not n.strip():
                errs.append(f"{t}: netlist_text is empty")
                continue
            if "{" in n or "context." in n:
                errs.append(f"{t}: placeholder ({{...}} or 'context.') found; write literal numbers")
            if not re.search(r"(?im)^\s*x\w*\s.*\b" + re.escape(self.circ["subckt"]) + r"\s*$", n):
                errs.append(f"{t}: missing CUT instance (X0 ... {self.circ['subckt']})")
            elif self.card:  # several (twin) instances allowed; each needs the exact pin count of the card
                npin = len(self.card["pins"])
                bias_nodes = set()
                check_follower = t == "tran_slew" and self.card.get("id") == "DA90"
                if check_follower:
                    pulse_nodes = set(re.findall(r"(?im)^[ \t]*v\S+\s+(\S+)[ \t]+\S+[ \t]+[^\n$]*?\bpulse\b", n.lower()))
                for m in re.finditer(r"(?im)^\s*x\w*\s+(.*?)\s+" + re.escape(self.circ["subckt"]) + r"\s*$", n):
                    nodes = m.group(1).lower().split()
                    if len(nodes) != npin:
                        errs.append(f"{t}: instance line has {len(nodes)} nodes, {self.circ['subckt']} needs exactly {npin} in the order: {' '.join(self.card['pins'])}")
                        continue
                    if bias_pin is not None:
                        bias_nodes.add(nodes[bias_pin])
                    if check_follower:
                        pins = dict(zip(self.card["pins"], nodes))
                        if self.card.get("tail_mirror_ua"):
                            sensor = re.search(r"(?im)^\s*cder[ \t]+" + re.escape(pins["vout"]) +
                                               r"[ \t]+dsn[ \t]+(\S+)", n)
                            if not sensor or parse_number(sensor[1]) != 1e-15 or not re.search(
                                    r"(?im)^\s*vder[ \t]+dsn[ \t]+0[ \t]+(?:dc[ \t]+)?0(?:\.0*)?\s*$", n):
                                errs.append("tran_slew: connect Cder (1f) from the actual DUT output to dsn, and Vder dsn 0 0.")
                        if pins["vinn"] != pins["vout"]:
                            errs.append(f"{t}: connect the negative input to the same node as the output in the DUT instance. Keep the card pin order and remove output voltage clamps.")
                        if pins["vinp"] not in pulse_nodes:
                            errs.append(f"{t}: use Vin vin 0 PULSE(...) with the actual step levels inside the card ICMR; connect vin to the DUT positive input.")
                        elif self.card.get("slew_pulse"):
                            expected = self.card["slew_pulse"]
                            pulse = re.search(r"(?im)^[ \t]*v\S+[ \t]+" + re.escape(pins["vinp"])
                                              + r"[ \t]+0[ \t]+[^\n$]*?\bpulse[ \t(]+([^)$\n]+)", n)
                            args = re.split(r"[\s,]+", pulse[1].strip()) if pulse else []
                            want = expected.split()
                            if len(args) != len(want) or not all(
                                parse_number(a) is not None and math.isclose(parse_number(a), parse_number(b))
                                for a, b in zip(args, want)
                            ):
                                errs.append(f"{t}: match the DA Lab reference stimulus: Vin {pins['vinp']} 0 PULSE({expected}).")
                if t in ("cmrr", "psrr") and "vout" in [q.lower() for q in self.card["pins"]]:
                    oi = [q.lower() for q in self.card["pins"]].index("vout")
                    outs = {m.group(1).lower().split()[oi] for m in re.finditer(
                        r"(?im)^\s*x\w*\s+(.*?)\s+" + re.escape(self.circ["subckt"]) + r"\s*$", n)
                        if len(m.group(1).split()) == npin}
                    if len(outs) < 2:
                        errs.append(f"{t}: the two DUT copies share one output node. Copy 1 ({'common-mode input' if t == 'cmrr' else 'own supply vddn with ac 1'}) "
                                    "drives vout, copy 2 (balanced +0.5/-0.5 differential) drives vout2; each copy has its own CL.")
                    if t == "cmrr" and not re.search(r"(?im)^\s*v\S+\s+\S+\s+0\s+(?:dc\s+)?\S+\s+ac\s+1\b", n):
                        errs.append("cmrr: no common-mode source. Use 'vcm cm 0 dc <VCM> ac 1' and tie both copy-1 inputs to cm with 'dc 0' sources.")
                if bias_nodes:
                    dc_sources = re.findall(
                        r"(?im)^[ \t]*v\S+[ \t]+(\S+)[ \t]+(\S+)[ \t]+(?:dc[ \t]+)?"
                        r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?[a-z]*(?=[ \t\r\n$]|$)", n,
                    )
                    dc_driven = {"0"}
                    # A source referenced to an independently driven rail also sets a DC bias.
                    while True:
                        connected = {node.lower() for a, b in dc_sources for node, ref in ((a, b), (b, a))
                                     if ref.lower() in dc_driven}
                        if connected <= dc_driven:
                            break
                        dc_driven.update(connected)
                    value = (self.card.get("bias") or {}).get("vbias")
                    value = f"{value:g}" if isinstance(value, (int, float)) else "<card vbias>"
                    for node in sorted(bias_nodes - (dc_driven - {"0"})):
                        errs.append(f"{t}: DA90 vbias pin uses node '{node}' without a DC voltage source. "
                                    f"Drive it with the card bias, e.g. Vbias_source {node} 0 DC {value}.")
            if not re.search(r"(?im)^\s*v\w+\s", n):
                errs.append(f"{t}: no voltage source (V...); write supply and input sources")
            if not re.search(r"(?im)^\s*\.(ac|tran|dc|op|noise)\b", n):
                errs.append(f"{t}: no analysis card (.ac/.tran/.dc/.op)")
            if re.search(r"(?im)^\s*\.ac\b", n) and not re.search(r"(?im)^\s*v\w+\s.*\bac\b", n):
                errs.append(f"{t}: .ac analysis but no source has 'AC <magnitude>'")
            if "psrr" in str(t).lower():
                vp = next((p for p in self.circ.get("ports", []) if self.role_of(p) == "supply_pos"), None)
                # with a card, twin DUT copies may use their own rail node (vddp, vddn ...)
                if vp and not re.search(r"(?im)^\s*v\w+\s+" + re.escape(vp) + (r"\w*" if self.card else "") + r"\s+\S+\s.*\bac\b", n):
                    errs.append(f"{t}: for PSRR the supply source needs 'AC 1' (e.g. Vdd {vp} 0 1.2 AC 1)")
        return errs

    def check_measure(self, d):
        ms = d.get("measurements")
        if not isinstance(ms, list) or not ms:
            return ["measurements must not be empty"]
        errs = []
        if self.card and str(self.card.get("id", "")).upper() == "DA90":
            import autofix
            for x in ms:
                if isinstance(x, dict) and isinstance(x.get("statement"), str):
                    x["statement"], notes = autofix.fix_measure(x["statement"], x.get("test_id"))
                    for n in notes:
                        self.lg.info(f"autofix {x.get('test_id')}: {n}", stage="measure", code="AUTOFIX")
        for x in ms:
            st = str(x.get("statement", ""))
            if self.det_skips(x.get("test_id")):
                continue
            if x.get("test_id") == "tran_slew" and re.search(r"\b(?:max|min)\s+deriv(?:ative)?\s*\(", st, re.I):
                errs.append("tran_slew: invalid peak derivative syntax. Measure the peak capacitor current divided by its capacitance using MAX PAR, with the actual stimulus element names and rising-edge window.")
            if x.get("test_id") == "tran_slew":
                for line in st.splitlines():
                    if re.match(r"\s*\.meas(?:ure)?\s+tran\s+slewrate\s", line, re.I) and re.search(
                        r"(?:\*\s*(?:1(?:\.0*)?e-0?6|1u)|/\s*(?:1(?:\.0*)?e\+?0?6|1meg|1000000))(?=[\s')]|$)", line, re.I
                    ):
                        errs.append("tran_slew: return peak dV/dt in V/s (sensor current divided by capacitance in F). Remove the V/us scale factor; the report converts units.")
            if not re.match(r"\s*\.meas", st, re.I):
                errs.append(f"{x.get('test_id')}: statement must start with '.meas'")
            if "{" in st or "context." in st:
                errs.append(f"{x.get('test_id')}: placeholder found; write literal numbers/node names")
        if self.card and self.card.get("tail_mirror_ua") and not self.det_skips("tran_slew"):
            peak = re.compile(r"\.meas(?:ure)?\s+tran\s+slewrate\s+max\s+par\(\s*'\s*i\(vder\)\s*/\s*([.\w+-]+)\s*'\s*\)"
                              r"\s+from\s*=\s*([.\w+-]+)\s+to\s*=\s*([.\w+-]+)", re.I)
            lines = [line.strip() for x in ms if x.get("test_id") == "tran_slew"
                     for line in str(x.get("statement", "")).splitlines() if line.strip()]
            match = peak.fullmatch(lines[0]) if len(lines) == 1 else None
            if not match or not all(parse_number(v) is not None and math.isclose(parse_number(v), expected)
                                    for v, expected in zip(match.groups(), (1e-15, 20e-9, 100e-9))):
                errs.append("tran_slew: V5 reference requires .meas tran slewrate max par('i(vder)/1e-15') from=20n to=100n (V/s).")
        return errs

    def candidate(self, ci):
        self.filled = {}
        temp = 0.2 + 0.25 * ci
        fb_s = fb_m = None
        stim = meas = None
        import detdecks
        if (detdecks.agent_ok(self.card) and detdecks.mode_of(self.ctx) in ("agent", "sessions")
                and set(self.analyses) <= set(detdecks.AGENT_TESTS)):  # the agent loop covers every selected analysis
            stim, meas = {"testbenches": []}, {"measurements": []}
            metrics, issues, tests = self.run_tests(ci, stim, meas)
            bad = self.rules_check(metrics)
            return {"candidate": ci, "metrics": metrics, "rules_passed": not issues and not bad, "issues": issues + bad, "tests": tests,
                    "attempts": 1, "filled": {}, "stimulus": stim, "measure": meas}
        for attempt in range(1, 4):
            chk_s, chk_m = self.check_stimulus, self.check_measure
            tag = f"_c{ci}_a{attempt}"
            if stim is None or fb_s:
                stim = self.call_stage("stimulus", chk_s, feedback=fb_s, temperature=temp, tag=tag)
                self.cur_stim = stim
            if meas is None or fb_m or fb_s:
                meas = self.call_stage("measure", chk_m, overrides={"stimulus": stim}, feedback=fb_m, temperature=temp, tag=tag)
            metrics, issues, tests = self.run_tests(ci, stim, meas)
            rule_bad = self.rules_check(metrics) if not issues else []
            if not issues and not rule_bad:
                return {"candidate": ci, "metrics": metrics, "rules_passed": True, "issues": [], "tests": tests, "attempts": attempt, "filled": dict(self.filled),
                        "stimulus": stim, "measure": meas}
            self.lg.warn(f"candidate {ci} attempt {attempt} failed: " + "; ".join(issues + rule_bad))
            sim_err = any("simulation error" in i for i in issues)
            fb_s = ([{"role": "assistant", "content": json.dumps(stim, ensure_ascii=False)},
                     {"role": "user", "content": "HSPICE reported: " + "; ".join(issues) + ". Fix the testbench."}] if sim_err else None)
            fb_m = ([{"role": "assistant", "content": json.dumps(meas, ensure_ascii=False)},
                     {"role": "user", "content": "Problem: " + "; ".join(issues + rule_bad) + ". Fix the .meas statements."}] if not sim_err else None)
            if rule_bad and not sim_err:  # ölçüm mantıksız: kaynak testbench'te de olabilir (örn. eksik AC kaynağı)
                fb_s = [{"role": "assistant", "content": json.dumps(stim, ensure_ascii=False)},
                        {"role": "user", "content": "The measured result is not plausible: " + "; ".join(rule_bad) + ". The testbench may have a source/connection error (missing AC source? for PSRR the AC source belongs on the supply). Fix the testbench."}]
            if attempt == 3:
                return {"candidate": ci, "metrics": metrics, "rules_passed": False, "issues": issues + rule_bad, "tests": tests, "filled": dict(self.filled),
                        "attempts": attempt, "stimulus": stim, "measure": meas}

    def cluster(self, cands):
        ok = [c for c in cands if c["rules_passed"]]
        groups = []
        for c in ok:
            for g in groups:
                ref = g[0]["metrics"]
                keys = set(ref) & set(c["metrics"])
                floor = {"vos": 1e-3} if self.card else {}  # golden circuits: offsets near 0 need an absolute floor
                if keys and all(abs(c["metrics"][k] - ref[k]) <= self.tol * max(abs(ref[k]), floor.get(k, 1e-12)) for k in keys):
                    g.append(c)
                    break
            else:
                groups.append([c])
        groups.sort(key=len, reverse=True)
        return groups

    def spec_checks(self, m):
        """Kullanıcının girdiği spesifikasyon sınırlarına göre kontrol (0 = sınır yok). Testbench hatası değil, tasarım değerlendirmesi."""
        out = []
        P = lambda aid, k: _fnum((self.analyses.get(aid) or {}).get("params", {}).get(k))
        lim = P("offset", "vos_max")
        if lim and "vos" in m:
            out.append({"name": "Input offset", "ok": abs(m["vos"]) <= lim * 1e-3, "detail": f"|vos| = {abs(m['vos']) * 1e3:.3g} mV (limit {lim:g} mV)"})
        lim = P("cl_gain", "tol_db")
        if lim and "cl_gain_err" in m:
            out.append({"name": "Closed-loop gain error", "ok": m["cl_gain_err"] <= lim, "detail": f"{m['cl_gain_err']:.3g} dB (limit {lim:g} dB)"})
        lim = P("tran_slew", "slew_min")
        if lim and "slewrate" in m:
            out.append({"name": "Slew rate", "ok": m["slewrate"] >= lim * 1e6, "detail": f"{m['slewrate'] / 1e6:.3g} V/µs (min {lim:g})"})
        lim = P("tran_slew", "ts_max")
        if lim and "tsettle" in m:
            out.append({"name": "Settling time", "ok": m["tsettle"] <= lim * 1e-6, "detail": f"{m['tsettle'] * 1e6:.3g} µs (max {lim:g})"})
        lim = P("vos_temp", "drift_max")
        if lim and "vos_drift" in m:
            out.append({"name": "Offset temperature drift", "ok": m["vos_drift"] <= lim, "detail": f"{m['vos_drift']:.3g} µV/°C (max {lim:g})"})
        return out

    def stage_verify(self, cands):
        groups = self.cluster(cands)
        flags = []
        if not groups:
            flags.append("No candidate passed the sanity rules.")
        winner = groups[0][0]["candidate"] if groups else None
        if len(cands) == 1:
            flags.append("Single candidate: no voting (N=1). Low confidence, no cross-check beyond the sanity rules.")
        elif groups and len(groups[0]) * 2 <= len(cands):
            flags.append(f"No majority: largest cluster {len(groups[0])}/{len(cands)}.")
        data = {"runs": [{"candidate": c["candidate"], "metrics": c["metrics"], "rules_passed": c["rules_passed"], "issues": c["issues"]} for c in cands],
                "clusters": [[c["candidate"] for c in g] for g in groups], "winner": winner, "flags": flags,
                "spec": self.spec_checks(next((c["metrics"] for c in cands if c["candidate"] == winner), {}))}
        handoff.save_stage(self.run, "verify", data, "script")
        self.lg.info(f"verify: winner={winner}, clusters={data['clusters']}, flags={flags}")
        return data

    def stage_report(self, ver, cands):
        win = next((c for c in cands if c["candidate"] == ver["winner"]), None)
        L = [f"# tMAGE report: {self.job.get('name')}", "",
             f"- Topology: {self.ctx['topology'].get('label')}", f"- Technology: {self.tech.get('label')} · corner {self.corner} · {self.tech.get('simulator')}",
             f"- Circuit: {self.circ.get('file')} · subckt `{self.circ.get('subckt')}`", f"- Candidates: {len(cands)}, winner: {ver['winner']}", ""]
        if win:
            L += ["## Measurements", "", "| Measurement | Value | Sanity range |", "|---|---|---|"]
            for k, v in sorted(win["metrics"].items()):
                rng = RULES.get(k)
                chk = "-" if not rng else (f"{rng[0]:g} … {rng[1]:g} " + ("✓" if rng[0] <= v <= rng[1] else "✗"))
                L.append(f"| {k} | {v:.6g} | {chk} |")
            L.append("")
        if win and any(str(x.get("source", "")).startswith(("agent", "script_shared")) for x in win["tests"].values()):
            L += ["## Agent decisions and textbook check", "", "| Test | Session | Source | Changed vs suggestion | Rounds | Parse errors | Textbook (first order, from the deck's .op) | Open findings |", "|---|---|---|---|---|---|---|---|"]
            for t, x in win["tests"].items():
                if not str(x.get("source", "")).startswith(("agent", "script_shared")):
                    continue
                tbk = x.get("textbook")
                txt = "; ".join(f"{r['metric']} {r['measured']:.4g} vs {r['predicted']:.4g} {'ok' if r['ok'] else 'OUT'}" for r in tbk) if isinstance(tbk, list) and tbk else "no formula"
                src = x.get("source")
                if src == "script_shared":
                    chg = "shared operating point of the ac session (no model parameters)"
                elif src == "agent_accepted":
                    chg = "suggestion accepted"
                elif src == "agent_changed_verified":
                    chg = "model changed " + ", ".join(x.get("changed") or []) + " (measured check: not worse)"
                elif src == "agent_reverted":
                    chg = f"model changed {', '.join(x.get('changed') or [])}, the measured check rejected it; suggestion used"
                elif src == "agent_changed":
                    chg = "model changed " + ", ".join(x.get("changed") or [])
                elif src == "agent_plan":
                    chg = ("model changed " + ", ".join(x["changed"])) if x.get("changed") else ("suggestion accepted" if x.get("deviation") is not None else "-")
                else:
                    chg = "script default"
                for c in x.get("checks") or []:
                    for w in c.get("why_check") or []:
                        chg += f"; why check (advisory): '{w['claim']}' {w['verdict']} ({w['detail']})"
                L.append(f"| {t} | {x.get('session') or '-'} | {src} | {chg} | {x.get('rounds')} | {x.get('parse_errors', 0)} | {txt} | {'; '.join(x.get('errors') or [])[:160] or '-'} |")
            L.append("")
            hf = sorted((self.run / "handoff").glob("handoff_*.json")) if (self.run / "handoff").is_dir() else []
            if hf:
                L += ["## Handoff files", ""] + [f"- [{f.name}](handoff/{f.name})" for f in hf] + [""]
            if (self.run / "tb_all.sp").exists():
                sh = (json.loads(hf[-1].read_text()).get("shared") if hf else None) or {}
                L += [f"- Combined testbench: [tb_all.sp](tb_all.sp) (shared vcm={sh.get('vcm')}, servo={sh.get('servo')}; if a session justified different vcm/servo, tb_all uses the ac_loop values)", ""]
            dflt = [t for t, x in win["tests"].items() if str(x.get("source", "")).startswith("agent_default")]
            if any(x.get("source") == "agent_default_rail" for x in win["tests"].values()):
                L += ["Slew rate by the **rail-step fallback**: no valid value inside the input range (missing or rejected as an edge spike), so the script stepped 0 to VDD and took the average slope between 40 % and 60 % of the output swing.", ""]
            if dflt:
                L += ["**Not decided by the model** (script defaults used; the model was unreachable or its plans never passed): " + ", ".join(dflt), ""]
            if (self.card or {}).get("agent"):
                L += ["## Circuit card (generated from the netlist)", "", "- Roles: " + ", ".join(f"{p}={r}" for p, r in self.card["roles"].items()),
                      f"- Input common-mode range: {self.card.get('icmr')} V, VCM {self.card['bias'].get('vcm')} V", ""]
        if ver["flags"]:
            L += ["## Warnings", ""] + [f"- {f}" for f in ver["flags"]] + [""]
        if ver.get("spec"):
            L += ["## Specification check", ""] + [f"- {'✓' if x['ok'] else '✗'} {x['name']}: {x['detail']}" for x in ver["spec"]] + [""]
        if win and win["stimulus"]["testbenches"]:
            n_tb = len(win["stimulus"]["testbenches"])
            fs, fm = win.get("filled", {}).get("stimulus", []), win.get("filled", {}).get("measure", [])
            L += ["## Model contribution", "", f"- Testbenches: {n_tb - len(fs)}/{n_tb} written by the model" + (f"; completed from the script draft: {', '.join(fs)}" if fs else ""),
                  f"- Measurements: the model wrote measurements for {n_tb - len(fm)}/{n_tb} tests" + (f"; completed from the script draft: {', '.join(fm)}" if fm else ""), ""]
            fbt = [t for t, x in win["tests"].items() if x.get("fallback")]
            if fbt:
                L += ["## Tests that used the script draft", "", "The model output did not run in HSPICE, so the verified script draft was used for: " + ", ".join(fbt), ""]
        bad = [c for c in cands if not c["rules_passed"]]
        if bad:
            L += ["## Dropped candidates", ""] + [f"- candidate {c['candidate']}: " + "; ".join(c["issues"]) for c in bad] + [""]
        L.append("_This report was generated by a script; the numbers are taken directly from the HSPICE output._")
        md = "\n".join(L)
        (self.run / "report.md").write_text(md)
        handoff.save_stage(self.run, "report", {"markdown": md}, "script")
        self.lg.info("report written: report.md")

    def go(self):
        t0 = time.time()
        self.lg.status("running", started=time.strftime("%Y-%m-%d %H:%M:%S"), stage="spec", pid=os.getpid())
        if not license_reachable():
            raise LicenseError(f"Pre-run license check failed: {license_spec()} unreachable. Bring the VPN up and restart.")
        self.lg.info(f"Run started: {self.job.get('name')} · {self.ctx['topology'].get('id')} · {self.tech.get('id')} · corner {self.corner} · N={self.n_cand}")
        try:
            self.lg.status("running", stage="spec")
            self.ensure_card()
            self.stage_spec()
            self.lg.status("running", stage="scenario")
            self.stage_scenario()
            if handoff.improved() and not (self.card and self.card.get("agent")):  # a generated card is already checked in HSPICE
                self.precheck()
            cands = []
            for ci in range(self.n_cand):
                self.cand_model = self.voters[ci % len(self.voters)] if self.voters else None
                self.lg.status("running", stage=f"candidate {ci + 1}/{self.n_cand}")
                self.lg.info(f"Candidate {ci + 1}/{self.n_cand}: model={self.cand_model or 'agent default'}")
                try:
                    c = self.candidate(ci)
                except LicenseError:
                    raise
                except Exception as e:  # tek adayın çökmesi oylamayı iptal etmez; aday elenmiş sayılır
                    self.lg.error(f"Candidate {ci + 1} could not be produced and was dropped: {e}")
                    c = {"candidate": ci, "metrics": {}, "rules_passed": False, "issues": [f"candidate failed: {e}"], "tests": {}, "attempts": 3,
                         "filled": dict(self.filled), "stimulus": {"testbenches": []}, "measure": {"measurements": []}}
                cands.append(c)
                if ci == 0 and c["stimulus"].get("testbenches"):
                    handoff.save_stage(self.run, "stimulus", c["stimulus"], self.model_for("stimulus"))
                    handoff.save_stage(self.run, "measure", c["measure"], self.model_for("measure"))
                c["model"] = self.cand_model
                c["test_sources"] = {t: x.get("source", "model") for t, x in c.get("tests", {}).items()}
                if self.ctx.get("rag"):
                    c["rag"] = self.ctx["rag"]
                if getattr(handoff, "LAST_SOURCES", None):  # retrieved sources, if the handoff exposes them
                    c["retrieved_sources"] = handoff.LAST_SOURCES
                (self.run / "work" / f"cand{ci}").mkdir(parents=True, exist_ok=True)
                (self.run / "work" / f"cand{ci}" / "result.json").write_text(json.dumps(c, ensure_ascii=False, indent=1))
                self.cand_model = None
            self.lg.status("running", stage="verify")
            ver = self.stage_verify(cands)
            self.stage_report(ver, cands)
            ok = ver["winner"] is not None
            self.lg.status("done" if ok else "failed", stage="finished", finished=time.strftime("%Y-%m-%d %H:%M:%S"), seconds=int(time.time() - t0))
            self.lg.info(f"Run finished ({int(time.time() - t0)} s): {'SUCCESS' if ok else 'no valid candidate'}")
            return ok
        except PrecheckError as e:
            self.lg.error(str(e))
            (self.run / "report.md").write_text(f"# tMAGE report: {self.job.get('name')}\n\n## Run stopped by the DUT precheck\n\n{e}\n")
            self.lg.status("failed", error=str(e)[:300], finished=time.strftime("%Y-%m-%d %H:%M:%S"))
            return False
        except Exception as e:
            self.lg.error(f"Run error: {e}\n{traceback.format_exc()}")
            self.lg.status("failed", error=str(e), finished=time.strftime("%Y-%m-%d %H:%M:%S"))
            return False


if __name__ == "__main__":
    sys.exit(0 if Pipeline(sys.argv[1]).go() else 1)
