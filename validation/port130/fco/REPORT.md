# Folded-cascode port 130 nm -> SAED90 (ported by worker)

## Source diff

- `foldedcascode_pm.sp` and `foldedlcascode.sp`: identical netlist (diff = only the `.INC param_folded_pm.cir` / `param_folded.cir` line; both param files hold the same numbers). Ported once.
- `foldedcascode_pm2.sp` / `foldedcascode_pm3.sp`: same 16-MOS netlist but per-device L (all LM1..8 = 1.39 um), ground-referenced rails (pm3: single VDD 1.2, inputs at Vb = 0.3; pm2: Vdd/Vss = 1.2/1.2 split) -- topology unchanged.
- All four are one topology: NMOS pair m1/m2, tail m4 mirrored from m3, PMOS folding sources m9/m10, PMOS cascodes m15/m16 (gate Vcm1), NMOS cascode mirror m5-m8 (m5/m6 gates on the diode-side output node, m7/m8 gate Vcm2), self-biased branch m11-m14 + Rb. The 130 nm decks differ only in L (0.5 um uniform vs 1.39 um uniform), supply handling and W. `param_fco.cir` is not used by any of these four (it belongs to `fcascode_llm.sp`).
- Result: two ports (same topology, different L class and bias handling): `fcpm_90` (short L 0.5 um, bias generated on chip, from pm / lcascode) and `fcpml_90` (long L 1.0 um, Vcm1/Vcm2 exposed as pins, from pm2 / pm3).

## Files
- `~/tmagev3/circuits/fco/fcpm_90.inc`, `fcpm_90.card.json`; `fcpml_90.inc`, `fcpml_90.card.json` (pin_map in the da5 card format).
- Pins: `vinp vinn vout vdd vss` (+ `vcm1 vcm2` for fcpml_90). Output = drain of m16/m8 (original `outp`); `outn` is the internal node `nx`.
- Decks/scripts: `gen.py cfg.py mk.py measure.py final.py optab.py card.py`; per-variant dirs `fcpm/`, `fcpml/` (tb_op, tb_ac, tb_cmrr, tb_psrr, tb_opm, slew/, icmr/, result.json).

## Sizing changes (w per finger in um, nf=2 on every device, L in um)

| dev | role | orig 130 nm W (um) | fcpm W/L | fcpml W/L |
|---|---|---|---|---|
| m1,m2 | input pair | 1.39 | 3 / 0.5 | 12 / 1.0 |
| m3,m4 | tail mirror | 1.39 | 8 / 0.5 | 12 / 1.0 |
| m5,m6 | NMOS mirror bottom | 1.00 | 4 / 0.5 | 9 / 1.0 |
| m7,m8 | NMOS cascode | 1.39 | 4 / 0.5 | 12 / 1.0 |
| m9,m10 | PMOS fold sources | 1.00 | 36 / 0.5 | 54 / 1.0 |
| m11,m12 | PMOS ref mirror | 1.00 | 36 / 0.5 | 54 / 1.0 |
| m13,m14 | PMOS ref cascode/diode | 1.00 | 36 / 0.5 | 54 / 1.0 |
| m15,m16 | PMOS cascodes | 1.84 | 36 / 0.5 | 99 / 1.0 |
| rb | bias resistor | 12.3 kohm | 10 kohm | 12 kohm |

Original W/L was about 1-3 (130 nm, +-0.75 V, Vcm1/Vcm2 = 10/20 mV absolute i.e. mid-rail). Ratios kept: tail = fold current (m3=m4 widths, m9=m10=m11=m12), cascode devices carry half of the fold current. PMOS widths scaled up much more than NMOS (lower mobility and Vdsat <= 0.13 V needed so the 1.2 V stack fits).
- fcpm_90 on-chip cascode biases (new devices, not in the original): m17/mn17 gives vcm1 = 0.58 V (m17 2/0.5 mirror of m11, mn17 0.4/2.2 diode), m18/mn18 gives vcm2 = 0.63 V (mn18 0.3/2.5). W/L of the NMOS diodes was set in .op so m5/m6 are saturated with margin (Vcm2 high enough that Vs7 = 0.157 V).
- fcpml_90: vcm1 = 0.58 V, vcm2 = 0.64 V applied from outside (stated in pin_map `bias_how`); everything else self-biased by the m11-m14/rb loop (no external current).
- Vcm1/Vcm2 of the 130 nm decks (0.01/0.02 V on +-0.75 V rails = mid supply) have no direct equivalent; they were re-derived in .op. CL = 1 pF in all my decks (original 0.5 pF, same as golden FCO90).

