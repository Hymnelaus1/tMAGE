# 34. Old reference vs Golden90: decomposition of the differences

Date: 2026-11-28. HSPICE X-2025.06-SP2, SAED90 `TT_12`, 25 C, VPN license reachable.
All simulations were run in a scratch directory (`/tmp/claude-1000/-home-user/50252637-6c05-4ed6-88cd-ee5c118ab46a/scratchpad/old_vs_golden/`, scripts in `tools/`, one HSPICE deck per run in `runs/`, raw results in `old_results.json`, `all_results.json`, `icmr_results.json`, `fo.json`, `tech.json`, `extra.json`). Nothing under `engine/`, `config/`, `scripts/`, `knowledge/` was touched.

## 0. Short answer

* The differences are large (gain 6 dB for DA, 41 dB for TSO, 32 dB for FCO; UGF 2x, 4.5x, 17x), but **no single measurement error explains them**. They decompose into (1) technology, (2) bad bias of the old circuits on SAED90, (3) measurement method, (4) a different design (different L, 3-30x more current, ideal bias sources).
* The old hand reference **is not a 130 nm result**. It is the 130 nm kit circuit, with the 130 nm sizes unchanged, re-targeted by tMAGE to SAED90 `n12/p12`, simulated with the tMAGE script-draft testbenches (single 1.2 V supply for DA/TSO, +/-0.6 V for FCO). I reproduced all of its numbers to 4 digits (section 1).
* The old reference **has real defects** (section 5): the "bw" is the unity-gain frequency, not a bandwidth; the AC runs have no DC servo so the gain is taken at an arbitrary DC output point (TSO 43.2 dB vs 59.7 dB with a servo); the adapted circuits have devices in triode (FCO: 4 devices, which is why 29.7 dB "looks low"); the CMRR formula is 6.02 dB too optimistic; CL is 0.5 pF instead of 1 pF.
* The golden values are **consistent with their own first-order checks and reproduce bit-exactly** (section 6). No golden value is contradicted. Two things to be aware of: the DA gain 36.5 dB is measured at Vout = 0.675 V (balanced), not at Vout = VCM like TSO/FCO (follower-point gain is 29.7 dB), and the golden TSO/FCO use ideal bias current sources which inflates their PSRR.

## 1. What the old reference really is

| Question | Finding | Evidence |
|---|---|---|
| Technology | SAED90 `TT_12` (`n12/p12`), **not** 130 nm. Device sizes are the 130 nm kit sizes (DA L=1.0-1.6 um, W=25-63 um; TSO/FCO L=W=0.184 um etc.) | `runs/20261120_183326_batch_DA_r1/circuit.sp` header `* tMAGE: gtu130 -> saed90`; `docs/17` section 6 says "SAED90 TT, drafts, no LLM" and "Device sizes are still the old 130 nm values" |
| Testbench | tMAGE script drafts: DA/TSO single supply VDD=1.2, VSS=0, VCM=0.6, +/-0.5 V differential AC drive, CL 0.5 pF, no DC servo; FCO VDD=+0.6, VSS=-0.6, VCM=0, `Vcm1=Vcm2=0.2` bias sources inside the subckt | `runs/*/work/cand0/ac_loop.sp`, `psrr.sp`, `cmrr.sp`, `tran_slew.sp` |
| Reproduced | DA: gain 42.5843 dB, "bw" 69.98 MHz, PM 63.642, PSRR 72.359, CMRR 67.84, Vos -1.605 mV, slew 24.63 V/us, P 161.4 uW. TSO: 43.224 / 9.203 MHz / 87.109 / 41.868 / 43.08 / 5.498 V/us / 172.1 uW. FCO: 29.712 / 6.812 MHz / 90.894 / 43.776 / 51.6 / -7.93 mV / 3.43 V/us / 76.45 uW | `tools/old.py`, identical to `cand0/ac_loop.ma0`, `power_area.mt0`, `psrr.ma0` |
| What "bw" is | `.meas ac bw when par('db(v(vout))')=0` is the **0 dB crossing = unity-gain frequency**. The real -3 dB bandwidth of the same circuits is 0.60 MHz (DA), 63 kHz (TSO), 222 kHz (FCO) | measured with `.meas ... when db = gain1hz-3` in the same deck |
| Kit original (130 nm) | The kit's own `knowledge/inputs/amp.sp` (130 nm model, VDD=1.2 single supply) gives gain 33.83 dB and 0.1697 mW (reproduced from `amp.ma0/mt0`); the 130 nm deck with tMAGE draft method gives 33.95 dB / 0.1697 mW. So the 130 nm gain of this DA is **34 dB, not 42.6 dB** | `kit130/`, `knowledge/inputs/amp.mt0` |
| Kit testbench `*_llm.sp` (+/-1.2 V, 2.4 V total) | 130 nm: DA 30.6 dB / TSO 17.3 / FCO 14.4; SAED90: DA 40.4 / TSO 24.7 / FCO 23.4. The kit decks use 2.4 V total, the tMAGE drafts use 1.2 V; the old reference uses the tMAGE drafts | `o130/`, `kit90/` |

