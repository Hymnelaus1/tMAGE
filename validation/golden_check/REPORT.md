# Golden90 check: TSO90 and FCO90 testbenches (independent re-run and textbook check)

Date 2026-12-14. HSPICE X-2025.06-SP2, licence OK (no VPN problem). Decks copied unchanged to
`validation/golden_check/{TSO90,FCO90}/` (the relative `../common/saed90_tt12.inc` include works because `common/` was copied beside them, no deck edits).
Scripts: `cmp.py` (golden compare), `regions.py` (region check), `calc.py` + `dev.py` (textbook table, output in `calc_out.txt`).
Pitfall experiments (modified deck copies and their logs): `pitfalls/TSO90`, `pitfalls/FCO90`.
`knowledge/golden90` was not touched.

## 1. Reproduction of golden.json

All 12 TSO90 and 9 FCO90 decks ran with exit 0. Every metric parsed from the `.lis` files matches golden.json
bit-for-bit (difference below 0.01 % for all: gain, bw, ugf, pm (ac_loop and .lstb), gm, cmrr, psrr, slew, settling, vos, icmr, swing,
noise, itot/power). The only item not compared is FCO `gate_area_m2`, which is netlist-derived, not a measure.
Verdict: golden.json reproduces exactly.

## 2. Deck review

### Operating point
- Every tb with a `.op` table (TSO 9 of 12, FCO 6 of 9) has all devices (TSO 8/16/24, FCO 18/36/54 incl. bias network and extra copies) reported Saturation. Tbs without table: dc_transfer, dc_swing, tran_slew (they sweep or step, EXPECT_SAT none).
- Margins |Vds|-|Vdsat| at VCM (ac_loop .op), mV.
  - TSO (VCM 0.4): m1 265, m2 263, m3 349, m4 350, m5 185, m6 308, m7 627, m8 259. Healthy. Note m3/m4 are moderate inversion (Vod 42 mV), so "saturation" has a wide Vdsat (91 mV).
  - FCO (VCM 0.75): mq11 133, mq4 105, mq9 71, mq10 69, mq7 62, mq8 63, mq5 198, mq3 401, mq6 494, mq1/mq2 about 676. The thinnest are mq7/mq8 and mq9/mq10 (60-70 mV). HSPICE says Saturation but gds is 19-35 uS, i.e. near the triode edge (golden NOTES already admit this; the "region" label is not reliable for FCO).
