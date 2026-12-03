# v2 deviation tests (2026-12-03)

Lab 8891 -> tMAGE 8865, Jetson Ollama, qwen3:4b-instruct unless noted, 1 candidate per run, sequential. Sizings: golden (pair 4/0.3, mirror 8/0.3, tail 8/0.3, nf 2,2,2), yarim (2/0.6, 4/0.6, 4/0.6, nf 1,1,1), kucuk (1.6/0.3, 3.5/0.3, 8/0.3, nf 2,2,2).
`ok` = metrics inside the card tolerance of golden_tb (the lab's golden-method deck on the same schematic).

## What the script does now

- **Measured check** (engine/devcheck.py, engine/sessions.py): a plan that passes its validators but differs from the suggestion in vcm/servo/flo/vl/vh gets the suggestion evaluated too (`<test>_sugg.sp`, cached, once per test). Criteria: (a) |v(out) - v(mirror diode node)| from each deck's own .op not larger by more than 1 mV; (b) no extra device out of saturation; (c) ac tests: gain not more than 0.5 dB lower; (d) offset: |vos| not worse (0.5 mV); (e) slew: follow ratio (output swing / input step) not lower by more than 0.02. If the suggestion deck fails its own checks the deviation is accepted; if no criterion can be evaluated it is rejected.
- **Burden of proof (addition beyond "not worse")**: a change that is only equal everywhere is rejected too. Accept needs a measured improvement in imbalance (>1 mV), fewer unsaturated devices, or better follow ratio. Gain and vos can only veto, never count as improvement: a higher gain or smaller offset at another vcm is a different measurement point that drifts from the reference. (Pass 2a counted +0.5 dB gain as an improvement; the kucuk runs showed why that is wrong, see below.)
- Labels: `agent_accepted`, `agent_changed_verified`, `agent_reverted` (UI: "model changed X, the measured check rejected it; suggestion used"), `script_shared`, `agent_default*`. On a revert the model gets, in the same session, one observation with the measured numbers of both and may re-plan (up to 3 rounds); if it then sends the suggestion it is `agent_accepted`, if it never does the suggestion result is used as `agent_reverted`. A revert is never a model success. Both measurements are in the session record (`measured_check`) and in the handoff as facts (`<test>_check_*_model/_suggested`, sources = `<test>_model.lis` / `<test>_sugg.lis`).
- `why` is only logged. Advisory `why_check` (keywords "higher gain", "balanced", "saturation" vs measured direction) is written to the report and to the lab detail view. The rule "why names a handoff key" is removed.
- **handoff_0**: the first definition (vcm where v(out) = mirror node) was meaningless: in this 5T the two are equal to 0.3 uV at every vcm, so the sweep returned the ICMR edge 1.16 V and the model cited it (gain 14.5 dB). Replaced by `vcm_sat_best`: vcm in the ICMR with the largest minimum over all devices of (|vds| - |vdsat|) (.dc sweep, `lv10` for vdsat), plus `sat_margin_best_v`, `sat_margin_at_suggested_vcm_v`, `sat_margin_worst_v`, all with `op0_sat.lis` as source. golden: vcm_sat_best 0.91 V (margin 0.2104 V), at the suggested 0.9 V 0.2037 V. The gain at vcm_sat_best is not measured (no tie-break needed, the maximum is unique); the suggested vcm stays the default.
- **offset and power_area** no longer have model parameters (MODEL_KEYS empty; power_area's servo as well, since it is also part of the shared operating point). Their sessions make no LLM call: the shared vcm/servo of the ac session (its accepted result, or the suggestion if reverted) is used, source `script_shared`. cmrr/psrr keep vcm/flo/servo with the measured check.
- Offline: scripts/sessions_selftest.py has the accept/revert tests (pure `devcheck.decide` on two measurement dicts, the real vcm 0.9 -> 0.95 case included); scripts/da_lab_wave_selftest.py now picks the newest v2 run folder or skips with a message.

## ok counts: pass 1 (first implementation) vs pass 2a vs final

Pass 1: accept if not worse, vcm_balanced fact, vcm free in offset/power. Pass 2a: + tie rejected, + vcm_sat_best, + script_shared, gain counts as improvement. Final: gain is veto only (final k_s1, k_s2, g_s1, y_s1 rerun with the final code; g_s2 and y_s2 are from pass 2a, whose outcome the last change cannot alter because those reverts were ties on gain too).

| run | pass 1 | pass 2a | final |
|---|---|---|---|
| g_s1 | 8/9 | 9/9 | 9/9 |
| g_s2 | 8/9 | 9/9 | 9/9 |
| g_a | 9/9 | 9/9 | 9/9 |
| y_s1 | 8/9 | 9/9 | 9/9 |
| y_s2 | 8/9 | 9/9 | 9/9 |
| y_a | 9/9 | 9/9 | 9/9 |
| k_s1 | 6/9 | 4/9 | 8/9 |
| k_s2 | 6/9 | 4/9 | 8/9 |
| k_a | 8/9 | 8/9 | 8/9 |
| g8 | 9/9 | 9/9 | 9/9 |

## Final pass: per-run results


| run | sizing | config | model | ok | sec | rounds (ac/rej/slew/off/pow) | parse_err | sources | deviations (suggested -> chosen, verdict) |
|---|---|---|---|---|---|---|---|---|---|
| g_s1 | golden | v8_sessions | qwen3:4b-instruct | 9/9 | 109 | 2/2/1/0/0 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:shr, power_area:shr | ac_loop r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>cmrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>psrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference) |
| g_s2 | golden | v8_sessions | qwen3:4b-instruct | 9/9 | 101 | 2/2/1/0/0 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:shr, power_area:shr | ac_loop r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>cmrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>psrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference) |
| g_a | golden | v7_agent | qwen3:4b-instruct | 9/9 | 56 | 1/1/1/1/1 | 0 | ac_loop:plan, cmrr:plan, psrr:plan, tran_slew:plan, offset:plan, power_area:plan | - |
| y_s1 | yarim | v8_sessions | qwen3:4b-instruct | 9/9 | 110 | 2/2/1/0/0 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:shr, power_area:shr | ac_loop r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>cmrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>psrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference) |
| y_s2 | yarim | v8_sessions | qwen3:4b-instruct | 9/9 | 102 | 2/2/1/0/0 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:shr, power_area:shr | ac_loop r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>cmrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: balanced:no measurable difference; saturation:no measurable difference)<br>psrr r1 vcm 0.9 -> 0.91 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference) |
| y_a | yarim | v7_agent | qwen3:4b-instruct | 9/9 | 62 | 1/1/1/1/2 | 0 | ac_loop:plan, cmrr:plan, psrr:plan, tran_slew:plan, offset:plan, power_area:plan | - |
| k_s1 | kucuk | v8_sessions | qwen3:4b-instruct | 8/9 | 125 | 2/2/3/0/0 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:dflt_rail, offset:shr, power_area:shr | ac_loop r1 vcm 0.9 -> 0.88 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>cmrr r1 vcm 0.9 -> 0.88 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference) |
| k_s2 | kucuk | v8_sessions | qwen3:4b-instruct | 8/9 | 116 | 2/2/3/0/0 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:dflt_rail, offset:shr, power_area:shr | ac_loop r1 vcm 0.9 -> 0.88 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference)<br>cmrr r1 vcm 0.9 -> 0.88 **reverted** [not worse, but nothing is measurably better than the suggestion (imbalance_v, unsaturated, gain_db)] (why: saturation:no measurable difference) |
| k_a | kucuk | v7_agent | qwen3:4b-instruct | 8/9 | 84 | 1/1/3/1/1 | 0 | ac_loop:plan, cmrr:plan, psrr:plan, tran_slew:dflt_rail, offset:plan, power_area:plan | - |
| g8 | golden-8b | v8_sessions (qwen3:8b) | qwen3:8b | 9/9 | 155 | 1/1/2/0/0 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:shr, power_area:shr | tran_slew r1 vh 0.952 -> 1.108 **reverted** [follow_ratio: chosen 0.91385 vs suggested 0.97692] |