## 2. Method (decomposition ladder)

Same three circuits (`knowledge/inputs/{amp,tso2,fcascode}_llm.sp`, subcircuits and `param_*.cir` unchanged), simulated in:

* **B (130 nm, old method)**: `130nm.txt` model, tMAGE draft testbench (same decks as the old reference).
* **A (SAED90, old method)**: reproduces the old reference.
* **C (SAED90, golden method at the old VCM)**: DC servo (`L=1 GH` from vout to vinn, `C=1 GF` vinn to ground), gain at 10 Hz, UGF and -3 dB frequency measured separately, PM = 180 + phase at UGF, CL 1 pF, PSRR+ = Ad - Avdd, CMRR with 1 V CM drive and vinn DC trimmed to the servo value, follower Vos, SR = max dV/dt with a 0.4 V step (ideal buffer + 1 F derivative sensor), power = VDD-VSS times supply current.
* **D (SAED90, golden method at the best VCM)**: same as C but VCM moved to the middle of the VCM range where the largest number of devices is saturated (found by per-VCM `.op` sweep, section 3): DA 0.3 V, TSO 0.3 V, FCO 0.2 V.
* **Golden**: `knowledge/golden90/*/golden.json` (re-run in the scratch directory, identical to the stored values, section 6).

Region criterion: HSPICE's `region` label is **not** reliable near the edge (for example golden DA m2 at VCM 0.62 V has Vds 107 mV < Vdsat 123 mV but is labelled Saturation), so devices were classified with |Vds| >= |Vdsat|; the label is used only for Subth/Linear information.

## 3. Bias point of the old circuits on SAED90 (.op, strict |Vds| vs |Vdsat|)

At the old VCM (open-loop DC point seen by the old AC runs):

| Circuit | DC Vout of the old AC run | Devices not in saturation (old bias) | VCM range with most devices saturated | Verdict |
|---|---|---|---|---|
| DA | 0.383 V (m5, m6 in weak inversion) | m4 (tail PMOS) Linear: Vds -160 mV vs Vdsat -435 mV | all 6 devices saturated for VCM 0.15-0.50 V; 0.6 V is outside | old VCM 0.6 V is outside the ICMR; same defect as golden finding F1 (user CC bias). On the 130 nm model the range is 0.10-0.55 V, 0.6 V is just outside too |
| TSO | 0.926 V (m6 weak inversion, m7 Linear) | m5 (input tail) Linear at **every** VCM (Vds -28 mV, Vdsat -438 mV); m7 Linear for VCM >= 0.85 V | 7/8 saturated for VCM 0.10-0.75 V (m5 never) | tail source is in triode, so the input-stage current is not set by the mirror; the circuit cannot be fully saturated by VCM alone |
| FCO | -0.276 V | m7, m8 (NMOS cascode mirror) Vds 0.49 mV, m9, m10 (PMOS fold sources) Linear, m13 Linear, m4 Linear | 12/16 saturated for VCM 0.05-0.40 V; m7, m9, m10, m13 are in triode at **every** VCM | the cascode mirror is in deep triode (ro of m8 about 250 ohm), so the "folded cascode" is not working as a cascode |

