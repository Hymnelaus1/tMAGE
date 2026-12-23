# Tests: tiers and categories

Entry point: `scripts/t.sh` (runs `tests/tiers.py`; modules are listed in `tests/tiers.json`).

| command | what | time |
|---|---|---|
| `scripts/t.sh mini` | 9 fast modules, at least one per category, plus `test_mini.py` (imports every engine module, parses one circuits/ netlist, loads one card) | < 1 s |
| `scripts/t.sh cat NAME` | one category: parse, measure, llm, report, infra | 0.1-0.6 s |
| `scripts/t.sh smoke` | every layer-1 module (all categories) + one script-mode HSPICE run of DA90_golden compared with `runs/v55int/regress27/nollm/DA90_golden.record.json` (5 % rule of regress27.compare). `--no-hspice` skips the run | 2 s + about 2 min |
| `scripts/t.sh milestone TAG [--run]` | prints (or with --run executes) `runs/evening_regress.sh TAG` (regress27 vs e2e_v1/B and v5.5, gate) and the 8 fault cases of validation/diag/run_case.py, no LLM | hours |
| `scripts/t.sh list` | categories and the mini set | |

Categories: parse (netlist, blocks, device classes, PDK elements), measure (cards, test decks, servo, slew, guards, extras),
llm (llm, skills, decisions, voting, tech brief, case base, diagnosis), report (report, recommendations, document conditions),
infra (gate, lane B, mini smoke). Every module must be in exactly one category: the runner fails with a message when a
new `test_*.py` (or an entry of the L1 list in `run_tests.py`) is missing from `tiers.json`.

When to use which:
- every small change: `mini`, or `cat NAME` of the area touched;
- before committing an engine change: `smoke`;
- milestone (tag, release): `milestone TAG --run`.

`tests/run_tests.py` (all L1 modules, `--hspice` for layer 2) still works unchanged. Exit code is 1 on any failure.
