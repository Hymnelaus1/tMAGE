# 49. E9, 130 nm -> SAED90 ports, TSO/FCO checks and first live runs (2026-12-14)

## E9 fixed (option C)
CMRR, PSRR, offset: vcm fixed at the card's balanced point (removed from the schema, ignored if sent). qwen3:8b 9 DAs x 2: **162/162 (was 152)**.
Both models now 100 % on the DA matrix. **DA frozen** (user, 2026-12-14): all DA decks verified byte-identical to the E9 state
(diff of every built deck, 4 DA cards x 6 tests, against backup e9-once); the changes below apply to topology tso/fco only.

## 130 nm -> SAED90 ports (planned by Opus, done by 4 Sonnet workers, checked with an independent deck)
| Port | Source | Gain | UGF | PM | CMRR | PSRR | Status |
|---|---|---|---|---|---|---|---|
| circuits/tso/tso1_90 | tso1_pm.sp | 86.2 dB | 23.6 MHz | 73.7 | 95.4 | 99.6 | ok, textbook 0.85-0.99 |
| circuits/tso/tso2_90 | tso2.sp | 83.8 | 23.4 | 69.2 | 94.9 | 110.6 | ok (no Rz: PM 12 deg below simple formula) |
| circuits/fco/fcpm_90 | foldedcascode_pm / foldedlcascode (identical) | 74.3 | 43.7 | 79.5 | 103 | 78.2 | ok |
| circuits/fco/fcpml_90 | foldedcascode_pm2 / pm3 (same netlist) | 81.8 | 38.2 | 56.8 | 135 | 83.4 | 2 external bias voltages |
| circuits/da130/amp_90 | amp.sp (diff_amp_pm same) | 38.7 | 47.6 | 88.4 | **55.7** | 78.0 | E10 |
| circuits/da130/wide_amp_fdiff_90 | wide_amp_fdiff.sp | -1.8 | - | - | - | - | excluded: diode loads, gain < 1, not an op-amp |
Worker reports: validation/port130/{tso,fco,da}/REPORT.md; my check: validation/port130/opus_check/.

## Golden TSO90 / FCO90 decks (worker W4, validation/golden_check/REPORT.md)
All 21 testbenches reproduce golden.json (< 0.01 %), all MOS saturated. Textbook agrees for gain, UGF, PM, slew, power;
CMRR not predictable first-order (TSO +6 dB body effect, FCO formula needs assumed mismatch) -> range only.

## Topology-aware slew (engine/topo.py, applied to tso/fco only)
Topology from the netlist (pair + tail; Miller C from output to a first-stage node, optional Rz; folding sources): 12/12 circuits right.
Limit: tso min(I_tail/Cc, I_out/(C_L+Cc)) (Sedra 13.1.6); fco min(I_tail, I_fold)/C_L (Sedra Eq. 13.70).
For tso/fco: pulse 100 ns (slow outputs did not finish in 20 ns), I_tail averaged inside the slew window, fco step 0.1 V past the
input range (0.17 V range could not overdrive the pair: ratio 0.78 -> 0.91/0.94).
Direct check (no LLM): TSO90 1.05, FCO90 1.05, tso1 1.01, tso2 1.07, fcpm 0.91, fcpml 0.94.

## Live runs (Jetson, qwen3:4b-instruct + qwen3:8b, 2 repeats, tag _tf1; TSO90 again with user bias, _tf2)
| Circuit | Result vs reference |
|---|---|
| tso1_90, tso2_90 | gain, UGF, PM, CMRR, PSRR, Vos, power all match the reference deck; slew 21.3 / 21.6 V/us = 1.25 x I/Cc (E13) |
| TSO90 (20 uA user value) | gain 84.17 (golden 84.98, -0.8 dB), UGF 41.5 (41.6), PM 82.9 (82.8), PSRR 98.2 (96.6), Vos, power ok; CMRR 101 (93.7, range only); slew 40.8 = 1.02 x I/Cc (golden 36.5 uses a smaller step) |
| TSO90 (no bias given) | card search picked 10 uA -> valid but different operating point (as designed in decision C; reference must use the same bias) |
| FCO90, fcpm_90 | UGF, CMRR, slew, power ok; **gain 38.8 (62.0) and 45.1 (74.3), PSRR 39 / 51 wrong** (E11) |
| fcpml_90 | FAIL at start: "pin map: port 'vcm1' has no role" (E12) |

## Open errors
| # | Problem | Cause | Options (recommended first) |
|---|---|---|---|
| E11 | FCO gain/PSRR 20-30 dB low | the card puts VCM in the middle of the input range [0.58, 1.2] = 0.89 V; the open-loop decks hold vout = vcm, and the FCO output range ends at ~0.97 V, so the output cascode (mq4) is in triode. The ICMR sweep holds the output at VDD/2, the tests do not | **A: VCM = middle of (input range intersected with the output range at that vcm)**, sweep with output held at vcm; B: open-loop decks hold vout at VDD/2 independent of vcm; C: ac_loop checks all MOS saturated in its own .op and reports it to the model |
| E12 | circuits with two bias-voltage pins cannot be described | the pin map / UI has one vbias field | **A: bias role list per pin (vbias per pin name) in UI and pin_map**; B: user wraps the circuit with internal bias |
| E13 | tso1/tso2 slew 1.25 x I_tail/Cc, flagged | the card's input range for the ports (0.10-0.75) is wider than the worker's; with the large step the off-side input device keeps up to 44 % and the window includes the Cc feedthrough edge | **A: tso window starts after the feedthrough (skip first 2 ns after the edge, like the golden TSO deck)** and keep the step at the range; B: step = 2*sqrt(2)*Vov around vcm only |
| E10 | amp_90 CMRR 55.7 dB vs ~75 for the similar da5_pmos_ref | likely vout held at vcm 0.34 V while the mirror diode sits at ~0.5 V (Vds asymmetry) - not proven | **B then A**: prove at a vcm with vout ~ Vgs3, then accept as the circuit's value |
| - | TSO90 gain 0.8 dB below golden | vcm 0.39 (card) vs 0.40 (golden) and servo | check after E11 |
| - | textbook gain/UGF predictions for tso/fco not yet in engine (only slew limit) | planned | after E11-E13 |
