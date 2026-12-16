#!/usr/bin/env python3
"""Index tMAGE's historical run evidence without changing the historical trees."""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HISTORY = ROOT.parent / "tmage"
DEFAULT_OUTPUT = ROOT / "docs/results/v3_history_inventory.json"
sys.path.insert(0, str(ROOT / "engine"))
import errcodes  # noqa: E402

TREES = ("runs", "batch", "bench")
RUN_ARTIFACTS = ("job.json", "context.json", "circuit.sp", "card.json", "pin_map.json", "logs/status.json",
                 "logs/events.jsonl", "logs/run.log", "trace.jsonl", "pipeline.err", "stages/05_verify.json")
GENERATION_KEYS = ("attempt", "prompt_tokens", "output_tokens", "temperature", "num_ctx", "num_predict",
                   "repeat_penalty", "seed", "done_reason", "stop_reason")
CODE_PATTERN = re.compile(r"\bE_[A-Z][A-Z_0-9]+\b")
VERSION = re.compile(r"\bHSPICE\s+(?:--\s+)?([A-Z]-\d{4}\.\d+(?:-[\w.]+)?)", re.I)

# These references are stable run artifacts whose original bytes remain in the history tree.
FIXTURES = {
    "truncated_all_draft": (
        "runs/20261202_140207_da_lab_chk_140148",
        ("logs/llm/001_stimulus_c0_a1.json", "logs/llm/002_stimulus_c0_a1.json", "logs/llm/003_stimulus_c0_a1.json",
         "logs/run.log", "work/cand0/result.json", "work/cand0/ac_loop.sp", "work/cand0/cmrr.lis",
         "work/cand0/cmrr_taslak.sp", "work/cand0/cmrr_taslak.lis"),
        "The recorded truncated replies are byte-identical; all six stimulus sources are drafts."),
    "repeat_loop": (
        "runs/20261202_160902_da_lab_chk_160833",
        ("logs/events.jsonl", "logs/llm/001_stimulus_c0_a1.json", "work/cand0/result.json"),
        "Loop detection identifies tran_slew; the original response and recovery remain inspectable."),
    "undriven_vbias": (
        "runs/20261201_213119_da_lab_chk_213100",
        ("logs/events.jsonl", "logs/llm/001_stimulus_c0_a1.json"),
        "The validator reports a DA90 bias pin with no DC drive."),
    "missing_psrr_drive": (
        "runs/20261130_113433_da_lab_chk_113412",
        ("logs/events.jsonl", "logs/llm/001_stimulus_c0_a1.json", "work/cand0/psrr.sp", "work/cand0/psrr.lis"),
        "PSRR needs AC excitation on the tested supply."),
    "mirror_slew": (
        "runs/20261202_135732_da_lab_chk_135707",
        ("circuit.sp", "job.json", "work/cand0/tran_slew.sp", "work/cand0/tran_slew.lis", "work/cand0/tran_slew.mt0"),
        "The recorded five-pin internal-mirror DUT has an Iref branch and no external VBIAS pin."),
    "slew_units": (
        "runs/20261201_175229_da_lab_chk_175211",
        ("stages/04_measure.json", "work/cand0/result.json", "work/cand0/tran_slew.sp", "work/cand0/tran_slew.lis"),
        "The historical slew result contains a V/us scaling mistake in a V/s field."),
    "renamed_agent_success": (
        "runs/20261203_143010_own_netlist_dax_pinmap",
        ("pin_map.json", "card.json", "logs/llm/001_agent_plan_c0_r1.json", "work/cand0/result.json",
         "work/cand0/ac_loop_agent.sp", "work/cand0/ac_loop_agent.lis", "work/cand0/ac_loop_agent.ma0",
         "work/cand0/power_area_agent.lis", "work/cand0/power_area_agent.ms0"),
        "A shuffled explicit map yields historical agent-plan results for all six selected analyses."),
    "ollama_timeout": (
        "runs/20261203_100237_own_netlist_test",
        ("job.json", "logs/run.log", "logs/events.jsonl", "work/cand0/result.json"),
        "The agent logs a transport timeout and records deterministic recovery as agent_default."),
    "license_unavailable": (
        "runs/20261202_162942_da_lab_chk_162914",
        ("logs/run.log", "logs/status.json", "logs/events.jsonl"),
        "An unreachable license server stops execution with a LicenseError."),
    "legacy_batch": (
        "batch/model_bench_20261026/qwen3_4b-instruct/DA/rep1",
        ("context.json", "stages/03_stimulus.json", "stages/04_measure.json", "stages/05_verify.json", "trace.jsonl"),
        "The historical multi-test wrapper still contains the original bundle and candidate votes."),
    "legacy_bench_failure": (
        "bench/20261025_190216/qwen3.5_4b",
        ("job.json", "trace.jsonl"),
        "The bench stage trace is preserved, including a run with an unsuccessful measurement stage."),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_digest(obj):
    return digest(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def object_at(path):
    try:
        data = json.loads(path.read_text())
    except (OSError, UnicodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def event_records(path):
    if not path.is_file():
        return
    with path.open(errors="replace") as lines:
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                yield event


def atomic_json(path, obj, *, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            if compact:
                # Keep the large indices readable at one run, reply, or snapshot per line.
                blocks = []
                for key, value in obj.items():
                    prefix = json.dumps(key) + ": "
                    if isinstance(value, dict) and len(value) > 20:
                        entries = ["    " + json.dumps(k) + ": " + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                                   for k, v in value.items()]
                        blocks.append("  " + prefix + "{\n" + ",\n".join(entries) + "\n  }")
                    else:
                        blocks.append("  " + prefix + json.dumps(value, ensure_ascii=False, indent=2).replace("\n", "\n  "))
                file.write("{\n" + ",\n".join(blocks) + "\n}\n")
            else:
                json.dump(obj, file, ensure_ascii=False, indent=2)
                file.write("\n")
            file.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


class Inventory:
    def __init__(self, history):
        self.history = history
        self.responses = defaultdict(list)
        self.snapshots = {}
        self.manifests = {}

    def relative(self, path):
        return path.relative_to(self.history).as_posix()

    def reference(self, path):
        if not path.is_file():
            return None
        return {"path": self.relative(path), "sha256": digest(path.read_bytes())}

    def runs(self):
        for tree in TREES:
            for parent, dirs, files in os.walk(self.history / tree):
                dirs[:] = sorted(name for name in dirs if name not in {".git", "code_snapshot"})
                if "job.json" in files:
                    yield Path(parent)
                    dirs[:] = []

    def manifest_dir(self, path):
        for parent in (path, *path.parents):
            if parent == self.history:
                break
            if (parent / "manifest.json").is_file():
                return parent
        return None

    def snapshot(self, parent):
        if not parent:
            return None
        name = self.relative(parent)
        if name not in self.manifests:
            manifest = object_at(parent / "manifest.json")
            directory = parent / "code_snapshot"
            code_id = None
            if directory.is_dir():
                files = {p.relative_to(directory).as_posix(): digest(p.read_bytes())
                         for p in sorted(directory.rglob("*")) if p.is_file()}
                code_id = json_digest(files)
                self.snapshots.setdefault(code_id, {"file_count": len(files), "paths": []})["paths"].append(self.relative(directory))
            self.manifests[name] = (manifest, code_id, self.reference(parent / "manifest.json"))
        return self.manifests[name]

    def log_call(self, path, run_id, failures):
        item = object_at(path)
        stage = item.get("stage")
        for message in item.get("errors") or []:
            failures.update(failure_codes(message, stage))
        diagnostics = item.get("diagnostics") or {}
        prompt = item.get("messages")
        retrieval = []
        for message in prompt or []:
            if not isinstance(message, dict) or message.get("role") != "user":
                continue
            try:
                payload = json.loads(message.get("content", ""))
            except (TypeError, ValueError):
                continue
            if isinstance(payload, dict):
                for field in ("retrieved", "references", "rag"):
                    if field in payload:
                        retrieval.append({"field": field, "sha256": json_digest(payload[field])})
        response = item.get("response")
        response_id = digest(response.encode()) if isinstance(response, str) else None
        if response_id:
            self.responses[response_id].append(self.relative(path))
        return {
            "file": path.relative_to(self.history / run_id).as_posix(),
            "stage": stage,
            "model": item.get("model"),
            "prompt_sha256": json_digest(prompt) if prompt is not None else None,
            "retrieval": retrieval or None,
            "response_sha256": response_id,
            "generation": {k: item.get(k, diagnostics.get(k)) for k in GENERATION_KEYS},
        }

    def run(self, path):
        run_id = self.relative(path)
        refs = {name: ref["sha256"] for name in RUN_ARTIFACTS if (ref := self.reference(path / name))}
        job = object_at(path / "job.json")
        ctx = object_at(path / "context.json")
        configuration = dict(job.get("rag") or {}, **(ctx.get("rag") or {}))
        llm = ctx.get("llm") or job.get("llm") or {}
        tech = ctx.get("technology") or job.get("technology") or {}
        circuit = ctx.get("circuit") or {}
        card = object_at(path / "card.json") or circuit.get("card") or job.get("golden_card")
        pin_map = object_at(path / "pin_map.json") or job.get("pin_map") or None
        batch_manifest, code_id, manifest_ref = self.snapshot(self.manifest_dir(path)) or ({}, None, None)
        failures = Counter()
        for name in ("logs/events.jsonl", "trace.jsonl"):
            for e in event_records(path / name):
                msg = e.get("msg") or e.get("error") or ""
                if e.get("code") or e.get("level") in ("WARN", "ERROR") or e.get("error"):
                    failures.update(failure_codes(msg, e.get("stage"), e.get("code")))
        stderr = path / "pipeline.err"
        if stderr.is_file() and stderr.stat().st_size:
            for line in stderr.read_text(errors="replace").splitlines():
                failures.update(failure_codes(line))
        calls = [self.log_call(p, run_id, failures) for p in sorted(path.glob("logs/llm/*.json"))]
        models = {m for m in (*((llm.get("agents") or {}).values()), *(llm.get("voters") or []),
                             *(call["model"] for call in calls)) if isinstance(m, str) and m}
        candidates = {}
        versions = set()
        for cand_dir in sorted((path / "work").glob("cand*")):
            if not cand_dir.is_dir():
                continue
            result_file = cand_dir / "result.json"
            result = object_at(result_file)
            sources = dict(result.get("test_sources") or {})
            for tid, data in (result.get("tests") or {}).items():
                source = data.get("source")
                if source:
                    sources.setdefault(tid, source)
                elif data.get("fallback"):
                    sources.setdefault(tid, "draft_fallback")
                for error in data.get("errors") or []:
                    failures.update(failure_codes(f"{tid}: {error}"))
            for error in result.get("issues") or []:
                failures.update(failure_codes(error))
            for listing in sorted(cand_dir.glob("*.lis")):
                with listing.open(errors="replace") as file:
                    for line in file:
                        if match := VERSION.search(line):
                            versions.add(match[1])
                        if "**error**" in line.lower() or "fatal" in line.lower():
                            failures.update(failure_codes(line))
            candidates[cand_dir.name] = {"result": self.reference(result_file), "model": result.get("model"),
                                         "sources": sources or None, "rules_passed": result.get("rules_passed")}
        old_verify = object_at(path / "stages/05_verify.json").get("data") or {}
        if not candidates:
            for candidate in old_verify.get("runs", []):
                key = "cand" + str(candidate.get("candidate", len(candidates)))
                candidates[key] = {"result": self.reference(path / "stages/05_verify.json"), "model": candidate.get("model"),
                                   "sources": None, "rules_passed": candidate.get("rules_passed")}
                for error in candidate.get("issues") or []:
                    failures.update(failure_codes(error))
        model_records = batch_manifest.get("models") or {}
        return {
            "topology": (ctx.get("topology") or {}).get("id") or job.get("topology"),
            "subckt": circuit.get("subckt"),
            "pins": circuit.get("ports"),
            "analyses": [a.get("id") for a in ctx.get("analyses") or job.get("analyses") or [] if isinstance(a, dict)],
            "state": object_at(path / "logs/status.json").get("state"),
            "configuration": configuration or None,
            "batch_manifest": manifest_ref,
            "code_snapshot_sha256": code_id,
            "dut_sha256": refs.get("circuit.sp"),
            "circuit_card_sha256": json_digest(card) if card else None,
            "pin_map": pin_map,
            "technology": {k: tech.get(k) for k in ("id", "pdk", "corner", "corners", "lib_lines", "temps", "vdd")},
            "simulator": {"name": tech.get("simulator"), "versions": sorted(versions) or None},
            "models": {m: {"digest": (model_records.get(m) or {}).get("digest")} for m in sorted(models)},
            "candidates": candidates,
            "failure_codes": dict(sorted(failures.items())),
            "llm_calls": calls,
            "artifact_sha256": refs,
        }

    def fixtures(self):
        cases = {}
        for name, (run_path, paths, outcome) in FIXTURES.items():
            artifacts = [self.reference(self.history / run_path / path) for path in paths]
            cases[name] = {"run": run_path, "evidence_type": "historical_artifacts", "expected": outcome,
                           "artifacts": [ref for ref in artifacts if ref],
                           "missing_artifacts": [p for p, ref in zip(paths, artifacts) if ref is None]}
        return cases

    def build(self):
        runs = {self.relative(p): self.run(p) for p in self.runs()}
        source_counts = Counter(s for run in runs.values() for c in run["candidates"].values() for s in (c["sources"] or {}).values())
        by_tree = Counter(name.split("/", 1)[0] for name in runs)
        return {
            "schema_version": 1,
            "history_root": str(self.history),
            "index_notes": {
                "null": "Metadata not present in the available artifact. No inference or backfill from the current configuration.",
                "failure_counts": "Occurrences in recorded events, candidate reports and simulator listings may describe the same failure.",
                "path_resolution": "Run keys and paths are relative to history_root. llm_calls.file and artifact_sha256 keys are relative to their run.",
                "hashes": "File hashes cover original bytes. Prompt, retrieval, card and snapshot hashes use sorted compact JSON; response hashes cover exact stored UTF-8 text.",
                "coverage": "Job-bearing runs in runs, batch and bench. Explicit recorded result sources are preserved; legacy per-test source fields may be unavailable.",
            },
            "counts": {"runs_by_tree": dict(by_tree), "calls": sum(len(r["llm_calls"]) for r in runs.values()),
                       "unique_responses": len(self.responses), "duplicate_responses": sum(len(p) - 1 for p in self.responses.values()),
                       "source_tags": dict(sorted(source_counts.items()))},
            "fixtures": self.fixtures(),
            "runs": runs,
            "response_refs": dict(sorted(self.responses.items())),
            "code_snapshots": self.snapshots,
        }


def failure_codes(message, stage=None, explicit=None):
    found = set(CODE_PATTERN.findall(str(message)))
    if isinstance(explicit, str) and CODE_PATTERN.fullmatch(explicit):
        found.add(explicit)
    if not found and message:
        code = errcodes.classify(message, stage=stage)["code"]
        if code not in {"E_IGNORE", "E_OTHER"}:
            found.add(code)
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    history = args.history.resolve()
    missing = [name for name in TREES if not (history / name).is_dir()]
    if missing:
        parser.error(f"missing evidence roots under {history}: {', '.join(missing)}")
    if args.output.resolve().is_relative_to(history):
        parser.error("output must be outside the historical evidence tree")
    evidence = Inventory(history).build()
    atomic_json(args.output, evidence, compact=True)
    print(json.dumps(evidence["counts"], sort_keys=True))
    print(args.output)


if __name__ == "__main__":
    main()
