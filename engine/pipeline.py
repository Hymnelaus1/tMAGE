#!/usr/bin/env python3
"""tMAGE boru hattı (v0): job -> ajanlar -> testbench -> HSPICE -> doğrulama -> rapor.

Kullanım: python3 engine/pipeline.py runs/<koşu klasörü>
Her adım logs/ altına kaydedilir (bkz. log.py).
"""
import math
import fcntl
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
from analysis_scope import AnalysisCheckpoint, AnalysisScope, atomic_json, digest, file_digest
import handoff  # noqa: E402
import biasmoves as BM  # noqa: E402
import llm  # noqa: E402
import rag  # noqa: E402
import sim  # noqa: E402
from log import RunLogger  # noqa: E402

# v5.6 (deneysel): the bw lower bound is 1 uHz (the AC sweep now starts at 1 mHz and may go to 1 uHz, a dominant pole below 1 Hz is real: Yan_AZ 0.10 Hz), was 1 Hz
GAIN_MAX_DB = 200   # v5.6 (deneysel): was 140; a low-frequency gain read at 1 mHz is the true A_v(0) and can exceed 140 dB (unseen2 dev Yan_AZ, reference 150.5 dB); the cmrr/psrr limit is 220 dB
# Sağlamlık kuralları: bir ölçüm bu aralığın dışındaysa aday elenir (LLM gerekmez)
RULES = {"gain": (0, GAIN_MAX_DB), "gainvv": (0, GAIN_MAX_DB), "phase_margin": (0, 180), "cmrr": (0, 220), "psrr": (0, 220),
         "zpower": (1e-12, 1), "ugf": (1, 1e12), "power": (1e-9, 1), "bw": (1e-6, 1e12), "gbw": (1, 1e12), "bw_3db": (1e-6, 1e12), "ppm": (0, 1e4), "slewrate": (0, 1e12),
         "cl_gain": (-60, 60), "cl_gain_err": (0, 30), "cl_bw": (1, 1e12), "vos": (-0.3, 0.3), "vos_max": (-0.3, 0.3),
         "vos_min": (-0.3, 0.3), "vos_drift": (0, 1e5), "tsettle": (0, 1e-3)}
# R4 (docs/57): CMRR, PSRR and Vos of one TT deck are systematic (no mismatch) values: reported, labelled, never pass/fail.
import provenance  # noqa: E402
from provenance import SYSTEMATIC_METRICS  # noqa: E402
import tech as techmod  # noqa: E402
# v5.2 (docs/70): per-metric rejection. A metric outside its sanity range is dropped from the result and reported "not measured: <reason>" while the others stay,
# EXCEPT these, whose failure means the open-loop response or the operating point itself is wrong, so every other number is suspect: the run is then rejected
# as before. Also run-stopping (unchanged): no measurement at all, HSPICE errors, a missing measurement, an unusable agent result, the physical validators (self.phys).
# Rule is deneysel (no book source): the dependence argument is that PM, UGF and BW are read from the same AC response as the gain.
WHOLE_RUN_METRICS = ("gain", "gainvv", "ugf", "bw", "gbw", "bw_3db")
DIAG_OBS_KEYS = ("margin", "margin_all", "margin_points", "vcm_probe", "ad_plain", "dc_out_plain", "slew_edges", "bench")
PELGROM_FILE = Path(__file__).resolve().parent.parent / "knowledge" / "pelgrom" / "e18_estimates.json"
DEFAULT_URL = "http://127.0.0.1:11434"
CONTEXT_RESERVE = 300
FEEDBACK_LIMIT = 1200


def _fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def safe(name):
    return re.sub(r"[^\w\-]+", "_", str(name)).strip("_") or "t"


def extract_dut(text, subckt, drop=()):
    """Netlistten yalnızca devreyi alır: .param, .inc ve .subckt ... .ends blokları."""
    keep, depth = [], 0   # v5.5: a .subckt inside a .subckt (layout exports) is closed by its own .ends; the block ends when the depth is back to 0
    names = {Path(p).name.lower() for p in drop}   # v5.7: model-card includes that the deck header already loads ("user card wins")
    for ln in text.splitlines():
        low = ln.strip().lower()
        if names and low.startswith((".inc", ".include")) and len(low.split()) > 1 and Path(low.split()[1].strip("'\"")).name in names:
            continue
        if low.startswith(".subckt"):
            depth += 1
        if depth:
            keep.append(ln)
            if low.startswith(".ends"):
                depth -= 1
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
    from deckformat import render_deck
    return render_deck(test_id, corner, lib, dut, tb, meas, title=TB_TITLES.get(test_id, test_id)).text


LicenseError = sim.LicenseError   # v5.9a: one class for the pre-run check and for sim / cardgen (not an Exception, see sim.LicenseError)


class PrecheckError(RuntimeError):
    pass


