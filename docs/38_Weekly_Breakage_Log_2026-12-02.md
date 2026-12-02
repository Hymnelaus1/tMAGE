# Weekly breakage log, 2026-11-29 -> 2026-12-02 (for the Opus decision)

Scope: read-only audit of `runs/`, `git status`, prompts and the DA lab. Nothing in code/config was changed. Golden = Golden90 DA (`gain 36.4985 dB, cmrr 74.544, psrr 36.4994, PM 86.64, SR 148.95 V/us, vos -3.98 mV, P 195.5 uW`).

## 0. State of the tree
* Last commit is 2026-11-29 15:21 (handoff). Since then **13 files modified and 5 untracked, none committed** (pipeline.py +177, da_lab_llm.py, da_lab.py, handoff.py, llm.py, rag.py, rag90.py, error cards, `agent_prompts_v4.json`, new `config/prompt_versions/v5_mirror/`, `AGENTS.md`, `scripts/backup_version.sh`).
* All python compiles (`py_compile` OK). No syntax breakage.
* Version backups exist in `~/tmage-version-backups/` (9 snapshots, 2026-12-02).
* Handoff step 1 (wire retry v2) was done in the working tree (pipeline.py), but the handoff's validation (`retry_replay.py`, short full run) is not recorded anywhere.

## 1. What is broken / suspicious (ranked)

**B1. 12 of 26 runs since 11-29 produced no result (11 DA90 + 1 `amp_llm`).** All 11 DA90 failures are the same: `Stage 'stimulus' did not produce valid output in 3 attempts` (qwen3:8b, Jetson). Causes in the LLM logs:
* `JSON could not be parsed: output was cut off` at the 3500-token cap (410-430 s per attempt, 3 attempts = 12-17 min wasted per run). Matches handoff finding: cut-offs are repetition loops, not long answers.
* `DA90 vbias pin uses node 'vbias' without ...` (7-9 errors/attempt, e.g. 12-01 21:31): the model leaves the bias pin floating or on VCM. The vbias rule was in `agent_prompts_v4.json` by its 12-01 18:11 mtime, yet runs 18:25, 20:29 and 21:31 still failed.
* Failed runs: 11-29 150412, 161252; 11-30 105328, 133705, 142629; 12-01 125711, 131851, 174002, 182531, 202942, 213119. The 12th (12-01 130147 `amp_llm`, topology DA) failed in `spec`: `unknown port: 1, 2, 3, 4, 5, 6` x3, mixed models, no rag config.

**B2. The "6/6 testbenches" numbers are mostly the script draft, not the model.** Every successful run lists `cmrr, psrr, tran_slew` (sometimes `offset`) as "completed from the script draft". The last run (12-02 14:02) is **0/6 written by the model**. The model has never produced a working cmrr/psrr deck this week. So the headline accuracy (gain 36.4985, PM 86.64, cmrr 74.544 exact golden values) is the draft's, not the LLM's.

**B3. Run-to-run drift with identical inputs.** Same DUT, same Jetson qwen3:8b, same config:
| run | gain dB | cmrr | PM | SR vs golden |
|---|---|---|---|---|
| 11-30 11:34 .. 12-01 10:35 | 36.50 | 74.54 | 86.64 | +3.3% |
| 11-30 14:38 | 35.11 | 71.78 | 87.63 | -4.7% |
| 12-01 10:03 / 10:18 | 33.37 | 65.46 | 86.52 | +11.1% |
| 12-01 10:43 | 32.84 | 66.24 | 88.73 | **-26.6%** |
| 12-02 14:02 | 34.57 | 70.13 | 87.75 | -4.0% |
Gain differing 3.6 dB between runs means the model-written ac_loop deck biases the DUT differently (servo/VCM/vbias), i.e. the testbench is not reproducible.

**B4. Slew rate is the original problem and is still not stable.** Values: +3.3%, -4.7%, +11.1%, -26.6%, **-100% (12-01 17:52: SR = 71.4, i.e. the model wrote `par('i(vdiff)*1e-6')`, a V/us number in a V/s field, plus a wrong sensor name)**, -4.0%, -6.0% (v5 single test). Tolerance is 5%. Only the script-draft pulse (`0.7 1 20n 100p 100p 150n 400n` from `card.slew_pulse`) lands near it. The plain voltage-follower SR (143 V/us baseline) also differs from golden 148.95 because the textbook value for the mirror is 156.1.

