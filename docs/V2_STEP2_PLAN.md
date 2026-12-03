## Plan: tMAGE v2, step 2 (structured output, analysis sessions, handoff, labels, tb_all.sp)

I read the files you listed in /home/hym/tmage_v2. I modified nothing and ran nothing that writes.

### Findings that change the plan
- **The backup script is already safe for v2.** `/home/hym/tmage_v2/scripts/backup_version.sh` sets `root` from `$(dirname "$0")/..`, so it backs up whichever folder holds the script. The archive goes to `~/tmage-version-backups/<ts>-<label>`, which v1 also uses. So:
  - Use a label like `v2-pre-sessions`.
  - Always run it from the v2 path, and leave `TMAGE_VERSION_SOURCE` unset.
  - No variant script is needed. At most, prefix `dest` with `tmage_v2-`.
- **The "method must be X (got None)" bug** is in `engine/agent.py`, `Agent.run`, around lines 197-209. When `llm.parse_json` raises, `plans={}`. `evaluate()` then still runs with `{}` (wasted HSPICE runs), and the method-mismatch message is put first in the feedback.
- **The source label is misleading.** `R["source"]="agent_plan"` is set even when the params equal `M.suggestions`. In `app/da_lab_llm.py`, `SOURCE_LABEL["agent_plan"]` then says "model decided".
- **`cl` is model-editable today.** It appears in `M.ranges`, `M.check_params`, `M.resolve` and in `M.describe` under every method.
- **`check_params` does not tie `vl`/`vh` to the card.** They are only bounded by 0..vdd.
- **Pitfalls file.** `knowledge/pitfalls_v2.json` is a list of 33 entries with keys `{id, test[], topology[], rule, detect, count, example_ref}`.
  - Test values: ac_loop, cmrr, psrr, tran_slew, offset, power_area, cl_gain, all.
  - Topology values: 5T, two-stage, folded-cascode, pmos-input, any.
- **Cards have no topology tag that matches those values.** DA90 has `"topology":"01_DA"` and `textbook.type=ota5t`. The plan adds a mapping for this.

### Naming and config
- New detdecks mode `"sessions"`.
  - `engine/detdecks.py` `mode_of`: add `"sessions"` to the accepted modes.
  - `owned()`: return True for `"sessions"`.
  - `agent_tests()`: treat `mode in ("agent","sessions")` the same way.
- Every `== "agent"` in `engine/pipeline.py` (`ensure_card` line 143, `run_tests` 481/531, `det_skips`, `candidate` 772) becomes `in ("agent","sessions")`.
- `app/da_lab_llm.py`:
  - `CONFIGS["v8_sessions"]="cards_books"` and `DETDECKS["v8_sessions"]="sessions"`.
  - `v7_agent` stays as the single-call ablation mode.
  - Change the default `API` to `http://127.0.0.1:8865` and check that the port env default is 8891. Runs on 8865/8891 should also be started with `TMAGE_API` set.

### Phase 0: safety (no HSPICE, no LLM)
1. Run `bash /home/hym/tmage_v2/scripts/backup_version.sh v2-pre-sessions`.
2. Run `grep -rn "/home/hym/tmage[^_]" /home/hym/tmage_v2/engine /home/hym/tmage_v2/app /home/hym/tmage_v2/scripts`. Any hard-coded v1 path that writes data must point to v2. Read-only references, such as `example_ref` in the pitfalls file, are fine.

### Phase 1: structured output and tolerant parsing
**New file `engine/plan_schema.py`:**
- `schema_for(tests, card) -> dict`, a JSON Schema in the format Ollama accepts:
  ```
  {"type":"object","properties":{"plans":{"type":"object","properties":{tid: {"type":"object",
    "properties":{"method":{"type":"string","enum":[M.METHODS[tid]]},
                  "params":{"type":"object","properties":PARAMS[tid],"additionalProperties":false},
                  "why":{"type":"string","maxLength":160}},
    "required":["method","params","why"]}}, "required":[tids]}},"required":["plans"]}
  ```
  - `PARAMS[tid]` is built from the new `M.model_params(test_id, card)` (Phase 3). Each entry is `{"type":"number","minimum":lo,"maximum":hi}`; servo is `{"type":"boolean"}`.
