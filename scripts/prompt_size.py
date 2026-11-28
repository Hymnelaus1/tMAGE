#!/usr/bin/env python3
"""Prompt size check for the Modular RAG configs C0-C3 (no LLM call). Usage: python3 scripts/prompt_size.py [--show DA90 stimulus C3]"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
import handoff  # noqa: E402
import rag90  # noqa: E402

TESTS = [("ac_loop", ["gain", "bw", "ugf", "phase_margin"]), ("cmrr", ["cmrr"]), ("psrr", ["psrr"]),
         ("tran_slew", ["slewrate"]), ("offset", ["vos"]), ("power_area", ["power"])]
CONFIGS = {"C0": {"prompt": "v3", "rag": "off", "drafts": True}, "C1": {"prompt": "v4", "rag": "off", "drafts": False},
           "C2": {"prompt": "v4", "rag": "cards", "drafts": False}, "C3": {"prompt": "v4", "rag": "cards_books", "drafts": False}}


def fake_ctx(card, rag):
    return {"job_id": "x", "technology": {"id": "saed90", "label": "SAED 90 nm", "vdd": 1.2, "lib_lines": {"TT": "/opt/synopsys/edk/SAED90nm_PDK_10222017/x.lib TT"}, "devices": {}, "notes": []},
            "circuit": {"file": "dut.inc", "subckt": card["subckt"], "ports": card["pins"], "port_hints": handoff.port_hints(card["pins"]), "params": [],
                        "adapted": False, "supply_hint": None, "card": card},
            "topology": {"id": card["id"][:2], "label": card["id"], "desc": ""},
            "analyses": [{"id": i, "label": i, "description": "", "metrics": m, "params": {}} for i, m in TESTS],
            "verification": {}, "llm": {}, "rag": {"num_ctx": 8192, "loo": True, **rag}}


def messages(card, cfg, stage, run):
    ctx = fake_ctx(card, cfg)
    (run / "context.json").write_text(json.dumps(ctx))
    (run / "circuit.sp").write_text(".subckt %s %s\n* body\n.ends\n" % (card["subckt"], " ".join(card["pins"])))
    spec = {"port_roles": card["roles"], "circuit_summary": "x", "assumptions": [], "open_questions": []}
    scen = {"tests": [{"id": i, "analysis_id": i, "purpose": "p", "connections": {}, "sweep": {}, "metrics": m} for i, m in TESTS], "order": [t[0] for t in TESTS]}
    stim = {"testbenches": [{"test_id": i, "file": i + ".sp", "netlist_text": "vdd vdd 0 1.2\\nvss vss 0 0\\nxi0 %s %s\\ncl vout 0 1p\\n.op\\n.ac dec 20 1 10g" % (" ".join(card["pins"]), card["subckt"])} for i, _ in TESTS]}
    ov = {"spec": spec, "scenario": scen, "stimulus": stim}
    return handoff.build_messages(run, stage, ov)


def main():
    show = sys.argv[sys.argv.index("--show") + 1:] if "--show" in sys.argv else None
    run = Path(tempfile.mkdtemp())
    print("%-6s %-8s %-4s %-5s %8s %8s %8s" % ("card", "stage", "cfg", "role", "chars", "tokens~", "total~"))
    for cid in ("DA90", "TSO90", "FCO90"):
        card = json.loads((ROOT / "knowledge" / "golden90" / "circuits" / (cid + ".json")).read_text())
        for stage in ("stimulus", "measure"):
            for cn, cfg in CONFIGS.items():
                if cn == "C0":
                    import os
                    os.environ["TMAGE_IMPROVED"] = "1"
                msgs = messages(card, cfg, stage, run)
                tot = sum(len(m["content"]) for m in msgs)
                for m in msgs:
                    print("%-6s %-8s %-4s %-5s %8d %8d %8s" % (cid, stage, cn, m["role"], len(m["content"]), len(m["content"]) // 4, str(tot // 4) if m["role"] == "user" else ""))
                if show and show[:3] == [cid, stage, cn]:
                    for m in msgs:
                        print("-----", m["role"]); print(m["content"])
    card = json.loads((ROOT / "knowledge" / "golden90" / "circuits" / "DA90.json").read_text())
    for st in ("stimulus", "measure"):
        r = rag90.retrieve(fake_ctx(card, {"prompt": "v4", "rag": "cards_books"}), st, [t[0] for t in TESTS])
        print("DA90 retrieved sources (%s): %s" % (st, r["sources"]))
        assert not any(s.startswith("01_DA") for s in r["sources"]), "leave-one-out violated"


if __name__ == "__main__":
    main()
