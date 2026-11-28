# 15_DA_DEGEN - da_degen (5T differential amplifier with resistor source degeneration) golden notes

**Status:** `golden_candidate` (every deck runs, no saturation violation in any `EXPECT_SAT` deck; book-check: 18 rows, 14 agree, 2 explainable, 2 disagree, 0 not_covered). `accepted_golden` needs a human review.
**Book coverage:** Sedra 7.3.4, 8.4.2, 9.1.4, 9.5; Razavi 7.2.4, 10.6.

## DUT and bias
- `dut.inc`: `.subckt da_degen vbias vdd vinn vinp vout vss`. NMOS pair m0/m6 with a resistor in each source (r0/r1 to the tail node), NMOS tail m2, PMOS mirror m5 (diode) / m4; the output is the drain of m6/m4. vinp is the diode side.
- Bias: VDD 1.2 V, VSS 0, 25 C, CL 1 pF; vbias = 0.5 V (ideal DC sources); VCM = 0.96 V = ICMR midpoint (0.71-1.2 V; the upper end is the 1.2 V sweep limit, not a device limit).
- Sizing: hand-sized for Vov of about 0.1-0.2 V at about 65 uA tail current, L >= 0.3 um, then frozen (sizing and optimisation are outside tMAGE). Ideal elements: bias sources, CL, input sources, the servo L/C, resistors.
- Every `EXPECT_SAT` deck was checked: all listed MOSFETs have region Saturation and |Vds| >= |Vdsat|.

## Which operating point each open-loop number refers to (finding G2)
- Primary open-loop numbers (`tb_ac_loop`, `tb_cmrr`, `tb_psrr`): **balanced point (vid = 0 DC, no servo; vout set by the load)**: the amplifier is gain-limited enough that the balanced operating point is reproducible; a servo is not needed.
- `tb_ac_loop_alt.sp` repeats Ad at the **DC servo point**: 25.43 dB vs 32.62 dB at the primary point (difference 7.19 dB).
- `tb_stb` (follower) loop gain 25.43 dB is the open-loop gain at the follower point (vout = vin): it need not equal either number above.

## Golden metrics (VCM 0.96 V)
Ad 32.62 dB (42.74 V/V) - BW_3dB 638 kHz - UGF 27.3 MHz - PM 91.8 deg (.lstb follower, primary), 90.1 deg (open loop, beta = 1) - Acm -41.75 dB - CMRR 74.36 dB (10 Hz; 1 MHz 74.30 dB) - Avdd -0.00 dB, PSRR+ 32.62 dB - SR+ 39.4 V/us / SR- 37.5 V/us (max dV/dt; 20-80 %: 19.7 / 19.1) - 1 % settling 25.33 ns - Vos(follower) -5.42 mV - P 77.9 uW (Itail 64.9 uA) - gate area 7.56 um^2 - Vout(balanced) 0.78 V - follower saturation range 0.71-1.04 V.

## Definition notes (against naive / LLM setups)
1. VCM is the ICMR midpoint (0.96 V), not 0.6 V by habit.
2. Ad: +-0.5 V AC (Vid = 1 V), one single-ended output; `vdb(vout)` = Ad at 10 Hz.
3. CMRR = Ad - Acm in ONE deck with a twin DUT; PSRR likewise (supply AC 1 on xi0 only).
4. PM: primary is the `.lstb` follower (probe vout -> vinn); the open-loop beta = 1 phase is also stored.
5. SR: primary = max |dVout/dt| (1 fF derivative sensor); 20-80 % uses the measured plateau levels. The follower step is 0.74-1.0 V, inside the follower saturation range, so SR here is the large-signal slope of a step that fits the class, not necessarily Itail/CL (see book-check).
6. Vos: systematic follower offset Vout - Vin (no mismatch in the model).
7. Area: sum of W*L*m of the MOSFETs from the netlist (resistors are ideal and not counted).

## Book-check (18 rows: 14 agree, 2 explainable, 2 disagree, 0 not_covered)
- `acm_10hz_db` [explainable_deviation]: formula -39.982 vs sim -41.746 (+1.76 dB). gm3=gm(m5)=352.9 uS, Rss=139.9 kOhm | Eq 9.137 neglects the body effect: the pair also draws gmb*vs, so the CM transconductance is reduced by gm/(gm+gmb)=0.833 (-1.59 dB) -> corrected prediction -41.568 vs sim -41.746
- `sr_pos_vus` [disagree]: formula 45.893 vs sim 39.352 (+16.6 %). Itail(idle)=61.5 uA, Vov(pair)=0.314 V, Ctot=1010.6 fF, input step 0.260 V; Itail/Ctot alone would give 60.8 V/us
- `sr_neg_vus` [disagree]: formula 45.893 vs sim 37.465 (+22.5 %). same inputs as sr_pos_vus
- `vos_follower_v` [explainable_deviation]: formula -0.0081523 vs sim -0.0054212 (-50.4 %). Vout(balanced)=0.7800 V, Vin=0.960 V, loop gain at the follower point 21.1 (balanced Ad 46.6) | the gain changes along the Vout trajectory from the balanced output to Vin; using the mean of the two end-point gains -> corrected prediction -0.0051626 vs sim -0.0054212

## Known limits / risks
- TT corner, 25 C only; no mismatch or Monte Carlo (SAED90 has no mismatch model here).
- Hand sizing: not optimised, frozen.
- Only the positive supply is ripple-tested; no noise deck for this class.
- Settling and SR decks are single large-signal runs; max dV/dt can include dynamic overshoot of the mirror/gate currents.