- VCM inside icmr of circuits/*.json: TSO 0.4 in [0.08,0.62] yes (follower-tracking definition 0.163-0.712 also contains it). FCO 0.75 in [0.58,1.2] yes.
- Follower DC servo makes Vout = VCM at DC, so VCM must be in the output swing too: TSO 0.014-1.18 (fine), FCO 0.171-0.970 (this is the tighter limit at the top, see pitfalls).

### Stimulus
- CMRR: both TSO and FCO use two independent DUT copies; Ad and Acm are each driven from a 1 V AC, CMRR = Ad(dB) - Acm(dB). TSO: Ad from vinp ac 1 (vinn ac 0 through the servo cap) and Acm from both inputs ac 1. FCO: +0.5/-0.5 differential (vid = 1 V) and +1 V common mode. Both correct; no 6 dB normalisation error (a 0.5 V split excitation would give one).
- PSRR: separate copies, 1 V AC on VDD or VSS with inputs at DC, PSRR = Ad - Aps (dB). TSO references Ibias to the local VSS for the VSS-ripple copy (right). FCO has CL to AC ground (right; CL to VSS would give a 41 dB artifact, per NOTES). Caveat: the ideal Ibias isolates the bias from supply ripple, so PSRR is optimistic against a real bias generator; fine for the DUT definition.
- PM: TSO and FCO both use `.lstb` with a 0 V break source in the follower feedback (primary) plus a servo open-loop 180+phase(UGF) cross-check; the two agree within 0.65 deg (TSO) and 0.13 deg (FCO).
- Servo: TSO 1 MH/1 MF, FCO 1 GH/1 GF. The servo does not disturb AC at the measured frequencies. Caution: TSO servo pole is at 1/(2 pi sqrt(LC)) = 0.16 uHz; with 1 kH/1 kF (what an LLM would pick) A0 at 10 Hz reads 78.3 dB instead of 85.0 (tested); FCO with 1 kH gives 13.4 dB instead of 62.0 and 1 MH gives 61.7 dB (about 0.3 dB low). FCO ac_loop starts at 0.1 Hz with A0 read at 1 Hz and works the same read at 10 Hz (62.04).
- Slew definition: peak dV/dt during slewing, derived from an ideal buffer + 1 F cap (TSO, i(vdiff) = dV/dt) or i(CL)/CL (FCO). Good. TSO excludes the first 2 ns after the edge because of a 54 V/us Cgd/Cc feedthrough spike (my run with the window from=20 ns returns 53.7 V/us, confirming it). Step size: TSO 0.35 V (0.25->0.60), FCO 0.4 V (0.5->0.9). Overdrive criterion |step| > sqrt(2)*Vov1: TSO Vov1 = 99 mV (Vdsat 137 mV) so threshold 0.14-0.19 V, step is 1.8-2.5x that; FCO Vov1 = 78 mV (Vdsat 110) so threshold 0.11-0.16 V, step is 2.5-3.6x that. Both adequate. A 50 mV step does not slew: TSO reads 10 V/us, FCO 31 V/us (both far below the real slew rate).
- TSO step top 0.60 V is within 20 mV of the sat-ICMR upper edge 0.62 V; 0.25 V bottom is inside 0.163. FCO 0.5-0.9 V: bottom 0.5 is below sat-ICMR low 0.58 (works only because the tail current droops slowly; golden SR- still 96.6), top 0.9 is 70 mV below the swing limit 0.97.

## 3. Textbook check (.op gm/gds/caps from the ac_loop decks)

Measured = golden/re-run value; predicted from the formulas in the task. ok rule: ratio 0.7-1.3, gain within 3 dB, PM within 10 deg.

| metric | measured | predicted | ratio / diff | ok | note |
|---|---|---|---|---|---|
| TSO A0 (dB) | 84.98 | 85.38 | -0.40 dB | ok | A1 = gm1/(gds2+gds4) = 115.3, A2 = gm6/(gds6+gds7) = 161.2 |
| TSO UGF (Hz) | 41.60 M | 42.75 M | 0.973 | ok | gm1/(2 pi Cc), gm1 = 268.6 uS |
| TSO BW3dB (Hz) | 2357 | 2300 | 1.024 | ok | UGF/A0 |
| TSO PM (deg) simple | 82.14 | 78.61 | +3.5 deg | ok | 90 - atan(UGF/(gm6/CL)), p2 = 206 MHz |
| TSO PM (deg) refined | 82.14 | 85.41 | -3.3 deg | ok | p2 = 172 MHz (with C1, CL+Cdb), LHP zero 218 MHz (Rz > 1/gm6), Rz*C1 pole 1.34 GHz |
| TSO SR+ (V/us) | 36.48 | 39.81 | 0.916 | ok | min(I5/Cc = 39.8, I7/(CL+Cc) = 40.8) |
| TSO SR- (V/us) | 39.98 | 39.81 | 1.004 | ok | |
| TSO SR+ 20-80 (V/us) | 32.41 | 39.81 | 0.814 | ok | tMAGE 20-80 definition about 11 % below peak |
| TSO CMRR 100 Hz (dB) | 93.71 | 87.69 | +6.0 dB | OUT | first order A1*2*gm3/gds5. Sim is higher. See note |
| TSO PSRR+ 100 Hz (dB) | 96.58 | 92.9 | +3.7 dB | marginal | A0 + 20log((gds6+gds7)/gds7), second stage only (Sedra 13.43) |
| TSO Itot (A) / P (W) | 141.4 uA / 169.6 uW | 141.4 uA / 169.6 uW | 1.000 | ok | I8+I5+I7, VDD*Itot |
| FCO A0 (dB), no body effect | 62.04 | 60.42 | +1.62 dB | ok | Rout_up = gm4 ro4 (ro2 ro10 par.) = 1.51 M, Rout_dn = gm6 ro6 ro8 = 10.7 M, Rout = 1.32 M |
| FCO A0 (dB), gm+gmb | 62.04 | 61.97 | +0.07 dB | ok | Rout = 1.58 M |
| FCO UGF (Hz) | 115.9 M | 126.5 M | 0.916 | ok | gm1/(2 pi CL), gm1 = 795 uS; with CL+Cd4+Cd6 = 1.015 pF: 0.930 |
| FCO BW3dB (Hz) | 91.97 k | 120.6 k | 0.763 | ok | 1/(2 pi Rout CL) without gmb; with gmb Rout 1.58 M gives 101 k (ratio 0.91) |
| FCO PM .lstb (deg) | 80.24 | 82.5 / 79.6 | -2.3 / +0.7 deg | ok | fold pole (gm4+gmb4)/Cfold = 884 MHz only / plus mirror pole 2.25 GHz |
| FCO SR+ (V/us) | 102.8 | 100.2 | 1.026 | ok | IB/CL, IB = 100.2 uA |
| FCO SR- (V/us) | 96.6 | 100.2 | 0.964 | ok | |
| FCO SR+ vs Itail/CL (Eq 13.70) | 102.8 | 117.2 | 0.877 | ok | Itail = 117.2 uA; IB (100 uA) is the real limit because IB < Itail |
| FCO CMRR 1 kHz (dB) | 87.54 | 78.05 | +9.5 dB | n/a | formula needs a mismatch: 2 gm1 Rss / dgm with dgm/gm = 1 % gives 78.0 dB; the sim implies 0.34 %. Assumption-driven, not a real disagreement |
| FCO Idd (A) / P (W) | 282.0 uA / 338.4 uW | 282.0 uA / 338.4 uW | 1.000 | ok | 2*IB + bias network (82 uA); the book-only 2*IB gives 240 uW (ratio 1.41) |

Notes on the two weak rows:
- TSO CMRR: I re-ran tb_cmrr with the PMOS pair bulks tied to the tail (copy `pitfalls/TSO90/dut_bulk.inc`): CMRR goes from 93.7 to 103.4 dB. So the pair body effect (gmb/gm = 0.18) is the first-order reason the book formula (87.7) is 6 dB off; the formula without gmb is not a bound on the simulator. CMRR is therefore only a sanity range (80-100 dB), not a tight target.
- FCO CMRR and PSRR have no book formula (CMRR depends on assumed mismatch). A generator should not predict them tightly.

## 4. Pitfalls for an LLM testbench generator

Measured with modified deck copies (pitfalls/*). A0 values are dB at low frequency.

TSO90
1. Ibias pin. The ibias pin is the diode node of m8 and needs an ideal 20 uA sink to VSS (`ib ibias vss 20u`). If it is left floating (a 1 Gohm resistor to ground), the circuit still runs, all devices report "Saturation", but A0 = 40.6 dB and UGF = 14.6 kHz. With 10 uA the pair current halves: A0 86.96, UGF 25.1 MHz, PM 74.0 deg. Each DUT copy (cmrr: 2, psrr: 3) needs its own source; sharing one halves the bias (golden NOTES: 96.3 instead of 93.7 dB).
2. VCM is PMOS-input. VCM = VDD/2 = 0.6 V is only 20 mV from the sat edge 0.62 (A0 86.4, UGF 40.9 M, PM 82.9, which is +1.5 dB off golden); 0.7 V puts m5 in Linear (A0 86.4, UGF 37.0 M); 0.9 V gives m5 Linear, A0 80.7 dB and UGF 12.3 MHz; 0.1 V gives A0 32.9 dB and 0.0 V puts m1, m2, m6 in Linear (A0 -10.7 dB). The follower servo also forces Vout = VCM at DC, so VCM near the rails collapses m6/m7 headroom too. Choose 0.3-0.5 V.
3. Servo size. 1 kH/1 kF reads A0 78.3 dB at 10 Hz (1 Hz is worse; NOTES saw 59.7 dB). Use 1 MH/1 MF, read at 10 Hz or lower, or use `.lstb`.
4. Slew is Cc-limited, not CL-limited, for CL about Cc. SR = min(I5/Cc = 39.8, I7/(CL+Cc) = 40.8 V/us) coincide for CL = Cc = 1 pF. With CL = 5 pF the rising slew drops (peak 19.0 V/us, 20-80 value 12.2, book I7/(CL+Cc) = 13.6) while falling stays at 37 V/us (still I5/Cc); with CL = 10 pF the rising value is 9.4 peak / 7.3 (20-80), falling 34.3. A generator that uses SR = I_tail/CL gets 4x too high at CL = 5 pF and ignores that rising and falling differ. Also, the peak definition is sensitive to the first nanoseconds: window from=20 ns (the edge) returns the 53.7 V/us Cgd/Cc feedthrough spike (golden 36.5). Use a window starting about 2 ns after the edge, or state 20-80 %.
5. Step and ICMR. Follower step top must stay near/inside ICMR (golden 0.25->0.60). My 0.2->1.0 V step still gives SR+ 36.8 V/us because the follower happens to track to 0.998 V, but this is out of the 0.08-0.62 sat ICMR and not reliable. A step smaller than about 0.15-0.2 V never slews (50 mV step: 10.4 V/us, and any 20-80 measure with hard-coded levels fails).
6. Pin order `vinp vinn vout vdd vss ibias` (vinp first, m1 gate = vinn). A swapped order gives a positive-feedback follower.
7. PM: 82 deg (and 83 at ac_loop) is only the unity-gain follower. The Rz zero is LHP (Rz = 1.5 k > 1/gm6 = 0.77 k) so removing Rz changes PM; textbook p2 alone predicts 78.6, +3.5 deg difference is normal.
8. CMRR and PSRR: use 1 V AC on the source and Ad - A in dB, with separate copies; PSRR- at 100 kHz is 52.5 dB (not 85.9) because Cc couples VSS to the output, so quote the frequency.

FCO90
1. Input range up to VDD and above. The json icmr is [0.58, 1.2] and the follower sat-ICMR high is 1.547 V (above VDD, only informational per NOTES; practical top = VDD). But the follower servo also forces Vout = VCM, and the output swing is only 0.171-0.970 V, so the usable ac_loop VCM is about 0.58-0.85. Tested (A0 golden 62.04 at 0.75): VCM 0.6 gives 65.6 dB / UGF 112 M (no region flagged, but +3.5 dB), 0.5 gives mq11 Linear and 57.2 dB, 0.4 gives mq11 Linear and 39.0 dB, 0.9 gives mq4 Linear and 37.0 dB (output at 0.9 is within 70 mV of the swing limit), 1.2 gives mq4 and mq10 Linear and A0 = 0.85 dB, and 1.4 gives gain below 0 dB. An LLM choosing VCM = 0.6 or VDD/2 gets an op point that looks saturated but changes A0 by +3.5 dB.
2. Servo size. 1 kH servo: A0 13.4 dB (true 62.0), since Rout is 1.3-1.6 M and the L (63 kohm at 10 Hz) loads the output. 1 MH: 61.7 dB (about 0.3 dB low, UGF/PM unchanged). Use 1 GH/1 GF and start AC at or below 1 Hz (or `.lstb`).
3. Slew is IB/CL, not Itail/CL: 100.2 uA/1 pF = 100 V/us (measured 102.8 / 96.6) while Itail/CL = 117 V/us is 12-18 % high. With CL = 5 pF the peak scales correctly (21.0 / -20.4 V/us, golden/5 = 20.6). Step choice: 0.5<->0.9 V; a 0.2<->1.2 V step goes beyond the swing (Vout reaches 1.139 V, 0.287 V low) and returns 121 / -105 V/us, which is above the nominal value; 0.6<->0.8 gives 86 V/us (because the node does not fully slew over 0.2 V); 50 mV steps give 30 V/us (linear, not slewing). Overdrive minimum is about 0.11-0.16 V; use at least 0.3 V and stay inside 0.2-0.95 V.
4. No ibias pin. Single 20 uA ideal source inside the subckt (`ibias vdd vb0 20u`); the testbench must not add any. Pin order is `vdd vss vinn vinp vout` (vinn before vinp, different from TSO; vinp = Q1 gate); instance names `mq*` because `q*` is a BJT in HSPICE (this matters for `.op` extraction by name).
5. HSPICE region labels are unreliable for FCO (mq7/mq8/mq9/mq10 have only 60-70 mV margin and gds of 19-35 uS). A saturation check should also use |Vds| - |Vdsat| >= 50 mV and sanity-check gds.
6. PSRR: the CL must sit on AC ground, not VSS, or PSRR- drops to 41 dB at HF. CMRR in dB 87.5 is flat from 1 Hz to 1 MHz, which a generator should not try to derive from first principles (mismatch driven).
7. `.meas` that references another `.meas` is evaluated as failed in sweeps (NOTES item 7); use `find ... at=` of a node or E-source error nodes.
8. Gate leakage: 20 Mohm resistors in dc_transfer give a 10 mV offset; keep 2 Mohm.

## Summary
- Reproduction: 21/21 decks run; all golden metrics identical.
- Operating points sane; stimuli (CMRR, PSRR, PM, servo, slew) correctly defined.
- Textbook: all rows ok except the three noted; CMRR TSO off by 6 dB (explained by body effect, confirmed by an experiment: 103.4 dB with bulk tied to tail), FCO CMRR is mismatch-assumption driven and has no meaningful book value; TSO PSRR+ 3.7 dB (second-stage formula only).
