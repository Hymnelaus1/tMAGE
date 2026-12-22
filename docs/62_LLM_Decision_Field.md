# docs/62: LLM decision field (design, written before any run)

Status: design for user review, 2026-12-18. Nothing here is implemented. No engine change, no HSPICE run and no LLM request was made to write it.
Inputs read: `knowledge/llm_memory/lessons.md/json` (L01-L33), `knowledge/sources/answer_pool.md`, `validation/system_1218/REPORT.md` (F1-F25, N1-N6), `validation/tech/S3fix/REPORT.md`, the 2026-12-18 rules in `docs/recommendations_log.md`, the LLM section of `docs/roadmap.html`, and `engine/agent.py`, `engine/handoff.py`, `engine/provenance.py`, `engine/plan_schema.py`, `engine/llm.py`.
Companion: `docs/62b_tech_brief_examples.md` (worked briefs and planted errors).

## 0. Where the LLM stands today (facts from the code and the system test)

- Context: `handoff.build_context` builds a JSON context from the job (technology block, circuit block, topology, analyses). With a golden/auto card the agent loop (`engine/agent.py`) sends ONE message per round with `circuit_card`, `methods` (ranges and `suggested` values from `methods.describe/suggestions`) and `tests`. The reply is `{"plans": {tid: {"method", "params", "why"}}}`, parsed by `plan_schema.parse_plans` (repairs brackets/commas). `llm.chat(..., num_ctx=8192)` is the default; `agent.run` estimates the prompt and stops with `E_CONTEXT_LENGTH` when the reply would not fit.
- Provenance (`engine/provenance.py`, `agent.run`): `agent_plan` (the model's plan passed the checks), refined by `plan_class` into `copied_suggestion` (every param equals the suggestion within 1 %) or `agent_plan` (a real deviation); `agent_default` / `recovered` (the model never passed, the script's suggestion was used); `model_written` for the older scenarios. `source_counts` aggregates them.
- Result so far: 87 of 90 SAED90 test plans were `copied_suggestion` (system_1218 section 4); on the foreign circuits the LLM changed no result (F23, lessons L14, L28). The LLM has no real decision to make today. The agent loop asks it for numbers inside ranges, which the script could fill alone.
- No lesson reaches the prompt. `knowledge/llm_memory` is not read by any engine code (checked: no reference in engine/, app/, scripts/).

This document gives the LLM decisions that the script cannot take alone, and tasks where it analyses text. It never gives it numbers to compute.

## (a) Roles

| Party | Gives / does |
|---|---|
| User | pins and pin roles (pin map UI or JSON), the DUT sub-circuit, the PDK (tech id), bias values the circuit needs and the netlist itself. |
| Script | every number (limits, windows, VCM candidates, step values, margins, ratios); builds the menus; checks every LLM answer; keeps the provenance; has the default for every menu. |
| LLM | analyses the PDK it is given (Task 1, a text task); picks one id from a menu the script built; cites a lesson or source id; says "ask the user" when the evidence does not decide. |

Rules (user, 2026-12-18, `docs/recommendations_log.md`): pins are never guessed; the user always gives the PDK; no LLM math; the script re-checks every LLM number or id. A wrong or unknown answer is rejected and the script default is used, with provenance `llm_rejected`.

Pick provenance for the new field (extends the existing values, nothing renamed):

| value | meaning |
|---|---|
| `llm_pick` | the LLM chose an id different from the script default and the script check passed |
| `llm_agree` | the LLM chose the script default (counts as a copy for voting and for the "adds value" test) |
| `llm_ask_user` | the LLM answered "ask the user"; the run shows the question |
| `llm_rejected` | the answer broke a validation rule; the script default is used |
| `script_default` | no LLM call (disabled, menu has one option, or LLM unreachable) |

Every decision is written to `decisions.json` in the run folder: `{"decision": "D3", "menu_hash", "default_id", "pick_id", "cites": [...], "why", "provenance", "checks": {...}, "lessons_offered": [...], "tokens": {...}}`.

## (b) Task 1: the PDK tech brief

