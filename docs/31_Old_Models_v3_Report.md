# Model benchmark report

Generated 2026-11-20 10:27 by `scripts/recompute_scores.py` from `batch/model_bench_v3_old4_20261120` (saved `.ms0/.mt0` files re-parsed with the fixed parser; no HSPICE or LLM calls).

Setup: each model alone (3 voters = the same model), circuits DA / FCO / TSO, 3 runs each, 3 voted candidates per run, SAED 90 nm, HSPICE X-2025.06, prompts v2 (`config/prompt_versions/v2_manual`). Reference values come from the hand-simulated reference (`knowledge/ref_da.json`, `docs/17_Handoff_for_new_chat.md`).

Definitions: **clean majority** = a run where at least 2 of 3 candidates passed the sanity rules (no failed `.meas`, values in range) and agree within 5 %. **Accuracy** = winner metrics within 10 % of the reference. **Draft fallbacks** = tests where the model output did not run and the script draft was used (the model's own contribution is lower than the majority suggests).

## Summary per model

| Model | Clean majority (of 9) | DA | FCO | TSO | Accuracy | Timeouts/failed runs | Draft fallbacks | Avg time per run |
|---|---|---|---|---|---|---|---|---|
| command-r7b | 9 | 3/3 | 3/3 | 3/3 | 40/40 | 0 | 1 | 1013 s |
| deepseek-coder:6.7b | 1 | 0/3 | 0/3 | 1/3 | 2/5 | 2 | 9 | 1643 s |
| qwen3:4b-instruct (Q4) | 9 | 3/3 | 3/3 | 3/3 | 48/48 | 0 | 14 | 658 s |
| qwen3:4b-instruct Q8 | 6 | 3/3 | 0/3 | 3/3 | 33/33 | 3 | 21 | 462 s |

## Where and why models failed

Candidates dropped by the sanity check (count over 27 runs x 3 candidates = 81 per model), grouped by cause:

* **qwen3:4b-instruct (Q4)**: no dropped candidates
* **command-r7b**: no dropped candidates
* **qwen3:4b-instruct Q8**: 9x no measurements
* **deepseek-coder:6.7b**: 19x no measurements

## Per circuit: runs with a clean majority (of 3)

| Model | DA | FCO | TSO |
|---|---|---|---|
| qwen3:4b-instruct (Q4) | 3/3 (9/9 cands ok) | 3/3 (9/9 cands ok) | 3/3 (9/9 cands ok) |
| command-r7b | 3/3 (9/9 cands ok) | 3/3 (9/9 cands ok) | 3/3 (9/9 cands ok) |
| qwen3:4b-instruct Q8 | 3/3 (9/9 cands ok) | 0/3 (0/9 cands ok) | 3/3 (9/9 cands ok) |
| deepseek-coder:6.7b | 0/3 (1/9 cands ok) | 0/3 (3/9 cands ok) | 1/3 (4/9 cands ok) |

## Reading the table

* Scores before the parser fix are **not comparable**: they counted the 25.0 / 1.0 artefact as a measurement. Use this report, not `22_Benchmark_Findings.md`, for conclusions.
* Timeouts: runs cut by the 45-minute batch cap are listed separately; they say the model was too slow on the Jetson, not that it was wrong.
* Details of the individual errors and the resulting prompt pitfalls: `20_Observed_Errors.md`, `config/prompt_versions/v3_pending_pitfalls.json`.
