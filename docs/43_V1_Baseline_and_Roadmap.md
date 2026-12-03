# V1 project baseline and implementation roadmap

Prepared with Astra on 2026-12-03. V1 names this project checkpoint. Existing V4–V7 prompt and execution configuration identifiers retain their meaning. This roadmap records proposed work, not completed implementation.

## Baseline

The snapshot includes current tracked and untracked source, local configuration, prompts, circuit inputs and knowledge. Historical runs, logs, batch, bench and work folders are archived separately, together with discovered temporary DA Lab run folders. SHA-256 files accompany both archives. These are private local backups and can contain machine configuration. Archives capture files available at snapshot time; running jobs can subsequently add results.

Current capabilities include raw LLM stimulus/measurement generation, script fallback, method-based agent planning, card generation and user pin mapping, waveform inspection, and a combined SPICE exporter. The normal formatter already groups library, DUT, testbench and measurements. Agent mode can own all six DA analyses. Preserve these capabilities when implementing the roadmap.

Documents 40–42 record prior tests and unresolved issues. Their reported results are historical evidence, not a new numerical validation of this checkpoint.

## Phase 1 — Make failures reproducible

Inventory the historical runs by configuration, circuit hash, model, source category and failure code. Select small fixtures with exact prompts, model responses, decks and simulator diagnostics. Deduplicate identical responses while retaining original run references. Preserve failed cases as well as successful cases. Record expected outcomes and whether evidence is a simulation, offline replay or manually reviewed example.

Create a run manifest with code snapshot identifier, prompt and retrieval hashes, model identifier and available model digest, generation settings, simulator version, PDK/corner, circuit card, pin mapping and DUT hash. Save the actual prompt and references used. Record missing metadata explicitly for older runs.

Acceptance: every selected regression case can be located from its manifest; replay results are reproducible without an LLM for parsing, recovery and validation tests. Live simulation tests distinguish unavailable licenses from circuit failures.

## Phase 2 — Bound generation by analysis

For the raw-writing path, request one analysis at a time, followed by measurements for that analysis. Pass only its card, requirements and relevant retrieved references. Keep CMRR and PSRR reference DUT copies together within their respective analyses. In agent mode, retain structured method planning and deterministic deck construction; split planning requests only where their size requires it.

Implement analysis-scoped stage files and retry state. Make missing-test recovery aware of the requested subset so it cannot fill unrelated tests prematurely. Update schemas, validation, reporting and aggregation to accept scoped results. Keep a reader for existing multi-test stage artifacts.

Preserve completed analyses across retries and restarts. Cache only against the full relevant identity, including DUT, bias, load, corner, method, prompt and model settings. Write results atomically. Preserve candidate isolation, cancellation and error propagation. Begin with sequential requests to the Jetson; benchmark concurrency separately before enabling it.

Correct token budgeting so a minimum output allowance cannot exceed remaining context. Log estimated versus reported prompt tokens, output tokens, context size, configured output limit and stop reason. Use distinct diagnoses for context overflow, output truncation, repetition and transport failure. Retry with concise feedback and bounded history.

Acceptance: six-analysis raw generation uses six scoped stimulus requests and corresponding measurement requests. A forced failure in slew retries only slew. Completed AC results survive restart. Oversized single-analysis requests produce an actionable diagnostic. Old runs remain readable. Compare latency, tokens and model-only success with the baseline on the same fixtures.

## Phase 3 — One readable SPICE format

Extend the existing deck formatter with consistent sections for provenance, library/DUT, supplies and bias, stimulus, DUT instances/loads, analysis commands and measurements. Document pin order and units. Build formatting in code so formatting does not consume model output budget. Preserve source mapping from a generated statement to its rendered file line.

Store each analysis deck, simulator listing, measurements and diagnostic summary together. Record stimulus provenance and measurement provenance separately. Link errors to the exact deck and line where available. Keep raw responses for diagnosis.

Retain the combined exporter as an optional artifact. Verify compatible shared parameters, instance naming, supply-current accounting and measurement dependencies before combining analyses. Reject incompatible combinations with reasons. Compare combined and separate results under matching conditions.

Acceptance: every execution path emits the same section structure; exported files rerun with documented dependencies; formatting preserves measured results. Combined exports agree with separate decks within declared tolerances for supported cases.

## Phase 4 — Measurement correctness and regression cases