## 4. Results

Units: gain dB, UGF MHz, BW3dB kHz (old reference had no BW3dB; the value is computed from the same deck), PM degrees, PSRR/CMRR dB, Vos mV, SR V/us, power uW. "Old ref" = the numbers used in all benchmark reports (identical to column A).

### 4.1 DA (diffamp; old: PMOS input, L 1.0 um; golden: `diffamp_basic`, NMOS input, L 0.3 um)

| Metric | Old ref | B: old ckt 130 nm, old method | A: old ckt SAED90, old method | C: SAED90 golden method, VCM 0.6 | D: SAED90 golden method, VCM 0.3 | Golden | Main cause of old-vs-golden difference |
|---|---|---|---|---|---|---|---|
| Gain | 42.58 | 33.95 | 42.58 | 42.04 | 40.09 | 36.50 (29.73 with Vout = VCM) | tech: 130 nm model gives -8.6 dB (low ro); method: -0.5 (servo/op point), bias: -1.9; design: -3.6 (L 1.0 vs 0.3 um outweighs gm 3x) |
| UGF ("old bw") | 70.0 | 79.4 | 70.0 | 41.9 | 44.4 | 148.8 | method: CL 0.5 -> 1 pF gives x0.6 (74.5 -> 44.5 MHz at VCM 0.3); design: gm1 315 uS vs 964 uS (x3.1) |
| BW3dB | (0.60) | 1.91 MHz | 0.60 MHz | 0.36 | 0.47 | 2.24 MHz | design; old "bw" 70 MHz must be compared with golden UGF 148.8, not with BW3dB 2.24 |
| PM | 63.6 | 73.9 | 63.6 | 68.8 | 71.6 | 86.6 open loop / 87.8 `.lstb` | CL (63.6 -> 71.9 at 1 pF) and design (mirror pole of the large m5/m6) |
| PSRR+ | 72.4 | 48.6 | 72.4 | 72.3 | 59.4 | 36.5 | design: old PMOS-input/NMOS-mirror has Avdd = -30 dB; golden NMOS-input/PMOS-mirror has Avdd = 0 dB so PSRR = Ad. Same definition numerically (old closed-loop follower 72.36 = Ad - Avdd 72.3) |
| CMRR | 67.8 | 63.5 | 67.8 (61.8 corrected) | 57.8 | 53.8 | 74.5 | error: old formula +6.02 dB; remainder design/bias |
| Vos | -1.6 | -5.95 | -1.6 | -1.6 | +0.89 | -3.98 | design (systematic offset of each circuit) |
| SR | 24.6 (20-80 %) | 31.8 | 24.6 | 41.8 / 52.8 | 43.1 / 56.1 | 149.0 / 141.6 | method: 20-80 % slope on 0.2 V step vs max dV/dt (x1.7-2.1); design: tail current 63 uA vs 163 uA |
| Power | 161 | 170 | 161 | 161 | 172 | 195.5 | design (tail current) |

### 4.2 TSO (two-stage; old: Rbias-biased, L=W=0.184 um, Cc 0.4 pF; golden: Sedra 13.1, L 0.5 um, ideal 20 uA, Cc 1 pF + Rz 1.5 k)

