#!/usr/bin/env python3
"""Phase 0 harness (docs/51): runs scripts/v3_da_matrix.py main() in-process with the first prompt changed.

  V1  describe() without "suggested"; task text "Give a value for every parameter of every test."
  V2  V1 + the text of validation/llm_f0/lessons_v2.txt as a "lessons" field of the first user message
Everything else (script fallback for omitted params, validators, rounds) is untouched. engine/ app/ scripts/ are not edited.
Usage: source config/env.sh; python3 validation/llm_f0/run_f0.py --variant V1 <v3_da_matrix.py args>
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "scripts")]
import v3_da_matrix as MX  # noqa: E402  (puts engine/ app/ scripts/ on sys.path)
import agent  # noqa: E402
import methods  # noqa: E402

TASK = "Plan every test in 'tests'. Give a value for every parameter of every test."
LESSONS = (HERE / "lessons_v2.txt").read_text()
_orig_describe = methods.describe
_dumped = set()


def describe_nosugg(card):
    d = dict(_orig_describe(card))
    d.pop("suggested", None)
    return d


def make_first_messages(variant):
    def first_messages(card, tests):
        user = {"circuit_card": agent._card_view(card), "methods": methods.describe(card)}
        if variant == "V2":
            user["lessons"] = LESSONS
        user["tests"] = tests
        user["task"] = TASK
        msgs = [{"role": "system", "content": agent.SYSTEM},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False, separators=(",", ":"))}]
        blob = json.dumps(msgs)
        if '"suggested"' in blob or "suggested value" in blob:
            raise RuntimeError("prompt leak: suggestions still in the first message")
        if variant not in _dumped:
            _dumped.add(variant)
            (HERE / f"prompt_{variant}.json").write_text(json.dumps({"variant": variant, "circuit": card.get("subckt"), "messages": msgs}, indent=1, ensure_ascii=False))
        return msgs
    return first_messages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=["V1", "V2"])
    a, rest = ap.parse_known_args()
    methods.describe = describe_nosugg          # agent.M is the methods module -> agent.M.describe is patched
    agent.first_messages = make_first_messages(a.variant)   # Agent.run looks the name up in agent's globals
    assert agent.M.describe is describe_nosugg
    sys.argv = ["v3_da_matrix.py"] + rest
    return MX.main()


if __name__ == "__main__":
    sys.exit(main())
