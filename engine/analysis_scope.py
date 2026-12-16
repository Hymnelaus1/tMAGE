"""Selection, coverage and atomic checkpoints for the raw analysis pipeline."""
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path


LIST_KEYS = {"stimulus": "testbenches", "measure": "measurements"}
MEAS = re.compile(r"^\s*\.meas(?:ure)?\s+(?:(?:ac|dc|tran|op|noise|sp)\s+)?(\w+)(?=\s)", re.I)
METRIC_ALIASES = {
    "bw_3db": "bw", "gbw": "ugf", "zpower": "power", "acm_db": "gaincm",
    "aps_db": "gainpsrr", "avdd_db": "gainpsrr",
}


def metric_name(name):
    name = name.lower()
    return METRIC_ALIASES.get(name, name)


@dataclass(frozen=True)
class AnalysisScope:
    analysis_id: str
    test_ids: tuple[str, ...]
    requested_metrics: tuple[str, ...]

    @property
    def metrics(self):
        # Silicon area is not an HSPICE .meas result.
        return tuple(metric_name(m) for m in self.requested_metrics if m.lower() != "zsarea")

    def context(self, ctx):
        return {**ctx, "analyses": [a for a in ctx.get("analyses", []) if a["id"] == self.analysis_id]}

    def scenario(self, scenario):
        out = {"tests": [dict(t, metrics=list(self.requested_metrics)) for t in (scenario or {}).get("tests", [])
                         if t["id"] in self.test_ids]}
        out["order"] = [tid for tid in (scenario or {}).get("order", self.test_ids) if tid in self.test_ids]
        return out

    def entries(self, stage, data):
        key = LIST_KEYS[stage]
        return {key: [x for x in (data or {}).get(key, []) if isinstance(x, dict) and x.get("test_id") in self.test_ids]}

    def coverage(self, stage, data):
        key = LIST_KEYS[stage]
        entries = data.get(key)
        if not isinstance(entries, list):
            return [f"{key} must be an array"]
        seen = {tid: set() for tid in self.test_ids}
        errors = []
        for entry in entries:
            tid = entry.get("test_id") if isinstance(entry, dict) else None
            if not isinstance(tid, str) or tid not in seen:
                errors.append(f"Unexpected test_id {tid!r}; requested: {', '.join(self.test_ids)}")
                continue
            if stage == "stimulus":
                if seen[tid]:
                    errors.append(f"{tid}: duplicate testbench")
                seen[tid].add(tid)
                for field in ("file", "netlist_text"):
                    if not isinstance(entry.get(field), str) or not entry[field].strip():
                        errors.append(f"{tid}: {field} must be a nonempty string")
                continue
            statement = entry.get("statement")
            if not isinstance(statement, str) or not statement.strip():
                errors.append(f"{tid}: statement must be a nonempty string")
                continue
            for line in statement.replace("\\n", "\n").splitlines():
                if not line.strip() or line.lstrip().startswith("+"):
                    continue
                match = MEAS.match(line)
                if not match:
                    errors.append(f"{tid}: expected a complete .meas statement")
                    continue
                name = match[1].lower()
                if name in seen[tid]:
                    errors.append(f"{tid}: duplicate .meas name {name}")
                seen[tid].add(name)
        for tid, names in seen.items():
            if not names:
                errors.append(f"{tid}: missing {'testbench' if stage == 'stimulus' else 'measurements'}")
            elif stage == "measure":
                errors += self.missing_metrics(tid, names)
        return errors

    def missing_metrics(self, tid, names):
        present = {metric_name(name) for name in names}
        missing = [m for m in self.metrics if m not in present]
        return [f"{tid}: missing metrics {', '.join(missing)}"] if missing else []


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def file_digest(path):
    try:
        with Path(path).open("rb") as stream:
            h = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
            return h.hexdigest()
    except OSError:
        return None


def atomic_json(path, data):
    """Replace a same-directory file after its new JSON is fully written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


class AnalysisCheckpoint:
    def __init__(self, directory, identity):
        self.directory = directory
        self.identity = digest(identity)
        self.inputs = identity

    def read(self, name):
        try:
            record = json.loads((self.directory / f"{name}.json").read_text())
        except (OSError, ValueError):
            return None
        if not isinstance(record, dict) or record.get("identity") != self.identity:
            return None
        return record.get("data")

    def write(self, name, data):
        atomic_json(self.directory / f"{name}.json", {"version": 1, "identity": self.identity, "inputs": self.inputs, "data": data})