| Metric | Old ref | B | A | C: VCM 0.6 | D: VCM 0.3 | Golden | Main cause |
|---|---|---|---|---|---|---|---|
| Gain | 43.2 | 41.4 | 43.2 | 59.67 | 54.97 | 84.98 | **method** +16.5 dB (no servo: old gain is taken at DC Vout 0.926 V with m6 in weak inversion, m7 in triode); bias -4.7; **design** +30.0 (A1 24.9 dB vs 41.2 dB, A2 34.8 vs 44.1: L 0.18 um vs 0.5 um); tech +1.8 (130 -> 90) |
| UGF ("old bw") | 9.20 | 8.66 | 9.20 | 10.16 | 13.71 | 41.60 | design: gm1 26 uS vs 269 uS (Id 4.7 uA vs 19.9 uA), Cc 0.4 vs 1 pF; first order gm1/(2 pi Cc): 10.5 vs 42.7 MHz |
| BW3dB | (0.063) | 0.073 | 0.063 | 0.0106 | 0.0245 | 0.00236 | method (servo) and design (gain 25-30 dB higher) |
| PM | 87.1 | 87.6 | 87.1 | 85.3 | 83.9 | 82.1 (.lstb) / 82.8 | within expectation; golden has Rz and Cc 1 pF |
| PSRR+ | 41.9 | 31.1 | 41.9 | 42.0 | 38.3 | 96.6 (100 Hz) | design/idealization: old bias is Rbias from the mirror diode to VSS (supply dependent), golden uses an ideal 20 uA source |
| CMRR | 43.1 | 33.8 | 43.1 (37.1 corrected) | 38.5 | 33.1 | 93.7 | error +6 dB; design (tail in triode in old circuit: Rss small; golden L 0.5 um, ideal Ibias) |
| Vos | +0.90 | +0.81 | +0.90 | +0.90 | -3.59 | +0.016 | design (golden satisfies the Sedra offset condition exactly) |
| SR | 5.50 | 4.60 | 5.50 | 20.8 / 23.1 | 27.8 / 31.5 | 36.5 / 40.0 | method (20-80 % on 0.2 V step vs max dV/dt, x3.8) and design (I5/Cc 9.5 uA/0.4 pF vs 39.8 uA/1 pF) |
| Power | 172 | 163 | 172 | 187 | 208 | 170 | same order; coincidence of totals (143-156 uA vs 141 uA); old tran-average at the open-loop DC point differs 8 % from follower point |

### 4.3 FCO (folded cascode; old: 16-device NMOS-input, L=W=0.184 um fixed Vcm1/Vcm2 = 0.2 V; golden: Sedra 13.10 + wide-swing mirror, ideal 20 uA)

| Metric | Old ref | B | A | C: VCM 0 | D: VCM 0.2 | Golden | Main cause |
|---|---|---|---|---|---|---|---|
| Gain | 29.7 | 21.8 | 29.7 | 33.80 | 37.29 | 62.04 | method +4.1 (no servo, Vout -0.276 V); bias +3.5; **design/bias +24.7**: 4 devices in triode (Ro 0.66 Mohm vs 1.59 Mohm) and gm1 91 uS vs 795 uS (x8.8); tech: SAED90 +7.9 dB over the 130 nm model |
| UGF ("old bw") | 6.81 | 4.68 | 6.81 | 3.62 | 3.56 | 115.9 | design: gm1/(2 pi CL) = 14.5 MHz first order vs 3.6 MHz simulated (folding node current loss with triode m9/m10/m7); golden gm1 795 uS |
| BW3dB | (0.222) | 0.381 | 0.222 | 0.074 | 0.049 | 0.092 | method/design |
| PM | 90.9 | 93.9 | 90.9 | 90.3 | 89.9 | 80.1 (OL) / 80.2 | design |
| PSRR+ | 43.8 | 40.8 | 43.8 | 43.8 | 37.7 | 67.7 | design/bias network |
| CMRR | 51.6 | 52.6 | 51.6 (45.6 corrected) | 34.1 | 55.4 | 87.5 | error +6 dB; strongly bias dependent in the old circuit (34-55 dB) |
| Vos | -7.9 | -22.2 | -7.9 | -7.9 | -9.6 | -0.14 | design/bias |
| SR | 3.43 | 1.66 | 3.43 | 4.2 / 4.6 | 4.1 / 4.7 | 102.8 / 96.6 | design: fold current 10.7 uA vs 100 uA; method x1.2-1.4 |
| Power | 76 | 54 | 76 | 76 | 79 | 338 | design: golden total supply current 282 uA (includes 20 uA bias network); old 64 uA |

