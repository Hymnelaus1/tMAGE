# TSO ports 130 nm -> SAED90 (tso1_90, tso2_90) -- ported by worker

Files: `~/tmagev3/circuits/tso/tso1_90.inc|.card.json`, `tso2_90.inc|.card.json`. Decks/results in this folder
(`run.py` ICMR sweep, `measure.py` all metrics, `*_results.json`, `*_icmr.json`). HSPICE, TT_12, 25 C, VDD 1.2 V, CL 1 pF.
Pins (both): `vinp vinn vout vdd vss` (5 pins). Neither source has an ideal bias current source: the bias is an on-chip
resistor, so there is NO ibias pin (bias in card JSON: `ibias: null`). Ideal passives inside the subckt: Rb, Cc (+Rz in tso1).

## Sizing changes vs 130 nm
Source W/L are not usable as-is (tso1: input pair 300 um, m8 264 um, others 1 um at L=0.5 um; tso2: L=0.18 um, input W=0.18 um, i.e. param file not a sane design). Rescaled by current budget, Vov ~ 80-150 mV, L 0.4-0.5 um. Topology kept 1:1.

| item | tso1 130 nm | tso1_90 | tso2 130 nm | tso2_90 |
|---|---|---|---|---|
| supplies | +-0.75 V | 1.2 V / 0 | 1.2 V | 1.2 V / 0 |
| input pair m1,m2 | 300u/0.5u | 16u/0.4u | 0.18u/0.18u | 12u/0.4u |
| load m3,m4 | 1u/0.5u | 2u/0.5u | 1u/0.18u | 2u/0.4u |
| m6 (CS) | 1u/0.5u | 8u/0.5u | 9u/0.18u | 12u/0.4u |
| m5 tail | 1.39u/0.5u | 16u/0.5u | 1.39u/0.18u | 8u/0.4u |
| m7 | 1u/0.5u | 32u/0.5u | 1u/0.18u | 24u/0.4u |
| m8 diode | 264u/0.5u | 8u/0.5u | 1.39u/0.18u (same as m5) | 8u/0.4u |
| bias stack m13-m16 | 1.84u/0.5u | 2u/0.5u | n/a | n/a |
| Rb | 50k | 28k | 50k | 45k |
| Cc / Rz | 0.4p / 1k | 1p / 2k | 0.4p / none | 1p / none |
| CL | 0.5p | 1p | 0.5p | 1p |
| currents (tail / out) | - | 17.4 / 35.5 uA | - | 17.8 / 54.8 uA |

Design rule used: W6/W4 = 2 W7/W5 (zero systematic offset). NMOS devices use small W/high Vov because at Vgs ~ Vth HSPICE reports
"Subth" (first draft had m3,m4,m6 sub-threshold, fixed). VCM tso1 = 0.42 V (ICMR 0.20-0.65 V), tso2 = 0.375 V (ICMR 0.15-0.60 V),
ICMR = follower sweep, 50 mV step, all MOS Saturation with Vds >= Vdsat+50 mV and vout tracking vin within 30 mV.
The upper ICMR limit is the PMOS tail m5 (PMOS input), the lower the pair/m6.

## .op region table (at VCM, open-loop servo deck)
All devices Saturation, minimum Vds-Vdsat margin: tso1 241 mV (m8), tso2 251 mV (m8).

tso1_90 (VCM 0.42 V)

| dev | region | Id uA | Vds mV | Vdsat mV | margin mV | gm uS | gds uS |
|---|---|---|---|---|---|---|---|
| m1 | Sat | 8.71 | 368 | 92 | 276 | 157.0 | 0.701 |
| m2 | Sat | 8.71 | 367 | 92 | 275 | 157.0 | 0.702 |
| m3 | Sat | 8.71 | 432 | 87 | 345 | 143.6 | 0.494 |
| m4 | Sat | 8.71 | 433 | 87 | 346 | 143.6 | 0.494 |
| m6 | Sat | 35.52 | 420 | 88 | 332 | 583.4 | 2.045 |
| m5 | Sat | 17.43 | 400 | 122 | 277 | 248.1 | 1.067 |
| m7 | Sat | 35.52 | 780 | 122 | 657 | 504.8 | 1.583 |
| m8 | Sat | 8.69 | 364 | 122 | 241 | 123.7 | 0.579 |
| m13 | Sat | 8.69 | 404 | 91 | 313 | 141.1 | 0.510 |
| m14 | Sat | 8.69 | 524 | 91 | 433 | 141.2 | 0.448 |
| m15 | Sat | 8.69 | 432 | 87 | 345 | 143.4 | 0.493 |
| m16 | Sat | 8.69 | 432 | 87 | 345 | 143.4 | 0.493 |

tso2_90 (VCM 0.375 V)