## Metrics per run (measured / golden_tb, ok or X vs tolerance); textbook row below each


### golden

| run | gain | bw | ugf | phase_margin | cmrr | psrr | slewrate | vos | power |
|---|---|---|---|---|---|---|---|---|---|
| g_s1 | 36.5 / 36.5 ok | 2.236e+06 / 2.236e+06 ok | 1.488e+08 / 1.488e+08 ok | 86.64 / 86.64 ok | 74.54 / 74.54 ok | 36.5 / 36.5 ok | 150.6 / 149 ok | -0.003981 / -0.003981 ok | 0.0001955 / 0.0001955 ok |
| g_s1 textbook | 36.55 | 2.258e+06 | 1.518e+08 | 87.67 | 74.37 | 36.55 | 161.1 | - | 0.0001955 |
| g_s2 | 36.5 / 36.5 ok | 2.236e+06 / 2.236e+06 ok | 1.488e+08 / 1.488e+08 ok | 86.64 / 86.64 ok | 74.54 / 74.54 ok | 36.5 / 36.5 ok | 150.6 / 149 ok | -0.003981 / -0.003981 ok | 0.0001955 / 0.0001955 ok |
| g_s2 textbook | 36.55 | 2.258e+06 | 1.518e+08 | 87.67 | 74.37 | 36.55 | 161.1 | - | 0.0001955 |
| g_a | 36.5 / 36.5 ok | 2.236e+06 / 2.236e+06 ok | 1.488e+08 / 1.488e+08 ok | 86.64 / 86.64 ok | 74.54 / 74.54 ok | 36.5 / 36.5 ok | 150.6 / 149 ok | -0.003981 / -0.003981 ok | 0.0001955 / 0.0001955 ok |
| g_a textbook | 36.55 | 2.258e+06 | 1.518e+08 | 87.67 | 74.37 | 36.55 | 161.1 | - | 0.0001955 |