## fcpm_90: region table (follower, VCM = 0.72 V, VDD 1.2 V; margin = |Vds|-|Vdsat|, need > 0.05)

| dev | region | Id (uA) | Vgs | Vds | Vdsat | margin | gm (uS) | gds (uS) |
|---|---|---|---|---|---|---|---|---|
| m1 | Saturation | 19.6 | 0.505 | 0.734 | 0.103 | 0.631 | 291 | 0.86 |
| m2 | Saturation | 19.6 | 0.505 | 0.735 | 0.103 | 0.632 | 290 | 0.86 |
| m3 | Saturation | 40.0 | 0.440 | 0.440 | 0.091 | 0.349 | 639 | 2.22 |
| m4 | Saturation | 39.3 | 0.440 | 0.215 | 0.091 | 0.123 | 627 | 5.60 |
| m5 | Saturation | 19.9 | 0.442 | 0.157 | 0.092 | 0.065 | 314 | 7.63 |
| m6 | Saturation | 19.9 | 0.442 | 0.158 | 0.092 | 0.066 | 314 | 7.49 |
| m7 | Saturation | 19.9 | 0.476 | 0.285 | 0.093 | 0.192 | 316 | 1.66 |
| m8 | Saturation | 19.9 | 0.476 | 0.562 | 0.093 | 0.469 | 317 | 0.99 |
| m9 | Saturation | -39.6 | -0.365 | -0.251 | -0.123 | 0.128 | 559 | 4.93 |
| m10 | Saturation | -39.6 | -0.365 | -0.250 | -0.123 | 0.127 | 559 | 4.98 |
| m11 | Saturation | -40.0 | -0.365 | -0.365 | -0.123 | 0.242 | 566 | 2.66 |
| m12 | Saturation | -40.0 | -0.365 | -0.365 | -0.123 | 0.242 | 566 | 2.65 |
| m13 | Saturation | -40.0 | -0.435 | -0.394 | -0.131 | 0.263 | 561 | 2.49 |
| m14 | Saturation | -40.0 | -0.435 | -0.435 | -0.131 | 0.304 | 561 | 2.31 |
| m15 | Saturation | -19.9 | -0.369 | -0.507 | -0.099 | 0.408 | 340 | 1.12 |
| m16 | Saturation | -19.9 | -0.370 | -0.230 | -0.100 | 0.130 | 338 | 2.55 |
| m17 | Saturation | -2.2 | -0.365 | -0.620 | -0.123 | 0.497 | 32 | 0.11 |
| mn17 | Saturation | 2.2 | 0.580 | 0.580 | 0.187 | 0.393 | 20 | 0.05 |
| m18 | Saturation | -2.2 | -0.365 | -0.566 | -0.123 | 0.443 | 31 | 0.11 |
| mn18 | Saturation | 2.2 | 0.634 | 0.634 | 0.229 | 0.405 | 16 | 0.04 |

All devices saturated with margin > 50 mV: yes. ICMR (follower, all MOS Vds > Vdsat+50 mV): 0.63 - 0.8 V (lower limit: m4 tail, ~Vth+Vov1+Vdsat4; upper limit: output swing, m16 cascode, because the follower output follows the input).

### Metrics fcpm_90