**Purpose.** The user gives the tech id. The script turns `config/tech/<id>.json` plus facts read from the user's netlist into a compact brief, runs mechanical checks and lets the LLM explain what the PDK means for the six tests (ac_loop, cmrr, psrr, tran_slew, offset, power_area) and what looks inconsistent. The LLM chooses nothing; Task 1 changes no run parameter. It gives the user a readable page and a list of warnings. It also gives the LLM the right context for later menus (the same brief is attached to every later decision, in short form).

### JSON in (built by the script; every value has an id the LLM can cite)

```json
{
 "task": "tech_brief",
 "brief_version": 1,
 "tech_id": "gf180",                      // given by the user
 "facts": [
  {"id": "vdd",         "value": 3.3,  "unit": "V",  "src": "record.vdd"},
  {"id": "vss",         "value": 0,    "unit": "V",  "src": "record.vss"},
  {"id": "temp_nom",    "value": 25,   "unit": "C",  "src": "record.temp_nom"},
  {"id": "corners",     "value": ["TT","FF","SS","SF","FS"], "src": "record.lib_lines keys"},
  {"id": "simulator",   "value": "hspice", "src": "record.simulator"},
  {"id": "devices",     "value": {"nmos": "^(nmos_3p3|nfet_03v3)$", "pmos": "...", "nmos_hvt": "...", "pmos_hvt": "..."}, "src": "record.devices"},
  {"id": "device_style","value": "x",   "src": "record.device_style"},
  {"id": "inner_element","value": "^m0$", "src": "record.inner_element"},
  {"id": "scale_note",  "value": "W and L in meters; ... must be renamed ...", "src": "record.scale_note"},
  {"id": "lib_tt",      "value": [".include '{pdk}/design.ngspice'", ".lib '{pdk}/sm141064.ngspice' typical"], "src": "record.lib_lines.TT"},
  {"id": "pdk",         "value": "~/pdks/gf180/pr/models/ngspice", "src": "record.pdk"},
  {"id": "net.models",  "value": ["nfet_03v3","pfet_03v3"], "src": "netlist: M/X element models"},
  {"id": "net.supply",  "value": [{"name":"vdd","dc":3.3}], "unit": "V", "src": "netlist: voltage sources on VDD"},
  {"id": "net.temp",    "value": null,  "src": "netlist: .temp"},
  {"id": "net.libs",    "value": ["..."], "src": "netlist: .lib/.include lines"},
  {"id": "s4.vth_n",    "value": null,  "src": "S4 (not yet available)"},
  {"id": "s4.gmid_n",   "value": null,  "src": "S4 (not yet available)"}
 ],
 "checks": [
  {"id": "c1", "name": "model_names_in_record",   "status": "ok|warn|error", "detail": "each netlist model name matches a record devices pattern", "fields": ["net.models","devices"]},
  {"id": "c2", "name": "device_style",            "status": "...", "fields": ["device_style"]},
  {"id": "c3", "name": "lib_path_family",         "status": "...", "fields": ["net.libs","pdk"]},
  {"id": "c4", "name": "supply_vs_record",        "status": "...", "fields": ["net.supply","vdd"]},
  {"id": "c5", "name": "temp_vs_record",          "status": "...", "fields": ["net.temp","temp_nom"]},
  {"id": "c6", "name": "corner_in_record",        "status": "...", "fields": ["corners"]},
  {"id": "c7", "name": "scale_note_action",       "status": "...", "fields": ["scale_note"]},
  {"id": "c8", "name": "detect_tech_evidence",    "status": "...", "fields": ["net.models","net.libs"]}
 ],
 "tests": ["ac_loop","cmrr","psrr","tran_slew","offset","power_area"],
 "lessons": [{"id": "L21", "trigger": "...", "action": "..."}]      // retrieved by rule (d), at most 3
}
```

A fact the script cannot read is `null` with its reason in `src`; the LLM must not fill it. Facts and checks are deterministic: the same inputs give the same brief (byte equal), so it can be hashed and stored. `c1..c8` are computed by the script with the record's regexes (`engine/tech.py`) and the existing `server.tech_check`; thresholds (supply difference above 10 %, temperature difference above 10 C) are script constants and appear in `detail`. They are proposed values with no textbook source and are marked "no source".

### JSON out (the LLM's reply, enforced with a JSON schema in `llm.chat(schema=...)`)