### yarim

| run | gain | bw | ugf | phase_margin | cmrr | psrr | slewrate | vos | power |
|---|---|---|---|---|---|---|---|---|---|
| y_s1 | 40.7 / 40.7 ok | 3.349e+05 / 3.349e+05 ok | 3.613e+07 / 3.613e+07 ok | 86.42 / 86.42 ok | 82.27 / 82.27 ok | 40.7 / 40.7 ok | 35.38 / 35.39 ok | -0.00279 / -0.00279 ok | 4.566e-05 / 4.566e-05 ok |
| y_s1 textbook | 40.73 | 3.369e+05 | 3.664e+07 | 87.21 | 82.14 | 40.73 | 37.84 | - | 4.566e-05 |
| y_s2 | 40.7 / 40.7 ok | 3.349e+05 / 3.349e+05 ok | 3.613e+07 / 3.613e+07 ok | 86.42 / 86.42 ok | 82.27 / 82.27 ok | 40.7 / 40.7 ok | 35.38 / 35.39 ok | -0.00279 / -0.00279 ok | 4.566e-05 / 4.566e-05 ok |
| y_s2 textbook | 40.73 | 3.369e+05 | 3.664e+07 | 87.21 | 82.14 | 40.73 | 37.84 | - | 4.566e-05 |
| y_a | 40.7 / 40.7 ok | 3.349e+05 / 3.349e+05 ok | 3.613e+07 / 3.613e+07 ok | 86.42 / 86.42 ok | 82.27 / 82.27 ok | 40.7 / 40.7 ok | 35.38 / 35.39 ok | -0.00279 / -0.00279 ok | 4.566e-05 / 4.566e-05 ok |
| y_a textbook | 40.73 | 3.369e+05 | 3.664e+07 | 87.21 | 82.14 | 40.73 | 37.84 | - | 4.566e-05 |

### kucuk

