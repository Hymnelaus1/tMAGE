# Compact retries and error codes (design)

Proposed by the user on 2026-11-29; design written by the lead. Implementation is prepared in new files while the RAG ablation runs and wired into the pipeline after it finishes, so that the ablation configurations C1-C3 all run under the same conditions.

## 1. Problem (measured)

When a stage fails its checks, `pipeline.call_stage` sends the model its **whole previous reply** plus a free-text error list and asks again. With prompt v4 the first reply can be up to 3500 tokens, so the retry prompt grows past the 8192-token context and Ollama drops the beginning of the conversation (the system prompt and the rules).

Measured in `batch/rag_ablation_20261128` (C1 and C2, all LLM calls):

| Call | Avg prompt (tokens) | Max prompt | Context full (prompt + reply >= 8000) | Reply cut at output cap |
|---|---|---|---|---|
| command-r7b, first attempt | 1808 | 2822 | 0 / 30 | 6 |
| command-r7b, retry | 4072 | 7706 | **10 / 49** | 10 |
| qwen3:4b-instruct, first attempt | 2418 | 3855 | 0 / 108 | 17 |
| qwen3:4b-instruct, retry | 5200 | 8093 | **9 / 29** | 5 |
| qwen3:8b, first attempt | 2371 | 3220 | 0 / 110 | 0 |
| qwen3:8b, retry | 3063 | 3891 | 0 / 64 | 0 |

So the context is large enough for the first attempt; it overflows only because of the way retries are built. A second, separate effect: some first replies are too long (they hit the 3500-token output cap) because the model rewrites all six testbenches, several with twin DUT copies, in one reply.

## 2. Solution

### 2.1 Compact retry: previous attempt as a JSON summary, only failing tests are rewritten

Instead of the previous reply, the retry message is a short JSON summary:

```json
{"attempt": 2,
 "ok_tests": ["ac_loop", "offset", "power_area"],
 "fix_tests": {
   "cmrr": [{"code": "E_PIN_COUNT", "detail": "instance has 5 nodes, needs 6: vbias vdd vinn vinp vout vss"}],
   "psrr": [{"code": "E_PSRR_AC", "detail": "supply source of copy 2 has no 'ac 1'"}]},
 "global": [],
 "reply_with": "only the tests in fix_tests",
 "fix_cards": [{"code": "E_PIN_COUNT", "fix": "...", "example": {"wrong": "...", "right": "..."}}]}
```

* The model rewrites **only the failing tests**; the pipeline merges them with the tests that were already correct (by `test_id`, for measurements by `test_id` + name). A correct test is never rewritten and therefore never broken again.
* The retry prompt stays at the size of a first attempt (system + circuit card + summary), so the context cannot overflow, and the reply is short.
* The previous reply text is not sent; at most a short excerpt of the failing line that a `detail` refers to.
* If the previous reply could not be parsed at all (`E_JSON_CUT`, `E_JSON_PARSE`), `reply_with` is "all tests" and the summary carries only the global error.

### 2.2 Our own error codes, explained to the model through RAG

The checker messages, HSPICE errors and sanity-rule failures are mapped to a fixed set of codes (`knowledge/error_cards.json`, built from the real error history, target >= 95 % coverage). Each code has a card: meaning, typical cause, fix, a short wrong/right example on a made-up circuit (never golden values), and the regexes that map raw messages to it.

Delivery follows the Modular RAG conditional (routing-on-error) pattern:

1. **System prompt:** only the code table of the stage, one line per code (`CODE: meaning -> fix`), about 200-250 tokens. The model knows the vocabulary from the first attempt on.
2. **Retry message:** the detailed cards (`fix_cards`) only for the codes that actually occurred, within a small budget (about 400 tokens).

A code is never given alone: small (4B) models cannot infer what `E_PSRR_AC` means, so every code travels with its one-line fix and an example.

Examples of codes (final list comes from the data):

| Code | Meaning | Fix (card) |
|---|---|---|
| `E_JSON_CUT` | reply cut at the token limit | write only the requested tests, no comments |
| `E_JSON_PARSE` | invalid JSON | one compact JSON object, `\n` escaped once |
| `E_TEST_MISSING` | a scenario test is missing | add it; one testbench per test |
| `E_PIN_COUNT` | wrong node count on the DUT instance line | copy `circuit_card.pins` in this order |
| `E_CUT_MISSING` | no DUT instance | `x1 <pins> <subckt>` |
| `E_PSRR_AC` | PSRR copy without `ac 1` on its supply | `vddp vddp 0 1.2 ac 1`, inputs DC only |
| `E_TWIN_DUT_MISSING` | CMRR/PSRR measured without the twin copy | second DUT for Ad in the same deck |
| `E_NO_SERVO` / `E_SERVO_ON_BALANCED` | servo missing at a high-impedance output / servo where the card says balanced drive | follow `circuit_card.notes` |
| `E_TRIODE` / `E_VCM_OUTSIDE_ICMR` | a device out of saturation in `.op` | use `circuit_card.bias.vcm` inside `icmr` |
| `E_MEAS_FORM` / `E_MEAS_FAILED` | invalid `.meas` / HSPICE printed failed | valid pattern; check the event lies inside the sweep |
| `E_HSPICE_NODE` | referenced node not found | copy node names from the testbench |
| `E_RANGE` | value outside the plausible range | check the setup the metric depends on |

### 2.3 Why it also helps the thesis

Error codes turn free-text failures into a measurable taxonomy: the effect of RAG, of the compact retry and of each prompt version can be reported per code (for example "E_PIN_COUNT -60 %, E_TRIODE unchanged"). This is not possible with today's free-text messages.

## 3. Implementation

| Part | File | When |
|---|---|---|
| Code table, cards, mapper, compact retry builder, merge | `engine/errcodes.py`, `knowledge/error_cards.json`, `scripts/errcodes_check.py` (new files) | now (Sonnet agent), no running file touched |
| Per-test error reporting in the checkers, retry of only the failing tests, merge, code table in the v4 system prompt, `fix_cards` in the retry | `engine/pipeline.py`, `engine/handoff.py` | after the ablation |
| Evaluation | qwen3:4b-instruct (best model), best configuration: old retry vs compact retry | after wiring |

Evaluation metrics: success rate of attempt 2 and 3, context overflows, prompt and reply tokens per retry, metrics within golden tolerance written by the model, error-code counts per attempt.

Related: one-test-per-call generation (each call writes one testbench) would also remove the over-long first replies; it is a separate, larger change and can be compared later.