class StageError(RuntimeError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _user_labels(text):
    """User-facing boundary: project labels deneysel / sayfa kontrol edilecek -> empirical / page to be checked (report.user_labels), also for report_legacy.md."""
    import report as RP
    return RP.user_labels(text)


def M_bias_text(card, p):
    import methods as _M
    if (card.get("roles") or {}).get(p) == "bias_current":
        v = _M.ibias_of(card, p)
        return "%.4g µA" % (v * 1e6) if isinstance(v, (int, float)) else "?"
    v = _M._bias_v(card, p)
    return "%.4g V" % v if isinstance(v, (int, float)) else "?"


def M_fd_notes(card):
    import methods as _M
    return _M.fd_notes(card)


def M_safe_range(card):
    import methods as _M
    try:
        return list(_M._vcm_script_range(card))
    except Exception:
        return None


def _fl(v):
    """float of a passive value that may be stored as text ('5e-13'); the text itself when it is no number."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return str(v)


class Pipeline:
    def __init__(self, run_dir):
        self.run = Path(run_dir).resolve()
        self.lg = RunLogger(self.run)
        sim.on_event = lambda msg: self.lg.warn(msg, stage="hspice")   # v5.9a: licence retries and simulations that did not run
        self.job = json.loads((self.run / "job.json").read_text())
        self.ctx = json.loads((self.run / "context.json").read_text())
        self.url = (self.ctx.get("llm") or {}).get("url") or DEFAULT_URL
        self.agents = (self.ctx.get("llm") or {}).get("agents") or {}
        self.circ = self.ctx["circuit"]
        self.tech = self.ctx["technology"]
        self.corner = (self.tech.get("corners") or ["TT"])[0]
        self.tech_rec = techmod.require(self.tech["id"])
        provenance.set_temp(techmod.temp_nom(self.tech_rec))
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
        if self.card or str((self.ctx.get("rag") or {}).get("detdecks")) != "agent":
            return
        import autocard
        try:
            files = {k: self.job[k] for k in ("designer_tb", "spec") if isinstance(self.job.get(k), str) and self.job[k].strip()}
            card = autocard.build(self.ctx, self.run, self.lg, self.job.get("pin_map"), self.job.get("vcm_v"), self.job_temp(), files)
        except autocard.CardError as e:
            raise PrecheckError(str(e))
        self.card = card
        if self.user_temp() is not None:
            provenance.set_temp(self.user_temp())   # M-12: the combined deck's .temp line follows the user's temperature
        self.circ["card"] = card
        for w in str(card.get("vdd_source") or "").split(" | LIMIT WARNING: ")[1:]:   # M-146: the device limit warnings are in the run log too
            self.lg.warn("LIMIT WARNING: " + w, stage="spec")
        self.ctx["rag"] = dict(self.ctx.get("rag") or {}, prompt="v4")
        (self.run / "context.json").write_text(json.dumps(self.ctx, ensure_ascii=False, indent=2))
        (self.run / "card.json").write_text(json.dumps(card, ensure_ascii=False, indent=1))

    def job_temp(self):
        """v5.2: the job's temperature in degC: job["temp_c"], else technology.temps when it holds exactly ONE value ("27"); None when empty (the record's
        temp_nom applies). A list of several values (the UI prefills the catalogue's "-40, 27, 125") is not a user temperature: the engine runs one temperature,
        so the list is not honoured, the nominal one is used, and a warning says so. Before v5.2 technology.temps was ignored altogether (the unseen benchmark
        ran at 25 C against the authors' 27 C)."""
        if str(self.job.get("temp_c", "")).strip() != "":
            return self.job.get("temp_c")
        t = (self.job.get("technology") or {}).get("temps")
        parts = list(t) if isinstance(t, (list, tuple)) else re.split(r"[,;\s]+", str(t or ""))
        parts = [x for x in parts if str(x).strip() != ""]
        if len(parts) > 1:
            self.lg.warn("technology.temps has %d values (%s): one run uses one temperature, so the technology's nominal temperature is used; "
                         "give a single value or temp_c to choose it" % (len(parts), ", ".join(str(x) for x in parts)))
            return None
        return parts[0] if parts else None

    def user_temp(self):
        """M-12: the temperature the user entered (degC) when the card was built with it, else None (the record's temp_nom applies)."""
        c = self.card or {}
        return c["bias"]["temp"] if c.get("temp_source") == "user" else None

    def condition_lines(self):
        """M-12 / M-13: temperature used (and where it came from) and the negative supply, as report lines."""
        c, b = self.card or {}, (self.card or {}).get("bias") or {}
        t = b.get("temp")
        src = "entered by the user" if c.get("temp_source") == "user" else "technology nominal temperature (temp_nom)"
        out = f"- Temperature: {t:g} C ({src})" if t is not None else "- Temperature: technology nominal (temp_nom)"
        out += "\n- vss = 0 (ground): no negative-supply pin; node 0 is the negative supply, no vss source is written. PSRR- (negative supply): not applicable" \
            if c.get("vss_ground") else f"\n- vss = {b.get('vss', 0.0):g} V (pin {', '.join(p for p, r in c.get('roles', {}).items() if r == 'supply_neg')})"
        for p in (c.get("auto") or {}).get("passives") or []:   # M-19: PDK passives read as R/C/L elements, value measured by HSPICE
            if p.get("text"):
                out += "\n- " + p["text"]
        return out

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

    def call_stage(self, stage, check, overrides=None, feedback=None, temperature=0.2, tag="", *, scope=None, messages=None):
        from retry2 import est_tokens, loop_info

        base = messages if messages is not None else handoff.build_messages(self.run, stage, overrides, scope=scope, context=self.ctx)
        model = self.model_for(stage)
        num_ctx = int(handoff.rag_cfg(self.ctx)["num_ctx"] or 8192)
        limit = handoff.MAX_TOKENS.get(stage, 1500)
        if handoff.v4_active(self.ctx):
            limit = handoff.MAX_TOKENS_V4.get(stage, limit)
        timeout = int(os.environ.get("TMAGE_LLM_TIMEOUT", "600"))
        label = f"{stage}/{scope.analysis_id}" if scope else stage
        initial_feedback = " ".join(m["content"] for m in (feedback or []) if m["role"] == "user")[:FEEDBACK_LIMIT]
        repair = initial_feedback
        started = time.monotonic()
        self.last = {"attempts": 0, "ms_total": 0, "ms_llm": 0, "out_tokens": 0, "failures": []}
        for attempt in range(1, 4):
            msgs = base + ([{"role": "user", "content": repair}] if repair else [])
            est = est_tokens(msgs)
            if repair and num_ctx - CONTEXT_RESERVE - est < min(limit, 300):
                msgs, est = base, est_tokens(base)
            room = num_ctx - CONTEXT_RESERVE - est
            record = {"stage": stage, "analysis": scope.analysis_id if scope else None,
                      "test_ids": list(scope.test_ids) if scope else None, "model": model, "attempt": attempt,
                      "endpoint": self.url, "ms": 0, "prompt_tokens": None, "output_tokens": None,
                      "estimated_prompt_tokens": est, "num_ctx": num_ctx, "configured_output_limit": limit,
                      "num_predict": max(0, min(limit, room)), "done_reason": None, "messages": msgs, "response": None}
            self.lg.info(f"LLM call: {label}{tag} model={model} attempt={attempt}", stage=stage, model=model, attempt=attempt,
                         analysis=record["analysis"], estimated_prompt_tokens=est, num_ctx=num_ctx, num_predict=record["num_predict"])
            data, code, errs = None, None, []
            if room <= 0:
                code = "E_CONTEXT_LENGTH"
                errs = [f"{label}: estimated prompt {est} tokens plus {CONTEXT_RESERVE} reserved exceeds context {num_ctx}. "
                        "Increase num_ctx or reduce the circuit, retrieved references or draft length."]
            else:
                try:
                    first_schema = handoff.schema_for(stage, self.ctx, scope) if attempt == 1 and (scope or handoff.improved()) else None
                    response = llm.chat(self.url, model, msgs, temperature=temperature, timeout=timeout,
                                        json_mode=not (handoff.improved() and attempt >= 2), schema=first_schema,
                                        num_predict=record["num_predict"], num_ctx=num_ctx)
                except llm.ContextLengthError:
                    code = "E_CONTEXT_LENGTH"
                    errs = [f"{label}: {model} rejected the request for context {num_ctx} (estimated prompt {est}, "
                            f"output limit {record['num_predict']}). Increase num_ctx or reduce the prompt references."]
                except (OSError, RuntimeError, ValueError) as exc:
                    code = "E_INFRA"
                    errs = [f"LLM transport failed for {label} model={model} endpoint={self.url}: {exc}"]
                else:
                    reply = response.get("text", "")
                    record.update({k: response.get(k) for k in ("ms", "prompt_tokens", "output_tokens", "done_reason")})
                    record["response"] = reply
                    loop = loop_info(reply, tail_slack=400) if len(reply) >= 300 else None
                    if loop:
                        code = "E_REPEAT_LOOP"
                        record["diagnostics"] = {"repetitions": loop["repeats"], "chunk": loop["chunk"][:150]}
                        errs = [f"{label}: repeated block ({loop['repeats']} copies). Write each statement once."]
                    else:
                        try:
                            data = self.post(stage, llm.parse_json(reply), scope=scope)
                        except ValueError as exc:
                            code = "E_JSON_PARSE"
                            errs = [f"JSON could not be parsed: {exc}"]
                        else:
                            errs = handoff.validate(stage, data, scope) or (check(data, scope=scope) if scope else check(data))
                            code = "E_VALIDATION" if errs else None
                        if errs and record["done_reason"] == "length":
                            code = "E_JSON_CUT"
                            errs = [f"{label}: response reached its output limit ({record['num_predict']} tokens). "
                                    "Return compact JSON containing only the requested test and required statements."]
            record.update(code=code, errors=errs)
            self.last.update(attempts=attempt, ms_total=int((time.monotonic() - started) * 1000))
            self.last["ms_llm"] += record["ms"] or 0
            self.last["out_tokens"] += record["output_tokens"] or 0
            name = self.lg.llm_call(stage + tag, record)
            if not errs:
                self.lg.info(f"LLM reply: {label} {record['ms']} ms, {record['output_tokens']} output tokens [{name}]",
                             stage=stage, analysis=record["analysis"], attempt=attempt, ms=record["ms"], tokens=record["output_tokens"], errors=[])
                return data
            failure = {"code": code, "stage": stage, "attempt": attempt, "errors": errs, "log": name}
            self.last["failures"].append(failure)
            self.lg.warn(f"{code}: {label} attempt {attempt}: " + " | ".join(errs[:3]), stage=stage,
                         analysis=record["analysis"], attempt=attempt, code=code, errors=errs)
            if code == "E_CONTEXT_LENGTH":
                raise StageError(code, errs[0])
            if code == "E_INFRA":
                if attempt < 3:
                    time.sleep(3)
                continue
            if attempt == 3 and stage in ("stimulus", "measure"):
                repaired = self.recover_stage(stage, data, record["response"], check, code, scope, overrides)
                if repaired is not None:
                    return repaired
            hint = handoff.retry_hint(self.run, stage, scope, self.ctx)
            repair = ("Correct this output: " + " | ".join(errs[:4]) + "\n" + hint)[:FEEDBACK_LIMIT]
        raise StageError(code, f"{label} did not produce valid output in 3 attempts. " + " | ".join(errs[:3]))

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
        agent_mode = str((self.ctx.get("rag") or {}).get("detdecks")) in ("agent", "sessions")
        if (handoff.improved() or agent_mode) and self.analyses:  # agent mode: the user's selection is the scenario, the model plans the methods
            data = {"tests": [{"id": a["id"], "analysis_id": a["id"], "purpose": a.get("label", a["id"]), "connections": {}, "sweep": a.get("params", {}),
                               "metrics": a.get("metrics", [])} for a in self.analyses.values()], "order": list(self.analyses)}
            handoff.save_stage(self.run, "scenario", data, "script")
            self.lg.info(f"scenario (script): {len(data['tests'])} tests: " + ", ".join(self.analyses))
            return data

        def check(d):
            t = d.get("tests")
            if not isinstance(t, list) or not t:
                return ["tests must not be empty"]
            if any(not isinstance(x, dict) or not isinstance(x.get("id"), str) or not x["id"].strip() for x in t):
                return ["each scenario test requires a nonempty string id"]
            tests = [safe(x["id"]) for x in t]
            if len(tests) != len(set(tests)):
                return ["test IDs must be unique, including after conversion to filenames"]
            present = {x.get("analysis_id") for x in t}
            return [f"analysis_id {aid!r} must be present exactly in the selected analyses" for aid in ids ^ present]
        data = self.call_stage("scenario", check)
        handoff.save_stage(self.run, "scenario", data, self.model_for("scenario"))
        self.lg.info(f"scenario done: {len(data['tests'])} tests: " + ", ".join(str(t.get("id")) for t in data["tests"]))
        return data

    def assemble(self, test_id, tb, meas):
        src = (self.run / "circuit.sp").read_text()
        try:   # library lines, extra libs (e.g. SAED90 BJT_12) and the explicit nominal temperature (R4) all come from the technology record
            dirs = [Path(self.job.get("circuit", {}).get("path") or "").parent, self.run]
            header = techmod.deck_header(self.tech_rec, self.corner, src, self.tech.get("pdk") or None, temp=self.user_temp(), user_dirs=dirs)
            _, msgs, user_files = techmod.apply_user_cards(self.tech_rec, techmod.lib_lines(self.tech_rec, self.corner, self.tech.get("pdk") or None), src, dirs, self.corner)
        except techmod.TechError as e:
            raise RuntimeError(str(e))
        if msgs and not getattr(self, "_user_card_logged", False):
            self._user_card_logged = True
            for m in msgs:
                self.lg.info(m, stage="testbench")
        dut = extract_dut(src, self.circ["subckt"], drop=user_files)
        tb = re.sub(r"(?im)^\s*\.(end|lib|inc|include|meas|measure|temp)\b.*$", "", tb)
        from deckformat import render_deck
        rendered = render_deck(test_id, self.corner, header, dut, tb, meas,
                               pin_order=self.circ.get('ports'), pin_roles=(self.card or {}).get('roles'),
                               provenance={'run': self.run.name, 'analysis': test_id,
                                           'source details': 'See candidate result.json for stimulus and measurement provenance'})
        self._last_rendered = rendered
        return rendered.text

    def copy_includes(self, workdir):
        src_dir = Path(self.job.get("circuit", {}).get("path") or "").parent
        for inc in re.findall(r"(?im)^\s*\.inc(?:lude)?\s+['\"]?([^'\"\s]+)", (self.run / "circuit.sp").read_text()):
            f = src_dir / inc
            if f.exists():
                shutil.copy(f, workdir / Path(inc).name)
            elif not (workdir / inc).exists():
                self.lg.warn(f"include file not found: {inc}")

    def drafts(self, scope=None):
        if scope:
            return rag.drafts(scope.context(self.ctx), handoff.load_stage(self.run, "spec"),
                              scope.scenario(handoff.load_stage(self.run, "scenario")))
        if not hasattr(self, "_dr"):
            self._dr = rag.drafts(self.ctx, handoff.load_stage(self.run, "spec"), handoff.load_stage(self.run, "scenario"))
        return self._dr

    def recover_stage(self, stage, data, text, check, code, scope, overrides):
        if not scope:
            if stage != "stimulus" or (self.card or {}).get("id") != "DA90":
                return None
            if code == "E_JSON_CUT" and handoff.v4_active(self.ctx):
                return self.recover_truncated_stimulus(text, check)
            if isinstance(data, dict) and isinstance(data.get("testbenches"), list):
                return self.recover_stimulus_entries(data["testbenches"], check)
            return None
        if not handoff.improved() or code == "E_REPEAT_LOOP":
            return None

        from analysis_scope import LIST_KEYS

        key = LIST_KEYS[stage]
        entries = data.get(key) if isinstance(data, dict) else None
        if not isinstance(entries, list):
            entries = []
            # Recover only complete JSON objects. A closing brace invented after truncation can hide a cut deck.
            array = re.search(r'"' + key + r'"\s*:\s*\[', text or "")
            if array:
                tail = text[array.end():].lstrip()
                decoder = json.JSONDecoder(strict=False)
                while tail.startswith("{"):
                    try:
                        entry, end = decoder.raw_decode(tail)
                    except ValueError:
                        break
                    entries.append(entry)
                    tail = tail[end:].lstrip()
                    if not tail.startswith(","):
                        break
                    tail = tail[1:].lstrip()
        draft_key = "draft_" + key
        drafts = self.drafts(scope)[draft_key]
        out, filled = [], []
        for tid in scope.test_ids:
            one = AnalysisScope(scope.analysis_id, (tid,), scope.requested_metrics)
            own = [x for x in entries if isinstance(x, dict) and x.get("test_id") == tid]
            part = self.post(stage, {key: own}, scope=one)
            if handoff.validate(stage, part, one) or check(part, scope=one):
                part = {key: [dict(x) for x in drafts if x["test_id"] == tid]}
                if stage == "measure":
                    for entry in part[key]:
                        entry.setdefault("expect", {"min": -1e12, "max": 1e12, "unit": ""})
                if handoff.validate(stage, part, one) or check(part, scope=one):
                    return None
                filled.append(tid)
            out.extend(part[key])
        self.filled[stage] = filled
        for tid in filled:
            self.lg.warn(f"{tid}: recovered {stage} from script draft after {code}", stage=stage, test=tid, code=code,
                         source="draft_stimulus" if stage == "stimulus" else "draft_measure")
        return {key: out}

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

    def post(self, stage, d, scope=None):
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
            if scope:
                return d
            have = {x.get("test_id") for x in tbs}
            for t in self.drafts()["draft_testbenches"]:
                if t["test_id"] not in have:
                    tbs.append(dict(t))
                    self.filled.setdefault("stimulus", []).append(t["test_id"])
                    self.lg.warn(f"stimulus: testbench '{t['test_id']}' was missing from the model output; completed from the script draft")
            d["testbenches"] = tbs
        if stage == "measure" and isinstance(d.get("measurements"), list):
            if scope:
                self.filled["measure"] = []
                return d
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

    def run_tests(self, ci, stim, meas, *, scope=None, allow_fallback=True):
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
            aid = scope.analysis_id if scope else tid
            if detdecks.scripted(det_mode) and aid in detdecks.DET_TESTS:
                det_done.add(aid)
                self.run_det_test(ci, wd, aid, tb.get("netlist_text"), det_mode, metrics, issues, tests)
                continue
            if det_mode == "agent" and tid in detdecks.agent_tests(self.card, det_mode):
                det_done.add(tid)  # planned and measured by the agent loop after this loop
                continue
            statements = by_test.get(tid)
            if not statements:
                issues.append(f"{tid}: no measurement statements")
                continue
            text = self.assemble(tid, tb["netlist_text"], "\n".join(statements))
            (wd / f"{tid}.sp").write_text(text)
            from deckformat import diagnose_deck
            findings = diagnose_deck(self._last_rendered, deck_path=str(wd / f"{tid}.sp"))
            atomic_json(wd / f"{tid}.diagnostics.json", {'source_map': self._last_rendered.source_map, 'findings': findings})
            r = sim.run_hspice(wd, f"{tid}.sp")
            self.lg.sim_output(f"cand{ci}_{tid}", r["stdout"])
            prob = sim.lis_problems(wd, tid)
            listing = wd / f"{tid}.lis"
            if "Unable to checkout" in r["stdout"] or (listing.exists() and "Unable to checkout" in listing.read_text(errors="replace")):
                raise LicenseError("HSPICE could not get a license (Unable to checkout). Check the VPN connection.")
            vals, failed = sim.read_measures(wd, tid, with_failed=True)
            self.lg.info(f"HSPICE {tid}: rc={r['rc']} {r['ms']} ms, measures={len(vals)}, errors={len(prob['errors'])}  {prob['license']}",
                         test=tid, ms=r["ms"], measures=vals, errors=prob["errors"])
            used_fallback = False
            missing = scope.missing_metrics(tid, vals) if scope else []
            reasons = [*prob["errors"], *missing]
            if failed:
                reasons.append("failed .meas: " + ", ".join(failed))
            if not vals:
                reasons.append("no measures")
            if reasons and allow_fallback and handoff.improved():
                fb = self.fallback(wd, tid)
                if fb:
                    reasons.extend(w for w in prob["warnings"] if re.search(r"undefined|ignored|omitted", w, re.I))
                    self.lg.warn(f"{tid}: draft_fallback selected: " + " | ".join(reasons),
                                 test=tid, source="draft_fallback", reasons=reasons)
                    vals, prob, used_fallback, failed = fb[0], fb[1], True, []
                    missing = scope.missing_metrics(tid, vals) if scope else []
            for w in prob["warnings"][:3]:
                self.lg.warn(f"{tid}: {w}")
            if failed:
                issues.append(f"{tid}: measure(s) failed in HSPICE (no value): " + ", ".join(failed))
            if prob["errors"]:
                issues.append(f"{tid}: simulation error: " + " | ".join(prob["errors"][:3]))
            elif not vals:
                issues.append(f"{tid}: no measurement produced (.meas statements gave no result)")
            issues.extend(missing)
            metrics.update(vals)
            if det_mode == "recipes" and tid in detdecks.DET_TESTS and vals and not used_fallback and not prob["errors"]:
                slots = detdecks.slots_from_model(tb.get("netlist_text"), tid, self.card)[0]
                self.phys += [f"{tid}: {p}" for p in detdecks.validate(tid, vals, slots)]
            filled = {k: {safe(x) for x in v} for k, v in self.filled.items()}
            fs, fm = tid in filled.get("stimulus", set()), tid in filled.get("measure", set())
            src = "draft_fallback" if used_fallback else ("draft_filled" if fs and fm else "draft_stimulus" if fs else "draft_measure" if fm else "model")
            tests[tid] = {"measures": vals, "errors": list(prob["errors"]) + missing + (["failed .meas: " + ", ".join(failed)] if failed else []) + (["no measures"] if not vals else []),
                          "warnings": prob["warnings"], "ms": r["ms"], "fallback": used_fallback, "source": src,
                          "stimulus_source": "draft_fallback" if used_fallback else "draft_stimulus" if fs else "model",
                          "measurement_source": "draft_fallback" if used_fallback else "draft_measure" if fm else "model",
                          "recovery_reasons": reasons if used_fallback else []}
        if not scope and detdecks.scripted(det_mode):  # tests the model left out are still built by the script skeleton
            for tid in detdecks.DET_TESTS:
                if tid in self.analyses and tid not in det_done:
                    self.run_det_test(ci, wd, tid, None, det_mode, metrics, issues, tests)
        if not scope and det_mode == "agent":
            self.run_agent_tests(ci, wd, metrics, issues, tests)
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

    def run_agent_tests(self, ci, wd, metrics, issues, tests):
        """cmrr / psrr / tran_slew / offset by the agent loop (engine/agent.py): the model chooses method and parameters, the script builds,
        simulates, validates (physics + textbook) and feeds the observation back. The result of a candidate is computed once and cached."""
        import agent
        import detdecks
        ids = [t for t in detdecks.agent_tests(self.card, "agent") if t in self.analyses]
        if not ids:
            return
        cache = self.__dict__.setdefault("_agent_cache", {})
        if ci not in cache:
            identity = {**self.checkpoint_inputs(), "candidate": ci, "model": self.model_for("stimulus"), "owner": "agent"}
            checkpoints = {tid: AnalysisCheckpoint(self.run / "stages" / f"cand{ci}" / (tid + "_agent"), identity) for tid in ids}
            completed = {}
            for tid, checkpoint in checkpoints.items():
                saved = checkpoint.read("result")
                if saved and saved.get("artifacts") and all(file_digest(self.run / f) == sha for f, sha in saved['artifacts'].items()):
                    completed[tid] = saved['result']
                    self.lg.info(f"candidate {ci} {tid}: resumed completed agent analysis", test=tid, resumed=True)
            pending = [tid for tid in ids if tid not in completed]
            def save_agent_result(tid, result):
                if result['final']['problems']:
                    return
                files = {str(p.relative_to(self.run)): file_digest(p) for p in wd.glob(tid + '_*')
                         if p.is_file() and p.suffix in ('.sp', '.lis', '.ma0', '.mt0', '.ms0')}
                checkpoints[tid].write('result', {'result': result, 'artifacts': files})
            self._agent_result_callback = save_agent_result
            try:
                produced = agent.Agent(self).run(ci, wd, pending, self.model_for("stimulus")) if pending else {}
            finally:
                del self._agent_result_callback
            cache[ci] = None if produced is None else {**completed, **produced}
        out = cache[ci]
        if out is None:  # methods not applicable to this card: the script skeleton with defaults takes over
            for tid in ids:
                if tid in detdecks.DET_TESTS:
                    self.run_det_test(ci, wd, tid, None, "defaults", metrics, issues, tests)
            return
        self.collect_agent_results(out, metrics, issues, tests)

    def collect_agent_results(self, out, metrics, issues, tests):
        import agent
        for tid, R in out.items():
            fin = R["final"]
            vals, probs = fin["vals"], fin["problems"]
            hard = [p for p in probs if re.search(r"HSPICE error|measurement missing|failed \.meas|no measurement", p)]
            na = fin["obs"].get("not_applied")   # v5.8 WP1: no number, no failure, the reason
            if na:
                self.lg.warn(f"{tid}: {na}", test=tid)
                tests[tid] = {"measures": {}, "errors": [], "not_applied": na, "fallback": False, "source": R["source"], "plan": R["plan"], "rounds": R["rounds"],
                              "history": R["history"], "textbook": None, "warnings": [], "obs": {}}
                continue
            unm = fin["obs"].get("slew_unmeasurable") if tid == "tran_slew" else None   # M-23: status N, no value, no failure
            if unm:
                self.lg.warn(f"{tid}: {unm['reason']}", test=tid)
                tests[tid] = {"measures": {}, "errors": [], "unmeasurable": unm, "fallback": False, "source": R["source"], "plan": R["plan"], "rounds": R["rounds"],
                              "history": R["history"], "textbook": None, "warnings": [], "obs": {k: fin["obs"][k] for k in DIAG_OBS_KEYS if fin["obs"].get(k) is not None}}
                continue
            if not hard:
                metrics.update({k: vals[k] for k in agent.METRIC[tid] if k in vals})
                metrics.update({k: vals[k] for k in ("power_bias_ext", "power_total") if tid == "power_area" and k in vals})
            if hard:
                issues.append(f"{tid}: agent result unusable: " + " | ".join(hard[:2]))
            elif probs:
                self.lg.warn(f"{tid}: {R['source']} result kept with open findings: " + " | ".join(probs[:2]), test=tid, source=R["source"])
            pm_warn = None
            if tid == "tran_slew":   # M-109: warning only, never PASS/FAIL
                import methods
                pm = ((out.get("ac_loop") or {}).get("final") or {}).get("vals", {}).get("phase_margin")
                pm_warn = methods.pm_slew_warning(pm, fin["obs"].get("osc_checked"))
                if pm_warn:
                    self.lg.warn(f"{tid}: {pm_warn}", test=tid)
            tests[tid] = {"measures": vals, "errors": probs, "fallback": False, "source": R["source"], "plan": R["plan"], "rounds": R["rounds"],
                          "history": R["history"], "textbook": fin["obs"].get("textbook"),
                          "warnings": ([fin["obs"]["scale_warning"]] if fin["obs"].get("scale_warning") else []) + list(fin["obs"].get("margin_warn_100mV") or []) + list(fin["obs"].get("margin_relaxed") or []) + list(fin["obs"].get("margin_step_warn") or []) + ([fin["obs"]["slew_note"]] if fin["obs"].get("slew_note") else []) + ([pm_warn] if pm_warn else []),
                          "obs": {k: fin["obs"][k] for k in DIAG_OBS_KEYS if fin["obs"].get(k) is not None}}   # evidence for engine/diagnose.py
            if fin["obs"].get("psrr_vss_reason"):   # v5.7 WP06: psrr_vss_db is null, with the reason
                tests[tid]["psrr_vss"] = {"psrr_vss_db": None, "reason": fin["obs"]["psrr_vss_reason"]}
            if fin["obs"].get("sr_bench"):   # v5.7 L2: option sr_bench_step
                tests[tid]["sr_bench"] = fin["obs"]["sr_bench"]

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
            if k in SYSTEMATIC_METRICS:   # R4: informational (shown in the report with its label), not a pass/fail rule
                continue
            if lo_hi and not (lo_hi[0] <= v <= lo_hi[1]):
                bad.append(f"{k}={v:g} is outside the plausible range {lo_hi}")
        if not metrics:
            bad.append("no measurements at all")
        bad += list(getattr(self, "phys", []))  # physical validators of engine/detdecks.py (mode "recipes")
        return bad

    def prune_implausible(self, metrics):
        """v5.2: remove the metrics outside RULES that may be dropped alone (not WHOLE_RUN_METRICS, not SYSTEMATIC_METRICS) from `metrics` in place.
        Returns {metric: reason} for the removed ones (reported as "not measured: <reason>")."""
        rej = {}
        for k, v in list(metrics.items()):
            lo_hi = RULES.get(k)
            if not lo_hi or k in WHOLE_RUN_METRICS or k in SYSTEMATIC_METRICS or lo_hi[0] <= v <= lo_hi[1]:
                continue
            why = f"{k} = {v:g} is outside the plausible range {lo_hi[0]:g} .. {lo_hi[1]:g}"
            if k == "phase_margin" and v <= 0:
                why = f"phase margin {v:.1f} deg is not positive: the open loop is unstable in unity feedback (Razavi 2e Sec. 10.3 p.418); with three or more stages a negative PM alone does not prove instability (Razavi 2e Sec. 10.8.1 p.439)"
            rej[k] = why
            metrics.pop(k)
            self.lg.warn(f"metric {k} not measured: {why}; the other metrics are kept", code="W_METRIC_REJECTED")
        return rej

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

    def check_stimulus(self, d, scope=None):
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
            aid = scope.analysis_id if scope else t
            if self.det_skips(aid):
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
                check_follower = aid == "tran_slew" and self.card.get("id") == "DA90"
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
                if aid in ("cmrr", "psrr") and "vout" in [q.lower() for q in self.card["pins"]]:
                    oi = [q.lower() for q in self.card["pins"]].index("vout")
                    outs = {m.group(1).lower().split()[oi] for m in re.finditer(
                        r"(?im)^\s*x\w*\s+(.*?)\s+" + re.escape(self.circ["subckt"]) + r"\s*$", n)
                        if len(m.group(1).split()) == npin}
                    if len(outs) < 2:
                        errs.append(f"{t}: the two DUT copies share one output node. Copy 1 ({'common-mode input' if aid == 'cmrr' else 'own supply vddn with ac 1'}) "
                                    "drives vout, copy 2 (balanced +0.5/-0.5 differential) drives vout2; each copy has its own CL.")
                    if aid == "cmrr" and not re.search(r"(?im)^\s*v\S+\s+\S+\s+0\s+(?:dc\s+)?\S+\s+ac\s+1\b", n):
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
            if "psrr" in str(aid).lower():
                vp = next((p for p in self.circ.get("ports", []) if self.role_of(p) == "supply_pos"), None)
                # with a card, twin DUT copies may use their own rail node (vddp, vddn ...)
                if vp and not re.search(r"(?im)^\s*v\w+\s+" + re.escape(vp) + (r"\w*" if self.card else "") + r"\s+\S+\s.*\bac\b", n):
                    errs.append(f"{t}: for PSRR the supply source needs 'AC 1' (e.g. Vdd {vp} 0 1.2 AC 1)")
        return errs

    def check_measure(self, d, scope=None):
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
            aid = scope.analysis_id if scope else x.get("test_id")
            if self.det_skips(aid):
                continue
            if aid == "tran_slew" and re.search(r"\b(?:max|min)\s+deriv(?:ative)?\s*\(", st, re.I):
                errs.append("tran_slew: invalid peak derivative syntax. Measure the peak capacitor current divided by its capacitance using MAX PAR, with the actual stimulus element names and rising-edge window.")
            if aid == "tran_slew":
                for line in st.splitlines():
                    if re.match(r"\s*\.meas(?:ure)?\s+tran\s+slewrate\s", line, re.I) and re.search(
                        r"(?:\*\s*(?:1(?:\.0*)?e-0?6|1u)|/\s*(?:1(?:\.0*)?e\+?0?6|1meg|1000000))(?=[\s')]|$)", line, re.I
                    ):
                        errs.append("tran_slew: return peak dV/dt in V/s (sensor current divided by capacitance in F). Remove the V/us scale factor; the report converts units.")
            if not re.match(r"\s*\.meas", st, re.I):
                errs.append(f"{x.get('test_id')}: statement must start with '.meas'")
            if "{" in st or "context." in st:
                errs.append(f"{x.get('test_id')}: placeholder found; write literal numbers/node names")
        if getattr(self, 'cur_stim', None):
            from deckformat import diagnose_deck
            for tb in self.cur_stim.get('testbenches', []):
                tid = tb['test_id']
                statements = '\n'.join(x['statement'] for x in ms if x.get('test_id') == tid)
                if not statements:
                    continue
                self.assemble(tid, tb['netlist_text'], statements)
                for finding in diagnose_deck(self._last_rendered):
                    if finding['severity'] == 'error':
                        errs.append(f"{tid}: {finding['code']} line {finding['line']}: {finding['message']}")
        slew_tests = (scope.test_ids if scope.analysis_id == "tran_slew" else ()) if scope else (
            ("tran_slew",) if any(x.get("test_id") == "tran_slew" for x in ms) else ()
        )
        if self.card and self.card.get("tail_mirror_ua") and not self.det_skips("tran_slew") and slew_tests:
            peak = re.compile(r"\.meas(?:ure)?\s+tran\s+slewrate\s+max\s+par\(\s*'\s*i\(vder\)\s*/\s*([.\w+-]+)\s*'\s*\)"
                              r"\s+from\s*=\s*([.\w+-]+)\s+to\s*=\s*([.\w+-]+)", re.I)
            for tid in slew_tests:
                lines = [line.strip() for x in ms if x.get("test_id") == tid
                         for line in str(x.get("statement", "")).replace("\\n", "\n").splitlines() if line.strip()]
                matches = [peak.fullmatch(line) for line in lines]
                matches = [m for m in matches if m]
                if len(matches) != 1 or not all(parse_number(v) is not None and math.isclose(parse_number(v), expected)
                                                for v, expected in zip(matches[0].groups(), (1e-15, 20e-9, 100e-9))):
                    errs.append(f"{tid}: V5 reference requires .meas tran slewrate max par('i(vder)/1e-15') from=20n to=100n (V/s).")
        return errs

    def checkpoint_inputs(self):
        """Shared generation and simulation inputs for the candidate's analysis checkpoints."""
        if hasattr(self, "_checkpoint_inputs"):
            return self._checkpoint_inputs
        source_dir = Path(__file__).resolve().parent
        circuit = self.run / "circuit.sp"
        text = circuit.read_text()
        original_dir = Path(self.job.get("circuit", {}).get("path") or "").parent
        includes = re.findall(r"(?im)^\s*\.inc(?:lude)?\s+['\"]?([^'\"\s]+)", text)
        library = (techmod.lib_files(self.tech_rec, self.corner, self.tech.get("pdk") or None) or [""])[0]
        simulator = shutil.which("hspice", path=sim.hspice_env().get("PATH"))
        simulator_stat = Path(simulator).stat() if simulator else None
        self._checkpoint_inputs = {
            "circuit_sha256": file_digest(circuit),
            "includes": {inc: file_digest(original_dir / inc) for inc in includes},
            "card_sha256": digest(self.card), "pin_mapping_sha256": digest(self.job.get("pin_map")),
            "technology": self.tech, "corner": self.corner, "mode": handoff.rag_cfg(self.ctx),
            "code": {p.name: file_digest(p) for p in sorted(source_dir.glob("*.py"))},
            "engine_config_sha256": file_digest(sim.ENV_SH),
            "pdk_library_sha256": file_digest(library) if library else None,
            "simulator": {"path": simulator, "size": simulator_stat.st_size, "mtime_ns": simulator_stat.st_mtime_ns} if simulator_stat else None,
            "llm_settings": self.ctx.get("llm"), "llm_endpoint": self.url,
            "llm_timeout": os.environ.get("TMAGE_LLM_TIMEOUT", "600"), "improved": handoff.improved(),
        }
        return self._checkpoint_inputs

    def analysis_artifacts(self, ci, tests):
        work = self.run / "work" / f"cand{ci}"
        files = {}
        for tid, test in tests.items():
            name = tid + "_taslak" if test.get("fallback") else tid
            for ext in ("sp", "lis", "ma0", "mt0", "ms0"):
                path = work / f"{name}.{ext}"
                if path.is_file():
                    files[str(path.relative_to(self.run))] = file_digest(path)
        return files

    def checkpoint_stage(self, checkpoint, stage, ci, scope, temp, attempt, feedback, base, overrides=None):
        identity = digest({"messages": base, "feedback": feedback, "attempt": attempt})
        saved = checkpoint.read(stage)
        if not saved or saved.get("request") != identity or "data" not in saved:
            check = self.check_stimulus if stage == "stimulus" else self.check_measure
            messages = [{"role": "user", "content": feedback}] if feedback else None
            try:
                data = self.call_stage(stage, check, overrides=overrides, feedback=messages, temperature=temp,
                                       tag=f"_c{ci}_{safe(scope.analysis_id)}_a{attempt}", scope=scope, messages=base)
            except StageError:
                checkpoint.write(stage, {"request": identity, "model": self.model_for(stage), "failure": self.last})
                raise
            saved = {"request": identity, "model": self.model_for(stage), "data": data,
                     "filled": self.filled.get(stage, []), "stats": self.last}
            checkpoint.write(stage, saved)
        self.filled[stage] = saved["filled"]
        return saved

    def raw_analysis(self, ci, scope, temp, *, slots=False):
        self.filled = {}
        aid = scope.analysis_id
        stim = {"testbenches": []}
        meas = {"measurements": []}
        bases = {stage: handoff.build_messages(self.run, stage, {"stimulus": stim}, scope=scope, context=self.ctx)
                 for stage in ("stimulus", "measure")}
        checkpoint = AnalysisCheckpoint(self.run / "stages" / f"cand{ci}" / safe(aid), {
            **self.checkpoint_inputs(), "candidate": ci, "analysis": aid, "test_ids": scope.test_ids,
            "temperature": temp, "stimulus_model": self.model_for("stimulus"),
            "measure_model": None if slots else self.model_for("measure"),
            "prompts": {stage: digest(base) for stage, base in bases.items()},
        })
        previous = checkpoint.read("result")
        if previous and previous.get("artifacts") and not previous["issues"] and not previous["rules"] and all(
            file_digest(self.run / file) == sha for file, sha in previous["artifacts"].items()
        ):
            self.lg.info(f"candidate {ci} {aid}: resumed completed analysis", test=aid, candidate=ci, resumed=True)
            return {**previous, "resumed": True}
        state = checkpoint.read("state") if previous is None else None
        state = state or {"attempt": 1, "stim_attempt": 1, "stim_feedback": "", "measure_feedback": "", "history": []}
        history = state["history"]
        fail = None
        for attempt in range(state["attempt"], 4):
            metrics, issues, tests, bad = {}, [], {}, []
            stage_records = {}
            try:
                stimulus = self.checkpoint_stage(checkpoint, "stimulus", ci, scope, temp, state["stim_attempt"],
                                                 state["stim_feedback"], bases["stimulus"])
                stim = stimulus["data"]
                self.cur_stim = stim
                stage_records["stimulus"] = stimulus["stats"]
                if not slots:
                    overrides = {"stimulus": stim}
                    base = handoff.build_messages(self.run, "measure", overrides, scope=scope, context=self.ctx)
                    measurement = self.checkpoint_stage(checkpoint, "measure", ci, scope, temp, attempt,
                                                        state["measure_feedback"], base, overrides)
                    meas = measurement["data"]
                    stage_records["measure"] = measurement["stats"]
            except StageError as exc:
                fail = exc.code
                history.append({"attempt": attempt, "stage_failure": self.last, "issues": [str(exc)]})
                if not slots:
                    issues.append(str(exc))
                    break
            if slots and not stim["testbenches"]:
                # A missing optional slot proposal can use the same script defaults as a rejected proposal.
                sim_stim = {"testbenches": [{"test_id": scope.test_ids[0], "netlist_text": None}]}
            else:
                sim_stim = stim
            metrics, issues, tests = self.run_tests(ci, sim_stim, meas, scope=scope, allow_fallback=attempt == 3)
            bad = self.rules_check(metrics) if not issues else []
            history.append({"attempt": attempt, "stages": stage_records, "issues": issues + bad})
            if not issues and not bad:
                break
            fail = "E_SIMULATION" if issues else "E_SANITY"
            self.lg.warn(f"candidate {ci} {aid} attempt {attempt} failed: " + " | ".join(issues + bad),
                         test=aid, attempt=attempt, candidate=ci, code=fail)
            if slots or attempt == 3:
                break
            detail = " | ".join((issues + bad)[:4])[:850]
            state.update(attempt=attempt + 1, measure_feedback=f"The last simulation of {aid} reported {detail}. Fix its measurements.")
            if bad or any("simulation error" in issue for issue in issues):
                state.update(stim_attempt=attempt + 1, stim_feedback=f"The last simulation of {aid} reported {detail}. Fix its testbench.")
            checkpoint.write("state", state)
        result = {"analysis_id": aid, "test_ids": list(scope.test_ids), "metrics": metrics, "issues": issues, "rules": bad,
                  "tests": tests, "attempts": attempt, "history": history, "failure_code": fail,
                  "stimulus": stim, "measure": meas, "filled": dict(self.filled), "artifacts": self.analysis_artifacts(ci, tests)}
        checkpoint.write("result", result)
        return result

    def candidate(self, ci):
        import detdecks

        mode = detdecks.mode_of(self.ctx) if detdecks.agent_ok(self.card) else "off"
        owned = set(detdecks.agent_tests(self.card, mode)) if mode in ("agent", "defaults") else set()
        scenario = handoff.load_stage(self.run, "scenario") or {}
        by_analysis = {}
        for test in scenario.get("tests", []):
            by_analysis.setdefault(test["analysis_id"], []).append(test["id"])
        temp = 0.2 + 0.25 * ci
        out = {"candidate": ci, "metrics": {}, "issues": [], "tests": {}, "attempts": 1, "filled": {},
               "stimulus": {"testbenches": []}, "measure": {"measurements": []}, "analyses": {}, "rejected": {}}
        for aid, analysis in self.analyses.items():
            if aid in owned:
                continue
            tid = tuple(by_analysis.get(aid, ()))
            if not tid:
                out["issues"].append(f"{aid}: scenario has no test for the selected analysis")
                continue
            scope = AnalysisScope(aid, tid, tuple(analysis.get("metrics", [])))
            raw = self.raw_analysis(ci, scope, temp, slots=mode == "slots" and aid in detdecks.DET_TESTS)
            out["analyses"][aid] = {k: raw[k] for k in ("test_ids", "attempts", "issues", "rules", "failure_code", "history", "artifacts")}
            out["analyses"][aid]["resumed"] = raw.get("resumed", False)
            out["metrics"].update(raw["metrics"])
            out["issues"].extend(raw["issues"] + raw["rules"])
            out["tests"].update(raw["tests"])
            out["attempts"] = max(out["attempts"], raw["attempts"])
            out["stimulus"]["testbenches"].extend(raw["stimulus"]["testbenches"])
            out["measure"]["measurements"].extend(raw["measure"]["measurements"])
            for stage, ids in raw["filled"].items():
                out["filled"].setdefault(stage, []).extend(ids)
        if owned & self.analyses.keys():
            self.filled = {}
            vals, issues, tests = self.run_tests(ci, {"testbenches": []}, {"measurements": []})
            out["metrics"].update(vals)
            out["issues"].extend(issues)
            if not issues:
                rej = self.prune_implausible(vals)
                for k in rej:
                    out["metrics"].pop(k, None)
                out["rejected"].update(rej)
                out["issues"].extend(self.rules_check(vals))
            out["tests"].update(tests)
        metrics = out["metrics"]
        if "cmrr" not in metrics and "gain" in metrics and "gaincm" in metrics:
            metrics["cmrr"] = metrics["gain"] - metrics["gaincm"]
        if not out["issues"]:
            out["issues"].extend(self.rules_check(metrics))
        out["rules_passed"] = not out["issues"]
        import extras
        if extras.enabled(self):   # v5.3: noise and output swing of op-amps, script-measured, never stops the run (extras.run_all catches everything but the licence error)
            wd = self.run / "work" / f"cand{ci}"
            wd.mkdir(parents=True, exist_ok=True)
            out["extras"] = extras.run_all(self, ci, wd, out["tests"])
        elif extras.switched_on(self) and self.card:   # v5.8 (WP10): loop_* in every report
            wd = self.run / "work" / f"cand{ci}"
            wd.mkdir(parents=True, exist_ok=True)
            out["extras"] = extras.run_loop(self, ci, wd, out["tests"])
        import moreana
        asked = moreana.requested(self)
        for n in (x for x in asked if x in moreana.EXTRA_NAMES and x not in (out.get("extras") or {})):   # v5.9a: noise / swing asked for by name
            wd = self.run / "work" / f"cand{ci}"
            wd.mkdir(parents=True, exist_ok=True)
            out.setdefault("extras", {})[n] = extras.run_one(self, n, wd, out["tests"])
        names = [x for x in asked if x in moreana.NAMES]
        if names:   # v5.9a: additional analyses, only on request (off by default), informational, never stop a run
            wd = self.run / "work" / f"cand{ci}"
            wd.mkdir(parents=True, exist_ok=True)
            out["more"] = moreana.run_all(self, ci, wd, out["tests"], names)
        return out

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
            out.append({"name": "Input offset", "ok": True, "info": True,   # R4: a systematic offset says nothing about the random offset: informational
                        "detail": f"|vos| = {abs(m['vos']) * 1e3:.3g} mV, {provenance.SYSTEMATIC_LABEL}; information only, not graded (limit {lim:g} mV would apply to the random offset)"})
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
        if (self.card or {}).get("unsaturated_warning"):
            flags.append("WARNING: the user accepted a design in which no VCM saturates every signal-path MOSFET: " + self.card["unsaturated_warning"]
                         + ". Measurements are at the best VCM with at least one device outside saturation; treat them as indicative (A&H 2e Sec. 5.2 p.186: ICMR needs every device saturated).")
        u = (self.card or {}).get("topology_unidentified")
        if u:   # v5.9 general path
            flags.append("TOPOLOGY NOT IDENTIFIED. Measured because: %s. Withheld: %s." % ("; ".join(u["reason"]), "; ".join(u["withheld"])))
        if (self.card or {}).get("vcm_unsaturated_warning"):   # M-142
            flags.append("WARNING: " + self.card["vcm_unsaturated_warning"] + ". The measurements are at that VCM and are indicative only (A&H 2e Sec. 5.2 p.186: ICMR needs every device saturated).")
        if len(cands) == 1:
            flags.append("Single candidate: no voting (N=1). Low confidence, no cross-check beyond the sanity rules.")
        elif groups and len(groups[0]) * 2 <= len(cands):
            flags.append(f"No majority: largest cluster {len(groups[0])}/{len(cands)}.")
        data = {"runs": [{"candidate": c["candidate"], "metrics": c["metrics"], "rules_passed": c["rules_passed"], "issues": c["issues"]} for c in cands],
                "clusters": [[c["candidate"] for c in g] for g in groups], "winner": winner, "flags": flags,
                "rejected": next((c.get("rejected") or {} for c in cands if c["candidate"] == winner), {}),
                "spec": self.spec_checks(next((c["metrics"] for c in cands if c["candidate"] == winner), {}))}
        handoff.save_stage(self.run, "verify", data, "script")
        self.lg.info(f"verify: winner={winner}, clusters={data['clusters']}, flags={flags}")
        return data

    def topology_label(self, key="label"):
        """R3: report/log label. A card recognised as two-stage or folded cascode shows that topology, not the job's catalogue entry
        ("DA" from the matrix harness). DA runs and runs without a card are unchanged. Used for the report and the log only, never for decks or prompts."""
        base = self.ctx['topology'].get(key if key == "label" else "id")
        card = self.card or {}
        names = {"tso": ("TSO", "Two-stage Miller OTA (TSO)"), "fco": ("FCO", "Folded-cascode OTA (FCO)"),
                 "sym": ("SYM", "Symmetrical (current-mirror) OTA (SYM)"), "tel": ("TEL", "Telescopic cascode OTA (TEL)")}
        try:
            import topo as T
            ty = (T.classify(card) or {}).get("type") if card else None
        except Exception:
            ty = None
        if card.get("topology_unidentified"):
            return "topology not identified" if key == "label" else "unknown"
        if ty in names:
            return names[ty][1] if key == "label" else names[ty][0]
        if base in (None, "", "None", "none"):   # v5.2: a topology the classifier and the catalogue do not know is said so, not printed as "None"
            if key != "label":
                return "unknown"
            own = str(card.get("topology") or "")   # the card's structural label, e.g. auto:single_stage_OTA_PMOS_input
            return "not recognised as a named type (two-stage Miller, folded-cascode, symmetrical or telescopic OTA)" + (
                "; circuit card: " + own[5:].replace("_", " ") if own.startswith("auto:") else "")
        return base

    def pelgrom_lines(self, metrics):
        """R4: random-mismatch estimate (E18, Pelgrom) as information for the circuits that have one; [] otherwise."""
        try:
            est = json.loads(PELGROM_FILE.read_text())
            e = est["circuits"].get(Path(str(self.circ.get("file") or "")).stem)
        except (OSError, ValueError, KeyError):
            return []
        if not e or not any(k in metrics for k in SYSTEMATIC_METRICS):
            return []
        return ["## Random mismatch estimate (information only)", "",
                f"The CMRR, PSRR and Vos values above are labelled systematic: they contain no device mismatch. Pelgrom estimate for this circuit "
                f"({e['n']} Monte Carlo samples): sigma(Vos) = {e['sigma_vos_mV']:.2f} mV, CMRR median {e['cmrr_median_db']:.1f} dB "
                f"(5-95 %: {e['cmrr_p5_db']:.1f} … {e['cmrr_p95_db']:.1f} dB), against the systematic {e['cmrr_systematic_db']:.1f} dB.",
                f"Assumption: {est['assumption']}.", ""]

    def node_limit_lines(self, win):
        """M-146: the technology record's VGS / VDS limits against the DC operating points the winner's decks already have (tech.node_limit_warnings)."""
        if not win or not self.card or not (self.tech_rec or {}).get("device_limits"):
            return []
        try:
            import timescale
            wd = self.run / "work" / f"cand{win['candidate']}"
            decks = sorted({f for pat in ("*_agent.lis", "*_op.lis", "tran_slew_op_*.lis", "offset_op_vcm.lis") for f in wd.glob(pat)})
            points = [(f.stem, timescale.op_devices(self.card, f.read_text(errors="replace"))) for f in decks]
            out = techmod.node_limit_warnings(self.tech_rec, (self.run / "circuit.sp").read_text(errors="replace"), points,
                                              (self.card.get("auto") or {}).get("devices_swapped_drain_source") or [])
        except Exception as e:   # noqa: BLE001  the check never breaks the report
            self.lg.warn(f"device limit check at the node voltages skipped: {e}")
            return []
        for w in out:
            self.lg.warn(w, stage="verify")
        return out

    def margin_level_lines(self, win):
        """S3d-b: the two saturation-margin levels, the signal devices under each at the card VCM, and the WARN lines of the tests."""
        auto = (self.card or {}).get("auto") or {}
        sig = (((auto.get("bias_saturation") or {}).get("margin_counts") or {}).get("signal")) or {}
        devs = (auto.get("bias_saturation") or {}).get("devices") or {}
        def _lst(names):
            return ", ".join(f"{n} ({devs[n]['margin_mV']:g} mV)" if n in devs and devs[n].get("margin_mV") is not None else n for n in names) or "none"
        b50, b100 = sig.get("below_50mV") or [], sig.get("below_100mV") or []
        warn_only = [n for n in b100 if n not in b50]
        L = ["## Saturation margin levels (signal-path devices)", "", "| Level | Value | Rule | Source | Signal devices below it at the card VCM |", "|---|---|---|---|---|",
             f"| active | 50 mV | below it a test FAILS | no source / empirical | {_lst(b50)} |",
             f"| warning | 100 mV | between 50 and 100 mV information only (WARN line in the run log), never a FAIL | Gray, Hurst, Lewis, Meyer 4e p.483 | {_lst(warn_only)} |", ""]
        mv = auto.get("margin_vcm")
        if mv:
            L += [f"Card VCM search with the active margin: {mv['how']} (best worst-device margin {mv['best_worst_margin_mV']} mV at VCM {mv['best_vcm']} V)." + (f" {mv['question']}." if mv.get("question") else ""), ""]
        if mv and mv.get("how") == "none" and mv.get("best_worst_margin_mV") is not None:
            L += [f"Relaxation (S3d-c): no VCM reaches the active 50 mV for every signal device (best {mv['best_worst_margin_mV']} mV at VCM {mv['best_vcm']} V, card search), "
                  "so a signal device with 0 <= margin < 50 mV is a WARN in the tests instead of a FAIL: it is saturated and the value is measured, but the device should be checked. "
                  "A negative margin still FAILs. A circuit where the card found a VCM with 50 mV keeps the FAIL.", ""]
        ws = sorted({(t, w) for t, x in win["tests"].items() for w in (x.get("warnings") or []) if str(w).startswith(("WARN device", "signal device"))})
        if ws:
            L += [f"- {t}: {w}" for t, w in ws] + [""]
        return L

    # ---------- M-20: user VCM outside the safe range ----------
    def vcm_warning_lines(self):
        """M-20: the VCM warning for the top of report.md, whatever the run outcome ([] when the VCM is the script's or inside the safe range)."""
        if not self.card:
            return []
        import methods as _M
        uw = _M.vcm_user_warning(self.card)
        return ["**Warning (VCM):** " + uw[0], ""] if uw else []

    def vcm_safe_run(self):
        """M-20: the second measurement. Only when the user's VCM is outside the safe range: the six VCM-dependent tests (methods.VCM_DEPENDENT) run once
        more with the script defaults at the script's VCM (methods.safe_vcm, never chosen by the model, no model call, so the LLM and the no-LLM path
        give the same VCM and the same numbers). Result in self.safe_run and work/vcm_safe/result.json; the user's own results are not touched."""
        self.safe_run = None
        import methods as _M, detdecks, agent
        sc = _M.safe_card(self.card) if self.card else None
        if sc is None or not detdecks.agent_ok(self.card) or detdecks.mode_of(self.ctx) != "agent":
            return
        ids = [t for t in detdecks.agent_tests(self.card, "agent") if t in self.analyses and t in _M.VCM_DEPENDENT]
        uw = _M.vcm_user_warning(self.card)
        rec = {"vcm": sc["bias"]["vcm"], "how": _M.safe_vcm(self.card)[1], "source": _M.SAFE_VCM_SRC, "user_vcm": uw[1], "safe_range": [uw[2], uw[3]],
               "tests_planned": ids, "metrics": {}, "issues": [], "tests": {}}
        self.lg.info(f"VCM {uw[1]:g} V is outside the safe range {uw[2]:g}..{uw[3]:g} V: second measurement at the script VCM {rec['vcm']:g} V ({rec['how']})")
        try:
            wd = self.run / "work" / "vcm_safe"
            wd.mkdir(parents=True, exist_ok=True)
            self.copy_includes(wd)
            ag = agent.Agent(self)
            ag.card = sc
            out = ag.run_defaults(wd, ids)
            if out is None:
                rec["issues"].append("methods not applicable to this card")
            else:
                self.collect_agent_results(out, rec["metrics"], rec["issues"], rec["tests"])
        except LicenseError:
            raise
        except Exception as e:   # noqa: BLE001  the second measurement never breaks the run
            rec["error"] = str(e)[:300]
            self.lg.warn(f"second measurement at the safe VCM failed: {e}")
        atomic_json(wd / "result.json", rec)
        self.safe_run = rec

    # ---------- v5.8: VCM sensitivity band (VCM not given: fallback) ----------
    def vcm_band_run(self, win):
        """Only when the script chose the VCM (vcm_source script_icmr_*, i.e. the user gave none): the winner's AC / CMRR / PSRR decks again at VCM +-25 / +-50 mV
        (engine/vcmsrc.py). Result in self.vcm_band and diagnostics.json["vcm_band"]; the main metrics are not touched."""
        self.vcm_band = None
        import detdecks
        if not win or not str((self.card or {}).get("vcm_source", "")).startswith("script_") or not detdecks.agent_ok(self.card) or detdecks.mode_of(self.ctx) != "agent":
            return
        try:
            import vcmsrc
            self.vcm_band = vcmsrc.band(self, self.run / "work" / f"cand{win['candidate']}", win.get("tests") or {})
        except LicenseError:
            raise
        except Exception as e:   # noqa: BLE001  the band never breaks the run
            self.lg.warn(f"VCM sensitivity band failed: {e}")
        if self.vcm_band:
            self.lg.info("VCM not given (fallback), sensitivity band: " + ", ".join(
                f"{k} {m['min']:.4g}..{m['max']:.4g}" + (" (VCM-sensitive)" if m["vcm_sensitive"] else "") for k, m in self.vcm_band["metrics"].items()))

    SAFE_LABEL = {"ac_loop": "AC gain / phase margin", "cmrr": "CMRR", "psrr": "PSRR", "offset": "Offset", "power_area": "Power", "tran_slew": "Slew"}

    @staticmethod
    def _test_value(tid, t):
        """(status, text): status ok (value, no open finding) / bad (a finding or no value); text = the main value with its unit, '' when none."""
        import agent
        m = (t or {}).get("measures") or {}
        errs = (t or {}).get("errors") or []
        if tid == "ac_loop":
            txt = ", ".join(f"{n} {m[k]:.4g}{u}" for k, n, u in (("gain", "gain", " dB"), ("phase_margin", "PM", "°")) if k in m)
        elif tid in ("cmrr", "psrr"):
            txt = f"{m[tid]:.4g} dB" if tid in m else ""
        elif tid == "offset":
            txt = f"{m['vos'] * 1e3:.4g} mV" if "vos" in m else ""
        elif tid == "power_area":
            txt = f"{m['power'] * 1e6:.4g} µW" if "power" in m else ""
            if txt and m.get("power_bias_ext"):
                txt = f"circuit {txt}, external bias {m['power_bias_ext'] * 1e6:.4g} µW, total {m['power_total'] * 1e6:.4g} µW"
        else:
            txt = f"{m['slewrate'] / 1e6:.4g} V/µs" if "slewrate" in m else ""
        return ("ok" if txt and not errs else "bad"), txt

    def vcm_safe_lines(self, ref):
        """M-20: the report section with the second measurement. ref = the user-VCM candidate record (winner, else the first candidate).
        A test counts as measured only when it has a value and no open finding (its own errors list is empty)."""
        sr = getattr(self, "safe_run", None)
        if not sr:
            return []
        uv, sv = sr["user_vcm"], sr["vcm"]
        L = [f"## Measurement at the safe VCM ({sv:.2f} V, chosen by tMAGE)", "",
             f"The user VCM {uv:g} V is outside the safe range ({sr['safe_range'][0]:g}–{sr['safe_range'][1]:g} V). The results above were measured at the user VCM and are the main results; "
             f"the same tests were also run once at the VCM tMAGE would choose ({sv:.2f} V; {sr['how']}). The script chooses this VCM, not the LLM. Source: {sr['source']}.", ""]
        if sr.get("error") or not sr["tests"]:
            return L + [f"The measurement at the safe VCM could not be made: {sr.get('error') or '; '.join(sr['issues']) or 'no test result'}.", ""]
        rt = (ref or {}).get("tests") or {}
        L += ["| Test | User VCM (%g V) | Safe VCM (%.2f V) |" % (uv, sv), "|---|---|---|"]
        lines = []
        cell = lambda s_, t_: t_ if s_ == "ok" else (f"failed the checks ({t_})" if t_ else "not measurable")
        for tid in sr["tests_planned"]:
            us, ut = self._test_value(tid, rt.get(tid))
            ss, st = self._test_value(tid, sr["tests"].get(tid))
            lab = self.SAFE_LABEL.get(tid, tid)
            L.append(f"| {lab} | {cell(us, ut)} | {cell(ss, st)} |")
            ubad = "was not measurable" if not ut else "was measured but failed the checks"
            if us != "ok" and ss == "ok":
                lines.append(f"- {lab} {ubad} at the user VCM ({uv:g} V); at the safe VCM ({sv:.2f} V) it measured {st} and passed the checks.")
            elif us != "ok":
                lines.append(f"- {lab} {ubad} at the user VCM ({uv:g} V); at the safe VCM ({sv:.2f} V) it also failed the checks" + (f" (value {st})." if st else " (not measurable)."))
            elif ss != "ok":
                lines.append(f"- {lab} measured {ut} at the user VCM ({uv:g} V); at the safe VCM ({sv:.2f} V) it failed the checks.")
            else:
                lines.append(f"- {lab}: {ut} at the user VCM ({uv:g} V), {st} at the safe VCM ({sv:.2f} V); both passed the checks.")
        return L + ["", *lines, "", "The numbers at the safe VCM are for information; the main metrics (the Measurements table and `analyses` in diagnostics.json) are at the user VCM and are not mixed. The safe-VCM results are under the `vcm_safe` key in diagnostics.json.", ""]

    def diagnose(self, win, extra_errors=(), write=True):
        """engine/diagnose.py: Diagnosis blocks (failed / warned tests) and Design observations. Optional LLM only when llm.url is set; never raises. -> (diag_lines, obs_lines) or None."""
        try:
            import diagnose
            b = (self.card or {}).get("bias") or {}
            ctx = {"tests": (win or {}).get("tests") or getattr(self, "_vcm_fail_tests", None) or {}, "card": self.card or {}, "run_errors": list(extra_errors), "measured": bool(win),
                   "vcm_safe": getattr(self, "safe_run", None),
                   "vdd": b["vdd"] if b.get("vdd") is not None else techmod.default_vdd(self.tech_rec, None, self.tech.get("vdd"))[0],
                   "vss": b["vss"] if b.get("vss") is not None else techmod.vss_of(self.tech_rec, self.tech.get("vss"))}
            ctx.update(diagnose.scan_run(self.run))
            url = (self.ctx.get("llm") or {}).get("url")
            res = diagnose.analyze(ctx, llm=None)   # docs/67: cause and observation sentences are the script's templates; the LLM writes only the comment fields
            self._diag_res = res
            if write:
                atomic_json(self.run / "diagnosis.json", res)
            n = len(res["diagnoses"])
            self.lg.info(f"diagnosis: {n} block(s), {len(res['observations'])} observation(s), provenance " + ",".join(d["provenance"]["source"] for d in res["diagnoses"]))
            return diagnose.render(res)
        except Exception as e:   # noqa: BLE001  the report must never fail because of the diagnosis
            self.lg.warn(f"diagnosis skipped: {e}")
            return None

    def write_report(self, ver, cands, win, summary, stopped=None):
        """docs/67: report_data.json from the run state, report.md rendered from it; the LLM only adds the comment fields. -> markdown."""
        import report as RP
        import decisions as DC
        import subprocess
        card = self.card or {}
        b = card.get("bias") or {}
        rec = self.tech_rec
        vsrc = card.get("auto", {}).get("vcm_source")
        try:
            ver_s = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(Path(__file__).resolve().parent), capture_output=True, text=True, timeout=5).stdout.strip() or "unknown"
        except Exception:
            ver_s = "unknown"
        decs = []
        dj = self.run / "decisions.json"
        if dj.exists():
            decs = json.loads(dj.read_text()).get("decisions", [])
        picked = {r["decision"]: r for r in decs}
        models = [v for v in self.agents.values() if v]
        tests = (win or {}).get("tests") or {}
        used_llm = bool(decs) or any(str(x.get("source")) == "agent_plan" for x in tests.values())
        smode = self.script_mode()
        meta = {"name": self.job.get("name"), "time": time.strftime("%Y-%m-%d %H:%M:%S"), "version": ver_s, "run": str(self.run),
                "llm": f"{RP.SYSTEM_LABEL} ({smode})" if smode else (f"{models[0]}@{self.url}" if (used_llm and models) else RP.SYSTEM_LABEL), "systematic_label": provenance.SYSTEMATIC_LABEL}
        nocard = "not determined (run stopped)", "the run stopped before the circuit card was built"
        inputs = [{"name": "VDD", "value": f"{b.get('vdd')} V", "source": card.get("vdd_source") or techmod.supply_source(rec, self.tech.get("vdd"))} if b.get("vdd") is not None else {"name": "VDD", "value": nocard[0], "source": nocard[1]},
                  {"name": "VSS", "value": f"{b.get('vss', 0.0)} V", "source": techmod.supply_source(rec, self.tech.get("vss"), "vss")} if b else {"name": "VSS", "value": nocard[0], "source": nocard[1]},
                  {"name": "Temperature", "value": f"{b.get('temp')} °C" if b else nocard[0], "source": ("user" if card.get("temp_source") == "user" else f"PDK default (config/tech/{rec.get('id')}.json temp_nom)") if b else nocard[1]},
                  {"name": "Corner", "value": self.corner, "source": "user (job definition)"}, {"name": "PDK / tech id", "value": f"{self.tech.get('id')} ({self.tech.get('label')})", "source": "user"},
                  {"name": "Simulator", "value": self.tech.get("simulator"), "source": f"PDK default (config/tech/{rec.get('id')}.json)"},
                  {"name": "DUT subcircuit", "value": self.circ.get("subckt"), "source": "user"},
                  {"name": "Pin roles", "value": ", ".join(f"{p}={r}" for p, r in (card.get("roles") or {}).items()) or ", ".join(f"{r}={p}" for r, p in ((self.job.get("pin_map") or {}).get("pins") or {}).items()) or "not determined", "source": "user (pin map)" if (self.job.get("pin_map") or {}).get("pins") else "script (card)"},
                  {"name": "VCM", "value": f"{b.get('vcm')} V" if b.get("vcm") is not None else nocard[0], "source": nocard[1] if not b else RP.vcm_row_source(card, "user" if vsrc == "user" else ("LLM choice (menu %s, verified by the script)" % picked["D5"]["final_id"] if provenance.is_llm_choice(picked.get("D5", {}))
                                                                         else f"script rule (card VCM search: {vsrc})"))}]
        for p, src in (card.get("bias_source") or {}).items():
            v = M_bias_text(card, p)
            dd = picked.get("D2:" + p)
            inputs.append({"name": f"Bias {p}", "value": v, "source": "user" if src == "user" else ("LLM choice (menu %s, verified by the script)" % dd["final_id"] if dd and provenance.is_llm_choice(dd) else "script search")})
        inputs.append({"name": "CL", "value": RP.si(b.get("cl"), "F") if b.get("cl") else (nocard[0] if stopped else "—"), "source": "user (job definition)" if b.get("cl") else (nocard[1] if stopped else "script")})
        d3 = picked.get("D3")
        fv = next((m.get("values") for m in (d3 or {}).get("menu") or [] if m["id"] == (d3 or {}).get("final_id")), None)
        inputs.append({"name": "Slew step levels", "value": f"{fv['vl']} … {fv['vh']} V" if fv else "differential -A..+A (FD bench), in the deck (tran_slew)" if M_fd_notes(card) else ("not applied (run stopped)" if stopped else "script rule; in the deck (tran_slew)"),
                       "source": nocard[1] if stopped else ("LLM choice (menu %s, verified by the script)" % d3["final_id"]) if d3 and provenance.is_llm_choice(d3) else "script rule (methods.fd_slew_step)" if M_fd_notes(card) else "script rule (methods.slew_bounds)"})
        import diagnose as DG
        res = getattr(self, "_diag_res", None) or {"diagnoses": [], "observations": []}
        diag = []
        for g in res["diagnoses"]:
            by = {c["id"]: c for c in g["menu"]}
            top = g["info_cause"] if g.get("info") else by[g.get("script_top1") or g["chosen"]]   # v5.9 P6
            d4 = [r for r in decs if r["decision"].startswith("D4:") and r["decision"].split(":")[1] in g["tests"]]
            diag.append({"title": "Saturation margin (VDS-VDSAT) is thin" if g.get("info") else g["problem_tr"], "tests": g["tests"],
                         "kind": "information" if g.get("info") else {"fail": "FAIL", "unmeasurable": "UNMEASURABLE (N)"}.get(g["kind"], "warning"),
                         "information": "; ".join((g.get("information") or [])[:2])[:400] or None,
                         "problem": "; ".join(g["trigger"][:2])[:400], "cause": f"{top['id']} {top['title_tr']}: {top['text_tr']}", "options": top["remedies"], "source": top["source"],
                         "evidence": ", ".join(f"{k}={('%.4g' % v) if isinstance(v, float) else v}" for k, v in top["evidence"].items()),
                         "llm_choice": "; ".join(f"{r['decision']}: {r.get('final_id')} ({r['provenance']})" for r in d4) or None,
                         "cause_id": top["id"], "cause_evidence": top["evidence"]})   # docs/68: the recommendation menu reads the top-1 cause and its evidence
        obs = [{"text": o["text_tr"], "value": f"{o['value']} {o.get('unit', '')}".strip(), "threshold": o["threshold"], "source": o["source"]} for o in res["observations"]]
        auto = card.get("auto") or {}
        safe = M_safe_range(card)
        card_lines = [] if (stopped and not self.card) else [("Topology", f"{self.topology_label()} (confidence {((auto.get('confidence') or {}).get('overall'))})"), ("ICMR (scan)", f"{card.get('icmr')} V"),
                      ("Safe VCM range", f"{safe} V (10 % inside the ICMR edges; A&H 2e Sec. 5.2 p.186; the 10 % is deneysel)"), ("Output range", f"{card.get('out_range')} V" if card.get("out_range") else "not measured"),
                      ("Passives", "; ".join(f"{x.get('name')}=" + RP.si(_fl(x.get('value')), "F" if str(x.get('name')).lower().startswith("c") else "Ω") for x in (auto.get("passives") or [])[:6]) or "none"), ("How the bias was found", (card.get("bias_how") or "")[:200] or "—")] + BM.lines(card)   # M-26: bias moved by a fine pass
        import guards
        relaxed = guards.relax_record(auto)   # S3d-c: with it, 0 <= margin < 50 mV does not fail a test
        checks = {"margins": [{"device": dv, "mV": v["margin_mV"], "status": ("information" if relaxed and v["margin_mV"] >= 0 else "FAIL") if v["margin_mV"] < DG.MARGIN_MIN_MV else ("information" if v["margin_mV"] < DG.MARGIN_GRAY_MV else "ok"), "where": "card VCM"}
                              for dv, v in sorted(DG._card_dev(card).items(), key=lambda kv: kv[1].get("margin_mV", 1e9))[:3] if v.get("cls") == "signal" and v.get("margin_mV") is not None]}
        ms = (tests.get("tran_slew") or {}).get("measures") or {}
        if ms.get("slewrate"):
            try:
                import topo as T
                formula = T.limit_text(T.classify(card))
            except Exception:
                formula = "I/C_out,tot (A&H 2e Sec. 5.2 p.193 Eq. 5.2-36)"
            imax = [("I_tail max in slew window rise/fall", f"{RP.si(ms.get('itail_max_r'), 'A')} / {RP.si(ms.get('itail_max_f'), 'A')}")] if ms.get("itail_max_r") else []
            checks["slew"] = {"formula": formula, "lines": [("I_tail", RP.si(ms.get("itail"), "A"))] + imax + [("C_out,tot", RP.si(ms.get("cout_tot"), "F")), ("SR ratio rising/falling", f"{RP.si(ms.get('sr_ratio_rise'), '')} / {RP.si(ms.get('sr_ratio_fall'), '')}"),
                                                           ("Band", "0.90 … 1.20"), ("pair steering", RP.si(ms.get("pair_steer"), ""))]}
        sec = [l[2:] for l in self.vcm_safe_lines(win or (cands[0] if cands else None)) if l.startswith("- ")]
        import extras as EX
        import specs as SPEC
        ex_on = EX.enabled(self)
        import moreana
        asked = [n for n in moreana.requested(self) if n in moreana.EXTRA_NAMES]   # v5.9a: an explicit request is reported even with the extras switched off
        ex_data = (win or {}).get("extras") if EX.switched_on(self) or asked else None
        if ex_on and ex_data is None:   # no winner / the run stopped: the report says why (never silent)
            why = "the run stopped before the measurement" if stopped else "no candidate produced a result"
            ex_data = {n: {"status": "not_measured", "reason": why} for n in ("noise", "swing")}
        for n in asked:
            if n not in (ex_data or {}):
                ex_data = dict(ex_data or {}, **{n: {"status": "not_measured", "reason": "requested, but the run stopped before the measurement" if stopped else "requested, but no candidate produced a result"}})
        if ex_data:
            atomic_json(self.run / "extras.json", ex_data)
        inp = {"meta": meta, "inputs": inputs, "card": {"lines": card_lines}, "tests": tests, "metrics": (win or {}).get("metrics") or {}, "rejected": (win or {}).get("rejected") or {}, "analyses": [r for r in summary["analyses"] if not win or r["candidate"] == win["candidate"]],
               "rules": {k: v for k, v in RULES.items()}, "spec": ver.get("spec"), "extras": ex_data, "user_specs": SPEC.load(self.ctx, self.job), "flags": list(ver.get("flags") or []) + self.node_limit_lines(win) + M_fd_notes(self.card or {}) + BM.warnings(self.card or {}) + sim.failure_lines(self.run / "work") + ["NOTE: " + t for t in BM.search_notes(self.card or {}, M_bias_text)], "vcm_lines": [l for l in self.vcm_warning_lines() if l.startswith("- ")], "decisions": decs,
               "diagnosis": diag, "observations": obs, "checks": checks, "second_run": sec or None, "card_full": card,
               "files": ["work/cand*/*.sp, *.lis (decks and HSPICE outputs)", "diagnostics.json", "decisions.json" if decs else "decisions.json (decision field off)", "report_data.json", "report_legacy.md (old format)", "logs/llm (prompts and replies)"]}
        if stopped:
            inp["stopped"] = stopped
        if (win or {}).get("more"):   # v5.9a: requested additional analyses (engine/moreana.py)
            inp["more"] = win["more"]
        if getattr(self, "vcm_band", None):   # v5.8
            import vcmsrc
            inp["vcm_band"] = vcmsrc.report_rows(self.vcm_band)
        data = RP.build(inp)
        data["script_mode"] = smode
        import methods as _M1
        data["bench"] = dict(zip(("rows", "notes"), _M1.bench_lines(tests, self.card)))   # v5.8 WP3: DC output level and bench of the open-loop tests
        try:   # docs/68 Part A: decision R1 (LLM picks inside the script's fix menu, script re-check); decision field off -> the script default list that build() made
            import recommend as REC
            menu = data["recommendations"]["menu"]
            dec = DC.for_ctx(self.ctx, self.run, self.lg, card=card, tech=self.tech.get("id")) if not smode else None
            data["recommendations"] = REC.decide_recommendations(dec, menu, data) if dec is not None else data["recommendations"]
            bad = REC.check_shown(data["recommendations"])
            if bad:
                self.lg.warn("recommendations failed the final check: " + "; ".join(bad))
            if dec is not None and dj.exists():
                data["decisions"] = json.loads(dj.read_text()).get("decisions", [])
                if data["meta"]["llm"] == RP.SYSTEM_LABEL and models and self.url:
                    data["meta"]["llm"] = f"{models[0]}@{self.url}"
        except Exception as e:   # noqa: BLE001  the report must never fail because of the recommendations
            self.lg.warn(f"recommendations skipped: {e}")
        data["techbrief_md"] = "\n".join(self.decision_lines())
        try:   # Task 2: the checks of the tech brief that the comments may cite (c# with status)
            tbj = json.loads((self.run / "techbrief.json").read_text()) if data["techbrief_md"] else None
            data["techbrief_checks"] = [{k: c[k] for k in ("id", "status", "detail")} for c in tbj["brief"]["checks"]] if tbj else []
        except Exception:   # noqa: BLE001
            data["techbrief_checks"] = []
        if used_llm and models and self.url and DC.enabled(self.ctx) and not smode:
            data["comments"] = RP.llm_comments(data, self.url, models[0])
        atomic_json(self.run / "report_data.json", data)
        md = RP.render(data)
        return md

    def write_stop_report(self, kind, text, diag, legacy):
        """Pre-check stop and run error: the same docs/67 renderer as a finished run; sections that do not apply say 'not applied'. The old short text is the fallback when the renderer fails."""
        try:
            (self.run / "report_legacy.md").write_text(_user_labels(legacy))
            md = self.write_report({"spec": None, "flags": []}, [], None, {"analyses": []}, stopped={"kind": kind, "text": text})
        except Exception as e:   # noqa: BLE001  never lose the report
            self.lg.warn(f"stop report (docs/67) failed, short text used: {e}")
            md = legacy
        (self.run / "report.md").write_text(md)

    def script_mode(self):
        """Reason text when the decision field switched this run to script mode (failed LLM preflight or mid-run switch), else None. Runs the cached preflight when it has not run yet."""
        try:
            import decisions as DC
            if not DC.enabled(self.ctx):
                return None
            if str(self.run) not in DC._MODE and self.url and self.model_for("judge"):
                DC.start_run(self.run, self.url, self.model_for("judge"))
            return DC.mode_of(self.run)
        except Exception:   # noqa: BLE001
            return None

    def decision_lines(self):
        """Decision field (docs/62): Task 1 tech brief page and the decisions table; [] (nothing changes in the report) unless ctx llm.decisions / TMAGE_DECISIONS=1. Never raises."""
        try:
            import decisions as DC
            if not DC.enabled(self.ctx) or self.script_mode():
                return []
            import techbrief as TB
            import skills as SK
            text = (self.run / "circuit.sp").read_text(errors="replace") if (self.run / "circuit.sp").exists() else None
            brief = TB.build(self.tech["id"], text, self.corner)
            try:
                res = TB.llm_brief(brief, self.url, self.model_for("judge"), env=SK.SkillEnv(card=self.card or {}, run=self.run, tech=self.tech["id"], brief=brief))
            except RuntimeError:
                res = {"clean": None, "dropped": [], "added": [c["id"] for c in brief["checks"] if c["status"] == "error"], "provenance": "script"}
            atomic_json(self.run / "techbrief.json", {"brief": brief, "result": res})
            L = TB.page_md(brief, res.get("clean"), res.get("dropped"), res.get("added"), res.get("provenance", "script")).splitlines() + [""]
            return L
        except Exception as e:   # noqa: BLE001  the report must never fail because of the decision field
            self.lg.warn(f"decision section skipped: {e}")
            return []

    def stage_report(self, ver, cands):
        from provenance import analysis_summary
        summary = analysis_summary(self.run, cands)
        win = next((c for c in cands if c["candidate"] == ver["winner"]), None)
        if getattr(self, "safe_run", None):   # M-20: both result sets, separate keys; the primary rows above stay the user's
            summary["vcm_safe"] = self.safe_run
            atomic_json(self.run / "diagnostics.json", summary)
        if getattr(self, "vcm_band", None):   # v5.8
            summary["vcm_band"] = self.vcm_band
            atomic_json(self.run / "diagnostics.json", summary)
        import methods as _M0
        if win is None and cands and self.card and _M0.vcm_user_warning(self.card):
            self._vcm_fail_tests = cands[0].get("tests") or {}   # M-20: no winner: the diagnosis reads the failed tests of the first candidate
        L = [f"# tMAGE report: {self.job.get('name')}", "",
             f"- Topology: {self.topology_label()}", f"- Technology: {self.tech.get('label')} · corner {self.corner} · {self.tech.get('simulator')}",
             f"- Circuit: {self.circ.get('file')} · subckt `{self.circ.get('subckt')}`", f"- Candidates: {len(cands)}, winner: {ver['winner']}"]
        bsrc = (self.card or {}).get("bias_source") or {}
        if bsrc:  # where the operating point came from: the user's value or the card's HSPICE search
            b = self.card.get("bias") or {}
            def _bv(p):
                if self.card["roles"].get(p) == "bias_current":
                    v = b.get("ibias"); v = v.get(p) if isinstance(v, dict) else v
                    return "%g uA" % (v * 1e6) if isinstance(v, (int, float)) else "?"
                v = b.get("vbias"); v = v.get(p) if isinstance(v, dict) else v
                return "%g V" % v if isinstance(v, (int, float)) else "?"
            L.append("- Bias: " + ", ".join(f"{p} = {_bv(p)} ({'user value' if src == 'user' else 'found by the card search'})" for p, src in bsrc.items()))
        L.append("")
        L += self.vcm_warning_lines()   # M-20: near the top, whatever the outcome
        L += ["## Analysis sources", "", "| Candidate | Model-written | Copied suggestion | Agent plan (model deviated) | Recovered | Unknown |", "|---|---|---|---|---|---|"]
        for entry in summary['candidates']:
            counts = entry['sources']
            L.append(f"| {entry['candidate']} | {counts['model_written']} | {counts['copied_suggestion']} | {counts['agent_plan']} | {counts['recovered']} | {counts['unknown']} |")
        L += ["", "Copied suggestion = every parameter the model gave equals the script's suggestion (1 %, booleans equal; a servo flip the script's own check demanded is not a decision). Only the Agent plan column holds model decisions.",
              "", "Per-analysis findings and file paths are recorded in diagnostics.json. Exact prompts and responses are in logs/llm.", ""]
        if win:
            L += ["## Measurements", "", "| Measurement | Value | Sanity range |", "|---|---|---|"]
            for k, v in sorted(win["metrics"].items()):
                rng = RULES.get(k)
                if k in SYSTEMATIC_METRICS:
                    chk = f"{provenance.SYSTEMATIC_LABEL}; information only, not graded"
                else:
                    chk = "-" if not rng else (f"{rng[0]:g} … {rng[1]:g} " + ("✓" if rng[0] <= v <= rng[1] else "✗"))
                L.append(f"| {k} | {v:.6g} | {chk} |")
            L.append("")
            L += self.pelgrom_lines(win["metrics"])
        if win and any(str(x.get("source", "")).startswith("agent") for x in win["tests"].values()):
            L += ["## Agent decisions and textbook check", "", "| Test | Source | Rounds | Textbook (first order, from the deck's .op) | Open findings |", "|---|---|---|---|---|"]
            for t, x in win["tests"].items():
                if not str(x.get("source", "")).startswith("agent"):
                    continue
                tbk = x.get("textbook")
                txt = "; ".join(f"{r['metric']} {r['measured']:.4g} vs {r['predicted']:.4g} {'ok' if r['ok'] else 'OUT'}" for r in tbk) if isinstance(tbk, list) and tbk else "no formula"
                prov = next((r.get("provenance") for r in summary["analyses"] if r["candidate"] == win["candidate"] and r["test_id"] == t), None) or x.get("source")
                L.append(f"| {t} | {prov} | {x.get('rounds')} | {txt} | {'; '.join(x.get('errors') or [])[:160] or '-'} |")
            L.append("")
            dflt = [t for t, x in win["tests"].items() if str(x.get("source", "")).startswith("agent_default")]
            if any(x.get("source") == "agent_default_rail" for x in win["tests"].values()):
                L += ["Slew rate by the **rail-step fallback**: the in-range step failed its follow / steer / limit checks (see the run log for the reason), so the script stepped 0 to VDD and took the average slope between 40 % and 60 % of the output swing.", ""]
            tsw = [(t, w) for t, x in win["tests"].items() for w in (x.get("warnings") or []) if "time scales" in w]
            if tsw:
                L += ["## Time scales not derived", ""] + [f"- {t}: {w}" for t, w in tsw] + [""]
            if dflt:
                L += ["**Not decided by the model** (script defaults used; the model was unreachable or its plans never passed): " + ", ".join(dflt), ""]
            if (self.card or {}).get("agent"):
                L += ["## Circuit card (generated from the netlist)", "", "- Roles: " + ", ".join(f"{p}={r}" for p, r in self.card["roles"].items()),
                      f"- Input common-mode range: {self.card.get('icmr')} V, VCM {self.card['bias'].get('vcm')} V",
                      self.condition_lines(), ""]
        if win and (self.card or {}).get("agent"):
            L += self.margin_level_lines(win)
        if ver["flags"]:
            L += ["## Warnings", ""] + [f"- {f}" for f in ver["flags"]] + [""]
        if ver.get("spec"):
            L += ["## Specification check", ""] + [f"- {'ℹ' if x.get('info') else '✓' if x['ok'] else '✗'} {x['name']}: {x['detail']}" for x in ver["spec"]] + [""]
        L += self.vcm_safe_lines(win or (cands[0] if cands else None))
        if getattr(self, "vcm_band", None):
            import vcmsrc
            vb = vcmsrc.report_rows(self.vcm_band)
            L += ["## VCM sensitivity (VCM not given: fallback)", "", vb["intro"], "", "| Measurement | Value at VCM | Range over ±50 mV | Tolerance | VCM-sensitive |", "|---|---|---|---|---|"]
            L += ["| " + " | ".join(r) + " |" for r in vb["rows"]] + [""] + [f"- {w}" for w in vb["warnings"]] + [""]
        diag = self.diagnose(win, extra_errors=[] if win else [i for c in cands for i in c["issues"]])
        if diag:
            L += diag[0]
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
        L.append("")
        if diag:
            L += diag[1]   # "Design observations" is the last section of the report
        legacy = "\n".join(L)
        (self.run / "report_legacy.md").write_text(_user_labels(legacy))   # the report format before docs/67, kept for tools that parse it
        try:
            md = self.write_report(ver, cands, win, summary)
        except Exception as e:   # noqa: BLE001  never lose the report: fall back to the old text
            self.lg.warn(f"report (docs/67) failed, legacy text used: {e}")
            md = legacy
        (self.run / "report.md").write_text(md)
        handoff.save_stage(self.run, "report", {"markdown": md}, "script")
        self.lg.info("report written: report.md")

    def go(self):
        t0 = time.time()
        for f in (self.run / "work").rglob(sim.FAIL_FILE):   # v5.9a: failures of an earlier run of this folder
            f.unlink()
        self.lg.status("running", started=time.strftime("%Y-%m-%d %H:%M:%S"), stage="spec", pid=os.getpid())
        self.lg.info(f"Run started: {self.job.get('name')} · {self.topology_label('id')} · {self.tech.get('id')} · corner {self.corner} · N={self.n_cand}")
        try:
            if not license_reachable():
                raise LicenseError(f"Pre-run license check failed: {license_spec()} unreachable. Bring the VPN up and restart.")
            self.lg.status("running", stage="spec")
            self.ensure_card()
            from provenance import run_manifest
            run_manifest(self.run)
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
                atomic_json(self.run / "work" / f"cand{ci}" / "result.json", c)
                self.cand_model = None
            self.vcm_safe_run()   # M-20: only when the user VCM is outside the safe range
            self.lg.status("running", stage="verify")
            ver = self.stage_verify(cands)
            self.vcm_band_run(next((c for c in cands if c["candidate"] == ver["winner"]), None))
            self.stage_report(ver, cands)
            ok = ver["winner"] is not None
            self.lg.status("done" if ok else "failed", stage="finished", finished=time.strftime("%Y-%m-%d %H:%M:%S"), seconds=int(time.time() - t0))
            self.lg.info(f"Run finished ({int(time.time() - t0)} s): {'SUCCESS' if ok else 'no valid candidate'}")
            return ok
        except PrecheckError as e:
            self.lg.error(str(e))
            dg = self.diagnose(None, extra_errors=[str(e)])
            self.write_stop_report("DUT precheck", str(e), dg, legacy=f"# tMAGE report: {self.job.get('name')}\n\n## Run stopped by the DUT precheck\n\n{e}\n\n" + "\n".join(self.vcm_warning_lines() + (dg[0] if dg else [])) + "\n")
            self.lg.status("failed", error=str(e)[:300], finished=time.strftime("%Y-%m-%d %H:%M:%S"))
            return False
        except (Exception, LicenseError) as e:
            self.lg.error(f"Run error: {e}\n{traceback.format_exc()}")
            if not (self.run / "report.md").exists():
                dg = self.diagnose(None, extra_errors=[str(e)])
                if dg:
                    self.write_stop_report("run error", str(e)[:600], dg, legacy=f"# tMAGE report: {self.job.get('name')}\n\n## Run error\n\n{str(e)[:600]}\n\n" + "\n".join(self.vcm_warning_lines() + dg[0]) + "\n")
            self.lg.status("failed", error=str(e), finished=time.strftime("%Y-%m-%d %H:%M:%S"))
            return False


if __name__ == "__main__":
    run_path = Path(sys.argv[1]).resolve()
    import autocard
    autocard.ALLOW_VCM_PROMPT = True   # v5.7: CLI run; asks only on a terminal without TMAGE_NONINTERACTIVE=1
    with (run_path / '.pipeline.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('This run already has an active pipeline.')
        sys.exit(0 if Pipeline(run_path).go() else 1)