| run | gain | bw | ugf | phase_margin | cmrr | psrr | slewrate | vos | power |
|---|---|---|---|---|---|---|---|---|---|
| k_s1 | 27.01 / 27.01 ok | 4.079e+06 / 4.079e+06 ok | 9.128e+07 / 9.128e+07 ok | 90.67 / 90.67 ok | 56.63 / 56.63 ok | 27.02 / 27.02 ok | 138.5 / 110.3 X | -0.01699 / -0.01699 ok | 0.0001934 / 0.0001934 ok |
| k_s1 textbook | 27.08 | 4.206e+06 | 9.5e+07 | 90.96 | 56.15 | 27.08 | 160.4 | - | 0.0001934 |
| k_s2 | 27.01 / 27.01 ok | 4.079e+06 / 4.079e+06 ok | 9.128e+07 / 9.128e+07 ok | 90.67 / 90.67 ok | 56.63 / 56.63 ok | 27.02 / 27.02 ok | 138.5 / 110.3 X | -0.01699 / -0.01699 ok | 0.0001934 / 0.0001934 ok |
| k_s2 textbook | 27.08 | 4.206e+06 | 9.5e+07 | 90.96 | 56.15 | 27.08 | 160.4 | - | 0.0001934 |
| k_a | 27.01 / 27.01 ok | 4.079e+06 / 4.079e+06 ok | 9.128e+07 / 9.128e+07 ok | 90.67 / 90.67 ok | 56.63 / 56.63 ok | 27.02 / 27.02 ok | 138.5 / 110.3 X | -0.01699 / -0.01699 ok | 0.0001934 / 0.0001934 ok |
| k_a textbook | 27.08 | 4.206e+06 | 9.5e+07 | 90.96 | 56.15 | 27.08 | 160.4 | - | 0.0001934 |

### golden-8b

| run | gain | bw | ugf | phase_margin | cmrr | psrr | slewrate | vos | power |
|---|---|---|---|---|---|---|---|---|---|
| g8 | 36.5 / 36.5 ok | 2.236e+06 / 2.236e+06 ok | 1.488e+08 / 1.488e+08 ok | 86.64 / 86.64 ok | 74.54 / 74.54 ok | 36.5 / 36.5 ok | 150.6 / 149 ok | -0.003981 / -0.003981 ok | 0.0001955 / 0.0001955 ok |
| g8 textbook | 36.55 | 2.258e+06 | 1.518e+08 | 87.67 | 74.37 | 36.55 | 161.1 | - | 0.0001955 |


## Pass 1 summary (for comparison)