| dev | region | Id uA | Vds mV | Vdsat mV | margin mV | gm uS | gds uS |
|---|---|---|---|---|---|---|---|
| m1 | Sat | 8.92 | 359 | 103 | 255 | 150.2 | 0.720 |
| m2 | Sat | 8.92 | 357 | 103 | 254 | 150.2 | 0.722 |
| m3 | Sat | 8.92 | 419 | 80 | 338 | 153.3 | 0.607 |
| m4 | Sat | 8.92 | 420 | 80 | 339 | 153.3 | 0.606 |
| m6 | Sat | 54.75 | 375 | 81 | 294 | 936.7 | 3.961 |
| m5 | Sat | 17.84 | 423 | 148 | 275 | 215.9 | 1.228 |
| m7 | Sat | 54.75 | 825 | 148 | 677 | 661.2 | 2.709 |
| m8 | Sat | 17.81 | 399 | 148 | 251 | 215.6 | 1.293 |

## Metrics
| metric | tso1_90 | tso2_90 |
|---|---|---|
| DC gain | 86.2 dB | 83.8 dB |
| -3 dB BW | 1.21 kHz | 1.52 kHz |
| UGF | 23.6 MHz | 23.4 MHz |
| phase margin | 73.6 deg | 69.2 deg |
| CMRR 100 Hz / 1 kHz / 100 kHz | 95.4 / 95.4 / 95.3 dB | 94.9 / 94.9 / 94.9 dB |
| PSRR+ (vdd) 100 Hz / 1 kHz / 100 kHz | 99.6 / 98.1 / 63.4 dB | 110.6 / 107.6 / 70.5 dB |
| slew +/- (peak dV/dt in 20-80 %, step 0.20->0.65 V / 0.15->0.60 V) | +17.1 / -17.9 V/us, min 17.1 | +19.1 / -17.7 V/us, min 17.7 |
| slew 20-80 % average (secondary) | +14.7 / -17.0 V/us | +16.9 / -17.3 V/us |
| Vos (follower) | 0.010 mV | 0.014 mV |
| power (VDD 1.2 V) | 84.4 uW | 108.5 uW |

Methods: open-loop AC with L=1 MH / C=1 MF servo on vinn (AC on vinp); follower slew with ideal buffer + 1 F capacitor (i = dV/dt);
Vos = Vout - Vin in unity follower; CMRR = Ad/Acm from 1 V excitation on identical copies; PSRR = Ad/A(vdd to out) with the third copy
(servo-held, vdd AC=1). PSRR on vss not measured. Vos ~ 0 is the nominal-matching result (no mismatch, systematic offset removed by W6/W4 = 2 W7/W5).

## Textbook check (Sedra/Smith 13.1, Razavi ch.10), using .op gm/gds
A = gm1/(gds2+gds4) * gm6/(gds6+gds7); UGF = gm1/(2 pi Cc); SR = min(Itail/Cc, I7/(CL+Cc)); PM = 90 - atan(UGF/fp2), fp2 = gm6/(2 pi CL).

| quantity | tso1 meas | tso1 pred | ratio | tso2 meas | tso2 pred | ratio |
|---|---|---|---|---|---|---|
| gain | 86.17 dB | 86.49 dB | -0.3 dB | 83.77 dB | 84.02 dB | -0.25 dB |
| UGF | 23.63 MHz | 24.99 MHz | 0.95 | 23.36 MHz | 23.90 MHz | 0.98 |
| slew (min edge) | 17.09 V/us | 17.43 V/us | 0.98 | 17.75 V/us | 17.84 V/us | 0.99 |
| PM | 73.6 deg | 75.7 deg | 0.97 | 69.2 deg | 81.1 deg | 0.85 |
| fp2 = gm6/(2 pi CL) | 92.8 MHz | | | 149 MHz | | |

Nothing outside 0.7-1.3 and gain within 3 dB. tso2 PM is 12 deg below the simple formula because there is no nulling resistor: the RHP zero gm6/(2 pi Cc) = 149 MHz costs ~9 deg (atan(23.4/149)) plus the first-stage mirror pole, neither in the simple formula. tso1 has Rz = 2 k (> 1/gm6 = 1.7 k) giving a slight LHP zero.

## Problems / doubts
- Source 130 nm param files are not a coherent design (see sizing table); ports follow topology only, sizes are new. The sources have no ibias source,
  so no ibias pin; if the tMAGE testbench expects an ibias pin for TSO it does not apply here.
- Bias is resistor-defined (Rb): Iref depends on Vdd and process (tso1 less so; both are simple self-biased). Rb is an ideal resistor (no SAED90 resistor model).
- tso1 bias stack: Rb (vdd -> m14 diode) feeds a cascode NMOS mirror; the PMOS reference m8 current is set by the stack, not directly by Rb. A zero-current latch state exists for such self-biased loops; the DC op converged to the intended state in all runs (no startup circuit added; source has none).
- Upper ICMR limit (0.65 / 0.60 V) is narrow because of the PMOS input with tail from VDD; at vin >= 0.7 m5 leaves saturation.
- No Monte-Carlo/mismatch and no corners were run; Vos is nominal only. Slew peak is slightly above the 20-80 % average because of Cc/Cgd edge and first-stage transitions.
