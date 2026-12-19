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

## E15 slew step from physics instead of a fixed constant (2026-12-16) — criterion written BEFORE
User: "where does TSO_SLEW_HALF come from, what is our source?" Honest answer: 0.15 (E13 B) and 0.25 (E14) are empirical grid values, no source.
Source found: Razavi, Fundamentals of Microelectronics, Ch.10 §10.3, Eq. (10.146): the MOS pair steers all of the tail current for
|Vin1 - Vin2| >= sqrt(2)·(VGS - VTH)equil (square law). In a follower step of size S, the pair stays fully steered (slewing) while the
remaining error > sqrt(2)·Vov; for the whole 20-80 % window to be slewing, 0.2·S >= sqrt(2)·Vov  ->  S >= 7.07·Vov (half-step >= 3.54·Vov).
Upper bound: the step stays inside the ICMR / rails. Short-channel devices need more than the square law -> margin k measured.
Options: half-step = k·3.54·Vov_in (Vov of the input pair at the card vcm, from the card sweep), k = 1.0, 1.2, 1.5, clipped to ICMR/rails;
for fco the same rule vs the current ICMR+0.10 / measured +0.20.
**Criterion:** SR/limit 0.90-1.20 and pair_steer <= 0.2 on TSO90, tso1_90, tso2_90, FCO90, fcpm_90, fcpml_90; one k for all; DA untouched.
If it passes: the script computes [min = physics bound, max = ICMR] and the LLM may choose inside it (validator keeps pair_steer/ratio).
Decision (user, 2026-12-16): apply layers 1 + 3 — (1) the script computes Vov and the bound and gives the LLM a ready range [physics min, ICMR max]
with source and fallback 0.25; (3) any number the LLM states is recomputed by the script, mismatch -> rejected with feedback.
No LLM arithmetic, no experiment on LLM math ("even 98 % is an unnecessary gamble"). Math-skill tool (layer 2) not needed for this.
Implementation after Phase 0 finishes and W9 gives k.
### E15 measured (W9, validation/recs/e15/)
Vov at card vcm: TSO90 0.099, tso1 0.030, tso2 0.048, FCO90 0.077, fcpm 0.062, fcpml 0.009 V (weak/moderate inversion on tso1, fcpml).
| circuit | k=1.0 | k=1.2 | k=1.5 |
|---|---|---|---|
| TSO90 | 1.038 (clipped to ICMR) | 1.038 | 1.038 |
| tso1_90 | 0.849 X | 0.839 X | 0.906 |
| tso2_90 | 1.029 | 1.044 | 1.084 |
| FCO90 | 0.973 | 0.989 | 1.014 |
| fcpm_90 | 0.909 | 0.873 X | 0.837 X |
| fcpml_90 | 0.368 X | 0.439 X | 0.495 X |
No k passes; vdsat instead of Vov (supplement): no k passes either.
Verdict: **WRONG** (my recommendation). Razavi (10.146) is a square-law, strong-inversion result; at 90 nm with Vov 0.01-0.03 V it gives
steps far too small. It explains the mechanism (bigger step -> more of the window in slewing), not a usable number.