| metric | value |
|---|---|
| DC gain A0 | 74.27 dB |
| BW (-3 dB) | 8.46 kHz |
| UGF | 43.69 MHz |
| PM (servo open loop) | 79.5 deg |
| CMRR dc / 1 kHz / 1 MHz | 103.0 / 103.0 / 96.8 dB (ideal matching, no mismatch) |
| PSRR+ 1 kHz / 1 MHz | 78.2 / 71.8 dB |
| PSRR- (vss) 1 kHz / 1 MHz | 84.0 / 63.7 dB |
| Slew (follower, step 0.63<->0.80 V = ICMR, 20-80 %, peak dV/dt, min of edges) | rise 29.5, fall 30.4 -> 29.5 V/us |
| Vos (follower, no mismatch) | -42.1 uV |
| Idd / power | 163.6 uA / 196.3 uW |

### Textbook check fcpm_90 (Sedra/Smith 13.2, Razavi 9.4; values from the .op table)

gm1 = 290.5 uS; R_up = gm16*ro16*(ro2||ro10) = 22.8 Mohm; R_dn = gm8*ro8*ro6 = 42.8 Mohm; Rout = 14.85 Mohm; I_tail = 39.3 uA, I_fold = 39.6 uA (I_fold ~ I_tail by design, so the SR limit is the same either way; Sedra Eq. 13.70 with I = I_tail).

| quantity | predicted | measured | ratio | flag |
|---|---|---|---|---|
| A0 = gm1*Rout | 72.70 dB | 74.27 dB | +1.57 dB | OK (within 3 dB) |
| UGF = gm1/(2 pi CL) | 46.2 MHz | 43.7 MHz | 0.94 | OK |
| SR = I_tail/CL | 39.3 V/us | 29.5 V/us | 0.75 | OK |
| SR = I_fold/CL | 39.6 V/us | 29.5 V/us | 0.75 | OK |

## fcpml_90: region table (follower, VCM = 0.72 V, VDD 1.2 V; margin = |Vds|-|Vdsat|, need > 0.05)

| dev | region | Id (uA) | Vgs | Vds | Vdsat | margin | gm (uS) | gds (uS) |
|---|---|---|---|---|---|---|---|---|
| m1 | Saturation | 15.7 | 0.462 | 0.669 | 0.077 | 0.591 | 283 | 0.61 |
| m2 | Saturation | 15.7 | 0.462 | 0.669 | 0.077 | 0.592 | 283 | 0.61 |
| m3 | Saturation | 31.7 | 0.447 | 0.447 | 0.096 | 0.351 | 499 | 1.30 |
| m4 | Saturation | 31.4 | 0.447 | 0.258 | 0.096 | 0.162 | 494 | 2.46 |
| m5 | Saturation | 15.8 | 0.423 | 0.191 | 0.084 | 0.107 | 271 | 2.39 |
| m6 | Saturation | 15.8 | 0.423 | 0.191 | 0.084 | 0.108 | 271 | 2.36 |
| m7 | Saturation | 15.8 | 0.449 | 0.232 | 0.077 | 0.155 | 284 | 1.38 |
| m8 | Saturation | 15.8 | 0.449 | 0.528 | 0.077 | 0.451 | 285 | 0.65 |
| m9 | Saturation | -31.5 | -0.374 | -0.273 | -0.129 | 0.144 | 429 | 2.64 |
| m10 | Saturation | -31.5 | -0.374 | -0.273 | -0.129 | 0.144 | 429 | 2.67 |
| m11 | Saturation | -31.7 | -0.374 | -0.374 | -0.129 | 0.245 | 432 | 1.49 |
| m12 | Saturation | -31.7 | -0.374 | -0.374 | -0.129 | 0.245 | 432 | 1.49 |
| m13 | Saturation | -31.7 | -0.446 | -0.379 | -0.137 | 0.241 | 427 | 1.49 |
| m14 | Saturation | -31.7 | -0.445 | -0.445 | -0.137 | 0.308 | 428 | 1.27 |
| m15 | Saturation | -15.8 | -0.347 | -0.503 | -0.084 | 0.419 | 297 | 0.68 |
| m16 | Saturation | -15.8 | -0.347 | -0.207 | -0.085 | 0.123 | 296 | 1.89 |

