# Plan: scripts as LLM skills + development memory (2026-12-16)

Planner: Opus 5.5. Workers: Sonnet 5.5. User direction: scripts stay; they become skills the LLM uses; the LLM gets real choices
where it is better (option c); development mistakes/wins become an LLM memory. DA frozen: everything here on TSO/FCO only.

## Why (measured)
6 agent runs (after_e11e13, qwen3:8b): the LLM gave 174 parameter values, 138 identical to the script suggestion, the other 36 were
`servo=true` copied from the script's round-1 feedback. Zero independent decisions. E14: no fixed script rule picks vcm on all six circuits
(reference vcm at 0.46-0.62 of the saturated range).

## Phases
| Phase | What | Engine change |
|---|---|---|
| **0** | Measure what the LLM knows: hide the suggestions, then add a short lesson memory | none (wrapper monkeypatches the prompt) |
| 1 | Skills: script functions the LLM calls (vcm_scan, slew_check, textbook_limits), choices logged vs suggestion | TSO/FCO gated |
| 2 | Memory: lessons from recommendations_log (CONFIRMED rules, WRONG as "do not"), topology-filtered, ~300 tokens | TSO/FCO gated |
| 3 | First real use: E14 vcm chosen by the LLM with vcm_scan + memory | TSO/FCO gated |

## Phase 0 (this run)
Harness: `validation/llm_f0/run_f0.py` wraps scripts/v3_da_matrix.py in-process and changes only the prompt:
- **V0** as today (suggestions shown) — existing runs after_e11e13 + e14rep are the baseline.
- **V1** suggestions hidden: `describe()["suggested"]` removed, the task text no longer says "left-out params take the suggested value";
  the card (icmr, bias, notes) and the parameter ranges stay. A left-out parameter still falls back to the suggestion inside the script,
  but is counted as "omitted", not as a model decision.
- **V2** = V1 + a lesson block (≤ 300 tokens) written from docs/recommendations_log.md (CONFIRMED rules and WRONG ones as "do not").
Models: qwen3:8b and qwen3:4b-instruct. Circuits: TSO90, FCO90, tso1_90, tso2_90, fcpm_90, fcpml_90. Repeats: 3.

Per parameter logged: suggestion, model value, omitted?, in range?; per test: rounds, validator problems, agent_default, final values.

### Criterion (written before; never changed after)
(Corrected once BEFORE the run, 2026-12-16: the absolute slew ≥ 0.9 clause failed V0 itself on 2 circuits.)
"Better" is also counted: a V1/V2 run that improves a V0 miss (FCO90/fcpml gain toward the reference, TSO90/fcpm slew ≥ 0.9) is listed separately.
Per parameter area (vcm of ac_loop/power, flo, servo, slew vl/vh):
- **independent**: in V1, ≥ 50 % of the model's values for that area are given (not omitted) and differ from the suggestion by > 1 %.
- **not worse**: every final metric of the run within 1 dB / 5 % of the V0 result of the same circuit, slew ratio ≥ 0.9 or not lower than V0's ratio (V0 is 0.876 on TSO90, 0.866 on fcpm_90), pair_steer ≤ 0.2,
  all MOS saturated, no agent_default — on ≥ 5 of 6 circuits in each repeat.
- An area is "LLM-capable" if both hold; "script area" otherwise.
- V2 vs V1: memory "helps" if the number of not-worse circuits rises or rounds fall, with no metric worse.
- Run-to-run spread from W7 (e14rep): V0 spread is 0 on every metric (3 runs). V1/V2 spread is measured over their own 3 repeats; a V1/V2 metric whose own spread crosses a limit counts as not-worse only if all 3 repeats pass.
- V2 lesson block: validation/llm_f0/lessons_v2.txt (written by the planner from the log before the run; note it states the E14 slew findings, which are measured but NOT yet applied in the engine).

Outputs: `validation/llm_f0/` (JSON per run, summary table), result entry in docs/recommendations_log.md.
