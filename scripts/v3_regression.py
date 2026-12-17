#!/usr/bin/env python3
"""Replay V3's 24 roadmap cases offline, using referenced history and local fixtures."""
import argparse
import copy
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from v3_inventory import DEFAULT_HISTORY, DEFAULT_OUTPUT, FIXTURES, ROOT, atomic_json, digest, object_at

import autocard
import deckformat
import handoff
import methods
import pipeline
import provenance
import retry2
import sim
import textbook
from analysis_scope import AnalysisCheckpoint, AnalysisScope

RESULT = ROOT / "docs/results/v3_regression.json"
MATRIX = ROOT / "docs/results/v3_regression.md"
GOLDEN_CARDS = ROOT / "knowledge/golden90/circuits"
VARIANT_CARDS = ROOT / "knowledge/da_variants"


def same(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


def check(condition, description):
    if not condition:
        raise AssertionError(description)


def card(name):
    golden = GOLDEN_CARDS / f"{name}.json"
    return object_at(golden if golden.is_file() else VARIANT_CARDS / f"{name}.json")


def scope(tid, *metrics):
    return AnalysisScope(tid, (tid,), metrics)


def stimulus_text(entry):
    return json.dumps({"testbenches": [entry]})


def similar(actual, expected, rel=1e-5):
    check(math.isclose(actual, expected, rel_tol=rel), f"expected {expected}, got {actual}")


class Replay:
    def __init__(self, history, inventory, work):
        self.history = history
        self.inventory = inventory
        self.work = Path(work)

    def fixture(self, name, rel=""):
        path = self.history / FIXTURES[name][0] / rel
        check(path.exists(), f"fixture artifact missing at {path}")
        return path

    def fixture_provenance(self):
        indexed = self.inventory["fixtures"]
        same(set(indexed), set(FIXTURES))
        for name, entry in indexed.items():
            same(entry["run"], FIXTURES[name][0])
            check(entry["run"] in self.inventory["runs"], f"fixture {name} lacks a run record")
            same(entry["missing_artifacts"], [])
            for ref in entry["artifacts"]:
                same(digest((self.history / ref["path"]).read_bytes()), ref["sha256"])
        run = self.inventory["runs"][indexed["truncated_all_draft"]["run"]]
        calls = run["llm_calls"][:3]
        same(len({item["response_sha256"] for item in calls}), 1)
        same(len({item["prompt_sha256"] for item in calls}), 2)
        check(all(item["retrieval"] for item in calls), "retrieved reference hashes missing")
        refs = self.inventory["response_refs"][calls[0]["response_sha256"]]
        check(all(f"{indexed['truncated_all_draft']['run']}/{item['file']}" in refs for item in calls), "lost original duplicate paths")
        return len(indexed)

    def pipeline(self, name="truncated_all_draft"):
        dst = Path(tempfile.mkdtemp(dir=self.work))
        src = self.fixture(name)
        for rel in ("job.json", "context.json", "circuit.sp", "stages/01_spec.json", "stages/02_scenario.json"):
            path = dst / rel
            path.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src / rel, path)
        pl = pipeline.Pipeline(dst)
        pl.ctx.setdefault("rag", {})["detdecks"] = "off"
        return pl

    def oversized(self):
        pl = self.pipeline()
        big = [{"role": "user", "content": "request input " * 8000}]
        with patch.object(pipeline.llm, "chat") as network:
            try:
                pl.call_stage("stimulus", pl.check_stimulus, scope=scope("ac_loop", "gain"), messages=big)
            except pipeline.StageError as exc:
                same(exc.code, "E_CONTEXT_LENGTH")
                check("Increase num_ctx" in str(exc), "context error lacks a useful action")
            else:
                raise AssertionError("oversized prompt was accepted")
        network.assert_not_called()
        record = object_at(next((pl.run / "logs/llm").glob("*.json")))
        same((record["analysis"], record["attempt"], record["num_predict"]), ("ac_loop", 1, 0))
        return "Oversized prompt records E_CONTEXT_LENGTH on attempt 1 with an actionable message and zero calls."

    def truncation(self):
        historical = [object_at(self.fixture("truncated_all_draft", f"logs/llm/00{i}_stimulus_c0_a1.json")) for i in range(1, 4)]
        same(len({r["response"] for r in historical}), 1)
        check(all(r.get("output_tokens") == 3500 for r in historical), "historical output limit evidence missing")
        pl = self.pipeline()
        ac_scope, slew_scope = scope("ac_loop", "gain"), scope("tran_slew", "slewrate")
        ac = pl.drafts(ac_scope)["draft_testbenches"][0]
        slew = pl.drafts(slew_scope)["draft_testbenches"][0]
        messages = [{"role": "user", "content": "scoped test"}]
        cut = '{"testbenches":[{"test_id":"tran_slew","file":"tran_slew.sp","netlist_text":"Vdd '
        replies = [{"text": stimulus_text(ac)}, {"text": cut, "done_reason": "length"}, {"text": stimulus_text(slew)}]
        with patch.object(pipeline.llm, "chat", side_effect=replies) as network:
            complete = pl.call_stage("stimulus", pl.check_stimulus, scope=ac_scope, messages=messages)
            repaired = pl.call_stage("stimulus", pl.check_stimulus, scope=slew_scope, messages=messages)
        same(network.call_count, 3)
        same(complete["testbenches"][0]["test_id"], "ac_loop")
        same(repaired["testbenches"][0]["test_id"], "tran_slew")
        same([(entry["analysis"], entry.get("code")) for entry in self.call_logs(pl)],
             [("ac_loop", None), ("tran_slew", "E_JSON_CUT"), ("tran_slew", None)])
        return "One saved length-cut reply is deduplicated; fake Ollama replay retries only the scoped slew request."

    @staticmethod
    def call_logs(pl):
        return [object_at(p) for p in sorted((pl.run / "logs/llm").glob("*.json"))]

    def repetition(self):
        historical = object_at(self.fixture("repeat_loop", "logs/llm/001_stimulus_c0_a1.json"))
        info = retry2.loop_info(historical["response"], tail_slack=400)
        check(info and info["chunk"] and info["repeats"] >= 12, "historic repetition disappeared")
        same(historical["diagnostics"]["loop_test"], "tran_slew")
        pl = self.pipeline()
        scoped = scope("tran_slew", "slewrate")
        draft = pl.drafts(scoped)["draft_testbenches"][0]
        replies = [{"text": historical["response"], "done_reason": "length"}, {"text": stimulus_text(draft)}]
        with patch.object(pipeline.llm, "chat", side_effect=replies):
            pl.call_stage("stimulus", pl.check_stimulus, scope=scoped, messages=[])
        record = self.call_logs(pl)[0]
        same((record["analysis"], record["code"]), ("tran_slew", "E_REPEAT_LOOP"))
        check(record["diagnostics"]["chunk"], "the repeated block was omitted from the diagnostic")
        return f"Historical tran_slew response contains {info['repeats']} repetitions; scoped retry records its chunk."

    def timeout(self):
        historical = self.fixture("ollama_timeout", "logs/run.log").read_text()
        check("Connection timed out" in historical, "historical timeout missing")
        pl = self.pipeline()
        with patch.object(pipeline.llm, "chat", side_effect=urllib.error.URLError("timed out")) as network, patch.object(pipeline.time, "sleep"):
            try:
                pl.call_stage("stimulus", pl.check_stimulus, scope=scope("offset", "vos"), messages=[])
            except pipeline.StageError as exc:
                same(exc.code, "E_INFRA")
            else:
                raise AssertionError("simulated transport error was accepted")
        same(network.call_count, 3)
        for attempt, record in enumerate(self.call_logs(pl), 1):
            same((record["attempt"], record["code"], record["endpoint"], record["model"]),
                 (attempt, "E_INFRA", pl.url, pl.model_for("stimulus")))
        return "Three mocked transport failures retain endpoint, model and attempt; historical agent recovery stays agent_default."

    def undriven_vbias(self):
        historical = object_at(self.fixture("undriven_vbias", "logs/llm/002_stimulus_c0_a1.json"))
        check(any("without a DC voltage source" in e for e in historical["errors"]), "saved bias diagnostic missing")
        pl = self.pipeline("undriven_vbias")
        raw = pipeline.llm.parse_json(historical["response"])
        target = next(x for x in raw["testbenches"] if x.get("test_id") == "ac_loop")
        scoped = scope("ac_loop", "gain")
        with patch.object(pl, "autofix_stimulus"):
            errors = pl.check_stimulus({"testbenches": [copy.deepcopy(target)]}, scope=scoped)
        check(any("vbias pin uses node" in e and "without a DC voltage source" in e for e in errors), errors)
        repaired = copy.deepcopy(target)
        pl.check_stimulus({"testbenches": [repaired]}, scope=scoped)
        check(any("autofix ac_loop: " in line and "bias" in line.lower() for line in (pl.run / "logs/run.log").read_text().splitlines()), "bias repair does not identify its change")
        return "Exact historical response reproduces the undriven-pin error with autofix disabled; normal path logs its repair."

    def internal_mirror(self):
        src = self.fixture("mirror_slew")
        c = object_at(src / "job.json")["golden_card"]
        same(c["pins"], ["vdd", "vinn", "vinp", "vout", "vss"])
        dut = (src / "circuit.sp").read_text()
        check(re.search(r"^iref\s+vdd\s+vbias\s+160u\s*$", dut, re.I | re.M), "missing reference current from DUT supply")
        (body, measure), _ = methods.build("power_area", c, c["subckt"], {})
        check(re.search(r"^xd\s+vdd_d\s+inn_d\s+inp_d\s+out_d\s+vss\s+", body, re.M), "wrong external pin order")
        check(not re.search(r"(?im)^i\S*ref\s|^vb_", body), "bench mistakenly duplicates the internal bias")
        check("abs(i(vdd_d))" in measure, "supply measurement misses the shared rail that feeds Iref")
        return "Archived five-pin DUT and generated power TB place the internal 160 µA Iref branch on the measured supply."

    def psrr_drive(self):
        pl = self.pipeline("missing_psrr_drive")
        raw = object_at(self.fixture("missing_psrr_drive", "logs/llm/001_stimulus_c0_a1.json"))
        check(any("supply source needs 'AC 1'" in e for e in raw["errors"]), "historical PSRR excitation diagnostic missing")
        with patch.object(pl, "autofix_stimulus"):
            data = pl.post("stimulus", pipeline.llm.parse_json(raw["response"]), scope=scope("psrr", "psrr"))
            errors = pl.check_stimulus(data, scope=scope("psrr", "psrr"))
        check(any("supply source needs 'AC 1'" in e for e in errors), errors)
        c = card("DA90")
        (body, _), _ = methods.build("psrr", c, c["subckt"], {})
        check(re.search(r"(?m)^vdd_s vdd_s 0 dc \S+ ac 1$", body), "test supply lacks AC excitation")
        check(not re.search(r"(?im)^v[pn]_s.*\bac\b", body), "PSRR supply copy has input AC drive")
        return "Historical omitted supply excitation triggers the validator; method deck drives only the tested supply copy."

    def undefined_measures(self):
        c = card("DA90")
        dut = (ROOT / c["dut_file"]).read_text()
        (body, measures), _ = methods.build("cmrr", c, c["subckt"], {})
        good = deckformat.render_deck("cmrr", "TT", "", dut, body, measures)
        same([d for d in deckformat.diagnose_deck(good) if d["code"] == "SPICE_UNDEFINED_MEASURE_DEPENDENCY"], [])
        broken = "\n".join(line for line in measures.splitlines() if " find vdb(out_d) " not in line)
        bad = deckformat.render_deck("cmrr", "TT", "", dut, body, broken)
        errors = [d for d in deckformat.diagnose_deck(bad, deck_path="cmrr.sp") if d["code"] == "SPICE_UNDEFINED_MEASURE_DEPENDENCY"]
        same(len(errors), 2)
        for error in errors:
            check("ad_db" in error["message"] and error["line"] and error["source"], "lost dependency location")
        return "Removing local ad_db yields CMRR and PSRR diagnostics with rendered and source lines before simulation."

    def gain(self):
        path = self.fixture("renamed_agent_success", "work/cand0")
        values = sim.read_measures(path, "ac_loop_agent")
        c = object_at(self.fixture("renamed_agent_success", "card.json"))
        (body, meas), p = methods.build("ac_loop", c, c["subckt"], {})
        same(methods.validate("ac_loop", values, p, c), [])
        check("ac 0.5 0" in body and "ac 0.5 180" in body and "gain-3.0103" in meas, "gain normalization or crossing changed")
        check(any("unity-gain" in x for x in methods.validate("ac_loop", dict(values, ugf=values["bw"] / 2), p, c)), "reversed crossing accepted")
        check(any("missing" in x for x in methods.validate("ac_loop", {"gain": values["gain"]}, p, c)), "missing crossings accepted")
        return f"Historical DAX90 explicit-map values are {values['gain']:.4f} dB gain, {values['bw']:.0f} Hz BW and {values['ugf']:.0f} Hz UGF."

    def slew_invalid(self):
        historical = object_at(self.fixture("slew_units", "stages/04_measure.json"))["data"]
        meas = [m for m in historical["measurements"] if m["test_id"] == "tran_slew"]
        check(meas, "historical erroneous slew measurement missing")
        pl = self.pipeline("slew_units")
        import autofix
        with patch.object(autofix, "fix_measure", side_effect=lambda text, tid: (text, [])):
            errors = pl.check_measure({"measurements": meas}, scope=scope("tran_slew", "slewrate"))
        check(any("V/s" in e for e in errors), errors)
        c = card("DA90")
        p = methods.resolve("tran_slew", {}, c)
        samples = {"vout_hi": p["vh"], "vout_lo": p["vl"], "slewrate_fall": -1e8, "slewrate_avg": 1e8}
        check(any("outside" in e for e in methods.validate("tran_slew", dict(samples, slewrate=0), p, c)), "zero slew was accepted")
        check(any("edge spike" in e for e in methods.validate("tran_slew", dict(samples, slewrate=8e8), p, c)), "edge spike was accepted")
        return "Historical wrong units and synthetic zero/edge-spike measure tables are rejected with specific diagnostics."

    def narrow_slew(self):
        names = ("DA90", "DAX90", "DAP90", "DAI90")
        for name in names:
            c = card(name)
            (_, follower), p = methods.build("tran_slew", c, c["subckt"], {})
            same(c["icmr"][0] <= p["vl"] < p["vh"] <= c["icmr"][1], True)
            _, rail = methods.build_slew_rail(c, c["subckt"], p, (0.3, 0.8))
            check("sr_rise" in follower and "sr_fall" in follower and "sr_fall" in rail, "rising/falling measurements incomplete")
            check("/(t80-t20)" in rail and "deriv('v(out)')" in follower, "comparison lost its measurement definitions")
        return "All four DA cards build in-range and rail decks with separate rising/falling definitions."

    def slope_definition(self):
        c = card("DA90")
        (_, meas), p = methods.build("tran_slew", c, c["subckt"], {})
        check("from='t20' to='t80'" in meas and "/(t80-t20)" in meas, "peak and average do not share the same window")
        archived = self.fixture("renamed_agent_success", "work/cand0")
        values = sim.read_measures(archived, "tran_slew_agent")
        check(values["slewrate"] > values["slewrate_avg"] > 0, "archived peak/average distinction missing")
        return f"Historical mapped DAX90 peak {values['slewrate']/1e6:.1f} V/µs and same-window average {values['slewrate_avg']/1e6:.1f} V/µs are distinct."

    def missing_metrics(self):
        for tid, metric in (("offset", "vos"), ("power_area", "power")):
            scoped = scope(tid, metric)
            errors = handoff.validate("measure", {"measurements": []}, scoped)
            check(any("missing measurements" in e for e in errors), errors)
            errors = scoped.missing_metrics(tid, ["wrong_name"])
            same(errors, [f"{tid}: missing metrics {metric}"])
        return "Scoped measure validation identifies missing offset/power tests and each absent requested metric."

    def power(self):
        archived = self.fixture("renamed_agent_success", "work/cand0")
        vals = sim.read_measures(archived, "power_area_agent")
        c = object_at(self.fixture("renamed_agent_success", "card.json"))
        similar(vals["power"], c["bias"]["vdd"] * vals["isup"], rel=2e-4)
        external = card("DAI90")
        (body, _), _ = methods.build("power_area", external, external["subckt"], {})
        check(re.search(r"(?m)^ib_\S+ vdd_d ib_\S+ dc ", body), "external NMOS reference branch bypasses measured supply")
        return f"Saved DAX90 power ({vals['power']*1e6:.2f} µW) matches supply current × VDD; DAI90 reference draws from the sensed supply."

    def drafts(self):
        ref = self.fixture("truncated_all_draft", "work/cand0/result.json")
        result = object_at(ref)
        counts = provenance.source_counts(result["tests"])
        same(counts, {"model_written": 0, "copied_suggestion": 0, "agent_plan": 0, "recovered": 6, "unknown": 0})
        check("E_JSON_CUT" in self.fixture("truncated_all_draft", "logs/run.log").read_text(), "initiating failure missing")
        return "The historical all-draft run has zero model-written passes and six recovered tests; its initiating E_JSON_CUT remains linked."

    def changed_identity(self):
        pl = self.pipeline()
        original = provenance.run_manifest(pl.run)
        dut = pl.run / "circuit.sp"
        dut.write_text(dut.read_text() + "\n* deliberate fixture identity change\n")
        changed = provenance.run_manifest(pl.run)
        check(original["input_hashes"][dut.name] != changed["input_hashes"][dut.name], "modified DUT retained old manifest identity")
        check(list((pl.run / "manifest_history").glob("*.json")), "old manifest lost")
        baseline = {"dut": original["input_hashes"][dut.name], "load": 1e-12, "bias": 0.5}
        cache = AnalysisCheckpoint(self.work / "identity_probe", baseline)
        cache.write("result", {"gain": 36.5})
        for k, v in {"dut": changed["input_hashes"][dut.name], "load": 2e-12, "bias": 0.49}.items():
            same(AnalysisCheckpoint(cache.directory, dict(baseline, **{k: v})).read("result"), None)
        return "Changing DUT, load or bias invalidates the checkpoint key; the old run manifest remains archived."

    def pin_map(self):
        c = object_at(self.fixture("renamed_agent_success", "card.json"))
        mapping = object_at(self.fixture("renamed_agent_success", "pin_map.json"))
        same(autocard.user_roles(mapping, c["pins"]), c["roles"])
        (body, _), _ = methods.build("ac_loop", c, c["subckt"], {})
        same(next(line for line in body.splitlines() if line.startswith("xd ")),
             "xd b_inb inn_d vdd_d out_d vss inp_d da_swapped")
        invalid = copy.deepcopy(mapping)
        invalid["pins"]["vinp"] = invalid["pins"]["vinn"]
        try:
            autocard.user_roles(invalid, c["pins"])
        except autocard.CardError as exc:
            check("entered more than once" in str(exc), "duplicate role lacks a precise error")
        else:
            raise AssertionError("duplicate explicit pin map was accepted")
        return "Archived shuffled DAX90 pin map yields exact declared instance order; duplicate mapping is rejected."

    def ambiguity(self):
        c = object_at(self.fixture("renamed_agent_success", "card.json"))
        same(autocard.reject_reasons(c), [])
        c["topology"] = "auto:arbitrary"
        c["auto"]["confidence"]["overall"] = 0.4
        c["auto"]["open_questions"] = ["AC polarity is inconclusive"]
        reasons = autocard.reject_reasons(c)
        for phrase in ("topology", "confidence", "inconclusive"):
            check(any(phrase in r for r in reasons), reasons)
        return "Auto-card refuses the synthetic unsupported topology and reports low confidence and inconclusive polarity individually."

    def icmr(self):
        c = object_at(self.fixture("renamed_agent_success", "card.json"))
        c["icmr"] = [0.74, 0.79]
        c["auto"]["open_questions"] = ["no VCM saturates all devices in the sweep"]
        reasons = autocard.reject_reasons(c)
        for phrase in ("no usable input common-mode range", "no VCM saturates"):
            check(any(phrase in r for r in reasons), reasons)
        return "Synthetic auto-card records both no usable ICMR and the failed bias search reason."

    def unsupported_formula(self):
        for name in ("TSO90", "FCO90"):
            c = card(name)
            check(c and not textbook.has_textbook(c), f"unexpected formula applicability for {name}")
            like_listing = self.fixture("renamed_agent_success", "work/cand0/ac_loop_agent.lis").read_text()
            same(textbook.predict(c, like_listing, 1e-12), {})
        return "Two-stage TSO90 and folded-cascode FCO90 return no estimate with a populated operating-point listing."

    def license_unavailable(self):
        pl = self.pipeline()
        with patch.object(pipeline, "license_reachable", return_value=False), patch.object(pipeline.sim, "run_hspice") as simulator:
            try:
                pl.run_tests(0, {"testbenches": []}, {"measurements": []})
            except pipeline.LicenseError as exc:
                check("unreachable" in str(exc), "license error lost infrastructure detail")
            else:
                raise AssertionError("unreachable license was accepted")
        simulator.assert_not_called()
        same(object_at(self.fixture("license_unavailable", "logs/status.json"))["state"], "failed")
        return "License preflight failure raises LicenseError before simulator invocation; historical failure status is preserved."

    def legacy(self):
        src = self.fixture("legacy_batch")
        count = 0
        for stage, key in (("stimulus", "testbenches"), ("measure", "measurements")):
            data = handoff.load_stage(src, stage)
            check(data and data[key], f"no entries in legacy {stage}")
            count += len(data[key])
        check(handoff.load_stage(src, "verify").get("runs"), "legacy verification votes unavailable")
        for fixture in ("legacy_batch", "legacy_bench_failure"):
            check(self.fixture(fixture, "trace.jsonl").stat().st_size > 0, "historical stage trace missing")
        return f"Current readers open the October multi-test wrappers with {count} saved entries and the candidate verification votes."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history', type=Path, default=DEFAULT_HISTORY)
    args = parser.parse_args()
    inventory = object_at(DEFAULT_OUTPUT)
    results = []
    with tempfile.TemporaryDirectory() as temp:
        replay = Replay(args.history, inventory, temp)
        names = ['fixture_provenance', 'oversized', 'truncation', 'repetition', 'timeout', 'undriven_vbias',
                 'internal_mirror', 'psrr_drive', 'undefined_measures', 'gain', 'slew_invalid', 'narrow_slew',
                 'slope_definition', 'missing_metrics', 'power', 'drafts', 'changed_identity', 'pin_map',
                 'ambiguity', 'icmr', 'unsupported_formula', 'license_unavailable', 'legacy']
        for name in names:
            try:
                detail = getattr(replay, name)()
                status = 'passed'
            except Exception as exc:
                detail, status = f'{type(exc).__name__}: {exc}', 'failed'
            results.append(dict(case=name, status=status, detail=detail))
            print(name, status, detail)
    atomic_json(RESULT, {'mode': 'offline replay and mock simulation', 'cases': results,
                         'numerical_validation': 'Pending licensed HSPICE and queued LLM runs'})
    MATRIX.write_text('# V3 offline regression results\n\nLive numerical validation is pending.\n\n' +
                     '\n'.join(f"- {r['case']} — {r['status']}. {r['detail']}" for r in results) + '\n')
    return int(any(r['status'] == 'failed' for r in results))


if __name__ == '__main__':
    sys.exit(main())