### 4.4 Technology effect, same circuit, same method (column B vs A)

| Circuit | Gain 130 / SAED90 (dB) | UGF (MHz) | PM | PSRR+ (dB) | Power (uW) |
|---|---|---|---|---|---|
| DA | 33.95 / 42.58 (+8.6) | 79.4 / 70.0 | 73.9 / 63.6 | 48.6 / 72.4 | 170 / 161 |
| TSO | 41.40 / 43.22 (+1.8) | 8.66 / 9.20 | 87.6 / 87.1 | 31.1 / 41.9 | 163 / 172 |
| FCO | 21.79 / 29.71 (+7.9) | 4.68 / 6.81 | 93.9 / 90.9 | 40.8 / 43.8 | 54 / 76 |

Intrinsic device numbers (W = 10 um, VDS = 0.6 V, current chosen for a given gm/Id, from `tools/tech.py`):

| Device | L (um) | gm/gds at gm/Id = 8 : 130 nm / SAED90 | at gm/Id = 12 : 130 nm / SAED90 |
|---|---|---|---|
| NMOS | 0.18 | 23 / 68 | 28 / 83 |
| NMOS | 0.30 | 34 / 129 | 42 / 179 |
| NMOS | 0.50 | 42 / 188 | 54 / 272 |
| NMOS | 1.00 | 60 / 262 | 80 / 374 |
| PMOS | 0.30 | 45 / 116 | 57 / 159 |
| PMOS | 1.00 | 184 / 260 | 268 / 371 |

At the same L and the same gm/Id the SAED90 `n12` has 2.5-4x (8-12 dB) higher intrinsic gain than the 130 nm kit model (`130nm.txt`, which has large DIBL/PCLM so a low ro). The gm/Id of the input devices is similar in both models for the same inversion level (DA: 10.3 on 130 nm, 10.1 on SAED90 at the old bias), so the technology difference shows up in ro (gain), not in gm/Id. The 130 nm model is therefore the "worse" technology; the old circuits gain 2-8 dB just by being simulated on SAED90.

## 5. Mistakes found

### 5.1 In the old reference