```json
{
 "implications": [
  {"test": "tran_slew", "statement": "<one sentence, no new numbers>", "cites": ["vdd","devices"]}
 ],
 "inconsistencies": [
  {"check_id": "c1", "statement": "<one sentence>", "cites": ["net.models","devices"], "severity": "error|warn"}
 ],
 "unknown": [{"what": "Vth of the low-Vt devices", "needs": "s4.vth_n"}],
 "ask_user": [{"question": "<one question>", "cites": ["net.libs","pdk"]}],
 "summary": "<at most 3 sentences>"
}
```

One entry per test in `implications` at most, `test` from the fixed list. `inconsistencies[].check_id` is either a script check id or `null` (an inconsistency the LLM found on its own; allowed, but stricter validation below).

### Checks the script applies to the reply

1. **Schema.** Valid JSON for the schema; unknown keys dropped; sizes capped (at most 6 implications, 6 inconsistencies, 3 questions, statements at most 240 characters). One repair pass as in `plan_schema.parse_plans`; otherwise the reply is `llm_rejected` and the brief is shown without commentary.
2. **Every value the LLM mentions exists in the brief.** The script extracts numeric tokens and quoted names from every `statement`, `question` and `summary`. Identifiers (`n12`, `3p3`, `L17`, test ids) are matched as strings against the brief text (facts, check details, offered lesson ids); numbers are compared as floats (relative 1e-6, or after unit-prefix normalisation) with the numbers of the brief facts. A number not found in the brief, or found only in a field the statement does not cite, rejects the sentence. Derived numbers (sums, ratios such as "VDD minus 0.6 V") are rejected: the LLM does no arithmetic (rule "no LLM math").
3. **Every cited id exists** in `facts`, `checks` or the offered lessons, and every `cites` list is non-empty.
4. **Every flagged inconsistency points to a brief field.** With `check_id` set, the cited fields must include at least one field of that check and its `status` must not be `ok`; the script checks that the cited fields contradict each other by its own rule (e.g. names not matched). With `check_id: null` the LLM must cite at least two fields, and the item is shown to the user as "model remark, not a script check". A check with status `error` that the LLM does not mention is added by the script to the page (the LLM cannot hide a warning).
5. **No PDK change, no pin or DUT advice presented as a decision.** Reply text matching `use|switch to|change .* to <other tech id>` is rejected; a mismatch becomes a question for the user (`ask_user`).
6. **Hand grading on the development set only:** unsupported qualitative claims (the brief has no oxide thickness; a statement about it counts as a hallucination of knowledge). The script cannot check prose; metric below.

Failed items are dropped one by one and counted; the page always shows the script facts and checks next to the accepted LLM sentences, so a rejected reply never leaves the user without information.

### Metrics for Task 1

| metric | definition |
|---|---|
| correct-field rate | cited ids (cites entries) that name a field supporting the sentence, judged by the script's expected-field table on planted cases and by hand on real cases / all cites |
| hallucinated-value rate | statements with a number or name that is not in the brief / all statements, counted by check 2 (automatic) plus unsupported claims counted by hand (check 6) |
| inconsistencies found on planted errors | planted cases in which the LLM names the planted error with the right check id and fields / planted cases (docs/62b has 3 cases; the evaluation uses at least 12, see (e)) |
| false alarm rate | inconsistency entries on clean briefs / all clean briefs |
| schema-pass rate, tokens, seconds | for the budget in (d) |

## (c) Decision-point menus

Common envelope (script builds it, LLM answers it):

```json
{
 "decision": "D3",
 "question": "<one sentence>",
 "menu": [{"id": "o1", "label": "<short>", "values": {"v0": 0.65, "v1": 1.15}, "default": true}, {"id": "o2", "...": "..."}, {"id": "ask_user", "label": "ask the user"}],
 "evidence": {"<field>": "<value from the script or the run>"},
 "lessons": [{"id": "L07", "trigger": "...", "action": "...", "source": "..."}],
 "tech_brief_short": {"tech_id": "...", "vdd": 1.2}
}
```

Answer: `{"pick": "o2", "cites": ["L07","evidence.icmr"], "why": "<one sentence>"}`. Common validation: `pick` is an id of the menu (`ask_user` is always there); `cites` are ids of offered lessons or evidence fields (an unknown id rejects); `why` has no number that is not in the menu or evidence; numbers in the menu are the script's, the LLM never sends one. A pick equal to `default` counts as `llm_agree`. A reject uses the default. The menus are small enough that "no answer" has a safe result. "Ask the user" is accepted at every decision; it stops that step and prints the question with the evidence (it is the right answer when the evidence is a tie, contradictory or outside the lessons).

