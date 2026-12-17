# 55 — Morning report, 2026-12-17

Night work: closing the gaps from the independent review (docs/56) before majority voting, following the plan in docs/57 (R1–R7).
Nothing was committed. All details are in `docs/recommendations_log.md` and the `validation/` folders named below.

## 1. Short summary
- **The engine is reproducible.** The regression was 15 circuits × 6 tests × 3 repeats with qwen3:8b. Every metric had a repeat spread of exactly 0.
- **The slew measurement was wrong, and it is fixed.** The 1 fF current sensor under trapezoidal integration inflated the slope: by 31 % on fcpml and by 15–19 % on the two-stage circuits. The engine now uses `deriv(v(out))` with gear integration. On all 15 circuits it agrees with the independent reference within 2.2 %.
- **The guards now catch the large Phase 0 errors.** All 9 bad LLM plans, each with 15–32 dB less gain, are rejected. No good plan was rejected.
- **Two circuits are outside the 0.90 slew band:** fcpml_90 at 0.842 and da5_pmos_ref at 0.896. In all 3 repeats their slew test ends as `failed`. They are not hidden.
- **There is no evidence the LLM contributes.** In 39 of 45 runs the model copied the script's suggestion for every test, and there are 0 independent decisions. The current system is script-driven, and the LLM acts as a wrapper that copies the suggestions.

## 2. What changed in the engine
| Work | Change | Validation | Folder |
|---|---|---|---|
| W11 | tso slew step h = 3.54·max(Vov_in, 0.075) V (Razavi 10.146 + Sansen Ch.1 p.19); fco step ICMR + 0.20 V; LLM allowed range (layer 1) + numeric check of the LLM "why" text (layer 3, non-blocking) | 6/6 inside the band, DA 80 files identical | validation/slew16 |
| W18 | Independent slew reference from v(out) dV/dt, no sensor (E22) | candidate C within 2.0 % on 15/15 | validation/recs/e22 |
| W15 | Slew method C (gear + deriv), band 0.85 → 0.90, per-edge FCO limit (E17) | R2 PASS (max 2.17 %), R5 PASS; only DA tran_slew decks change | validation/slewC |
| W17 | Guards: saturation margin ≥ 50 mV (no region flag) + vcm gain-plateau probe; CMRR/PSRR/Vos labelled "systematic, TT, 25 °C" and not graded; Pelgrom estimate added as information | R1 PASS (9/9 bad plans rejected, 0 good plans rejected) | validation/guards |
| W19 | `copied_suggestion` provenance class; topology labels; README/ROADMAP rewritten; errata appended to docs/47 and docs/48 | — | validation/r3 |
| W20 | fcpml_90 Custom Compiler library (see section 6) | schematic re-netlist: 0 differences; gain 0.0000 dB difference | validation/cc_fcpml |
| Planner | Temperature `.temp 25`. My R4 text said 27 °C, which was wrong: 27 °C shifted DA gain by up to 0.18 dB | DA numbers 0.000 difference | — |

Backups: slew16-once/sonra, slewC-once/sonra, guards-once/sonra, temp25-sonra (`~/tmage-version-backups/`).

## 3. Regression (W16, validation/reg3x/summary.md)
| Criterion | Result |
|---|---|
| Repeat spread 0 | PASS (all circuits × metrics) |
| DA unchanged except slew (0.01 dB / 0.1 %) | PASS (27 DA runs: 0.000) |
| DA slew within 3 % of E22 reference | PASS (worst DA90_small +2.05 %) |
| TSO/FCO gain/UGF/PM/PSRR vs V0 | PASS (0.000 difference) |
| pair steer ≤ 0.2 | PASS (≤ 0.003) |
| Slew 0.90–1.20 | 13/15; **fcpml_90 0.842, da5_pmos_ref 0.896 FAIL** |
| Every run finishes 6/6 cleanly | **FAIL on 6/45** (the two circuits above, tran_slew only) |
| Guard false positives | 0 |
| DA deck diff vs slew16-once | only the tran_slew method lines + `.temp 25` + one new `power_area_op.sp` probe deck |
| Self-tests | runtime 8/8; deck 3/4 (failure pre-existing); regression 22/23: `slew_invalid` is stale (it expects "edge spike") |

Slew ratios:
- DA: DA90_golden 1.020, half 1.028, small 1.058, DAX90 1.054, DAP90 0.959, DAI90 1.027, da5_nmos_ref 1.064, da5_nmos_res 0.918, da5_pmos_ref **0.896**.
- TSO/FCO: TSO90 0.915, tso1 0.925, tso2 0.960, FCO90 1.016, fcpm 0.921, fcpml **0.842**.
- The TSO "1.04–1.10" reported earlier came from sensor inflation.

