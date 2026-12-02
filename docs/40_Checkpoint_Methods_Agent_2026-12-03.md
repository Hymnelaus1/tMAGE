# 40. Checkpoint: circuit-independent methods + agent loop (2026-12-03)

> The "open" items at the end were closed the same day, see `41_Agent_Mode_Wired_and_Bench_2026-12-03.md`.

Restore point of the "methods + agent" design, before it is wired into `pipeline.py`. Local backup: `~/tmage-version-backups/*-methods-agent-checkpoint` (tar.gz + SHA-256, made with `scripts/backup_version.sh`). To return to this state, extract that archive over `~/tmage` (the project excludes `runs/`, `batch/`, `logs/`).

## What exists at this checkpoint (new files, not yet used by the pipeline)

| File | Role |
|---|---|
| `engine/methods.py` | Method cards: `ac_rejection` (CMRR, PSRR: three DUT copies D/C/S), `slew_follower`, `offset_follower`. Pins, supplies and bias sources come from the card roles; parameter ranges from `icmr`/`bias`. Decks and validators. |
| `engine/agent.py` | The loop: one LLM call plans all tests, the script builds/simulates/validates, the model sees the observations and revises (max 3 rounds). |
| `engine/textbook.py` | First-order textbook check (Sedra/Razavi) from the deck's own `.op` table; enabled per card by a `textbook` entry. |
| `knowledge/da_variants/` | DAP90 (PMOS input, shuffled pins) and DAI90 (current-bias pin, `bias_current_dir: source`), no golden values. |
| `scripts/methods_smoke.py`, `scripts/agent_selftest.py` | LLM-free checks: methods on 5 circuits; the agent loop with a fake model. |

## Who does what in this setting

| Step | LLM | Script |
|---|---|---|
| Choose the method for each test | decides (from the method descriptions) | offers the methods, rejects a wrong method name |
| Choose parameters (vcm, vl/vh, cl, flo, servo) | decides, inside ranges derived from the card | checks the ranges, takes suggested values for anything missing |
| Write the HSPICE deck (element lines, `.meas`) | does not | writes it from the card roles |
| Simulate, read `.meas`, `.op` table | does not | does |
| Judge the result | does not | validators (0 dB, -560 dB, output moved, rise/fall ratio), open-loop gain probe (servo rule at 60 dB), textbook check |
| Learn from the result | reads the observation (measured values, verdicts, open-loop gain, DC output, textbook estimate) and revises the parameters | builds the observation text, limits the loop to 3 rounds |
| After 3 failed rounds | nothing | uses the suggested parameters (servo from the gain rule), tagged `agent_default` |

Not covered: ac_loop and power_area are still written by the model through the normal stimulus/measure stages.

## LLM-free results at this checkpoint

| Circuit | CMRR dB | PSRR dB | SR V/us | vos | Servo chosen by the rules |
|---|---|---|---|---|---|
| DA90 | 74.54 | 36.50 | 149.1 | -3.98 mV | no (36 dB open loop) |
| TSO90 | 93.71 | 96.58 | 33.8 (golden 36.5) | +0.016 mV | yes (85 dB) |
| FCO90 | 87.54 | 67.68 | 99.3 | -0.14 mV | yes (67 dB) |
| DAP90 | 70.1 | 39.5 | 53.2 at the default step, 61-64 with a 0.5 V step | +1.9 mV | no |
| DAI90 | 74.9 | 36.6 | 145.4 | -3.8 mV | no |

DA90, TSO90 and FCO90 match golden values (judging only). The textbook check caught two wrong plans of the fake model and showed that DAP90's default slew step is too small (53 vs 65 V/us from `Itail/Ctot`; a 0.5 V step gives 61-64). The PSRR textbook formula (PSRR = Ad) is only valid for NMOS input + PMOS mirror load (`psrr_equals_ad` in the card).

## Open at this checkpoint
* `pipeline.py` does not call `agent.py` yet (detdecks mode "agent" and a lab config are still to be added); the v6 recipe runs (modes `recipes`) were still running on the Jetson.
* No LLM run of the agent loop yet; the loop was tested only with a fake model.
* The servo threshold (60 dB) was derived from three circuits.
