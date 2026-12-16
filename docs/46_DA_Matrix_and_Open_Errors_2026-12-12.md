# 46. DA matrix V3 vs V2, open errors and next steps (2026-12-12)

## Changes made today (backups `~/tmage-version-backups/*-once` / `*-sonra`)
| Change | V3 | V2 |
|---|---|---|
| Agent plan JSON schema + bounded parse retry + context budget (`engine/plan_schema.py`, `agent.py`): E_CONTEXT_LENGTH before the call, E_OUTPUT_TRUNCATED retried with more room, broken reply not echoed back | yes | had it already |
| Fix B: agent/sessions mode writes the scenario from the user's selection (`pipeline.stage_scenario`) | yes | yes |
| Fix C: bias current searched in HSPICE when not given (`cardgen.search_ibias`), user ibias/vbias from the pin panel (`pin_map.json` `bias`), report line `- Bias: ... (user value / found by the card search)` | yes | yes |
| Runners `scripts/v3_da_matrix.py`, `v2_da_matrix.py` (`--bias`, `--tag`); manual references `validation/manual_tb/make_decks.py`; `validation/compare.py`, `validation/summary.py` | yes | runner |

New circuits: `circuits/da5/` three 5-pin DAs with internal bias (instructor style): `da5_nmos_ref`, `da5_pmos_ref`, `da5_nmos_res` (pins AVDD/AGND/INP/INM/OUT). All recognised without a pin map, confidence 0.9.

## Results
Circuits: DA90 golden/half/small (DA-lab golden method reference), DAX90/DAP90/DAI90 (pin map), 3 x da5 (no pin map). References: manual HSPICE decks at the bias of each run's own card.

| Set | Runs ok | Metrics correct | Mean time |
|---|---|---|---|
| V3 Jetson, qwen3:4b-instruct + qwen3:8b, 4 repeats (before fix B) | 38/72 | – | – (34 stopped at scenario) |
| V3 Jetson, same, after fix B | 72/72 | 94 % (only slew marked, see E6/slew) | 118-135 s (Jetson shared) |
| V2 4060, same | 72/72 | 94 % | 94-133 s |
| V2 Jetson (code from before fix B; V2 did not need it) | 72/72 | 94 % | 267-291 s (shared) |
| V3 4060 new models x2: command-r7b, phi4:14b, ministral-3:14b, qwen2.5:14b, qwen2.5:7b | 90/90 | 84-85 %, qwen2.5:7b 79 % (DAI90 rows: reference bias mismatch only) | 58-127 s |
| Full run after B+C, qwen3:4b-instruct, V3 + V2 (9 DAs + user-bias DAI90/DAP90) | 22/22 | all metrics at own bias; slew ok with the agent's own step | V3 113 s, V2 165 s |

Slew with the agent's own input step vs manual peak dV/dt: DAX90 0.9 %, DAP90 0 %, da5_nmos_ref 3.5 %, da5_pmos_ref 1.6 %, da5_nmos_res 0.2 %, **DAI90 17 %** (20 uA runs).
Every repeat gives identical numbers: qwen3 models always send the script suggestion (V3: 236/240 agent_plan, DA90_small slew agent_default every time).

## Open errors (to fix)
| # | Error | Cause | Options (recommended in bold) |
|---|---|---|---|
| E6 | DAI90 slew 17 % below the manual deck at the same step | not verified; only circuit with a bias-current pin, suspect how the slew follower drives that pin | compare decks line by line, then fix `methods.build_slew_follower` / or the reference; **add a validator check that the slew deck has the same bias current as the AC deck**. Recheck at 80 uA. |
| SLEW | No single slew definition: peak dV/dt vs 20-80 % slope, and the input step is chosen per tool; values differ 1.5-4x (DAP90 20 vs 127 V/us at a fixed step) | method definition | pick one definition with a textbook/paper reference; fix the step rule (amplitude, edge) in the card; report both rising/falling. **First task 2026-12-13.** |
| E7 | qwen2.5:7b put parameters at the range edges (CMRR vcm 0.64/cl 0.1p/flo 0.1 Hz, PSRR vcm 1.16/cl 20p/flo 10 kHz); CMRR 51.8 vs 74.5 dB, PSRR 14.5 vs 36.5 dB accepted as agent_plan | schema/validator only check ranges | A physical limits (flo <= BW/10, vcm margin 10 % from ICMR edges, cl fixed by card); B port V2 devcheck (measured deviation check); **C both** |
| AGENTIC | models copy the suggestion; the only deviation (qwen2.5:7b) was wrong | structural | skill registry: scripts as tools the local model calls (planned) |
| UI | bias value boxes and pin panel not clicked in a browser (only gjs syntax check) | – | click-through test |
| TB | textbook check absent for 5-pin DAs with internal reference (device count 6) | `autocard.textbook_roles` | user: not needed, manual HSPICE references are the validation |

## Next (2026-12-13)
1. Slew: definition + step rule, E6 (DAI90), then rerun the slew rows of the matrix.
2. E7 fix (C) if approved.
3. TSO90 and FCO90: manual reference decks, matrix runs (V3, V2), textbook/literature checks; two-stage and folded-cascode cards.
