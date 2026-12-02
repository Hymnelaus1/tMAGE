# 39. Deterministic CMRR / PSRR / slew decks and prompt-method runs (2026-12-02)

Follows `docs/38_Weekly_Breakage_Log_2026-12-02.md`. DUT: Golden90 `diffamp_basic` (5T, SAED90 TT_12, VDD 1.2 V). Nothing here uses a golden testbench to *build* a deck; golden values are used only to judge results.

## 1. Why this change

In 26 DA-lab runs the small models never produced a working cmrr, psrr or tran_slew deck (docs/38 section 4-5). The three tests always fell back to the script draft, so "6/6 testbenches" mostly measured the draft, and every failed run burned 7-17 minutes of retries. Root causes, all structural:

| Test | What the model wrote | Result |
|---|---|---|
| CMRR | second DUT copy cloned from the first (same differential drive), both measures on `vout` | Ad = Acm, CMRR = 0 dB (inside the 0..220 sanity range, so accepted) |
| PSRR | no AC on the input of copy 1, roles of the two copies mixed | Avdd = -560 dB, PSRR = 559.99 |
| Slew rate | `.cder` as a dot command, trailing `when`, a second source on the pulse node, `.tran` stop shorter than the measure window, wrong pulse levels | HSPICE syntax error, no measurement |

Prompt rules and retries did not fix these (the validator catches them, the model repeats them). So the decks are now written by the script and the model only fills small slots.

## 2. Method (derived from the HSPICE User Guide and circuit theory)

Design written by an Opus agent from `hspice_sa.pdf` (Synopsys material, kept local, not in the repo) and validated in HSPICE against first-order estimates, without reading the golden testbenches.

* **CMRR / PSRR:** one `.ac` run on three identical DUT copies with shared DC bias: D (differential, AC 0.5 at 0 and 180 deg, gives Ad), C (both inputs on one AC 1 source, gives Acm), S (AC 1 on its own VDD, inputs DC only, gives Avdd). CMRR = Ad - Acm, PSRR+ = Ad - Avdd, in dB at 10 Hz. `.alter` and `.ac SWEEP` were rejected: each case lands in a separate result file, so the ratio cannot be formed in the deck. `.tf` agrees with the AC result and is kept as a cross-check.
* **Slew rate:** unity-gain follower; pulse levels VL = VDD/2 + 0.05 and VH = VDD - 0.25 (0.65 and 0.95 V; derived from the input range and the output limit, not from golden numbers); 50 ps edges; the peak slope comes from a 1 fF capacitor-current sensor (`cder`/`vder`, `max par('i(vder)/1e-15')`, V/s); the `.tran` stop time is computed from the same numbers as the pulse so every measure window fits.
* **Validators** (reject the old failure signatures): any gain below -200 dB; |Ad-Acm| or |Ad-Avdd| below 1 dB; Acm or Avdd not below Ad; Ad outside 10..80 dB; CMRR outside 20..140 dB or PSRR outside 6..120 dB; the output did not move over the pulse; slew rate outside 1e6..1e10 V/s; rise and fall slopes more than 2x apart.

First-order check (HSPICE vs hand estimate from `.op`): Ad 36.50 vs 36.55 dB, Acm -38.05 vs -37.8 dB, CMRR 74.54 vs 74.4 dB, PSRR 36.50 vs 36.5 dB, SR 149 V/us vs Itail/CL about 155 V/us.

## 3. What changed in the code