## E16 slew step with Sansen's weak/moderate-inversion correction (2026-12-16) — criterion written BEFORE
Source: W. Sansen, Analog Design Essentials (Springer 2006): Ch.1 p.19 (Comparison of MOST and bipolar transistors): the transition from weak to
strong inversion is at VGS-VT = 2nkT/q, about 70-80 mV, independent of channel length; Ch.3 p.102-103 (differential pair): a MOST pair is
fully switched at sqrt(2)(VGS-VT); for a MOST in moderate inversion (VGS-VT = 52 mV) at sqrt(2)x52 = 70 mV; bipolar pair within 1 % at ~6kT/q.
Why E15 failed: below 2nkT/q the square-law Vov is not the switching scale (fcpml Vov 0.009, tso1 0.030).
Rule: Vov_eff = max(Vov, 2nkT/q), 2nkT/q taken as 0.075 V (Sansen's 70-80 mV; script constant, no LLM math); half-step h = k·3.54·Vov_eff,
k = 1.0 (no tuning) and 0.8, clipped to ICMR/rails; tso: vcm ± h; fco: same rule vs ICMR+0.20.
Criterion: SR/limit 0.90-1.20 and pair_steer <= 0.2 on TSO90, tso1_90, tso2_90, FCO90, fcpm_90, fcpml_90; one k for all; DA untouched.
### E16 measured (W10, validation/recs/e16/)
| circuit | Vov_eff | k=1.0 h | ratio / steer | k=0.8 ratio / steer | ICMR+0.20 (E14) |
|---|---|---|---|---|---|
| TSO90 | 0.099 | 0.352 (clipped to ICMR) | 1.038 / 0.015 | 1.038 | - |
| tso1_90 | 0.075 | 0.266 | 1.088 / 0.110 | 0.986 | - |
| tso2_90 | 0.075 | 0.266 | 1.097 / 0.107 | 1.060 | - |
| FCO90 | 0.077 | 0.274 | 0.973 | 0.957 | 1.035 |
| fcpm_90 | 0.075 | 0.266 | **0.872 X** | 0.906 | 0.9145 |
| fcpml_90 | 0.075 | 0.266 | 0.987 | 0.925 | 1.196 |
Verdict: k=1.0 (untuned) 5/6 (fcpm_90); k=0.8 6/6 PASS by the written criterion (pre-declared option) but fcpm margin 0.006.
Sansen floor fixes the E15 failures (tso1, fcpml). fcpm_90 is the outlier in E14/E15/E16: its ratio is not monotonic in the step
(0.906 at top 0.922, 0.872 at 0.976, 0.9145 at 1.2) -> points to the fcpm limit/measurement, not the step rule. Open as E17.
Note (2026-12-16): k=0.8 has NO source — the planner added it as a guess ("90 nm may need a smaller step") when writing the criterion.
It was pre-declared, but it is a fudge factor like 0.25. Only k=1.0 is Sansen's rule. Recommendation: tso Sansen k=1.0; fco E14 ICMR+0.20
(empirical, marked so); fcpm_90 separately (E17). Decision: pending (user).

## 2026-12-16 late — decisions and criteria written BEFORE the next work
User: stop Phase 0, do the fixes. Phase 0 stopped at 52 runs (qwen3:8b V1 18 + V2 18 complete; qwen3:4b-instruct V1 16/18; V2 none).
### Slew rule (decision: user OK) — implementation W11
tso: half-step h = 3.54·max(Vov_in, 0.075 V) (Razavi 10.146 + Sansen Ch.1 p.19 / Ch.3 p.102-103), step vcm ± h clipped to ICMR/rails;
fco: ICMR + 0.20 V (E14, empirical, labelled so). LLM layer 1: the script gives the range (step at least the bound, at most ICMR/rails) with
source; layer 3: a step below the bound is rejected; a Vov/h number stated by the LLM is recomputed, mismatch > 5 % -> feedback. DA untouched.
**Acceptance:** end-to-end agent run (qwen3:8b) on the 6 TSO/FCO circuits: slew ratio 0.90-1.20 and pair_steer <= 0.2 on all 6; every
other metric equal to the after_e11e13 run within 0.01 dB / 0.1 %; DA cards and all DA decks byte-identical to e11e13-sonra.
### E17 fcpm slew outlier (Sansen Ch.7 slide 0724 p.222) — W12, analysis only
Hypothesis: one cascode branch of fcpm is driven to ~zero current while slewing (I_fold ≈ I_tail), so one edge has its own, lower limit.
**Criterion:** confirmed if (a) on fcpm the weak edge shows a minimum cascode-branch current < 10 % of its DC value during slewing and FCO90 /
fcpml do not, and (b) a per-edge limit (each edge vs its own current) gives both edges of all three fco circuits 0.90-1.20 at the ICMR+0.20 step.
### E18 CMRR/offset are systematic-only (Sansen Ch.15 p.429-435) — W13, analysis only
**Criterion:** (a) find whether SAED90 TT_12 has mismatch / Monte Carlo parameters; if yes, 100-sample MC of offset and CMRR on the 6 circuits;
Sansen's relation CMRR_random × Vos_random ≈ V_E·L_tail holds within a factor 3; (b) Sansen's offset-return CMRR method equals our 3-copy
systematic CMRR within 1 dB on all 6. If no mismatch models exist: report it; (a) becomes a Pelgrom estimate with a stated A_VT source.

## Phase 0 result (W8, validation/llm_f0/summary.md) — docs/51 criterion
52 runs (8b V1 18, 8b V2 18, 4b V1 16/18, 4b V2 not run). Verdict: **all four areas (vcm, flo, servo, slew) = script area**, both models.
- 8b independent (>= 50 % own values) in every area, but not-worse only 1/6 circuits per repeat (V1), 0-1/6 (V2); needed 5/6.
- 8b vcm on folded cascodes: 0.84-0.88 V ("near the balanced point"), gain FCO90 49 dB, fcpm 45, fcpml 52 -> non-physical choice.
- 8b slew: full range steps; fixes TSO90 (1.038) and fcpm (0.901) but over-runs tso1/tso2 (1.2-1.35x) and never corrects in 3 rounds -> agent_default.
- 8b flo/servo "decisions" come from the describe text / lessons, not from measurement.
- V2 (lessons) did not help: not-worse 3 -> 1 runs, rounds 30 -> 34.
- 4b: omits 132/280 params, never sets servo despite 3 validator messages; passes 0 circuits.
- Leak noted: describe() says "the suggested vl/vh already span the input range" (slew hint) in V1/V2.
Reading: with free parameters the small models choose non-physical values; useful LLM room only exists inside script-computed, validated
ranges (layers 1 + 3, docs/51 decision), which is what W11 implements for the slew step. Voting among unbounded choices would not fix this.
### E17 measured (W12, validation/recs/e17/)
DC: cascode currents equal left/right in all three fco (Sansen condition met). fcpm/fcpml I_fold ≈ I_tail; FCO90 I_fold 100 < I_tail 117 uA.
(a) FAIL: the off-side cascode drops to 1-3 % of DC while slewing in ALL three fco circuits, not only fcpm -> my hypothesis (dead cascode only
in fcpm) is **WRONG**. Sansen's condition is met; it does not explain fcpm.
Real cause of fcpm 0.914: the engine limit takes the fold currents from the RISE window and the mean tail current for both edges; the fall
edge runs on a lower tail current (36.2 vs 40.2 uA). Per-edge limit (each edge with its own window currents):
FCO90 1.035 / 1.040, fcpm 0.963 / 0.973 (pass), fcpml 1.346 / 1.356 (fail).
(b) FAIL only on fcpml: its peak slope is follower ringing (slope oscillates 10-42 V/us; plateau 26.3, sr_avg 23.0 V/us; PM 56.8°), not slew.
Against the plateau fcpml would be ~0.84 / 0.94 (information only).
New findings: (1) fco limit must be per edge (script fix, topo.py/methods fco only); (2) the peak-slope metric is fooled by ringing on a
low-PM follower — the slew definition is shared with DA (frozen), so any change must be fco/tso-gated or a flag. Decision: pending (user).

## E21 slew metric robust to ringing (2026-12-17) — criterion written BEFORE
User: "it may affect DA, no problem" -> the DA freeze is lifted for the slew definition (only this change; every DA effect is measured and shown).
Decision (user OK): E17 per-edge limit for fco -> implement after W11 (same file).
Options for the slew value (same deck, same window 20-80 % of the output swing, both edges, min of edges):
 P  peak dV/dt (now; docs/47 chose it: manual decks 9/9 at 0.90-1.07; the 20-80 % AVERAGE was WRONG for DA: 0.32-0.90 — not an option again)
 M  median of dV/dt inside the window
 S  peak of a smoothed dV/dt (moving average over 2 ns, and over 5 ns)
 F  P + ringing flag (count of slope sign/level oscillations in the window; flag when the slope swings > 50 % around its median)
**Criterion:** ONE definition for all topologies: ratio 0.90-1.20 on all DA manual-deck circuits (validation/manual_tb, 9 DAs) and the 6 TSO/FCO
circuits (fco with the per-edge limit of E17), and on fcpml_90 the value within 10 % of the slew plateau W12 found (26.3 V/us rise).
If no definition passes all, F is the fallback (no number changes, ringing visible in the report).
### E21 measured (W14, validation/recs/e21/) — 15 circuits, P/M/S2/S5/F, trap and gear
Verdict by the written criterion: **no definition passes; F (flag) is the fallback.** P 0.899-1.348, M 0.58-1.01, S2 0.87-1.24, S5 0.55-1.08.
**Major finding (changes E17):** the fcpml "ringing" is a NUMERICAL ARTEFACT of the 1 fF cap-current slope sensor under trapezoidal
integration: with `.option method=gear` fcpml rise = 26.31 V/us (= plateau), and even with trap the 10 ps dV/dt of v(out) gives 26.24.
The sensor inflates P wherever it is noisy: fcpml +61 %, TSO/tso rise peaks +4-15 %. -> E17 reading "fcpml ringing" is **WRONG** (mine).
Under gear, P is 0.90-1.20 on all circuits except da5_pmos_ref 0.899 (known marginal) and fcpml 0.835 / 0.949 (its per-edge limit 31.5 V/us is
above what it slews: limit expression for fcpml still open).
Open question (important): the docs/47 manual decks may use the same sensor -> the slew validation may share the artefact. To check.
Decision: pending (user, morning). Candidates: gear in slew decks; v(out) derivative instead of the cap sensor; F flag.
Checked: validation/manual_tb/slew_ratio_check.py (the docs/47 "independent" slew check) uses the SAME 1 fF cap sensor (cder/vder) as the
engine -> that validation was not independent of this artefact. W14: on DA the gear and trap values agree (DA unaffected in practice),
the inflation shows on TSO/tso (+4-15 %) and fcpml (+61 %).
### E18 measured (W13, validation/recs/e18/)
SAED90 TT_12 has NO mismatch/MC models (only global corner multipliers) -> Pelgrom estimate, A_VT ≈ 1 mV·um/nm tox (Pelgrom JSSC 1989;
no verified 90 nm measurement found -> absolute scale uncertain), VT mismatch only via delvto, 100 samples, 3 copies share the sample.
Random vs systematic CMRR (median, dB): TSO90 85.0/101.0, FCO90 70.8/86.2, tso1 94.3/94.9, tso2 87.5/93.2, fcpm 77.8/102.1, fcpml 85.1/128.6.
σVos 0.9-2.7 mV vs systematic 0.01-0.12 mV.
(a) Sansen CMRR×Vos ≈ V_E·L within ×3: 4/6 with the median (tso1 ×7.0, tso2 ×4.3) -> **not met**. (All 6 pass with the p5 CMRR — that is a
post-hoc choice made after the median failed; NOT counted.)
(b) offset-return method = 3-copy within 1 dB: 5/6 (0.00-0.09 dB); **fcpml +19.9 dB -> not met**. Cause verified: the 3-copy DC loop through
fcpml's high-impedance output carries the input gate tunnelling current (igcmod) -> operating point shift; with an ideal DC buffer 148.4 dB.
-> fcpml 128.6 dB (and part of its vcm drift) is a testbench artefact.
E10 amp_90 (analysis only): 55.7 dB reproduced; cause = input-pair gds asymmetry (pair drains at different VDS: 0.351 / 0.466 V),
CMRR ≈ gm1/|gds1-gds2| = 55.1 dB (within 1 dB); NOT the tail source. Topology property, not a tMAGE error.
Decisions pending (user): label CMRR/offset "systematic", add Pelgrom random estimate (labelled), 3-copy DC buffer (engine change).

## R3 done (W19, validation/r3/) — docs/57
provenance class `copied_suggestion` (all given params = suggestion ±1 %); one interpretation beyond the spec: a servo flip demanded by the
script's own probe feedback is not counted as a model decision (planner agrees: that is following feedback, not an independent choice).
after_e11e13 runs: 6 copied / 0 agent_plan; f0v1 8b runs: 1 copied / 5 agent_plan. TSO/FCO reports show their topology. README/ROADMAP
rewritten (voting no longer claimed to verify); errata appended to docs/47, 48. DA deck identity: shown by import independence + hashes only;
true before/after diff will be done in the final regression against backup slew16-once.

## R2 / E22 measured (W18, validation/recs/e22/) — independent slew reference (v(out) dV/dt, no sensor; gear 5 ps primary)
Reference converges within 1 % on 12/15 (DA90_small 3.0 %, TSO90 2.2 %, da5_pmos_ref 1.3 %).
Candidates vs reference (R2 acceptance: within 3 % on all 15): A sensor+trap (current) 9/15, max 30.8 % -> **rejected**;
B sensor+gear 15/15 (max 2.5 %); **C deriv(v(out))+gear 15/15 (max 2.0 %)**; D deriv+trap 15/15 (max 2.8 %, inside DA90_small's own spread).
Planner pick for W15: **C** (passes R2, smallest error, no sensor).
Reference ratios: DA 0.928-1.072 except da5_pmos_ref 0.891 (C: 0.903); TSO90 0.921, tso1 0.945, tso2 0.959 (the earlier 1.04-1.10 were
sensor-inflated); FCO90 1.012, fcpm 0.916; **fcpml 0.834 fails** (its E17 fall-edge limit came from trap currents; limit expression open).

## W11 done — slew rule in the engine (validation/slew16/)
tso: h = 3.54·max(Vov_in, 0.075), fco: ICMR+0.20; LLM range (layer 1) via ranges()/check_params; layer 3 non-blocking (logged + observation).
Acceptance (sensor+trap measurement, still the OLD slew sensor): slew 0.914-1.196, steer <= 0.114 on all 6 -> PASS; other metrics identical;
DA 80 files identical -> PASS. Caveat: these slew values are sensor-inflated (E21/E22); final numbers come after W15 (method C).
The LLM copied the suggested step on all 6 (bounds never exercised in a live run).

## W15 done — slew method C + band 0.90 + per-edge fco limit (validation/slewC/)
R2 PASS: engine slew within 3 % of the independent reference on all 15 (max 2.17 % tso1). R5 PASS: FCO90 1.049/1.016, fcpm 0.947/0.921.
DA identity PASS: only the 11 tran_slew decks differ (method lines); 69 other files identical. DA slew changes <= 2 % except DAP90 -4.3 %
(sensor inflation removed). Layer-1 rejection works (unit level).
Outside 0.90-1.20 (not hidden): **fcpml_90 0.842** (slew correct within 0.08 %; per-edge limit 31.2/29.6 V/us above what it slews — limit
expression open, user analyses in Custom Compiler) and **da5_pmos_ref 0.896** (known marginal; PMOS peak still rising at window end).
TSO ratios now 0.915-0.960 (previous 1.04-1.10 were sensor inflation).

## W17 done — guards (R1) + systematic labels (R4) (validation/guards/)
R1 PASS: all 9 Phase-0 8b plans > 6 dB below V0 rejected (FCO90 0.84 V margin 11.7 mV + plateau 7.5 dB; fcpm/fcpml by margin, devices
at -26/-15 mV); the 9 TSO plans (within 0.12 dB) not rejected; 6 V0 plans and 9 DA reference circuits not rejected (worst DA margin 98.9 mV,
FCO90 V0 margin 61.4 mV — close to the 50 mV limit). Guard (a) covers ac_loop/cmrr/psrr/power, not tran_slew/offset.
R4: cmrr/psrr/vos labelled systematic, not graded; Pelgrom section in the report.
**Planner correction (before the regression):** R4 said `.temp 27`; HSPICE's default and the golden decks / card use 25 °C, and 27 shifted DA
numbers (gain <= 0.18 dB, UGF <= 1.7 %). Changed provenance.TEMP_C to 25 -> decks only gain an explicit `.temp 25` (= previous default),
so DA numbers stay identical. My R4 text (27) was wrong.

## W16 done — 3-repeat regression (validation/reg3x/)
Spread 0 everywhere; DA identical except slew method + `.temp 25`; guards 0 false positives; 13/15 inside slew band; fcpml_90 0.842 and
da5_pmos_ref 0.896 tran_slew fail in all 3 repeats (6/45 runs not clean). Provenance: 0 agent_plan — the model copied every suggestion.
Morning report: docs/55.

## User decisions on docs/55 open items (2026-12-17 morning)
1 -> (a): user analyses fcpml_90 limit in Custom Compiler. 2 -> da5_pmos_ref 0.896 accepted as within error (0.004); nothing changed there.
3 -> gather analytical knowledge (Sansen and similar books) for the vcm choice so it can be an LLM decision (RAG). 4 -> no action.
5 -> (c): show script-computed h / numbers in the first prompt. 6 -> add margin guard to tran_slew and offset decks. 7 -> measure whether the
rail-step fallback is needed before deciding. Commit v4 before these changes: branch v4, commit e2944b7, tag v4.0 (local, not pushed).
R6: user has no more circuits -> search the internet for open circuits (repos/books) for a hold-out set.

## R6 decision (user, 2026-12-17)
Hold-out circuits run in their OWN PDK (user supplies netlist + PDK/tech file), not ported to SAED90: tMAGE's goal is technology-
independent testbenches, and porting would alter the human design. My earlier "re-size to SAED90" proposal was wrong for this goal.
Next: feasibility of open PDK models in HSPICE (SKY130, GF180, IHP SG13G2) and an audit of SAED90 assumptions in the engine (W24).

## W21 item 6 finding — saturation margin at follower DC points rejects good plans
50 mV margin at the slew-step ends (probe .op at vl/vh) fails 14/15 V0/DA plans; at the offset follower point 3 DA fail (DA90_small -34.7 mV).
Cause: the slew step deliberately drives the output to the swing edges (large-signal), so devices sit in triode there by design; the follower
point Vout=Vin differs from the open-loop point. **My item-6 criterion (margin at step ends) was wrong for a large-signal test.** Guard left
measure-only (non-blocking). User decides: measure-only / offset-only / drop / other criterion (e.g. mid-step point).
Item 7 provisional: fallback never used in 45 reg3x runs; last use 2026-12-13 before the output-following window -> dead in practice.

## W24 done — open PDKs in HSPICE + engine tech audit (validation/r6_pdk/README.md)
HSPICE: GF180 works as shipped; SKY130 works after 2 scripted syntax edits on a copy; IHP SG13G2 works via native PSP (LEVEL=69) after
2 edits (as shipped it silently creates 0 MOSFETs!); PTM130 site unreachable, BAIcO-distributed cards used. LPCAS GF180 .op matches its
README (Idd 18.77 vs 18.75 uA). **The engine is NOT technology-independent yet:** saed90-only checks (pipeline.py:333, autocard.py:124),
SAED90 lib/corner hard-coded, foreign models mapped to n12/p12, bare M elements assumed (X-wrapped PDK devices break .op parsing/guards),
absolute volt/time constants tuned for 1.2 V. Proposed: a tech record (lib per corner, device regex, X/M style, temp_nom, sat_margin, avt,
bias grid) + a ".lis has >= 1 MOSFET" check.

## W21 done (validation/w21/) — committed
5c PASS (script_numbers in the tso/fco slew prompt). Item 6: follower margin guard implemented measure-only (FOLLOWER_MARGIN_BLOCKS = ());
blocking would reject 14/15 good slew plans + 3 DA offset plans -> user decision open (options measure-only / offset-only / drop / mid-step).
Item 7: rail-step fallback dead in the current flow (0 uses in 60 recent runs; works when forced: 156/75.6/36.2/99.1 V/us) -> proposal (b)
rewire the trigger as a safety net; user decides. DA 80 files identical vs v4.0; 15x1 run metrics identical to reg3x.

## User decisions on docs/58 §4 (2026-12-17 evening)
6 -> follower margin guard stays measure-only (S3d confirms, no new criterion). 7 -> rewire the rail-step fallback trigger as a safety net
(planned with S3b, the slew-step group). 8 -> update the three stale tests to the current engine (slew_invalid, da_lab_wave_selftest,
deck selftest combined_rejects_incompatible_load); worker updates, planner reviews diff; done as S0b before S1.
1 -> user has no time for the Custom Compiler analysis; planner (Opus) analyses the fcpml_90 slew limit expression instead.

## fcpml_90 slew 0.842 analysed (planner + measurement worker, validation/fcpml_slew/)
Cause: the per-edge fco limit divides by C_L only; the out node carries 0.193 pF of device capacitance at mid swing (captab: cdtot m16 95.7 fF
+ cdtot m8 10.3 fF + cgtot m2 87.1 fF). C_L sweep 0.5-4 pF: uncorrected ratio 0.73/0.84/0.91/0.96 (rises toward 1 as C_L grows);
fitted C_par 0.194 r / 0.207 f pF; corrected ratio I/(C_L+C_par_mid) = 1.002-1.013 at every C_L. Limits: out-node cap is voltage dependent
(0.18 pF at lv20, 0.63 pF at lv80 when m16 enters triode); the engine compares a peak slope with window-averaged currents, so the
correction holds on the peak basis (average basis 0.93-0.98). Comparison: fcpm 0.921 -> 0.972, FCO90 1.016 -> ~1.04, TSO90 tail term binds
at 1 pF (parasitic not relevant). Proposal to user: limit = I/(C_L + C_out,par) with C_out,par from the .op captab at the follower point.
Source for the correction: Allen & Holberg 2e, Sec. 5.2, p.193, Eq. 5.2-36: SR = Iss/C, where C is "the capacitance from the output node
to ac ground" (the total node capacitance, so device parasitics are included). Local: knowledge/books_extra/allen_holberg_2e.txt line ~13243.

## Order change (user, 2026-12-17 evening)
Main path first: S0c -> S1 -> S2 -> S3a-e -> S4 -> S3f -> S5 -> S6, then the tests. S0b (stale tests) moved to the end; rail-step rewire with S3b.
To save time S1 runs in parallel with S0c in a separate git worktree (~/tmagev3-s1, branch tech-S1 from tech-S0); the two touch different
files (S0c: slew limit in topo/methods; S1: tech record, pipeline/autocard/cardgen/batch). Merged by the planner, then gate.sh re-run.
Tech record format (planner decision): one JSON per technology in config/tech/<id>.json.

## S2 accepted by the planner (2026-12-17 night)
G1, G2, G4 pass; G3/G5 pass on BAIcO, kburp, IHP. LPCAS: G5 strict count 20/33 missed because HSPICE drops 13 dummies with all four
terminals on one node (accounted 20+13=33; listed in auto.shorted_devices); G3 Vds cross-check differs 1e-4 relative (~10 uV) against
the worker's own 1e-6 tolerance (written too tight; Vdsat/Vth/gm/Id within 1e-6). Planner judges both as definitional, not engine
faults, and accepts S2; reported to the user. Open for S3: LPCAS 4 bias-chain devices in triode (-250..-144 mV) -> S3d rule for which
devices the saturation criterion applies to; kburp guards raise MosPathError (two-level hierarchy) -> S3.

## S3a done (uncommitted, awaiting user decision) + LPCAS slow fall explained (validation/lpcas_fall/)
S3a: G1-G4 pass; LPCAS UGF 382.3 kHz (pub. 381), gain 78.6 dB (79.8), PM 89.3 (89.3). Variant B still changes 8 SAED90 decks in
the engine path (4 DA slew pulse widths where 20 ns did not settle, SR change <= 0.2 %; 4 cmrr/psrr/probe .ac upper limit 1->10 GHz).
Planner recommends accepting (option a). LPCAS fall 0.0243 V/us is REAL circuit behaviour: during the fall the PMOS output cascode XM5
cuts off, the folding node collapses, only the 1x sink XM2/XM4 (1.217 uA) discharges 50 pF (KCL closes). Rise 0.18-0.21 V/us; README's
0.26 V/us / 5.24 us is consistent with the rising edge (edge not stated -> inferred). The engine's fco fall limit assumes sink >= tail;
wrong for this circuit (predicts 0.129). Proposal for S3b: report SR per edge, each against its own limit (A&H 2e Sec. 6.6 p.317,
Fig. 6.6-14: "slew rate is determined from the slope of the output waveform during the rise or fall"), and bound each edge's limit by
the DC current of the output-branch device that must carry it (KCL; Sedra Eq. 13.70 "smaller of the currents"; no direct page for the
cut-off-cascode case).
- S3a accepted by user 2026-12-17 (8 SAED90 deck changes approved; sources A&H Sec. 6.1 p.248, Sec. 6.6 p.317). S3b approved with per-edge slew report + per-edge limit (A&H Example 6.6-1 p.319-321, Sec. 6.6 p.317, Sec. 5.2 p.193).

## Answer pool (knowledge/sources/answer_pool.md, 2026-12-18)
88 rows over 10 rules; no outright contradictions. Qualifications to act on: (1) saturation margin 50 mV has no source; Gray 4e p.483 uses
100 mV -> S3d decides; (2) engine SR = peak dV/dt in 20-80 %, TI defines SR as average rate -> keep both values reported (sr_avg exists);
(3) PSRR only PSRR+, A&H p.314 measures PSRR+ and PSRR- separately -> add PSRR- later; (4) servo corner vs A&H p.311 (RC corner ~ dominant
pole / A0) -> check by script in S3e; (5) two-stage negative slew: A&H Example 6.6-1 uses (I_out - I_Cc)/C_L -> S3b per-edge limit should
follow it. Gaps (no source): 20-80 % window, min(rise,fall), 30 mV follow tol, 3.54/0.4 factors (Razavi not local), three-copy deck,
VCM mid-range rule, 50 mV margin.

## Overnight authorisation (user, 2026-12-18 night)
User: "if everything is on the line you can keep going on for S4 S5 S6, computer will be open". Planner rules for the night:
continue S3b -> S3c -> S3d -> S3e -> S4 -> S3f -> S5 -> S6 while gates pass. Stop and wait for the user on: a failed gate; any SAED90
metric leaving its band or moving more than 1 % (other than the S3b per-edge slew ratios, which are approved in principle); any choice
the user reserved (S3d margin value: keep 50 mV, measure 100 mV, report). S6: planner writes CRITERIA.md before running (tolerances vs
published values); it is marked "written before the run, not yet reviewed by the user"; results are judged against it in the morning.

## 4060 Ollama back (2026-12-18 night)
http://127.0.0.1:11434 answers (127.0.0.1 on the 4060 itself). Models: qwen3:8b, qwen3:4b(-instruct), qwen2.5:7b/14b-instruct, phi4:14b,
ministral-3:14b, llama3.1:8b, command-r7b, qwen2.5:3b, qwen2.5vl:7b, bge-m3 (embeddings), qwen2.5-7b-nsga:fine-tuned. User: may be used
for tests. Plan: S6 runs on the 4060 (faster), Jetson as second endpoint; voting can mix models (e.g. qwen3:8b, qwen2.5:14b, phi4:14b).

## 2026-12-18 morning: S3b decisions, tests, day run
- S3b committed (tag tech-S3b). User answered "ok" to the 4 recommendations: (1) narrower SAED90 fco slew step accepted,
  (2) LPCAS steer 0.42 goes to S3d, (3) absolute 1e5..1e10 V/s band stays removed, (4) out-range tolerance 0.005*VDD kept, S3c refines it.
- Edge-case test suite (tests/, 258 layer-1 + 9 HSPICE cases) merged from branch tech-tests. User: fix the 3 bugs it found
  (tech.load path id, timescale derived/ac_stop negative sr/ugf) at the start of S3c; every later gate runs the suite.
- After the merge 36 cases fail because they were written against tech-S3a; the S3c worker checks each against S3b/REPORT.md and updates them.
- Night 02:00-07:00 window lost (all workers stopped on the usage limit at ~00:50). Day run: Jetson regression x3 on frozen tech-S3b
  (validation/day_1218). 4060 is off today; the model comparison waits for it.

## 2026-12-18 09:40: pin mapping rule, roadmap page
- User decision: pins are never guessed. The user defines them in the pin map UI, or gives a JSON that matches the pins; otherwise the run
  stops with a clear message. Pin mapping is NOT an LLM decision point.
- After the system test: LLM decision field (docs/62, to be written): script menu -> LLM picks and cites a lesson/source id -> script checks.
- docs/roadmap.html: step list with ticked boxes (ticked only after gates pass and the tag exists) and the textbook background under each idea.
  The planner updates it after each step.

## 2026-12-18 10:20: user go-ahead S3c -> S5
User: if the system tests are OK, continue per plan S3c part 1 -> S3d -> S3e -> S4 -> S3f -> S5, with small tests at each step to validate the change.
Planner rules for this run:
- "Tests OK" = SAED90 part A has no unexplained difference, tests/run_all.sh at 0 FAIL, and gate.sh shows only the 75 known S3b slew-deck diffs.
  Foreign-circuit failures (part B) are expected before S4/S5; they are recorded, not blockers, unless one shows an SAED90-path bug.
- Each step: CRITERIA.md first; small targeted tests added to tests/ for every changed function (layer 1, plus a layer 2 HSPICE case when cheap);
  tests/run_all.sh --hspice at 0 FAIL; gate.sh; 15-row SAED90 table; commit + tag; roadmap box ticked with its source.
- Stop and wait for the user: failed gate; SAED90 metric out of band or moved > 1 %; S3d margin choice (keep 50 mV, measure 100 mV, report);
  pins are never guessed (S5: pin map UI or JSON only).
- Gate baseline refresh: still waiting for the user.

## 2026-12-18 11:20: system test outcome, S3-fix inserted
- System test (validation/system_1218/REPORT.md): SAED90 90/90, metrics identical; foreign circuits break before measuring.
- User approved: insert step S3-fix before S3c part 1, then continue the plan (S3c1 -> S3d -> S3e -> S4 -> S3f -> S5).
  S3-fix scope: F24 (time scales not derived on DA90_golden/half/small), N1 (IHP/PSP parse_op reads two .op blocks -> wrong PMOS margin sign),
  N2 (cardgen raw IndexError on source-side bias-current pin -> clear CardError), N6 messages (detect_tech false hit, first-subckt-is-DUT
  ignores pin_map subckt, misleading HSPICE error text), F25 (collector legacy slew keys). Each with a test. Expected SAED90 change:
  S3a pulse/AC stop on the 3 DA circuits (approved in S3a); metrics must move <= 1 %.

## 2026-12-18 11:40: user rule, the PDK is given by the user
- The user must give the PDK (tech id) for every circuit. Neither the script nor the LLM chooses it; detect_tech is only a consistency
  check (warning on mismatch); a missing tech id stops the run with a clear message (no silent saed90).
- The LLM's role here is analysis, not choice: the script builds a "tech brief" from the given record (VDD, VSS, corners, temperature,
  model names, device types, later S4 values such as Vth and gm/ID) and checks the netlist model names against it; the LLM reads the brief,
  explains what it means for the tests (e.g. supply range, ICMR room, which devices are low/high Vt) and flags inconsistencies. No numbers from the LLM.
- Same rule family as pins: pins, DUT subckt and PDK come from the user.
- S3-fix worker told: detect_tech never selects; missing tech id -> stop; tests for both.
- 2026-12-18 11:25 user: when S3-fix ends, rerun the system tests (SAED90 regression + foreign circuits end to end, compare with system_1218) before S3c part 1.

## 2026-12-18 14:40: S3d-a started (user: plan with Opus, do with Sonnet)
- Scope: (A) saturation margin check on signal-path devices only; dummies and bias chain stay in the simulation but are reported separately
  (never deleted from the netlist); pin-role confidence separated from bias saturation. (B) VCM search with the DC servo instead of the output
  held at mid-supply; user VCM accepted with provenance "user". Effects measured A alone, then A+B; foreign circuits without the forced card.
- 50 mV stays active, 100 mV (Gray 4e p.483) also computed; the choice remains the user's.
- Worker in its own worktree (~/tmagev3-s3d, branch s3d). Demo server 8870 stopped (user: demo done).
- 2026-12-18 14:45 user: pause the tests; PDK independence is enough for now. S3d-a worker told: skip gate.sh, the SAED90 table, the selftests and the HSPICE test layer; keep the layer-1 tests and the 4 foreign circuits (the goal). SAED90 regression for this step is unverified until the tests resume.
- 2026-12-18 16:00: S3d-a merged (tag tech-S3da). Without a forced card: kburp 6/6, BAIcO 6/6, LPCAS card accepted (5 tests fail: signal xm3/xm4 at 30 mV), JKU unchanged.
  SAED90 guarded by gate identity only (VCM/ICMR/roles identical); metrics not re-measured (tests paused by the user). Reverse-mode device rule added (empirical 90 %).
  Waiting for the user: 50 vs 100 mV; LPCAS card-search vs guard margin mismatch; slew step (root cause 3); JKU UGF/PM/slew.
- 2026-12-18 16:10 user OK ('tamamdir'): S3d-b = (1) card VCM search uses the same active margin as the guard (50 mV), best-effort with an open question if none; (2) 50 mV active, 100 mV (Gray 4e p.483) as WARN only; (3) then the slew rule for carrier-limited edges (LPCAS). JKU diagnosis after that.
- 2026-12-18 S3d-b merged (tag tech-S3db): one 50 mV margin for card+guard, 100 mV WARN (Gray p.483), per-edge slew rule. LPCAS tran_slew now measured; LPCAS ac/cmrr/psrr/power still fail (xm3/xm4 max 31 mV at any VCM). Waiting for the user: LPCAS margin option a/b/c.
- 2026-12-18 user chose (b): when no VCM gives every signal device >= 50 mV (recorded by the card search), the guard WARNs instead of FAILs for signal devices with margin 0..50 mV; negative margin still FAILs; cards that found a >=50 mV VCM keep the FAIL. Worker S3d-c started.
- 2026-12-18 user: build our own known-answer set. Port the SAED90 default DA (DA90_golden) to sky130/gf180/ihp/ptm130 with the same I_D and V_ov targets; first measure it with our own hand testbench vs the textbook .op formulas (±15 % gate); only consistent PDKs go through the engine (no forced card, no LLM); compare engine/hand. Worker XPDK started in parallel with S3d-c (no engine edits).
- 2026-12-18 S3d-c merged (tag tech-S3dc): LPCAS 6/6 measured with WARN on xm3/xm4 (~30 mV); kburp, BAIcO 6/6; JKU 4/6 unchanged.
- 2026-12-18 XPDK merged: DA90 ported to 5 PDKs; hand TB vs textbook PASS on saed90/sky130/ihp/ptm130 (gf180 SR fall 0.77, 3.3 V mirror pole); engine = hand TB within 0.1 % (SR within 1 % except sky130 rise 0.899 by method). IHP tran_slew fails on the engine's DA itail sampling (methods.py ~378), fix pending. JKU: hand TB = engine; mirror pole 13 MHz and edge feedthrough -> netlist, not engine.
- 2026-12-18 user: run GF180 flagged; fix the IHP DA slew check (S3e, methods.py in-slew itail); port the SAED90 references (DA, TSO, FCO) to 90/130/180 nm as a per-PDK reference library, so random GitHub circuits can be checked against them (check_foreign.py). Two workers: s3e (engine) and xpdk2 (no engine edits).
- 2026-12-18 XPDK-2 merged (no engine change): GF180 DA flagged, engine=hand within 0.1 %; TSO/FCO ported to 5 PDKs, engine 10/10 cards accepted, 6/6 measured, engine=hand ~0.01 %; hand-vs-textbook gate fails on TSO SR rise (all 5 incl. golden, 0.73-0.83) and FCO UGF sky130/gf180 (0.81-0.82). REFERENCE.md + check_foreign.py added. S3e (IHP slew) held: da5_nmos_res fall 0.8987 < 0.90; DAX90/DAI90 tran_slew broken before S3e, bisect running.
- 2026-12-18 user approved: per-edge DA slew (itail_r/itail_f; A&H p.193, p.319; Razavi p.434) and bias_current_dir from generate_card (A&H Sec. 4.3 p.126-127). After merge: a cross-PDK test with the LLM (4060 back on: qwen2.5:7b-instruct; Jetson glm4:9b).
- 2026-12-18 user chose (e) for DA90_small: for DA I_tail edges, 'current-limited' is decided by the pair-steer check; SR/(I_edge/C) < 0.90 with a full steer becomes a WARN with the script-computed mirror pole (no FAIL); a failed steer stays FAIL; the 1.2 upper bound stays FAIL.
- 2026-12-18 user: the measurement is right; improve the check method. New slew check: V1 slope at 0.5x step (Razavi 2e Sec. 9.9 p.390-391, A&H p.319), V2 input-edge x4 (feedthrough), steer as support, SR/(I/C) reported with a WARN only (mirror pole). Thresholds 0.85 / 10 % empirical. Worker s3e resumed.
- 2026-12-18 22:0x: new slew check first pass stopped: 3 SAED90 + DA sky130 'window too small' (VDD/6 floor at 0.5x), DA ptm130 V1 0.84<0.85. User approved: V1 threshold = 0.75 (midpoint of linear 0.5 and slew 1.0 hypotheses, Razavi 2e p.390-391); half-step floor = 100 x VNTOL (measurement resolution), VDD/6 kept for the full step only.
- 2026-12-18 user approved decision table rows 1-4 (docs/visual_quick PDF p.6): (1) docs/62 LLM decision-space: accept thresholds, stop at D1/D2, flag the others, FAIL always with reason; (2) book-formula misses kept as reference ranges: TSO SR out-edge 0.73-0.83 (A&H 2e p.270), FCO UGF ~0.82 (A&H 2e p.304-307); (3) 50 mV margin active (empirical), 100 mV warning (Gray 4e p.483); (4) circuits never reaching 50 mV -> WARN. Row 6 (slew V1/V2) explained, pending. Full tests overnight by the user; now: dev items (power_area servo in LLM path, Jetson 5xx retry).
- 2026-12-18 merged: llm 5xx retry once (2 s, empirical; REPORT P4) and power_area gain/servo verdict shared with ac_loop via servo_gain_problems (60 dB empirical; REPORT P1/P2), vout_dc in power_area observation. Fast suite 418 cases, 0 FAIL. HSPICE regression: user runs overnight.
- 2026-12-18 user: row 6 closed. The S3d-c slew check has no problem on the 4 target PDKs; the redesign (V1/V2) was only for IHP DA, now out of scope. Patch validation/tech/S3e_abandoned_uncommitted.patch kept as archive only.
- 2026-12-18 user chose (a) for unseen-circuit phase 1: re-size all 20 so every device has VDS-VDSAT >= 100 mV (Gray 4e p.483 warning level); keep the current thin-margin set as "edge" cases; phase 2 runs both sets.
- 2026-12-18 user: simplify. Stop diag/cond (resume after tag). Now: one e2e test of the current engine (4 PDKs, no IHP/JKU): regression + 15 SAED90 + DA/TSO/FCO x4 PDK + kburp/baico/lpcas, no-LLM and LLM; if clean, tag tech-v1-4pdk (local).
- 2026-12-19 user: when the measurement is correct a weak design is the designer's problem; tMAGE should still list visible design problems (thin margins, headroom limit, follower range...) in a "Tasarım gözlemleri" section at the end of the report (no FAIL). After the v1 tag, with item (3).
- 2026-12-19 user approved for diag2: PM band 45-90 deg (A&H 2e Sec 6.2 p.255; Gray 4e Ch.9 p.630): <45 observation, 45-60 info note (60 preferred), >90 unusual; ICMR "narrow" has NO % threshold: observe only when ICMR misses the card VCM or the follower/slew step levels (A&H 2e Sec 6.6 p.314-315, page to be checked), else ICMR reported as info; sat_device_sizing (others >=100 mV) and sat_wrong_bias (>=2 devices) stay "deneysel". Then SAED90 regression and merge.
