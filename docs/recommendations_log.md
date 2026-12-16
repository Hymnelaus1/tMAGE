# Recommendations log

Rule (user, 2026-12-14): every recommendation is validated BEFORE it goes into tMAGE.
For each error: options; a pass criterion written BEFORE the experiment, against an independent reference
(golden deck, worker deck, manual deck, textbook); every option measured, not only the recommended one; the user decides;
after the fix, a re-run result. A recommendation that turned out wrong stays in the log, marked WRONG.

| Field | Meaning |
|---|---|
| criterion | written before running, never changed after |
| evidence | numbers per option, files |
| decision | the user's pick |
| after | re-run result after the fix (live runs) |
| verdict | CONFIRMED / WRONG / PARTIAL |

---

## Earlier recommendations (back-filled)
| # | Recommended | Evidence before | After | Verdict |
|---|---|---|---|---|
| B (scenario) | script writes the scenario in agent mode | scenario failures 34/72 | 144/144 runs | CONFIRMED |
| Slew 20-80 % avg (12-13 morning) | 20-80 % average slope | none measured before applying | 0.32-0.90 x I/C, 1/9 >= 0.90 | **WRONG** (replaced by peak, docs/47) - the case that motivates this log |
| Slew peak in output window | peak dV/dt, full-ICMR step | manual decks 9/9 0.90-1.07 | 36 live runs = manual within 0.67 % | CONFIRMED |
| E7 A | vcm margin 10 %, flo <= 1 kHz, cl fixed | none measured before | 4b 100 %, 8b moved to the new edge (E9) | PARTIAL |
| E8 A | slew check uses deck's own I_tail | DA90_small direct check | default -> agent_plan | CONFIRMED |
| E9 C | vcm fixed for CMRR/PSRR/offset | qwen3:8b plans on the limits | 162/162 | CONFIRMED |
| slew step "0.1 V past ICMR" for all | proposed for every topology | TSO ratio went 1.01 -> 1.25, steer 0.32 | restricted to fco | PARTIAL (wrong for tso, caught by direct check) |
| slew "Cpar at output explains FCO 0.78" | hypothesis | Cpar only 4-11 % | - | **WRONG** (real cause: pair not switched) |

---
## E11 FCO gain 20-30 dB low (2026-12-14)
Cause: card vcm = middle of input range [0.58, 1.2] = 0.89 V; the open-loop decks hold vout = vcm; FCO output cascode leaves saturation.
**Criterion (written before):** open-loop gain within 1 dB of the reference (FCO90 golden 62.04; fcpm_90 74.27; tso1 86.17; tso2 83.77)
and all MOS saturated, on every circuit. Files: validation/recs/e11.py, e11d.py, e11d2.py (+ .json).
| Option | FCO90 | fcpm_90 | tso1_90 | tso2_90 | Pass |
|---|---|---|---|---|---|
| now: mid of card ICMR | 0.89 V: 38.8 dB, 1 non-sat | 0.88: 45.1 | 0.425: 86.24 | 0.375: 83.77 | no |
| **A (my first recommendation)**: mid of ICMR ∩ follower output range | 0.81: 54.8 | 0.715: 74.5 | - | - | **no -> WRONG** (follower range too generous) |
| B: output held at VDD/2 | 67.4 | 76.9 | - | - | no |
| D: max-gain flat region | 1.2 V: 847 dB (non-sat, nonsense) | 1.18: 111 | 0.59: 87.2 | 0.5: 84.9 | no -> WRONG |
| D2: max-gain flat region, saturated points only | 0.63: 65.9 | 0.63: 76.3 | 0.59: 87.2 | 0.50: 84.9 | no (biased to one edge) |
| **E: middle of the range where every MOS is saturated in the test deck itself (output held at vcm)** | 0.73: 63.4 (golden 0.75: 62.0) | 0.73: 73.7 | 0.42: 86.17 | 0.37: 83.68 | 3/4; FCO90 misses by 1.34 dB only because its vcm is 0.73 not 0.75 |
Reading: the gain depends on vcm, so a 1 dB criterion at a different vcm is strict; E removes the 20-30 dB error on every circuit.
**Recommendation now: E** (card search holds the output at vcm, as the tests do; vcm = middle of the all-saturated range). Decision (2026-12-16): user asked to plan and apply -> E, worker W1 (docs/50).