- `parse_plans(text) -> (plans:dict, err:str|None)`, in this order:
  1. `json.loads`.
  2. Repair, then load again. Repairs: strip fences; remove trailing commas; drop one surplus `}` or `]` by brace balance (this is the v1 case of an extra `}` after the offset params); close missing braces; on "Extra data", keep the first complete JSON object (`json.JSONDecoder().raw_decode`).
  3. On failure, return `err` as `"your reply is not valid JSON: <e.msg> at line L col C (char N): ...<text[N-40:N+40]>..."`.
- `diff_vs_suggestion(tid, params, card) -> dict`. It returns `{k: {"suggested": s, "chosen": v}}` for keys where `abs(v-s) > 1e-9*max(1,|s|)` or the bool differs. Only keys the model may set count.

**`engine/agent.py`:**
- Add a module flag `STRUCTURED=True`.
- Call `llm.chat(..., schema=plan_schema.schema_for(pending_tests, card))` when `STRUCTURED`. CLI models ignore `schema` and use `json_mode`. If Ollama returns HTTP 400 on `format`, fall back to `json_mode`; catch this in `llm.chat` by retrying without `format=schema`, then with `"json"`.
- Replace the `parse_json` block with `parse_plans`.
- **On parse error:**
  - Do not run `evaluate`.
  - Do not count the round for any test (`R["rounds"]` stays the same; add `R["parse_errors"]+=1`).
  - Append to the messages: the assistant reply, then the user message `{"parse_error": err, "task": "Re-send the same plans as valid JSON only."}`.
  - Use a separate `MAX_PARSE_RETRIES=2` so a bad reply does not use up the planning rounds.