All devices saturated with margin > 50 mV: yes. ICMR (follower, all MOS Vds > Vdsat+50 mV): 0.59 - 0.79 V (lower limit: m4 tail, ~Vth+Vov1+Vdsat4; upper limit: output swing, m16 cascode, because the follower output follows the input).

### Metrics fcpml_90

| metric | value |
|---|---|
| DC gain A0 | 81.79 dB |
| BW (-3 dB) | 3.26 kHz |
| UGF | 38.22 MHz |
| PM (servo open loop) | 56.7 deg |
| CMRR dc / 1 kHz / 1 MHz | 135.3 / 135.2 / 93.6 dB (ideal matching, no mismatch) |
| PSRR+ 1 kHz / 1 MHz | 83.4 / 62.8 dB |
| PSRR- (vss) 1 kHz / 1 MHz | 98.3 / 55.1 dB |
| Slew (follower, step 0.59<->0.79 V = ICMR, 20-80 %, peak dV/dt, min of edges) | rise 22.5, fall 23.2 -> 22.5 V/us |
| Vos (follower, no mismatch) | -18.3 uV |
| Idd / power | 126.3 uA / 151.6 uW |

### Textbook check fcpml_90 (Sedra/Smith 13.2, Razavi 9.4; values from the .op table)

gm1 = 282.7 uS; R_up = gm16*ro16*(ro2||ro10) = 48.0 Mohm; R_dn = gm8*ro8*ro6 = 184.2 Mohm; Rout = 38.05 Mohm; I_tail = 31.4 uA, I_fold = 31.5 uA (I_fold ~ I_tail by design, so the SR limit is the same either way; Sedra Eq. 13.70 with I = I_tail).

| quantity | predicted | measured | ratio | flag |
|---|---|---|---|---|
| A0 = gm1*Rout | 80.63 dB | 81.79 dB | +1.15 dB | OK (within 3 dB) |
| UGF = gm1/(2 pi CL) | 45.0 MHz | 38.2 MHz | 0.85 | OK |
| SR = I_tail/CL | 31.4 V/us | 22.5 V/us | 0.72 | OK |
| SR = I_fold/CL | 31.5 V/us | 22.5 V/us | 0.72 | OK |

## Problems / remarks

- Not a flag but close: SR ratios are 0.75 (fcpm) and 0.72 (fcpml), near the 0.7 edge. Causes: the 20-80 % window excludes the initial peak and the small follower step (0.17-0.20 V) is partly linear-settling, so the peak never reaches the full I/CL.
- ICMR is narrow (0.63-0.80 / 0.59-0.79 V) at the 50 mV margin: NMOS-input folded cascode at 1.2 V with the output tied to the input (follower) is limited by m4 at the bottom and m16/m10 at the top; ICMR step for slew is therefore only about 0.17-0.20 V.
- First attempt with W5-W8 = 12 um had m5/m6 in triode-like region (gds 40-175 uS although HSPICE said Saturation); fixed by raising vcm2 (HSPICE `region` is not reliable here, margin criterion used as in golden notes).
- fcpml_90 PM = 56.7 deg (L = 1 um raises parasitic cap at the folding/mirror nodes); fcpm_90 PM = 79.5 deg. Both PM from the DC-servo open-loop AC, not `.lstb`.
- CMRR/Vos are ideal (no mismatch), so CMRR 103-135 dB and Vos ~ uV are not representative; `.op` convergence of the Rb self-bias loop was fine in every run (no .nodeset), but the zero-current state is a valid DC solution of this loop (startup not guaranteed by a circuit; HSPICE found the active state).
- fcpml_90 PSRR assumes ideal vcm1/vcm2 sources referenced to ground (they do not move with vdd/vss); real bias derived from the supply would change PSRR.
- Pin order differs from golden FCO90 (golden: vdd vss vinn vinp vout; here: vinp vinn vout vdd vss) as requested. Topologies differ from golden FCO90: self-biased resistor loop and mirror-fed cascode biases, no ideal reference current; the NMOS mirror gate node is the diode-side output (like golden Q7/Q8).
- No git commits; engine, scripts, golden90 untouched.