## E13 TSO slew 1.25 x I_tail/Cc (2026-12-14)
**Criterion (written before):** SR/limit in 0.85-1.2 and pair_steer <= 0.2, on TSO90, tso1_90, tso2_90, step from tMAGE's own card. File: validation/recs/e13.py.
| Option | TSO90 | tso1_90 | tso2_90 | Pass |
|---|---|---|---|---|
| now: step = card ICMR | 1.09 / steer 0.15 | **1.25 / 0.32** | 1.07 / 0.01 | no |
| **A (my first recommendation)**: window 2 ns after the edge | 1.09 | 1.25 | 1.07 | **no -> WRONG** (window already starts later; no effect) |
| **B: step = vcm +- 0.15 V** | 0.88 / 0.02 | 0.95 / 0.01 | 0.99 / 0.01 | **yes, 3/3** |
Real cause: the card's lower ICMR edge (0.10 V) is outside where the pair works; off-side device keeps 32 %. Same root as E11 (card range from a sweep with the output held at VDD/2).
**Recommendation now: B for tso** (DA untouched). Decision (2026-12-16): B, worker W2 (docs/50).

## E12 two bias-voltage pins (2026-12-14)
Criterion: fcpml_90 runs and matches validation/port130/opus_check (81.79 dB, 38.2 MHz, PM 56.8, CMRR 134.8, PSRR 83.4) within 1 dB / 5 %.
Options: A per-pin bias values in UI + pin_map; B user wraps bias inside. Not yet measured (needs the change). Decision (2026-12-16): A, worker W3 (docs/50).

---
## After E11/E12/E13 (2026-12-16, docs/50; W1-W3 changes, W4 end-to-end, qwen3:8b, runs/v3_matrix_20261216_212127after_e11e13_qwen3-8b)
Independent reference deck at the card's own vcm reproduces every tMAGE number within 0.01 dB -> the measurement is right; all misses are the vcm choice.
| Error | After | Verdict |
|---|---|---|
| E11 (E) | FCO90 63.91 (ref 62.04 at vcm 0.75; card vcm 0.72) **FAIL +1.87**; fcpm 74.75 PASS; tso1 86.30 PASS; tso2 84.13 PASS; all saturated; 20-30 dB error gone on FCO90/fcpm | **PARTIAL** (criterion missed on FCO90 by vcm choice) |
| E13 (B) | TSO90 0.876 / tso1 0.950 / tso2 0.985, steer <= 0.02 -> written band 0.85-1.2 PASS | **PARTIAL**: my written criterion (0.85) was looser than the user's standing rule (slew ratio >= 0.9). TSO90 now 0.876 < 0.9 (was 1.038). Planner error in the criterion, logged. |
| E12 (A) | fcpml_90 runs (was: pin map error); UGF 38.23, PM 56.8 PASS; gain 84.16 (+2.37), CMRR 128.6 (-6.2), PSRR 85.4 (+2.0) FAIL; card vcm 0.68 vs reference 0.72; reference deck at 0.68 gives 84.16/128.5/85.4 | **PARTIAL** (mechanism works; numbers miss by vcm choice) |
| DA freeze | 11 DA circuits, 66 test decks + all sweep decks identical to e11e13-once (only path prefix differs) | CONFIRMED |
| Other | fcpm_90 slew 0.866 < 0.9 (unchanged since before, fco rule) | open |
New open item E14: vcm choice inside the saturated range (FCO90, fcpml_90) and slew < 0.9 (TSO90, fcpm_90). Options not yet measured.