- When a test is missing from valid JSON, the feedback is `"test <tid> missing from your plans"`, not "method wrong". Only put "method must be" when the method is a non-empty string that differs from `M.METHODS[tid]`.
- Keep `json_mode` (no schema) as the default for `v7_agent` (Ollama's `json` format, no schema). This keeps the ablation unchanged. The switch is `ctx["rag"]["structured"]` (default True for sessions, False for agent).

### Phase 2: handoff files (`engine/handoff2.py`, new)
`engine/handoff.py` already exists and holds the stage handoffs, so do not reuse that name.

**Layout:**
- Path: `run/handoff/handoff_<n>.json`.
- Shape:
  ```
  {"n":int,"after":"init"|session_id,"created":iso,
   "facts":{key:{"value":float|bool|str,"unit":str,"source":"work/cand0/op0.lis","how":"read .op node voltage"|".meas ad_db"|...}},
   "shared":{"vcm":..,"cl":..,"servo":..,"set_by":session_id,"source":...},
   "sessions":[{"id","tests","status":"ok|default","rounds","deviation":{...}}]}
  ```
- Facts are numbers parsed from `.lis`, or card values with `"source":"card.json"`. Prose from the model is never stored.

**Functions:**
- `init(pl, wd) -> dict`.
  - Build `M.build_probe(card, subckt, M.resolve("ac_loop",{},card))`, write it as `op0.sp`, run it, and read the probe's `ad_plain` (as `dc_gain_db`). From `M.op_nodes`, read `dc_out_plain`.
  - Read the not-saturated device list with `score_golden.parse_op`, as in `Agent.evaluate`.
  - Take `icmr` from the card, with `source` set to card.json/autocard.
  - Output swing: add `M.build_swing(card, subckt, p)`. This is the follower DC sweep from 0 to vdd (reuse `build_offset_follower` with a wide `.dc` and `.meas max/min v(out)` where `|v(out)-v(vin)|<50mV`). If it is too complex, use a two-point measure: the `vout_lo`/`vout_hi` that `build_slew_rail` already measures, for the rail step (`tran_slew_rail_swing` gives `vout_lo`/`vout_hi`). Either way, record `swing:[lo,hi]` with its source file.
  - Save as `handoff_0`.
- `append(run, prev, session_id, facts, shared, session_rec) -> dict`. It writes `handoff_<n+1>.json` and never edits earlier files.
- `view(h) -> dict`. This is the compact form for the prompt: facts as value and unit, shared values, and `source` kept briefly.

### Phase 3: method and parameter changes (`engine/methods.py`)
- Remove `cl` from model control.
  - In `resolve`, take `cl` only from the card or spec, and ignore `cl` from params.
  - In `check_params`, report `"cl is fixed by the spec (x F); do not set it"` only as a note, not an error. Strip the key instead.
  - Remove `cl` from the `describe()` params and from `MODEL_KEYS`.
- New constant `MODEL_KEYS = {"ac_loop":("vcm","flo","servo"),"cmrr":("vcm","flo","servo"),"psrr":(...same),"tran_slew":("vl","vh"),"offset":("vcm",),"power_area":("vcm","servo")}`.
- New `model_params(tid, card, handoff=None)` returns the schema property ranges:
  - `vcm` within the ICMR.
  - `vl`/`vh` within the intersection of the ICMR and the measured swing (from the handoff), else the ICMR.
  - `flo` 0.1..1e4.
- Change `ranges(card, handoff=None)` and `check_params(test_id, params, card, handoff=None)` to enforce `vl`/`vh` within ICMR∩swing.
  - Message: `"vh=0.95 outside the input range∩output swing 0.31..0.82 V (from handoff_0: icmr card.json, swing op0.lis)"`.
  - Keep the `vh-vl>=0.25` check, but if that cannot be met inside the range, say so explicitly (the rail fallback still applies).
- `suggestions()` should also clip `vl`/`vh` to the swing when a handoff is given.

### Phase 4: analysis sessions (`engine/sessions.py`, new; `agent.py` stays for v7)
- `SESSIONS = [("ac", ["ac_loop"]), ("rej", ["cmrr","psrr"]), ("slew", ["tran_slew"]), ("offset", ["offset"]), ("power", ["power_area"])]`. Filter to the tests that are in `pl.analyses`.
- Class `Sessions(pl)` reuses `agent.Agent` for `evaluate`/`probe`/`rail_slew`/`textbook`. To do so, refactor `Agent.run` into `Agent.loop(ci, wd, test_ids, model, msgs_builder, schema, check_extra)` so both modes share one loop. `Agent.run` (v7) keeps its current behaviour and prompt.
- Per session:
  - The prompt is `SESSION_SYSTEM[sid]` (≤6 sentences, method-specific).
  - The user payload is `{card_view, method: describe(card)["methods"][m] limited to MODEL_KEYS, suggested, handoff: handoff2.view(prev), pitfalls: pitfalls_for(tests, card), first_data}`.
  - For the first session, `first_data` = `.op` summary (`dc_out_plain`, devices not saturated), swing, and DC gain from handoff_0.
- Pitfalls:
  - `pitfalls_for(tests, card)` (in `engine/pitfalls.py`, new) loads the JSON once.
  - It keeps entries where `set(e["test"]) & (set(tests)|{"all"})` and `set(e["topology"]) & (topo_tags(card)|{"any"})`.
  - Only the `rule` texts are sent, with a cap of about 6. Drop generic JSON/deck-syntax rules (P01, P03, P05, P06, P08, P09, P11-P14, P21-P26) in method mode: keep a `METHOD_MODE_IRRELEVANT` id set, and keep it for free mode later.
  - `topo_tags(card)`:
    - use `card.get("topo_tags")` if it is present;
    - else `ota5t` textbook or DA90 gives `{"5T"}`;
    - an `input_pos` device type of pmos (autocard) adds `"pmos-input"`;
    - TSO gives `two-stage` and FCO gives `folded-cascode` (by card id prefix);
    - else `set()`.
- Shared consistency, checked by the script in `check_extra`:
  - After `ac` is ok, `shared={vcm, servo}` from its final params (`cl` from the spec), with source `ac_loop_agent.lis`.
  - In `rej` and `power`, a plan whose `vcm` or `servo` differs from `shared` gets the problem `"vcm/servo differ from ac_loop (handoff_1: vcm=.., servo=..); keep them or give a measured reason in 'why'"`. It is accepted only if the plan also passes its own validators and `why` cites a handoff fact key. The check is that `why` contains the name of a fact key (e.g. `dc_gain_db`). Record `justified_deviation` in the session record.
  - Offset uses the shared `vcm` by default.
- After each session, call `handoff2.append`:
  - facts = the final measured values with their `.lis` names (e.g. `ac_loop_agent.lis: gain, ugf, pm`; probe `ad_plain` from `cmrr_probe.lis`);
  - shared;
  - the session record (status, rounds, parse_errors, deviation).
- If a session ends on defaults, the shared values come from the defaults and `set_by` is `"script_default"`.
- Interfaces for next step's free mode: each session entry carries `mode:"method"`, and `Sessions.run_session(sid, tests, mode)` dispatches on mode; `"free"` raises NotImplementedError for now. The section names used are those of `combined.build` (common, tb1, tb2, tb3, analyses, meas), so section repair can later target one key.
- Pipeline wiring: in `run_agent_tests`, branch to `sessions.Sessions(self).run(ci, wd, ids, model)` when the mode is `"sessions"`. Make the output dict the same shape as `Agent.run` (`final`, `source`, `plan`, `rounds`, `history`), plus `deviation` and `session`. Call `handoff2.init` once per candidate in `wd`, with the handoff files in `self.run/"handoff"` (candidate 0; others go to `handoff/c<ci>/`).

### Phase 5: labels
- In `Agent.loop`/`Sessions`, when a test passes:
  - `R["deviation"] = plan_schema.diff_vs_suggestion(...)`;
  - `R["source"] = "agent_accepted"` if the deviation is empty, else `"agent_changed"`;
  - `R["changed"] = sorted(deviation)`.
  - The defaults stay `agent_default` / `agent_default_rail`.
  - In v7 mode, keep `"agent_plan"` but add the deviation too, so old labels in the reports stay readable.
- `pipeline.run_agent_tests`: add `deviation` and `session` to `tests[tid]`.
- `pipeline.stage_report`: the agent table gets the columns `Session | Source | Changed vs suggestion | Rounds | Parse errors`. The text is "suggestion accepted" / "model changed vcm, servo" / "script default". Also add a "Handoff files" list linking `handoff/handoff_*.json`.
- `app/da_lab_llm.py`:
  - `SOURCE_LABEL` adds `agent_accepted:"model accepted the script suggestion (method + params unchanged)"` and `agent_changed:"model changed {X} from the suggestion"`. Format it with `t["changed"]` in `compare()`.
  - `compare()` sets `src="model"` only for `agent_changed`/`agent_plan`/`model`; add a third value `"accepted"`.
  - `deck_used()` covers the new sources (same `_agent.sp`).
  - `how_rows()` adds `deviation` and `session`.
  - Static UI table: add a "changed vs suggestion" column. Find the renderer: `grep -n "decided_by" app/static/*`.

### Phase 6: tb_all.sp
- At the end of `Sessions.run` (and also of `Agent.run` in v7, optional), build `params = handoff.shared ∪ slew vl/vh ∪ flo`. Call `combined.render(card, subckt, lib, dut, params, title=job name)`.
- `lib`/`dut` come from the same parts `pl.assemble` uses. Expose `pl.deck_parts()`, which returns `(lib, dut)`, factored out of `assemble`/`deck_layout`.
- Write to `self.run/"tb_all.sp"`. Optionally run it once in HSPICE and store the `.meas` in `handoff_final.json` as a cross-check. Leave this behind a flag that is off by default, because of the shared HSPICE.
- Add a report link line `- Combined testbench: [tb_all.sp](tb_all.sp) (shared vcm=…, servo=…)`. If cmrr and ac_loop justifiably differ, note that `tb_all` uses the ac_loop values.

### Verification
1. **Offline unit tests: no HSPICE, no LLM.** Add `scripts/sessions_selftest.py`, Python 3.9 stdlib, plain asserts. It covers:
   - `parse_plans` on the v1 malformed reply. Copy the text from `/home/hym/tmage/runs/20261203_163200_da_lab_chk_163143/logs/llm/*agent_plan*_r1.json` into the test as a literal. Expect a repair success, or an error string with the position.
   - `schema_for` is JSON-serialisable and has an enum and min/max.
   - `check_params` rejects `vh` outside the swing, and `cl` is stripped.
   - `diff_vs_suggestion` gives accepted vs changed.
   - `pitfalls_for(["cmrr","psrr"], DA90)` contains only cmrr/psrr/all rules, with 5T or any.
   - `handoff2.append` creates sequential files in a scratch directory under the run (e.g. `work/selftest/`).
   - The consistency check flags a `vcm` mismatch.
   - Run with `cd /home/hym/tmage_v2 && python3 scripts/sessions_selftest.py`.
2. **Regression:** run `python3 -m py_compile engine/*.py app/*.py`, then `python3 scripts/detdecks_selftest.py` and `python3 scripts/errcodes_check.py` if they are offline.
3. **Fake-LLM mechanics:** extend `scripts/agent_selftest.py` with `--sessions`, where the fake chat returns a bad JSON first, then valid plans. This needs HSPICE, about 10-20 small decks. Run it once on DA90 only, after confirming the v1 benchmark is not at a peak.
4. **One real run:**
   - Start v2: `TMAGE_PORT=8865 ./run.sh`, and `DA_LAB_PORT=8891 TMAGE_API=http://127.0.0.1:8865 ./run_da_lab.sh`.
   - Run one DA90 check, config `v8_sessions`, `qwen3:4b-instruct` on the Jetson, n=1.
   - Check that the run has `handoff/handoff_0..5.json` with sources, `tb_all.sp`, the report columns, the lab "changed vs suggestion" column, no "method must be … got None", and `parse_errors` logged.
5. Compare with `/home/hym/tmage/runs/20261203_163200_da_lab_chk_163143` by reading it only.

### Risks
- **Ollama `format` with a schema:** the Jetson Ollama version may not support it, or the 4b model may degrade under the constraint. Keep the fallback chain: schema, then `"json"`, then the tolerant parser.
- **Shared resources:** the swing sweep and probes add HSPICE runs per candidate (about 2-3), and sessions add LLM calls (5 instead of 1-3). This matters on the shared Jetson and HSPICE, so keep n=1 and `num_predict` around 400 per session.
- **Justified deviation:** the `why`-keyword rule is a heuristic. Log it, and do not use it as a hard pass.
- **Topology tags:** the mapping is heuristic. Unknown cards get only `any` pitfalls, which is safe.
- **`cl` removal in v7:** removing `cl` from `describe` changes v7's prompt. Gate it on the mode (sessions only) so the ablation stays faithful.
- **`combined.render`:** it uses one shared vcm/servo. If sessions justify different values, `tb_all.sp` differs from the separate decks, so record this in the report.
- **Ports:** `da_lab_llm.API` defaults to 8765 (v1), so a v2 lab started without `TMAGE_API` would submit to v1. Change the default.

### Critical Files for Implementation
- /home/hym/tmage_v2/engine/agent.py
- /home/hym/tmage_v2/engine/methods.py
- /home/hym/tmage_v2/engine/pipeline.py
- /home/hym/tmage_v2/app/da_lab_llm.py
- /home/hym/tmage_v2/engine/combined.py
- New: /home/hym/tmage_v2/engine/sessions.py, /home/hym/tmage_v2/engine/handoff2.py, /home/hym/tmage_v2/engine/plan_schema.py, /home/hym/tmage_v2/engine/pitfalls.py, /home/hym/tmage_v2/scripts/sessions_selftest.py
- Small edits: /home/hym/tmage_v2/engine/detdecks.py (mode "sessions"), /home/hym/tmage_v2/engine/llm.py (fallback when Ollama rejects the schema)