| File | Change | Reason |
|---|---|---|
| `engine/detdecks.py` (new) | builders for the cmrr/psrr and tran_slew decks, slot parser, validators | the script writes every element line; the model supplies VCM, VBIAS, CL, pulse levels at most |
| `engine/pipeline.py` | `run_det_test`, `det_skips`; `rag.detdecks` = `off` (default, old behaviour), `defaults` or `slots` | build the three tests from the skeleton; skip validating the model's own deck for them so no retries are wasted; a rejected slot set falls back to the card defaults and is tagged `skeleton_default` |
| `engine/autofix.py` (new), `engine/handoff.py`, `engine/rag.py`, `engine/rag90.py`, `engine/errcodes.py`, `engine/llm.py` | deterministic repairs of recurring model mistakes (vbias source, PSRR `AC 1`, follower wiring, derivative sensor), error codes, v5 prompt selection | work of the week of docs/38 that was never committed |
| `app/da_lab_llm.py` | configs `v4_det_defaults`, `v4_det_slots`; result labels `skeleton_slots`, `skeleton_default` | run the new path from the DA lab and show that a skeleton default is not a model success |
| `app/da_lab.py`, `app/static/da_lab.html` | per-transistor netlist editor and LLM check; run folder default is now `$TMPDIR/da_lab_runs` | the old default pointed into a session-specific temp path |
| `config/agent_prompts_v4.json`, `config/prompt_versions/v5_mirror/` | vbias, `.meas` and current-mirror prompt rules | v5 (instructor's current-mirror DUT) |
| `knowledge/error_cards*.json` | new error cards | RAG error hints |
| `scripts/detdecks_selftest.py` (new) | builds the skeleton decks, runs HSPICE, applies the validators, no LLM | proves the decks independent of any model |
| `scripts/backup_version.sh`, `AGENTS.md` | local version checkpoints before and after each change | rule: back up before and after every version |

Not committed on purpose: `knowledge/golden90/index/hspice_guide.json` (derived from the Synopsys manual, now git-ignored), `turnoff.md` (session note), books and the license server address.

## 4. Self-test without any LLM (`scripts/detdecks_selftest.py`)

| DUT / bias | CMRR dB | PSRR dB | SR rise / fall V/us |
|---|---|---|---|
| Golden90 sizes, VCM 0.9, VB 0.5, CL 1 pF | 74.544 | 36.499 | 149.4 / 141.5 |
| Lab half-width sizes (every W halved) | 74.534 | 36.494 | 76.9 / 74.4 |
| Golden sizes, VCM 0.8, VB 0.55, CL 2 pF | 57.65 | 35.28 | 118.7 / 116.8 |

Golden reference for the first row: 74.544 / 36.499 / 148.95 V/us (SR within 0.3 %). The half-width lab DUT halves the tail current, so its slew rate halves; it must not be compared with the golden SR.

## 5. LLM runs with the skeleton decks (1 candidate each, prompt v4, RAG cards_books)

Config A = Golden90 DUT, `detdecks=defaults`. B = half-width DUT, `detdecks=slots`. C = Golden90 DUT with VCM 0.8, VB 0.55, CL 2 pF, `detdecks=slots`. Source of cmrr/psrr/slew: `skeleton_default` = card defaults, `skeleton_slots` = model slots accepted.

| Host / model | Config | Result | Time | cmrr / psrr dB | SR V/us | ac_loop gain dB | offset vos |
|---|---|---|---|---|---|---|---|
| Jetson qwen3:4b-instruct | A | success | 170 s | 74.544 / 36.499 | 149.4 | 36.497 | +0.292 V (model) |
| Jetson qwen3:4b-instruct | B | success | 163 s | 74.534 / 36.494 | 76.7 | 36.492 | +0.292 V (model) |
| Jetson qwen3:4b-instruct | C | **failed** | 495 s | 57.65 / 35.28 | 120.5 | 35.258 | +0.379 V (model) |
| 4060 qwen3:8b | A | success | 84 s | 74.544 / 36.499 | 149.4 | 36.497 | +0.292 V (model) |
| 4060 qwen3:8b | B | success | 117 s | 74.534 / 36.494 | 76.7 | 36.492 | -0.0040 V (draft fallback) |
| 4060 qwen3:8b | C | success | 363 s | 57.65 / 35.28 | 120.5 | 35.27 | -0.0039 V (draft fallback) |

Findings:
* In all six runs cmrr, psrr and tran_slew were valid on the first try; no retry was spent on them. The values match the self-test; no 0 dB or 559 dB result.
* The one failed run (Jetson C) failed only because the model's own `offset` deck is an open-loop deck (vinn floating, a `.vbias` typo): vos = 0.379 V is outside the plausible range of 0.3 V, three times. The three fixed tests passed.
* **Offset is the next broken test.** In 4 of 6 runs the model's offset result is +0.29 V against a golden of about -4 mV; only the draft fallback gives the right value. The same skeleton approach applies (follower, `vinn = vout`, vos = vout - vin at VCM).
* In B and C the model supplied `cl` and `vcm` slots, and for the slew test also `vl`/`vh` (4060 C: `cl`, `vh`, `vl`); everything else came from the card.
* Speed: the 4060 with qwen3:8b ran A in 84 s against 170 s on the Jetson with qwen3:4b-instruct.

## 6. Prompt-method runs (detdecks off, so the model's own decks show; 4060, qwen3:8b, 1 candidate, Golden90 DUT)

| Lab config | Prompt / RAG | Result | Time | cmrr | psrr | tran_slew | offset |
|---|---|---|---|---|---|---|---|
| `v4` | v4, RAG off | "success" | 231 s | draft fallback 74.544 | **model 0.129 dB (wrong)** | draft fallback 149.0 | model +0.292 V (wrong) |
| `v4_cards` | v4, cards | "success" | 147 s | draft fallback 74.544 | **model 0.129 dB (wrong)** | draft fallback 149.0 | model +0.292 V (wrong) |
| `v4_cards_books` | v4, cards + books | failed | 313 s | model 5e-12 dB (wrong) | model 560 dB (wrong) | draft fallback 149.0 | model +0.292 V (wrong) |
| `v5_mirror` | v5, cards + books | failed | 188 s | none | none | none | none |

Findings:
* No prompt method produces a correct cmrr or psrr deck. `v4` and `v4_cards` are reported as "success", but their psrr = 0.129 dB (golden 36.5) is accepted by the old sanity range 0..220; the "success" is a false pass. The new validators reject exactly this.
* cmrr was right only through the draft fallback in v4/v4_cards; in v4_cards_books the model's own deck gave 5e-12 dB and 560 dB, the run failed after three attempts.
* `v5_mirror` failed in the measure stage: `check_measure` hard-requires `.meas tran slewrate max par('i(vder)/1e-15') from=20n to=100n` (a window unrelated to the stimulus or `.tran`), the model repeated the same reply three times. With `detdecks` on this rule is skipped for the script-built tests. The hard-coded window itself is still in the code for `detdecks=off`.
* The older prompts v1/v2/v3 were not run (not selectable in the DA lab, decision of the user).

## 7. Open items and next steps

1. Offset skeleton (follower deck by script) - the model's offset deck is now the main reason a run fails or reports +0.29 V.
2. Make `detdecks=slots` the default for DA90 after a multi-run check (3 repeats per config).
3. Remove the hard-coded `from=20n to=100n` rule in `pipeline.check_measure` for `detdecks=off`; decide whether v5 (current mirror, 5 pins) replaces v4 for the slew work.
4. The lab DUT is not the Golden90 DUT when the user edits W/L; slew references only apply to the golden sizes.
5. Fix the report `dev%` unit mix (V/s vs V/us) noted in docs/38.
6. `docs/24_All_Runs_Log.md` and the roadmap are still at 2026-11-29.

Run folders: `runs/20261202_212644_da_lab_chk_212623` (A, Jetson), `..._213831` (B), `..._214203` (C), `..._213944`, `..._214156`, `..._214418` (4060 A, B, C), `..._215047`, `..._215513`, `..._215811`, `..._220352` (prompt methods v4, v4_cards, v4_cards_books, v5_mirror). `runs/` is git-ignored; the numbers above are copied from `work/cand0/result.json` of each run.