**B5. vos is wrong whenever the model writes the stimulus.** `+0.1358 V`, `-0.0525 V` (multiple runs) vs golden `-0.00398 V` (limit 10 mV). Only runs where `offset` fell back to the draft (12-01 10:03/10:18) or the run of 11-30 13:44 reach `-0.0042`. Likely the follower input is not at VCM or the sweep point is off. The report's "Specification check" only passed for 12-02 14:02 (-6.5 mV).

**B6. v5 (current-mirror) is wired but has never been validated end-to-end.**
* The only v5 run (12-02 13:57, config `v5_mirror`, 1 test) recorded `rag.prompt: "v4"` in its `job.json`, i.e. it ran **v4 prompts on the five-pin DUT** (hence the draft deck with `Iref/Mref`). Result SR 140.2 V/us, textbook 156.1, golden TB 140.2 (golden JSON 148.95).
* `handoff.py`, `da_lab_llm.py` and `v5_mirror/agent_prompts.json` all carry the same mtime **14:57:52** (a bulk write), after that run. So v5 prompt selection (`rag.prompt=v5`) has had zero runs since being wired.
* `v5_mirror` text drops "servo / vbias" rules and says "no DC servo, balanced +-0.5". It is a different DUT (5 pins, internal Iref 160 uA). It cannot be compared with the v4 numbers above.
* Mismatch to watch: v5 sets `card.tail_mirror_ua`; `rag.py` `card_draft` and `pipeline.py` (lines ~518, ~589) read it. Untested together.
* Mirror SR gap: mirror 140.2 vs baseline (voltage-biased) 143.0 vs golden 148.95. Gap to golden is -5.9% (tolerance 5%), so the mirror does not yet meet the golden SR.

**B7. Misc.**
* `pipeline.err` is empty in every run (errors only in `logs/run.log`).
* `docs/24_All_Runs_Log.md` stops at 11-29: this week's 24 runs are not logged there. `ROADMAP.md`/handoff not updated after 11-29.
* `rag90._rank` now returns `[]` for DA90+tran_slew (removes reference decks), so RAG gives the slew stage no example. Intentional per the comment, but it is a change that was made while SR was failing; effect not measured.
* The vbias rule is injected into `system` by `_build_messages_v4` only for DA90; the 5-pin v5 card has no vbias so it is skipped (OK).

## 2. Evidence paths
* Failure logs: `runs/<id>/logs/run.log`, `logs/llm/00N_stimulus_c0_a1.json`
* v5 run: `runs/20261202_135732_da_lab_chk_135707/` and `<scratchpad>/da_lab_runs/135707_004/result.json` (temp, may be cleaned)
* Latest v4: `runs/20261202_140207_da_lab_chk_140148/`
* SR unit slip: `runs/20261201_175229_da_lab_chk_175211/stages/04_measure.json`