| Case | Implementation/check | Required outcome |
|---|---|---|
| Context overflow | Request budget and scoped generation | Actionable context error, bounded retry |
| Output truncation | Stop reason and JSON completeness | Retain valid analyses, retry affected analysis |
| Repeated stimulus blocks | Repetition diagnostics | Identify analysis and repeated content |
| Ollama timeout | Transport classification | Record endpoint/model and attempts, preserve completed tests |
| Missing external VBIAS | Card-aware connectivity checks | Explain undriven pin before simulation |
| V5 internal current mirror | Pin order and bias ownership | Five external pins, correct reference branch accounting |
| PSRR excitation missing | Supply source validation | Require AC excitation on tested supply |
| CMRR/PSRR undefined measures | Local dependency validation | Identify missing local measure before simulation |
| Gain/BW/UGF discrepancy | Drive normalization, DC point, crossings | Identify invalid measurement or quantify discrepancy |
| Slew zero or edge spike | Wiring, pulse, waveform and window checks | Explain rejection with waveform evidence |
| Narrow-range slew | In-range and rail-step method comparison | Record method, rising/falling values and validity limits |
| Peak versus interval slope | Explicit metric definition | Compare matching measurement definitions |
| Missing offset/power test | Requested metric coverage | Explicit missing result or labeled recovery |
| Wrong power | Supply sign and reference branch checks | Correct total DUT supply power |
| All-draft result | Separate source fields and counters | Expose model generation failure alongside recovery |
| Changed W/L/nf/load/bias | Result identity and reference regeneration | Prevent stale golden/textbook comparisons |
| Renamed/shuffled pins | Card and explicit mapping validation | Correct wiring or a specific role error |
| Ambiguous polarity or topology | Structural and simulation checks | Explain unsupported or uncertain mapping |
| Mismatch and unusable ICMR | Bias diagnostics | Preserve reasons and distinguish search failure |
| Mixed agent/raw analyses | Ownership and aggregation | Every selected test runs once |
| Unsupported textbook formula | Formula applicability metadata | Report estimate unavailable with reason |
| License/network failure | Infrastructure preflight | Preserve diagnostic and avoid false circuit verdict |
| Cancellation/resume | Process and artifact ownership | No orphaned task or partially accepted result |
| Old run/config compatibility | Versioned readers and fixtures | Historical results remain inspectable |

Start with DA90, DAX90, DAP90 and DAI90 across the existing sizing variants. Include voltage bias, internal mirror, external current bias, asymmetric pairs and renamed pins. Expand to TSO90/FCO90 using applicable validation methods. Do not use agreement with a first-order textbook formula as the sole correctness criterion. Investigate the documented narrow-range slew disagreement and DAP90 CMRR discrepancy explicitly.

Acceptance: run offline regressions first, then licensed HSPICE cases, then a bounded real-model benchmark. Report unresolved cases individually. A fallback success must retain the initiating failure and its source.

## Phase 5 — Make results easy to inspect

Add per-analysis status, method, source, retry count, timing and failure code to the report. Link to SPICE, listing, waveform and relevant prompt. Report raw model-written success, agent-plan success, script/default recovery and numerical agreement separately. Show baseline comparisons by circuit and metric, with configuration and hardware held constant where practical.

Acceptance: a user can open a failed metric and identify the stimulus, measurement definition, source, error and recovery without searching multiple folders. Verify the actual DA Lab and main UI workflows, including mixed analyses and cancellation.

## Delivery order and completion gates

1. Freeze V1 and inventory evidence.
2. Implement analysis scoping and bounded retries with regression fixtures.
3. Standardize SPICE and artifact links.
4. Resolve measurement cases using waveform and simulation evidence.
5. Compare benchmarks and verify the user interfaces.

Take before/after backups for each implementation milestone. Publish a short change record with tests run, evidence paths, unresolved findings and rollback checkpoint. Start each later phase only after its dependencies have passed. Completion means the agreed cases have documented outcomes and the workflow has passed end-to-end checks; numerical validation remains pending whenever the simulator, PDK or license is unavailable.

## Saved checkpoint locations

- Pre-roadmap source snapshot: /home/hym/tmage-version-backups/20261203T132311236032491Z-v1-baseline-once
- Historical case archive: /home/hym/tmage-version-backups/20261203-v1-case-history-162326
- Final source and roadmap snapshot: the timestamped v1-baseline-sonra directory in /home/hym/tmage-version-backups.