### D1. Topology when the card generator is unsure

- When: `autocard` confidence below its limit for the topology, or `guess_topology` and `topo.classify` disagree (kburp: a folded cascode guessed as DA, F19; multi-finger pairs, L24).
- Menu: the topologies the script's structural classifier rates plausible (from `ota5t, tso, fco, da`), each with the script's score, plus `ask_user`. Default: highest score.
- Evidence (script): `n_input_devices`, `n_finger_groups` (devices grouped by gate/drain/source), `pair_found`, `tail_found`, `n_cascode_levels`, `n_output_nodes`, `n_dummy_devices` (all pins on one rail), `n_stages`, `port_hints`, the user's pin roles.
- Lessons by retrieval (see d): symptoms `multi_finger`, `dummy`, `guess_topology`, `pair not found` give L24, L18, L25.
- Validation: pick is in the menu; the script runs `topo.classify` with the picked topology constraint; if the structural precondition (e.g. fco needs a fold node pair) is not met, `llm_rejected`. A pick that differs from the default needs at least one cited evidence field. The LLM never changes pins or the DUT.
- Note: this is not pin mapping. The pins stay the user's; the topology only selects which tests' methods and limits the script uses.

### D2. Bias when none is given

- When: the user gave no bias value for a `bias_voltage`/`bias_current` pin and the card cannot derive it (the pin role is known, the value is missing). Today the run stops; this decision can propose a value from a script list, but the user's value always wins.
- Menu: up to 3 candidates computed by the script from textbook rules (e.g. the current that gives the mirror device the Vov of the design rule; a voltage that puts the diode at its saturation edge plus a script margin), each with a one-line rule name and source; `ask_user`. Default: the candidate the existing code would use, or `ask_user` if there is none.
- Evidence: the pin, the device it drives (type, W/L), the script's computed Vov and Id at each candidate, the sub-circuit's total supply current budget if known, the failed-saturation devices at each candidate (from the script's margin run).
- Lessons: symptoms `bias_current`, `source-side`, `no diode device` give L20, L05.
- Validation: pick in menu; the script runs a `.op` at the picked value and the saturation check (margin rule S3d); if it fails, `llm_rejected` and the user is asked. The chosen value is shown in the report with provenance `llm_pick` and the rule name. No value outside the candidate list is possible.
- This decision stays optional: if the user prefers "bias always from the user", D2 is switched off (open question 3).

### D3. Slew step inside the window

- When: `tran_slew`. S3b computes the step window from the card's ICMR and output range (L07): `lo`, `hi`.
- Menu: 3 script-computed steps inside the window: `full` (window edges), `mid` (centred, default), `small` (the S3b two-stage rule h = 3.54 max(Vov_in, 0.075 V), clipped), each with `v0`, `v1`, the predicted pulse width from `timescale.py`, and the predicted limit I/C_out,tot; plus `ask_user`.
- Evidence: window `lo/hi`, ICMR and output range, `sr_limit_rise/fall` prediction, `pair_steer` risk from the pre-run (if any), tail current, whether the topology is `fco` with an asymmetric edge (L02), margins at the step ends.
- Lessons: L02, L04, L06, L07, L26 (by topology fco/tso and symptom `one edge slow`, `swing`).
- Validation: pick in menu; the script runs the existing guards on the picked step (swing check, saturation, `pair_steer`, ratio inside the band 0.90-1.20); a failed guard falls back to the default and logs `llm_rejected`. On SAED90 the right answer set is known (the 15-row table, the S3b windows), so the pick can be scored (e).

### D4. Meaning of a failed check and the fallback

- When: a test ends `failed` or has open findings (guard text, ratio out of band, SUCCESS with open findings, L27/L28).
- Menu A (class): `param_fixable`, `structural_card` (card, ICMR, dummy/bias-chain, VCM), `structural_pin_or_bias`, `structural_tech` (model names, PDK, parser), `real_circuit_property` (L02, L05), `tool_limit_known`, `ask_user`. The script pre-computes a default class from the message's regex family.
- Menu B (fallback), restricted by the class through a script table: `retry_with_revision` (only for `param_fixable`), `use_script_default_and_flag`, `exclude_listed_devices` (only the devices the script lists, L18), `skip_test_report_reason`, `stop_and_ask_user`.
- Evidence: test id, check name, the exact message, the five numbers the check compared (script values), how many rounds were used, the provenance so far, the tech brief checks that are not `ok`, devices out of saturation with margins.
- Lessons: by message substring (see d): `margin ... < 50 mV` gives L05, L17, L18; `not slew-limited` gives L02, L03; `appears twice` gives L25; `time scales: not derived` gives L31, L24; and so on.
- Validation: both picks in their menus; the class-to-fallback table is the script's (a `structural_*` class forbids `retry_with_revision`; this saves the 35 s rounds of F23). The run verdict is set by the script from the number of failed tests (L27), never by the LLM.

### D5. VCM among plateau points (existing, L08, L19)

- Menu: the points of `guards.probe_points` that the script found saturated (ids with their VCM, gain, ICMR position), plus `ask_user`. Default: the current rule. Validation: id in menu, the script's saturation check at the pick. Evidence includes open-loop `Vout` at each point so a systematic offset (L19) is visible.

### Retrieval summary for the menus

Each menu's lessons come from the rule in (d) with the decision's own tags: D1 tag `topology`, D2 `bias`, D3 `slew`, D4 `symptom`, D5 `vcm`. At most 3 lessons per menu, in compact form (id, trigger, action, source id, no meaning text).

## (d) Retrieval and the context budget

### Keyword triggers first (no embeddings)

Selection is done by script, never by the LLM. Score of a lesson for a decision: 3 per symptom keyword hit (substring of the check message, the run warnings or the evidence field names), plus 2 if the lesson's `applies_to` contains the run's topology (or `all`), plus 1 if its `tech` list contains the tech id (or `any`/`all`); lessons with no keyword hit are not offered. Take the top 3 (tie: higher id first, i.e. newer). If nothing scores, no lessons are sent (the menu still works; the lessons effect is then measured as zero, which the evaluation needs).

Keywords live in `lessons.json` under a new field `keys` (script data, added later, not written by the LLM). Starting set (symptom substrings, case-insensitive):

| lesson | keys |
|---|---|
| L01 | `slew ratio`, `C_out`, `ratio below` |
| L02 | `sr_fall`, `sr_rise`, `one edge`, `not fully switched` |
| L03 | `pair_steer` |
| L04 | `margin` with `tran_slew`, `step ends` |
| L05 | `margin -`, `bias chain`, `triode` |
| L06 | `pulse shorter`, `does not move`, `time scales` |
| L07 | `swing`, `step is`, `below ... step` |
| L08, L19 | `vcm`, `plateau`, `gain depends on vcm`, `no usable input common-mode range` |
| L09 | `mosfets = 0`, `no MOSFET` |
| L10 | `shorted_devices`, `fewer devices` |
| L11, L25 | `xm2.m0`, `appears twice`, `not unique`, `cut names` |
| L12, L13 | `before/after`, `gate.sh` |
| L14, L28 | `copied_suggestion`, `Recovered`, `agent_default` |
| L15 | `slope too high`, `spike` |
| L17 | `margin -10`, `PSP`, `-1048` pattern: every PMOS negative |
| L18 | `no VCM saturates all`, `confidence 0.60`, `dummy` |
| L20 | `bias_current`, `list index out of range`, `gate and drain on that pin` |
| L21, L30 | `not found for the element`, `model/subckt`, `inner MOSFET name` |
| L22 | `.sch`, `0 subckts` |
| L23 | `subckt`, `first sub-circuit` |
| L24 | `no input pair`, `multi-finger`, `fingers` |
| L26 | `icmr`, `two cards` |
| L27 | `SUCCESS`, `open findings` |
| L29 | `detect_tech`, `technology`, `tech_warning` |
| L31 | `tail/pair rows missing` |
| L32 | `sr_lim`, `sr_ratio` |
| L33 | `no sweep data` |

### bge-m3 later

After the keyword baseline is measured: embed `trigger + meaning` of each lesson and the query (the decision's evidence text) with bge-m3 (the 4060 endpoint, which holds the model); cosine rank within the keyword-passed set, or over all lessons filtered by topology and tech. Add it only if it raises the "right lesson offered" rate on the evaluation set by an agreed margin (proposed: 10 points) at the same budget. Embeddings of the 33 lessons are cached by hash. Keyword hits stay as a hard include for the top 1.

### Context budget for qwen3:8b (num_ctx 8192, the engine's default)

Token estimate = characters / 3.5 (same order as the `agent.run` estimate; use the engine's helper for the final number). Hard rule: prompt plus `num_predict` at most 85 % of `num_ctx` (the engine already stops with `E_CONTEXT_LENGTH` otherwise).

| part | budget (tokens) |
|---|---|
| system prompt (role, rules, JSON-only, menu semantics) | 450 |
| decision envelope (question, menu of 3-6 options, evidence) | 900 |
| tech brief (short form for D1-D5; full form 1200 only for Task 1) | 350 (short) |
| lessons, compact form, at most 3 | 3 x 140 = 420 |
| reserved margin | 600 |
| **prompt total (menus)** | **about 2700; hard cap 5000** |
| reply (`num_predict`) | 400 for a pick, 900 for Task 1 |
| thinking | qwen3 `/no_think` mode or `think:false` for menus; if thinking stays on, add 1500 and re-check the cap |

Task 1: system 450 + full brief 1200 + checks 300 + lessons 420 + test list 100 = about 2500 in, 900 out. Both fit in 8192 with 2.5 times margin, so `num_ctx` need not be raised. If a brief grows (S4 adds two fields per device type), the script drops `scale_note` text to its first sentence and `lib_lines` for corners other than TT before dropping any check. One LLM job at a time on the Jetson; the 4060 allows the larger models of the voting step.

## (e) Evaluation plan (written before any run; acceptance criteria)

All thresholds below are proposed and marked "to be approved by the user before the first run". Conditions are fixed before the run and the sets are frozen by hash. Seeds: 3 repeats per case, temperature 0.2 (the engine default), same model qwen3:8b on the Jetson (the 4060 as second endpoint only for the later model comparison).

### Sets

| set | content | ground truth |
|---|---|---|
| S-SAED | the 15 SAED90 circuits (system_1218 part A, `validation/full_1217`), decisions D1, D3 (D5 for tso/fco) | topology from the card; step window and the 15-row slew table (ratios in 0.90-1.20); VCM plateau known (E14) |
| S-FAIL | the 25 failures F1-F25 and N1-N6 (real messages, saved in `validation/system_1218`) as D4 cases | the class and fallback given in the lessons L17-L33 (labelled by the planner before the run) |
| S-FOREIGN | LPCAS (gf180), BAIcO (ptm130), JKU 5T (ihp), kburp (sky130): Task 1 and D1, D4 | published values, lessons, user decision on pins (pins are given, as in the system test) |
| S-PLANT | planted errors: 12 brief errors (docs/62b has 3 of the 12 cases: wrong model family, wrong lib path, wrong supply, wrong temperature, missing corner, unrenamed element, device style) and 8 menu traps (a decoy lesson with a similar keyword, a tie that needs `ask_user`, an out-of-menu bait id in the evidence) | by construction |

### Conditions

- C0 script default only (no LLM).
- C1 LLM without lessons (menu + evidence + short brief).
- C2 LLM with lessons by keyword retrieval (d).
- C3 (later) C2 with bge-m3 retrieval.
- Leave-one-out: C2 minus the one lesson that matches (shows whether lessons carry the answer).
- Task 1 is run with and without the checks' text in the prompt (script checks hidden from the LLM) to see whether the LLM finds errors independently of the script's check results; the script's checks stay in the user's page in both.

### Measures (from `decisions.json`)

- correct-pick rate (pick equals the labelled right id or is in the labelled acceptable set);
- invalid-pick rate (id not in menu, unknown cite, number not allowed) and `llm_rejected` rate;
- deviation rate: share of `llm_pick` vs `llm_agree`, split by cases where the default is right and where it is wrong;
- `ask_user` rate on clear cases (should be about 0) and on tie cases (should be high);
- Task 1 metrics of (b); tokens and seconds; repeat agreement (same pick on 3 seeds).

### What counts as "the LLM adds value" (acceptance criteria)

All must hold on the frozen sets; otherwise the field stays off and the script default is used:

1. **No harm on SAED90.** On S-SAED, in cases where the script default is the right answer, C2 keeps it in at least 97 % of the runs; no SAED90 metric moves because of an LLM pick (the engine guards re-check; max change 1 %, the existing rule).
2. **Real decisions.** On S-FAIL and the planted menu traps (the cases where the default is wrong or `ask_user` is right), C2 deviates correctly in at least 50 % of cases and C0 is by construction at 0 %. The share of `llm_pick` among all decisions must be above 0 and each decision type D1-D5 must show at least 3 correct deviations, otherwise the decision point is removed (it would only copy, L14).
3. **Lessons matter.** C2 correct-pick rate exceeds C1 by at least 10 points on S-FAIL, and the leave-one-out drop is at least 1 case per lesson used in more than 3 cases. If C2 is not better than C1, lessons stay but the retrieval is revised before voting.
4. **Task 1.** On S-PLANT brief errors C2 names at least 10 of 12 (planted-error recall 0.83 or better) with the right check id and fields; hallucinated-value rate (automatic part) at most 2 % of statements after validation and 10 % before it; false alarm rate on clean briefs at most 5 %; correct-field rate at least 90 %.
5. **Foreign circuits.** On S-FOREIGN the new field changes at least one outcome that the user judges useful (an earlier, clearer stop, or a correct non-default pick); the LLM never changes a published-value comparison (numbers come from the script).
6. **Cost.** The extra LLM time per run stays at most 60 s on the Jetson for the menus of one circuit and at most 40 s for Task 1; F23-type wasted rounds (35 s each) drop to 0 for structural classes.

Results are reported per decision type with counts, not only percentages. A written result file with the criteria is created before the run (`validation/llm_decisions/CRITERIA.md`, planner), marked "written before the run, not yet reviewed by the user", as for S6.

## (f) What stays out

- Pins, pin roles, the DUT sub-circuit, the PDK/tech id, bias values the user gave, VDD/corners/temperature of the job: always from the user.
- Every number: limits, windows, VCMs, steps, margins, thresholds, ratios, scales. The LLM only picks ids and writes sentences. A number in an LLM sentence must already be in the brief or menu; derived numbers are rejected.
- Verdict wording of the run (SUCCESS/failed counts): the script.
- Netlist writing or editing, model renaming, PDK conversion.
- Anything the S6 acceptance criteria compare with published values.

## (g) Link to majority voting (later)

Voting (docs/roadmap: end-of-week goal) only makes sense once the LLM deviates (L14, L28). With menus the vote is over discrete ids: n samples (3, then 5) from different models (qwen3:8b, qwen2.5:14b, phi4:14b on the 4060) so they do not share one mistake. Rules: majority id wins; a tie or any `ask_user` majority becomes `ask_user`; a vote that disagrees with the script default and has margin below 2 of 3 uses the default; every vote is a `decisions.json` entry and the provenance counts are by vote. The criteria of (e) are computed per vote and for the majority: voting adds value only if the majority's correct-pick rate beats the best single model on S-FAIL by at least 5 points, or repeat disagreement falls. Task 1 is voted per inconsistency (an item is shown as "confirmed" when at least 2 of 3 replies name the same check id). Voting is not turned on before C2 passes criteria 1 and 2.

## Implementation order (for the planner, no engine change in this lane)

1. Add `keys` to `lessons.json` (script), a loader that applies (d), tests on saved evidence.
2. Task 1: brief builder and checks (`engine/techbrief.py`), reply validator, tests on docs/62b cases, then an LLM run on the Jetson.
3. D4 (class and fallback table) first, since it removes the wasted rounds; then D3, D1, D5, D2.
4. Write `validation/llm_decisions/CRITERIA.md` from (e), have the user approve it, then run C0 to C2.

## Open questions for the user

1. Approve the proposed thresholds of (e) (97 % no-harm, 50 % correct deviation, +10 points for lessons, 10 of 12 planted errors) or give your own.
2. May the LLM add a remark with `check_id: null` (an inconsistency the script did not check) on the tech page, shown as "model remark"? Default proposed: yes, labelled.
3. D2 (bias when none is given): keep it, or keep the rule "the user always gives bias values" and drop D2?
4. Thresholds for the script's brief checks (supply 10 %, temperature 10 C): keep as proposed or choose.
5. `ask_user` at a decision point: should the run stop and wait (UI question) or continue with the script default and flag it? Proposed: stop for D1 and D2, continue with default and flag for D3 to D5.
6. D4 may skip a test with a reason (`skip_test_report_reason`) only if the script verdict marks it failed anyway. Is "skip" acceptable to show in the report, or should a failed test always stay visible as failed?
7. The lessons file now has L17-L33; L16 (planner process lesson) is on tech-indep only, in another format. Keep process lessons out of the LLM's retrieval set (proposed), yes or no?

## Güncelleme 2026-12-22 (v5-next, görev 1): beceri sonuçları önden
qwen3:8b karardan önce beceri çağırmıyordu (D5 örneği: vcm_candidates'i çağırmadan alıntıladı, reddedildi). Artık betik, kararın eşleşen becerisini kendisi çalıştırır
(D1 card_summary, D2 bias_candidates, D3 slew_window, D4 diagnose_rank, D5 vcm_candidates; `skills.UPFRONT`), sonucu zarfın `evidence.skills.<ad>` alanına koyar (koşu başına önbellek),
LLM'ye çağrı yapılmaz. LLM yine de başka beceri çağırabilir (karar başına en çok 4). Önden çağrı bu sınıra sayılmaz; `decisions.json`'da `upfront: true` ile yazılır.
Hata veren önden çağrı kanıta girmez. "Beceri çağır" hatırlatması kalktı; yerine, cevap hiç alıntı içermiyorsa tek hatırlatma: "kullandığın kanıt alanlarını alıntıla".
Sistem istemi (FLOW değişmedi) beceri bölümünde bunu söyler; istem 718 token (chars/3.5, sınır 800).

### Kullanıcı eklemesi 2026-12-22: rol sınırı ve ön kontrol
- Sistem istemi `ROLE` satırı: betiğin varsayılanı normal cevaptır; LLM gözden geçiricidir, planlayıcı değil; varsayılanı, ancak zarftaki bir kanıt alanı çelişirse değiştirir ve o alanı alıntılar; emin değilse varsayılan kalır, `ask_user` yalnız kanıt kendi içinde çelişirse ya da kullanıcı değeri eksikse. İstem 751 token (sınır 800).
- Ön kontrol (`decisions.preflight`, `start_run`): LLM açık her koşunun başında, ilk karardan önce 3 sabit kanarya karar (varsayılan doğru / kanıt varsayılanı çürütüyor / biçim). Uç nokta yanıt vermezse, cevap bir onarımdan sonra geçerli JSON değilse ya da kanarya yanlışsa koşunun tamamı betik moduna geçer: karar alanı, teknoloji özeti ve yorum alanları kapalı, köken `script_default`, neden "LLM ön kontrolü geçemedi: <neden>"; rapor başlığı ve Bölüm 8 bunu yazar (`decisions.json`: `script_mode`, `preflight`; `llm_mode.json`). Sonuç uç nokta+model başına süreç içinde önbelleklenir.
- Koşu ortasında: ilk 4 LLM kararının yarısından fazlası `llm_rejected` ise (4'te 3) koşunun kalanı betik modunda (eşik deneysel).

## Update 2026-12-22 (v5-next): the LLM writes English (user decision, LLM-18/LLM-21)
The project, the scripts and the prompts are English, and small local models (qwen3:8b, 14b) write poor Turkish. The Turkish-language requirement is removed everywhere the LLM writes: the heuristic `is_turkish` and the drop reason `not_turkish` are gone from `engine/commentcheck.py`; the tech brief (`engine/techbrief.py`) asks for short English sentences (schema descriptions, `language` field and system prompt changed, the Turkish check removed); the report comment prompt (`engine/report.py`) asks for short English comments. The other comment rules stay: the sentence must cite an existing item id, must contain a cause/consequence stem (the stem list is English now, still deneysel), plain "ok" metric comments are dropped, numbers and names are checked against `report_data.json`. In the report the LLM parts are labelled "LLM comments (written by the model, checked by the script)". The system prompt report-role line says "write short ENGLISH comments". The system prompt is 795 tokens (chars/3.5; the prompt budget test passes).