| # | Mistake | Evidence | Effect |
|---|---|---|---|
| O1 | "bw" is the unity-gain frequency (0 dB crossing), reported as "BW" in all benchmark reports and in `scripts/recompute_scores.py` `REF`; the key is also called `bw` in the tMAGE metric set | `ac_loop.sp`: `.meas ac bw when par('db(v(vout))')=0`; real BW3dB: DA 0.60 MHz, TSO 63 kHz, FCO 222 kHz | Comparing old "bw" to golden BW3dB would give a false 31x (DA) / 3900x (TSO) gap. Correct pairs: old "bw" vs golden UGF (70 vs 148.8, 9.2 vs 41.6, 6.8 vs 115.9 MHz) |
| O2 | Old circuits adapted to SAED90 are not properly biased; the kit decks assumed 2.4 V (+/-1.2 V), the tMAGE drafts use 1.2 V (DA/TSO) or +/-0.6 V (FCO). DA tail m4 and TSO tail m5 are in triode, FCO has m7, m8 (Vds 0.49 mV), m9, m10, m13 in triode, several mirrors are in weak inversion | section 3; `runs/da90_old_ac/t.lis`, `fco90_old_ac/t.lis` | FCO 29.7 dB "looks low" because the cascode mirror is a triode device; the reference is a regression value for the tMAGE flow, not a performance of a working folded cascode. The note in `docs/17` ("harmless BSIM4 geometry warning, sizing out of scope") understates this |
| O3 | AC gain without DC servo; DC output is whatever the offset produces | DC Vout of the old AC run: DA 0.383 V, TSO 0.926 V, FCO -0.276 V (should be about VCM). With 1 GH/1 GF servo at the same VCM: DA 42.04 (old 42.58), TSO 59.67 (old 43.22), FCO 33.80 (old 29.71) | TSO gain understated by 16.5 dB, FCO by 4.1 dB, DA by 0.5 dB. Servo size also matters: with 1 kH/1 kF the old FCO reads 3.2 dB and the old TSO 57.6 dB (1 MH/1 MF is already converged: 33.79 / 59.67), see golden F9 |
| O4 | CMRR formula: both inputs driven with AC 0.5 V (common mode 0.5 V) but compared to a 1 V differential drive: `cmrr = gain - gainCM` is **+6.02 dB too high** | `cmrr.sp`: `Vin AC 0.5`, `Vinn AC 0.5`; re-run with 1 V CM drive: DA gainCM -25.25 -> -19.23, TSO 0.14 -> 6.16, FCO -21.89 -> -15.87 | Old CMRR (DA 67.8, TSO 43.1, FCO 51.6) should be 61.8, 37.1, 45.6 (before the bias/servo corrections) |
| O5 | DA VCM = 0.6 V is outside the ICMR of the old DA on SAED90 (0.15-0.50 V) and the tail is in triode | section 3 | PSRR 72.4 (VCM 0.6) vs 59.4 (VCM 0.3), gain 42.6 vs 40.1, i.e. the reference moves 2-13 dB with VCM |
| O6 | CL 0.5 pF while the golden pack uses 1 pF | DA UGF 74.5 -> 44.5 MHz and PM 63.3 -> 71.9 when CL goes 0.5 -> 1 pF (old method, VCM 0.3: `old_best05` / `old_best10`) | UGF/PM of the old reference are not comparable with golden unless CL is aligned |
| O7 | Slew rate: 20-80 % slope of a 0.2 V follower step; golden uses max dV/dt | DA 24.6 vs 41.8-52.8 V/us; TSO 5.5 vs 20.8-23.1 (same circuit, golden method) | definition, factor 1.7-4 |
| O8 | Power from `.tran avg power` at the open-loop DC point, bias dependent | TSO 172 uW (old) vs 187 uW (follower point, same circuit) | 8 % |

### 5.2 In the golden pack

I found **no value that is contradicted** by a first-order check or by my re-simulation. Points to be aware of:

