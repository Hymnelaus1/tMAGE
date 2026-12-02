# 41. Agent mode wired into the pipeline, and the 3-circuit x 3-sizing bench (2026-12-03)

Supersedes the "open at this checkpoint" list of `40_Checkpoint_Methods_Agent_2026-12-03.md`: the agent loop is now wired (`rag.detdecks = agent`) and was run with real models.

## What changed today
| Area | Change | Reason |
|---|---|---|
| `engine/pipeline.py`, `engine/detdecks.py` | new mode `agent` (`run_agent_tests`, `owned()`); the model plans cmrr, psrr, tran_slew, offset, the script builds, simulates, validates and feeds the observation back | the model decides method and parameters, never writes element lines for these tests |
| `engine/handoff.py` | in agent mode the four tests are removed from the stimulus/measure task list (DA90 card) | no double work, shorter prompt |
| `app/da_lab_llm.py`, `app/static/da_lab.html` | config `v7_agent`; `agent_plan` counts as a model source in the lab comparison | selectable next to v4..v6, which are all kept |
| `engine/methods.py` | new methods `ac_response` (gain, bw, ugf, phase margin) and `supply_power`; slew default level follows narrow input ranges | extend the agent to ac_loop and power_area |
| `engine/textbook.py` | predicts bw, ugf, phase margin and power (incl. reference branch); card field `textbook.ref_branch`, `psrr_equals_ad` | the textbook layer covers the same metrics as the lab |
| `engine/agent.py` | probes for ac_loop and power_area; actionable slew feedback (output swing ends below the input range); default step follows the observed swing | the model gets something it can act on |
| `knowledge/da_variants/` | DAX90 (same 5T drawn differently, pin `inp` physically inverting), DAP90, DAI90 with textbook roles | generality test: roles come from the card, not from pin names |
| `scripts/agent_bench.py` | 4 circuits x 3 sizings (W scale 1.0/0.5/1.5, L 0.3/0.6/0.4 um, nf 2/1/4), real LLM, ICMR by cardgen, ibias scaled with W/L | the bench of this document |

## Bench results (6 tests per case, `agent_plan` = the model's plan passed the validators and the textbook check)
| Circuit | qwen3:8b (4060) | qwen3:4b-instruct (Jetson) |
|---|---|---|
| DA90 (S1-S3) | 18/18 | 18/18 |
| DAX90, DAP90, DAI90 (S1-S3), fixed code | 96/108 over both models | |
| same, before the slew fix | 95/108 | |

Misses (12): slew on DAX90 (4) and DAP90 (6), CMRR on DAP90 S2 (2). The slew fix did not close them; the input range of these circuits is narrow (0.27 and 0.32 V), so a 0.25 V step does not reach full slewing.

## Findings
* Equal results of the 8b and 4b model mean the script, not the model, decides most outcomes: the bench measures decisions, not netlist writing.
* DAI90 needs the bias current scaled with W/L; a fixed 80 uA moved the operating point (vos -51 mV, CMRR 17 dB) at S2.
* The lab runs of the six DA settings: CMRR, PSRR, vos 6/6 on both hosts; slew 4/6 (8b) and 3/6 (4b); power_area (still model-written) 3/6 and 0/6. A pass of S2 slew on the Jetson contradicted the textbook estimate and was not caught: open.
* An ICMR sweep with a mismatched pair (m6 W=6 and W=4.4) fails in the lab ("no usable interval"): open.

## Open
* Real-LLM agent runs on TSO90 and FCO90; textbook formulas for two-stage and folded-cascode OTAs.
* Slew method for narrow input ranges; DAP90 S2 CMRR (3 dB off the textbook).
* Proposed: RAG-backed LLM for verify (advisory diagnosis, never changing pass/fail) and for report (numbers guarded by a script check).