## 3. Decisions to take with Opus
1. **Commit point.** Tag the tree before more changes (user runs commit; no Claude attribution per project rule). Which of the 13 modified files are keepers?
2. **Reproducibility first.** Should the testbench stage be locked to a script draft (model only fills measurements) until the model passes cmrr/psrr on its own? Needs a per-test fallback metric in the report (already present as "script draft").
3. **Slew method.** Adopt the current-mirror (instructor's suggestion) as the DUT for SR work: run `v5_mirror` for real (`rag.prompt=v5` in `job.json`), 6 tests, 3 repeats, and compare against golden within 5%. Decide Iref (160 uA now) and how to account for the 5.9% gap (sensor/pulse window or the DUT itself).
4. **Stimulus loop failures.** Wire/verify retry v2 (loop abort, compact repair, per-test split) before any more qwen3:8b DA runs; every failed run costs 7-17 min.
5. **Model.** qwen3:8b on Jetson fails stimulus ~50% of the time; the handoff lists qwen3:4b-instruct and command-r7b on the 4060 as candidates.

## 4. DA lab failure taxonomy (extracted from 26 runs' events.jsonl, 2026-12-02)
Count = occurrences / number of runs.
| # | Symptom | Where | Count | Result |
|---|---|---|---|---|
| P1 | `vbias` pin without a DC source (all 6 tests, every attempt) | stimulus validator | 16/12 runs (cmrr, psrr), 12/11 (ac_loop, tran_slew, offset, power) | attempts burned, then 0 answer |
| P2 | JSON cut off at 3500-token cap (repetition loop) | stimulus | 17/8 + 3/1 | 0 answer or draft |
| P3 | PSRR supply source has no `AC` | stimulus validator | 10/10 | retry, then draft |
| P4 | tran_slew wiring: follower not wired, DUT instance replaced, wrong PULSE | stimulus validator | ~18/5 | retry |
| P5 | missing CUT instance / no analysis card / wrong pin count | stimulus validator | ~10/6 | retry |
| P6 | tran_slew measure `max deriv(v(vout))` = HSPICE syntax error | measure -> HSPICE | 12/12 (every successful run) | tran_slew ALWAYS falls back to draft |
| P7 | cmrr/psrr twin-DUT deck: `duplicate element vbias` / `vbias_source`, `attempts to redefine cl` | measure -> HSPICE | 24/14 | cmrr, psrr ALWAYS fall back to draft |
| P8 | stimulus omitted whole tests (cmrr, psrr, tran_slew, offset, power_area) | stimulus merge | 4/4 each | draft fill |
| P9 | `.meas vos` failed | offset | 2/2 | draft |

Root causes: P1/P3-P5 come from the model ignoring card rules (validator catches them, retries do not fix them). P2 is the loop bug (retry v2 target). P6 is a prompt/model habit: `deriv()` is not valid HSPICE; the v4 text told it `max deriv(v(vout))` until the 12-01 edit. P7 is a structural prompt gap: the twin-DUT deck needs unique element names (`vbias1/vbias2`, one `cl` per copy) and the prompt never says so.

Proposed fixes (not applied, need decision): (a) auto-inject the `Vbias` source in the stimulus post-processor instead of asking the model; (b) PSRR: patch `ac 1` on the second copy's VDD in code; (c) rewrite `deriv(...)` to the cder/vder sensor in a measure post-processor; (d) rename duplicate elements in twin-DUT decks in a post-processor; (e) retry v2 loop abort; (f) report "model vs draft" per test so a draft is never counted as an LLM success.

## 5. Root cause per draft-fallback test (3-run check 2026-12-02, runs 155038 A / 160902 B, compared with knowledge/golden90/01_DA/tb_*.sp)
* cmrr: golden = 2 copies, copy 1 inputs both on `vcm ... ac 1` (common mode) -> vout, copy 2 balanced +-0.5 -> vout2, measure on two DIFFERENT outputs. Model: copy 2 is a clone of copy 1 (same balanced drive), no common-mode source, measures ad and acm both on `vout`. Autofix renamed `cl`->`cl_2` and dropped the 2nd `.ac`, so the deck now RUNS: ad=acm -> cmrr=0, accepted (0 is inside 0..220). Before autofix the deck crashed -> draft. Never model-correct in any v4 run.
* psrr: golden = copy 1 on its own supply `vddn ... ac 1` with no input AC, copy 2 balanced on clean vdd -> vout2. Model: AC 1 on the shared `vdd` (both copies), inputs still AC-driven, both measures on `vout` -> psrr=0. Run B: 3 copies, measures all on `vout`.
* offset: golden = follower (vinn tied to vout), `vin` DC sweep, vout-vinp. Model: open loop with balanced inputs, measures v(vout)-v(vcm) -> -0.613 V (open-loop output level, not an offset) -> rejected -> draft. Prompt says "follower" but model copies the ac_loop block.
* tran_slew (B): model looped 20x on the tran_slew block (E_REPEAT_LOOP), JSON cut at 3500 tokens, 3 IDENTICAL attempts (same prompt, deterministic) -> no complete entry -> draft. Every test after it in the JSON (offset, power_area) was lost too -> draft.
* tran_slew values: model/draft decks use PULSE 1n edges, `.tran 20p`, levels from ICMR; golden uses 0.7->1.0, 100p edges, `.tran 5p 350n`. A matched by luck (149.3 vs 147.2); B draft 96.97 vs golden 102.46 (-5.4%). The lab card has no slew_pulse, so the draft does not use golden pulse.
* Report bug: lab rows show dev% +143 / +54 / -535 for values within 2-5%: dev_pct mixes units (V/s vs V/us, W).
