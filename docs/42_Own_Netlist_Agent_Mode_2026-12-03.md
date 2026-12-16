# 42. Agent mode on the user's own netlist (2026-12-03)

## Use
Main UI `http://127.0.0.1:8765`: load a SAED90 netlist, pick the analyses, tick **v7 agent**, save, start.

## Path
`engine/autocard.py` -> `engine/cardgen.py` (roles from structure, bias search, ICMR sweep, AC polarity check in HSPICE) -> card with `agent: true`
-> agent loop owns ac_loop, cmrr, psrr, tran_slew, offset, power_area (DA90 golden card: still the original four) -> report with source, rounds,
textbook comparison and the generated card. No golden number is used. Other selected analyses go the old model-written path with the card.

## Refusal
The run stops with the reasons when the topology is not a single-ended one/two-stage differential amplifier, role confidence < 0.65, the AC polarity
check is inconclusive, no VCM saturates all devices, or the input range is below 0.1 V. DAX90 (variant drawing) is refused: confidence 0.40.

## Checks
Textbook formulas only for the one-stage mirror-load amplifier (roles derived from the device list). Two-stage: none.
Planned: literature ranges per topology family with citation, normalised to current and load, warnings only.

## Tested
| netlist | model | result |
|---|---|---|
| anonymous pin names a..f, 5T | qwen3:8b (4060) | card and measures ok; LLM call timed out, all six agent_default |
| da_pmos.inc | qwen3:4b-instruct (Jetson), before error-message fix | 3 agent_plan, 3 agent_default ("vcm" sent as range text) |
| da_pmos.inc | same, after fix | 6/6 agent_plan; textbook rows ok where a formula exists |
Card generation only (no run): DA90, DAP90, DAI90, anonymous 5T, TSO90 accepted; DAX90 refused. Fake-model self-test DA90 unchanged against golden.

## Open
DAX90-type bias detection; TSO90/FCO90 end-to-end run through the UI; mixed selection (agent + other analyses) untested; UI click-through untested
(runs were started through the same API); card generation takes about 100 s.

## Rail-step slew fallback (added later the same day)
Used only when the in-range follower step yields no slew rate after the agent rounds and defaults: PULSE 0 -> VDD, average slope between
40 % and 60 % of the output swing (idea from a lab testbench; its `DERIV V(out) WHEN V(out)=0.9` was not taken, it reads near the top of the
swing). Source tag `agent_default_rail`. Direct call: DAX90 S1 120.4 V/us (textbook 122.4; in-range step: no value), DA90 154.5 (golden
148.95; the in-range step gives 149.1 and stays the primary). Falling edge is smaller (DAX90 69, DA90 91 V/us). Not primary: DAI90 S1 and DAP90 S1
get worse with it. The automatic switch inside a full run has not been exercised (the in-range plan passed in the end-to-end try). DAP90 slew stays open.

## DA90 in agent mode: all six tests; rail trigger widened
Agent mode now gives DA90 all six tests (before: ac_loop and power_area were model-written, which produced draft fallbacks with command-r7b and a
wrong but "passed" power of 32.6 uW with qwen3:4b-instruct). The rail-step fallback also runs when the in-range slew value is rejected as an edge
spike. Lab runs (8791, restarted): golden sizes, qwen3:4b-instruct, 9/9 inside the golden tolerance, all model, 73 s (before 127 s, power wrong);
pair W 1.6 / mirror 3.5 / tail 8 um, command-r7b, 8/9, 156 s; slew by rail step 138.5 V/us vs golden-method TB 110.3 and textbook 160.4
(in-range ICMR 0.74-1.00 V; which slew value is right on this sizing is open). The other lab ports were not restarted.

## User pin map (main UI)
For DA / TSO / FCO topologies the page shows a generic schematic with the lab's pin names; the user selects the netlist port for each. Stored in
job.json (`pin_map`) and the run's `pin_map.json`, downloadable. The mapping replaces the guessed roles and is still checked in HSPICE (a
contradicting AC polarity or no saturating VCM stops the run). DAX90 with a correct map: accepted, 6/6 agent_plan; swapped inputs: refused;
FCO90 card accepted (no full run). Page script checked with gjs, not clicked in a browser.

## DA lab waveforms and "how it was measured"
`app/da_lab_wave.py` re-simulates copies of golden and LLM decks with added .print lines and the page draws SVG plots (no WaveView); a bottom
section lists per metric the deck, method, parameters, rounds, validator messages, textbook and golden comparison. `POST /api/waves`.
Planned by an Opus subagent, implemented by a Sonnet subagent. Self-test `scripts/da_lab_wave_selftest.py`. Only lab 8791 was restarted.
