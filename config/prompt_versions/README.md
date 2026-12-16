# Prompt versions
- v1_old: before 2026-10-26 (Turkish stage goals in stages.json, no HSPICE-manual rules in the measure agent).
- v2_manual: English stage goals + 8 measure rules and 3 pitfalls taken from the HSPICE manual. Used by batch/model_bench_20261026.
To roll back: copy the two JSON files from v1_old into config/. Do NOT edit config/ while a benchmark is running; prompts are read on every call.
- v3_pitfalls: v2 plus 6 measure and 4 stimulus pitfalls from the benchmark (active from 2026-10-27, commit "Add benchmark pitfalls"). The fake 25.0/1.0 pitfall was not added because the parser bug is fixed; the cross-testbench cmrr pitfall already existed. v3_pending_pitfalls.json is the source list.
- v5_mirror: active DA Lab current-mirror prompts. Jobs select these with `rag.prompt=v5`. All six DA analyses use the five-pin mirror DUT.
- v4_2026-11-28: frozen copy of `config/agent_prompts_v4.json` as first committed (Golden90, modular RAG). Snapshot only; the live file is `config/agent_prompts_v4.json`.
- v4_2026-12-02: frozen copy of the live v4 prompts after the 12-01 edits (vbias rule, `.meas` derivative rule). Snapshot only; v4 itself is never overwritten by the detdecks work: `detdecks=recipes` (lab config `v6_recipes`) only appends a runtime note to the system message, built from `engine/detdecks.py`; `detdecks=off` gives exactly the v4 behaviour (the lab configs `v4`, `v4_cards`, `v4_cards_books` and `v5_mirror` all pass `off`).