| # | Point | Evidence | Verdict |
|---|---|---|---|
| G1 | All checked golden values reproduce exactly when the pack decks are re-run here: DA Ad 36.4985, BW3dB 2.2358 MHz, UGF 148.806 MHz, PM 86.639 (open loop), `.lstb` PM 87.768, P 195.525 uW; TSO A0 84.983, UGF 41.602 MHz, PM 82.789 (ac) ; FCO A0 62.042, UGF 115.93 MHz, PM 80.112, power 0.3384 mW | `g90/*/rr_*.m*0` | OK |
| G2 | DA gain 36.50 dB is measured with balanced inputs (Vout = 0.675 V); TSO/FCO golden gains use a DC servo (Vout = VCM). DA with the same 1 GH/1 GF servo at VCM 0.9 gives **29.73 dB**, UGF 145.0 MHz, PM 87.766 | `g90/01_DA/servo_da.sp`; golden itself lists `loopgain_follower_db` 29.757 | Not an error (both documented) but the pack uses two operating points for one "Ad". Use 29.7 dB when comparing with servo-based measurements of other circuits, 36.5 dB for the balanced open-loop definition |
| G3 | DA PM 87.77 (`.lstb`) vs 86.64 (open loop) | the servo open-loop run at Vout = VCM gives 87.766 = `.lstb`; the balanced run gives 86.639 | The 1.1 degree difference is the output operating point, not a method error. Both inside the 2 degree tolerance |
| G4 | DA ICMR 0.65-1.15 V (`sweep_icmr`) | `sweep_icmr.py/json` are not present in `knowledge/golden90/01_DA/` (only referred to in NOTES.md). My own per-VCM `.op` sweep (20 mV grid) gives 0.62-1.16 V by HSPICE label and about 0.643-1.159 V when |Vds| >= |Vdsat| is required (m2 at 0.62 V: Vds 107 mV, Vdsat 123 mV, still labelled Saturation) | The pack value is right (the pack's strict edges are the correct ones, HSPICE labels are optimistic near the edge). The missing script is a reproducibility gap, not a wrong number. With a servo (follower, Vout = VCM) the all-saturated range shrinks to about 0.62-0.94 V, so golden VCM 0.90 V is near the upper edge for follower use |
| G5 | TSO PSRR+ 96.6 dB, FCO PSRR+ 67.7 dB, DA vbias 0.5 V | TSO/FCO use an ideal 20 uA bias source, DA an ideal 0.5 V tail bias; declared in `golden_meta.ideal_elements` | Inflates PSRR relative to the old resistor-biased circuits (old TSO bias is Rbias to VSS). Expected, not a mistake |
| G6 | First-order checks in the pack (`book_check.json`) | DA gm1(ro2||ro4): 36.55 vs 36.50 dB; TSO A0 85.38 vs 84.98; FCO A0 60.4 / 61.3 vs 62.04; UGF DA 151.8 vs 148.8, TSO 42.7 vs 41.6, FCO 126.5 (126.5 -> 117.7 refined) vs 115.9; SR TSO 39.8 vs 36.5; FCO power 0.338 mW = 2 IB + bias network | agree |

Not examined (outside the three circuits): COMP `pavg` mismatch and the other seven topologies.

## 6. First-order plausibility of the remaining design difference

Old circuits, from the `.op` of the servo run at VCM 0.6 (C), using gm, gds, Id from HSPICE (`tools/fo.py`, `fo.json`):

| Circuit | Formula | First-order | Simulated (C) | Note |
|---|---|---|---|---|
| DA SAED90 | A = gm1/(gds2+gds6), gm1 = 315 uS | 42.03 dB | 42.04 dB | agree |
| DA 130 nm | same | 35.08 | 35.30 | agree |
| TSO SAED90 | A1 = gm1/(gds2+gds4) 24.9 dB, A2 = gm6/(gds6+gds7) 34.8 dB | 59.73 | 59.67 | agree |
| TSO SAED90 | UGF = gm1/(2 pi Cc), Cc 0.4 pF | 10.5 MHz | 10.16 MHz | agree |
| TSO SAED90 | SR = I(m5)/Cc | 23.6 V/us | 20.8 / 23.1 | agree |
| FCO SAED90 | A0 = gm1 Ro, Ro = [gm16 ro16 (ro2||ro10)] || [gm8 ro8 ro6] = 0.66 Mohm | 35.6 dB | 33.80 | agree within gmb effect |
| FCO SAED90 | UGF = gm1/(2 pi CL) | 14.5 MHz | 3.62 MHz | first order is 4x too high because the folding node loses signal current into triode m9/m10; golden FCO: 126.5 vs 115.9 MHz (-8 %) |
| DA | UGF = gm1/(2 pi CL), CL 1 pF | 50.1 MHz | 41.9 MHz | parasitic caps |

Golden vs old, the numbers that carry the difference:

| Quantity | Old DA | Golden DA | Old TSO | Golden TSO | Old FCO | Golden FCO |
|---|---|---|---|---|---|---|
| gm of input device | 315 uS | 964 uS | 26 uS | 269 uS | 91 uS | 795 uS |
| Id of input device | 31 uA | 81 uA | 4.7 uA | 19.9 uA | 9.0 uA | 58.6 uA |
| gm/Id | 10.1 | 11.8 | 5.6 | 13.5 | 10.1 | 13.6 |
| gm/gds (input device) | 340 | 119 | 52 | 220 | 91 | 210 |
| L of input device | 1.0 um | 0.3 um | 0.184 um | 0.5 um | 0.184 um | 0.3 um |
| Output-stage/cascode Ro or A2 | - | - | A2 34.8 dB | A2 44.1 dB | Ro 0.66 Mohm | Ro 1.59 Mohm |

Plausibility: DA UGF scales with gm (x3.06 vs UGF x3.55 because CL is equal at 1 pF in both C and golden); TSO UGF x4.1 = gm1 x10.2 / Cc x2.5; FCO gain +28 dB = gm x8.8 (+18.9 dB) and Ro x2.4 (+7.6 dB) + the triode loss. The DA gain difference runs the other way (golden lower) because the old DA uses L = 1 um and the golden L = 0.3 um (gm/gds 340 vs 119). All differences are explained by sizing, current and bias network, none requires a measurement error in the golden pack.

## 7. Differences that are expected, and why

1. **Technology** (130 nm kit model vs SAED90): same circuit gains +1.8 to +8.6 dB on SAED90 (lower DIBL/CLM in `n12/p12`, gm/gds 2.5-4x higher at equal L and gm/Id). So "130 nm" vs "90 nm" reduces the gap but is not the main cause for TSO/FCO.
2. **Different designs**: the golden DUTs are sized for the pack (L 0.3-0.5 um, 20 uA reference, Vov about 0.1-0.15 V, gm/Id 12-15, Cc 1 pF + Rz), the old circuits are 130 nm kit sizes (L=W=0.184 um for TSO/FCO). 3-30x more input gm gives the UGF gap; longer L and cascodes give the gain gap.
3. **Operating point**: golden bias is checked with `.op` (every transistor saturated) and VCM is inside the ICMR; the old reference runs at VCM = VDD/2 outside the ICMR (DA) or with triode devices (TSO tail, FCO cascode mirror).
4. **Definitions**: UGF and BW3dB are different quantities (old "bw" = UGF); gain at 1 kHz without servo vs 10 Hz with servo; CL 0.5 pF vs 1 pF; SR 20-80 % vs max dV/dt; PSRR old (closed-loop follower) and golden (Ad - Avdd) are the same quantity numerically (DA 72.36 vs 72.3, FCO 43.78 vs 43.77, TSO 41.87 vs 41.96 on the same bias point).
5. **Ideal elements in the golden pack**: ideal bias currents/voltages raise PSRR and CMRR compared with the resistor-biased old circuits.
6. **Power** is similar for DA and TSO (161-172 uW vs 170-196 uW) only because the supply is the same and tail currents are of the same order; FCO golden is 4.4x higher because of 10x higher input current and the on-chip bias network.

## 8. What could not be verified

* The kit `amp.sp` (130 nm, single-ended AC drive) shows a low-frequency roll-off (33.8 dB at 100 Hz, 28.3 dB at 1 kHz, 0 dB at 30 kHz; `bw` = 30.4 kHz in the kit's own `amp.ma0`), which does not appear in the tMAGE draft deck on the same 130 nm model (flat to MHz, UGF 79 MHz). I reproduced the kit numbers but did not find the cause (not the `ad/as` area expressions); it does not influence the old reference (made with the tMAGE drafts) but means the "130 nm result" of the original author is not directly comparable either.
* Original 130 nm numbers of the TSO/FCO as the kit author measured them are not in the repo; only my own 130 nm re-simulation is available (column B).
* The "best VCM" for TSO and FCO is a compromise: no VCM saturates all devices, so column D is not a fully valid golden-style measurement of those circuits; it shows the bias sensitivity (gain +/-5 dB).
* Golden pack: I did not re-run the other seven topologies, the noise/ICMR/temperature decks, FineSim cross-checks, nor the COMP `pavg` issue. The DA `sweep_icmr.py/json` files named in `01_DA/NOTES.md` are not in the folder, so that script itself could not be re-run (the value was verified independently).
* Model name coverage: SAED90 TT_12 only, 25 C, no corners, no Monte Carlo (no mismatch model in the PDK).