## E14 vcm choice + slew < 0.9 (2026-12-16) — criteria written BEFORE the experiments
User: "try these options, then we choose". Options measured outside tMAGE (no engine edits), files validation/recs/e14/.
**Criterion vcm (a, b):** ONE rule for all circuits (no per-circuit tuning): open-loop gain within 1 dB of the reference and all MOS saturated on
FCO90 62.04, fcpm_90 74.27, tso1_90 86.17, tso2_90 83.77, TSO90 84.98 (golden), fcpml_90 81.79; fcpml_90 also CMRR 134.8 / PSRR 83.4 within 1 dB / 5 %.
No other metric (UGF, PM, CMRR, PSRR) moves more than 1 dB / 5 % away from its reference compared with the current vcm.
**Criterion slew (c):** SR/limit in 0.90-1.20 (user rule >= 0.9) and pair_steer <= 0.2 on TSO90, tso1_90, tso2_90, FCO90, fcpm_90, fcpml_90, at the card vcm of the chosen vcm option.
**Criterion repeat (d):** report the spread of every metric over 3 repeats; a metric whose spread is larger than its distance to the limit is "not decidable from one run".
DA: not touched by any option (DA freeze).
### E14 vcm options — measured (W5, validation/recs/e14/vcm/)
Gain error vs reference (dB), independent deck, all MOS saturated everywhere:
| circuit | a1 f=.5 (now) | a2 f=.6 | a3 .65 | a4 .7 | a5 .75 | a6 max margin | b user vcm |
|---|---|---|---|---|---|---|---|
| FCO90 | +1.87 X | +0.72 | -0.84 | -1.81 X | -4.21 X | -4.21 X | 0 |
| fcpm_90 | +0.48 | -1.27 X | -2.11 X | -3.11 X | -5.70 X | -5.70 X | 0 |
| tso1_90 | +0.13 | +0.72 | +0.88 | +0.99 | +1.06 X | -0.45 | 0 |
| tso2_90 | +0.36 | +0.95 | +1.13 X | +1.27 X | +1.36 X | +0.08 | 0 |
| TSO90 | -0.81 | +0.31 | +0.56 | +0.85 | +1.01 X | -1.07 X | 0 |
| fcpml_90 | +2.37 X | +0.75 | -0.89 | -3.15 X | -4.58 X | -0.89 | 0 |
fcpml CMRR: only b within 1 dB (a2 -2.2). Reference vcm sits at 0.46-0.62 of the tracking range: no common fraction exists.
Verdict: **no automatic rule passes**; b passes by construction (references were made at that vcm). a2 closest but fails fcpm_90 and is fitted to FCO90/fcpml (overfitting flag).
### E14 slew options — measured (W6, validation/recs/e14/slew/)
Ratio / pair_steer, criterion 0.90-1.20, steer <= 0.2:
| circuit | tso ±0.15 (now) | ±0.18 | ±0.20 | ±0.25 |
|---|---|---|---|---|
| TSO90 | 0.876 X | 0.856 X | 0.893 X | 1.008 / 0.095 |
| tso1_90 | 0.950 | 1.023 | 0.976 | 1.082 / 0.188 |
| tso2_90 | 0.985 | 1.035 | 1.044 | 1.081 / 0.082 |
| circuit | fco +0.10 (now) | +0.15 | +0.20 | +0.30 |
| FCO90 | 1.047 | 1.041 | 1.035 | 1.016 |
| fcpm_90 | 0.866 X | 0.874 X | 0.9145 | 0.940 |
| fcpml_90 | 1.153 | 1.191 | 1.196 | 1.197 |
Pass on all: tso ±0.25 (also at vcm f=0.65) and fco +0.20 / +0.30. Thin margins: tso1 steer 0.188; fcpm 0.9145 (+0.20); fcpml 1.196-1.197 vs 1.20.
TSO90 ratio not monotonic in step (0.876/0.856/0.893/1.008): small steps leave part of the 20-80 % window in linear settling. Cause of <0.9 is the step, not I_tail or the second stage (I_tail during slew = limit).
### E14 repeat (W7, validation/recs/e14/repeat/)
3 runs (W4 + 2), qwen3:8b: every metric identical, spread 0; the LLM chose identical params each run. All E14 misses are reproducible, not noise.
