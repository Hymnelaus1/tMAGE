# tMAGE V3 implementation

V3 is an isolated copy at `/home/hym/tmagev3`, based on the V1 checkpoint's project lineage and the source available on 2026-12-03. Existing prompt configuration names remain available. Changes were implemented with Sol agents and an Astra 6.2 High architecture review. The Sol agents reached their usage limit during implementation, and the primary agent completed integration and verification.

## Implemented behavior

Raw stimulus and measurement generation are scoped to one analysis. The prompt, schema, retrieved references, coverage validation, recovery and simulator checks use that scope. CMRR and PSRR retain their reference copies within their analysis. Retry feedback is bounded and previous full responses do not accumulate in the prompt. Context budgeting cannot force a minimum output allowance beyond the estimated space available.

Each candidate stores analysis checkpoints under `stages/candN/`. Completed simulation results are reused only when their request identity and artifact hashes match. Identity includes circuit bytes, card, mappings, technology, code, effective prompts, model/backend settings and simulator/library metadata. Raw generation and simulation progress are saved separately. Agent mode also checkpoints successful methods, and retries contain only pending tests and current observations. The model identifier is available, but a remotely changed model behind the same tag cannot be detected without a supplied model digest. Cached results should be refreshed after changing that remote model.

The shared SPICE formatter preserves executable statement order and continuation lines while adding sections and pin information. Raw decks have line-to-source maps and diagnostics files. Clear structural errors and undefined local measurement dependencies are reported before raw simulations. Combined export validates compatible shared parameters and has separate follower supplies for current-biased DUT copies. DA Lab golden decks use the shared layout and preserve their executable statements.

Simulator invocations serialize ownership of each basename, archive previous outputs, save attempt evidence and suppress partial measurement files after failure. Old successful output cannot become a new failed invocation's result. Resume preserves logs, stages and work. Fresh starts remain explicit. The UI offers resume and cancellation, and cancellation verifies the target process identity.

Run manifests record input and source hashes. `diagnostics.json` and the UI expose per-analysis findings and file paths. Reports count model-written tests, agent plans and script recovery separately. The inventory records 787 historical runs and 7,018 LLM calls, deduplicated into 2,764 response hashes, with 11 curated evidence sets. Original historical files are referenced read-only.

## Start and verify

```bash
cd /home/hym/tmagev3
./run.sh --no-browser
./run_da_lab.sh
```

The default main UI address is `http://127.0.0.1:8865`. DA Lab uses `http://127.0.0.1:8866` and submits to the V3 main server. Its temporary runs are under `work/da_lab_runs`. Explicit environment overrides still apply.

```bash
python3 scripts/v3_verify.py
```

The verification script runs bounded offline checks and writes `docs/results/v3_verification.json`. Historical replay uses `/home/hym/tmage` as a read-only evidence source. Results include orchestration with mocked LLM/simulator responses, formatter checks, historical replay and waveform parsing. They do not establish new numerical accuracy or live model success rates.

## Jetson test request

`docs/results/v3_jetson_queue_request.json` contains a single-candidate, serial, six-analysis smoke request using `qwen3:4b-instruct` to limit the first live experiment. This is a pending request file. It has not been submitted to the existing queue because the current queue entry point has not been confirmed. Existing Jetson work was not interrupted or reconfigured.

The runner prints its plan by default. Execution requires `--execute` and should be invoked by the existing scheduler after its current jobs. It checks the HSPICE license before sending an LLM request.

```bash
python3 scripts/v3_live_check.py --url http://100.113.87.120:11434 --model qwen3:4b-instruct
```

## Validation limits and remaining work

The HSPICE executable was found, but the license endpoint was unreachable. A minimal local invocation exited with code 2. This session also rejected local HTTP binding with `Operation not permitted`, so browser click-through and live server validation are pending. No Jetson generation requests were sent.

The narrow-input-range slew disagreement and the DAP90 CMRR discrepancy require licensed waveform comparisons. The current changes preserve method definitions and expose their differences. They do not establish which historical value is physically correct. Combined-versus-separate numerical equivalence, live token/latency benchmarks and full UI interactions also remain pending. Textbook formulas retain their existing topology applicability.

## Roadmap case coverage

| Case | Offline evidence | Remaining live evidence |
|---|---|---|
| Context overflow | Oversized request rejected before a model call | Backend limit behavior |
| Output truncation | Historical replay and scoped retry | Live completion rate |
| Repeated stimulus | Repetition detector and scoped repair | Model repetition frequency |
| Ollama timeout | Transport replay with retained attempt details | Queued retry behavior |
| External VBIAS missing | Historical validation and logged repair | Repaired deck numerical result |
| V5 mirror | Five-pin topology and reference branch checks | Mirror full-analysis comparison |
| PSRR excitation | Historical missing excitation rejection | PSRR waveform/AC validation |
| Undefined measurements | Dependency error with exact rendered line | HSPICE parser equivalence |
| Gain/BW/UGF | Historical values and ordering checks | New sizing comparisons |
| Slew zero/edge spike | Unit and synthetic waveform-value rejection | Waveform-based accuracy |
| Narrow-range slew | Four DA cards build explicit methods | Resolve method discrepancy |
| Peak/interval slope | Both definitions retained and differentiated | Matching-window comparisons |
| Missing offset/power | Requested metric coverage checked | Live model coverage |
| Wrong power | Reference branch structure and historical current check | New numerical comparison |
| All-draft result | Source counts and historical failure links | Model-only success benchmark |
| Changed W/L/nf/load/bias | Input and artifact identity invalidation | DA Lab edit click-through |
| Renamed/shuffled pins | Historical mapping and exact instance order | Additional netlists |
| Ambiguous roles | Specific rejection reasons tested | Expanded topology set |
| Unusable ICMR | Distinct search/range failure diagnostics | Mismatched-pair sweep |
| Mixed agent/raw | Ownership dispatch called once per path | Full live mixed run |
| Unsupported formula | TSO/FCO estimate absent as expected | Additional applicable formulas |
| License failure | Preflight and stale-output rejection | Licensed simulation |
| Cancel/resume | Identity checks, raw and agent cache tests | Host process cancellation/UI |
| Historical compatibility | Old stages and waveform artifacts read | Host UI browsing |

The release is an offline-verified implementation with the live completion gates above still open.

## Final offline verification

All five verification groups passed. The runtime suite has 8 tests, deck suite 4 tests with six circuit variants, scope/resume suite 6 tests, historical replay 23 cases, and waveform suite 21 checks. JavaScript syntax checks passed for both interfaces. Four golden DA Lab decks retained every executable statement in order. Python compilation and whitespace checks passed. These counts include mocked infrastructure and historical replay.