Gain against the reference card:
- TSO90, tso1, tso2 and fcpm are within 0.81 dB.
- FCO90 is +1.87 dB and fcpml +2.37 dB off. This is the open E11/E14 vcm issue.

## 4. Phase 0 conclusion (validation/llm_f0/summary.md)
- In all four areas (vcm, folding, servo, slew), the LLM without suggestions could not reach the reference result. The areas belong to the script.
- The lessons block (V2) did not help.
- qwen3:4b-instruct passed 0 circuits.
- In the night regression, the model with suggestions copied them every time.
- **Consequence:** majority voting would be a vote among three copies of the script suggestion. It cannot be evaluated today, because there is no decision for voting to improve.

## 5. Independent review (docs/56) vs my view
| docs/56 finding | Status |
|---|---|
| A 15 dB LLM error passes every check | **Closed:** R1 guards, 9/9 rejected |
| Slew validation not independent; rule tuned on its own check | **Closed:** E22 is an independent reference, and C was chosen by a criterion written in advance |
| CMRR/Vos graded as real specs | **Closed:** labelled systematic, Pelgrom added as information |
| Contribution claim not supported | **Still true.** README/ROADMAP were rewritten defensibly, but the data shows 0 independent LLM decisions |
| No hold-out set, single corner | **Open (R6):** this needs circuits from you |
| Voting is premature | **I agree.** Reason: section 4 |

My view: the measurement and guard layer is now solid. The open question is whether the LLM has anything to do. If there is nothing for it to decide, then voting adds nothing either.

## 6. fcpml_90 — for you, in Custom Compiler
Before opening Custom Compiler, turn on the VPN and run `source ~/tmagev3/config/env.sh`. Then:
1. `cd ~ && custom_compiler`.
2. Open `tmage_fcpml` → `fcpml_90` → `schematic`.
3. The testbench is `fcpml_90_tb`.

Details are in `validation/cc_fcpml/README.md`. Things to know:
- The schematic was placed automatically.
- The testbench has no simulation setup: no `.lib`, `.tran` or `.meas`. Ready-made HSPICE decks are in `~/synopsys_custom/tmage_fcpml_verify/`.
- Measure slew with `.option method=gear` and `deriv('v(out)')`.
- The README's 42.5 V/µs slew figure is the old sensor value. The real slew is about 25.7–26.3 V/µs.

The open question: is the per-edge limit right for this circuit? It is 31.2 V/µs rise and 29.6 V/µs fall, which gives a ratio of 0.842.

## 7. Open decisions (all yours)
1. **What to do about the two slew failures.**
   - (a) Fix the fcpml limit expression after your analysis.
   - (b) Use a per-topology band or a band given as a percentage.
   - (c) Leave them as known failures.
2. **The da5_pmos_ref window.** The slope of the PMOS input is still rising at the end of the window.
   - (a) Use a wider step for PMOS inputs.
   - (b) Accept 0.896 as a known marginal case.
3. **E14 vcm:** FCO90 +1.87 dB and fcpml +2.37 dB off the reference. No fixed fraction works.
4. **E18:** fcpml's gate-current DC loop (offset-return method 19.9 dB off).
5. **Layer 3 (the LLM number check):** keep it non-blocking, make it blocking, or show the script's h in the first prompt.
6. **Guard coverage:** add a margin check to the slew and offset decks as well (currently ac_loop/cmrr/psrr/power only)? FCO90 V0 margin is 61 mV, close to the 50 mV limit.
7. **Stale code:** `engine/agent.py:372` looks for "edge spike", which never fires now, and `v3_regression.py slew_invalid` expects it. Delete or update?
8. **v4 commit:** the plan was to commit if the morning results were good. My view: commit the measurement and guard work as v4. Do not start voting until the LLM has a real decision to make.

## 8. Proposed next steps
1. Your fcpml analysis, then decision 1.
2. R6: give me at least 4 unseen, human-made circuits for a hold-out set. Then run an SS/FF × temperature pass.
3. Find a real decision area for the LLM. Candidates are choices where the script range is wide and the answer depends on a trade-off: the slew step inside its allowed range, the vcm inside the plateau, compensation. Measure first whether the LLM chooses better there than the script's default. Do voting only after that.
4. The 4060 + router setup (docs/52, first step) is still waiting for hardware.