| run | sizing | config | model | ok | sec | rounds | parse_err | sources | deviations |
|---|---|---|---|---|---|---|---|---|---|
| g_s2 | golden | v8_sessions | qwen3:4b-instruct | 8/9 | 81 | 2/1/1/1/1 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:chg, power_area:acc | ac_loop r1 vcm 0.9 -> 1.16 **reverted** [gain_db: chosen 14.477 vs suggested 36.498] (why: balanced:no measurable difference)<br>offset r1 vcm 0.9 -> 0.64 **verified** |
| g_a | golden | v7_agent | qwen3:4b-instruct | 9/9 | 56 | 1/1/1/1/1 | 0 | ac_loop:plan, cmrr:plan, psrr:plan, tran_slew:plan, offset:plan, power_area:plan | - |
| y_s1 | yarim | v8_sessions | qwen3:4b-instruct | 8/9 | 90 | 2/1/1/1/1 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:chg, power_area:acc | ac_loop r1 vcm 0.9 -> 1.15 **reverted** [gain_db: chosen 15.409 vs suggested 40.697] (why: higher gain:disagrees; balanced:no measurable difference)<br>offset r1 vcm 0.9 -> 0.65 **verified** |
| y_s2 | yarim | v8_sessions | qwen3:4b-instruct | 8/9 | 81 | 2/1/1/1/1 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:chg, power_area:acc | ac_loop r1 vcm 0.9 -> 1.15 **reverted** [gain_db: chosen 15.409 vs suggested 40.697] (why: higher gain:disagrees; balanced:no measurable difference)<br>offset r1 vcm 0.9 -> 0.65 **verified** |
| y_a | yarim | v7_agent | qwen3:4b-instruct | 9/9 | 63 | 1/1/1/1/2 | 0 | ac_loop:plan, cmrr:plan, psrr:plan, tran_slew:plan, offset:plan, power_area:plan | - |
| k_s1 | kucuk | v8_sessions | qwen3:4b-instruct | 6/9 | 110 | 1/1/3/1/1 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:dflt_rail, offset:chg, power_area:chg | offset r1 vcm 0.9 -> 0.74 **verified** (why: saturation:agrees)<br>power_area r1 vcm 0.9 -> 0.74 **verified** (why: balanced:no measurable difference; saturation:no measurable difference) |
| k_s2 | kucuk | v8_sessions | qwen3:4b-instruct | 6/9 | 98 | 1/1/3/1/1 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:dflt_rail, offset:chg, power_area:chg | offset r1 vcm 0.9 -> 0.74 **verified** (why: saturation:agrees)<br>power_area r1 vcm 0.9 -> 0.74 **verified** (why: balanced:no measurable difference; saturation:no measurable difference) |
| k_a | kucuk | v7_agent | qwen3:4b-instruct | 8/9 | 84 | 1/1/3/1/1 | 0 | ac_loop:plan, cmrr:plan, psrr:plan, tran_slew:dflt_rail, offset:plan, power_area:plan | - |
| g8 | golden-8b | v8_sessions (qwen3:8b) | qwen3:8b | 9/9 | 114 | 1/1/2/1/1 | 0 | ac_loop:acc, cmrr:acc, psrr:acc, tran_slew:acc, offset:acc, power_area:acc | tran_slew r1 vh 0.952 -> 1.108 **reverted** [follow_ratio: chosen 0.91385 vs suggested 0.97692] |
| g_s1 | 36.5 / 36.5 ok | 2.236e+06 / 2.236e+06 ok | 1.488e+08 / 1.488e+08 ok | 86.64 / 86.64 ok | 74.54 / 74.54 ok | 36.5 / 36.5 ok | 150.6 / 149 ok | 0.000555 / -0.003981 X | 0.0001955 / 0.0001955 ok |

Pass 1 findings: the model picked vcm = 1.16 (the bogus vcm_balanced) in ac and was reverted by the gain check (14.5 dB vs 36.5 dB), then took the suggestion. But offset moved vcm 0.9 -> 0.64 (golden) / 0.65 (yarim) and the check "verified" it because nothing was worse (|vos| was even smaller), which drifted vos away from golden_tb (8/9, vos X). kucuk: offset and power vcm 0.9 -> 0.74 verified, 6/9.

## Pass 2a to final (kucuk)

In pass 2a the ac session's vcm 0.9 -> 0.88 was accepted for kucuk because gain rose 27.01 -> 28.56 dB (counted as improvement); later sessions inherited 0.88 and gain, psrr, bw, slew, vos then drifted from golden_tb (4/9, same drift mechanism as the original problem, now with a measured justification). With gain as veto only the change is a tie and reverted: 8/9, equal to v7_agent. The single remaining miss in kucuk (slewrate 138.5 vs golden_tb 110.3, `agent_default_rail`) is identical in v7_agent: no valid slew inside the input range, rail fallback.

## Notes

- Every revert in the final pass of golden/yarim/kucuk is the model proposing vcm 0.88-0.91 from the handoff margin facts; measured differences are within tolerance (ties), hence reverted with an extra round (ac 2 rounds, rej 2 rounds). Cost: sessions runs take ~100-125 s vs 56-84 s for v7_agent.
- qwen3:8b golden: ac/rej/offset/power plain suggestions; slew vh 0.952 -> 1.108 was reverted (follow ratio 0.914 vs 0.977); 9/9.
- parse errors: 0 in all runs (structured output works on the Jetson).
- Not verified: only qwen3:4b-instruct/8b on one topology (DA, 5T); the TSO/FCO topologies and non-textbook cards (no load_diode, so no imbalance criterion) were not run; the vcm_sat sweep is one simulation per candidate; run-to-run variability is small (two identical runs per sizing gave identical results), but the LLM is stochastic at temperature 0.2.
