# 14_DA_CASC - da_casc (Telescopic cascode differential amplifier, single-ended output (cascoded PMOS mirror load)) golden notes

**Status:** `golden_candidate` (every deck runs, no saturation violation in any `EXPECT_SAT` deck; book-check: 17 rows, 10 agree, 0 explainable, 3 disagree, 4 not_covered). `accepted_golden` needs a human review.
**Book coverage:** Sedra 9.1.6 (Fig 9.13), 8.5; Razavi 10.4 (Fig 10.41).

## DUT and bias
- `dut.inc`: `.subckt da_casc vbias vbn vbp vdd vinn vinp vout vss`. NMOS pair m0/m6, NMOS cascodes m1/m7 (gates vbn), PMOS cascodes m3/m8 (gates vbp) on the PMOS mirror m4/m5; the mirror gates are the drain of m3 (wide-swing cascode mirror). Three bias pins: vbias (tail), vbn, vbp.
- Bias: VDD 1.2 V, VSS 0, 25 C, CL 1 pF; vbias = 0.5 V, vbn = 1.1 V, vbp = 0.61 V (ideal DC sources); VCM = 0.79 V = ICMR midpoint (0.6-0.98 V).
- Sizing: hand-sized for Vov of about 0.1-0.2 V at about 65 uA tail current, L >= 0.3 um, then frozen (sizing and optimisation are outside tMAGE). Ideal elements: bias sources, CL, input sources, the servo L/C.
- Every `EXPECT_SAT` deck was checked: all listed MOSFETs have region Saturation and |Vds| >= |Vdsat|.

## Which operating point each open-loop number refers to (finding G2)
- Primary open-loop numbers (`tb_ac_loop`, `tb_cmrr`, `tb_psrr`): **DC servo point (L = C = 1 G; vout = vcm)**: the output is high-impedance, so the DC loop is closed with the 1 G servo and all gains are read around vout = vcm.
- `tb_ac_loop_alt.sp` repeats Ad at the **balanced point**: 62.78 dB vs 66.31 dB at the primary point (difference 3.53 dB).
- `tb_stb` (follower) loop gain 66.16 dB is the open-loop gain at the follower point (vout = vin): it need not equal either number above.

## Golden metrics (VCM 0.79 V)
Ad 66.31 dB (2067 V/V) - BW_3dB 35.3 kHz - UGF 71.3 MHz - PM 77.4 deg (.lstb follower, primary), 77.2 deg (open loop, beta = 1) - Acm -32.82 dB - CMRR 99.12 dB (10 Hz; 1 MHz 86.52 dB) - Avdd -1.51 dB, PSRR+ 67.82 dB - SR+ 50.6 V/us / SR- 46.0 V/us (max dV/dt; 20-80 %: 40.7 / 40.5) - 1 % settling 8.52 ns - Vos(follower) 0.0155 mV - P 77.4 uW (Itail 64.5 uA) - gate area 52.56 um^2 - Vout(balanced) 0.8182 V - follower saturation range 0.64-0.88 V.

## Definition notes (against naive / LLM setups)
1. VCM is the ICMR midpoint (0.79 V), not 0.6 V by habit.
2. Ad: +-0.5 V AC (Vid = 1 V), one single-ended output; `vdb(vout)` = Ad at 10 Hz.
3. CMRR = Ad - Acm in ONE deck with a twin DUT; PSRR likewise (supply AC 1 on xi0 only).
4. PM: primary is the `.lstb` follower (probe vout -> vinn); the open-loop beta = 1 phase is also stored.
5. SR: primary = max |dVout/dt| (1 fF derivative sensor); 20-80 % uses the measured plateau levels. The follower step is 0.66-0.86 V, inside the follower saturation range, so SR here is the large-signal slope of a step that fits the class, not necessarily Itail/CL (see book-check).
6. Vos: systematic follower offset Vout - Vin (no mismatch in the model).
7. Area: sum of W*L*m of the MOSFETs from the netlist (resistors are ideal and not counted).

## Book-check (17 rows: 10 agree, 0 explainable, 3 disagree, 4 not_covered)
- `acm_10hz_db` [not_covered]: formula -32.92 vs sim -32.817 (-0.10 dB). nodal solve gives -32.92 dB
- `cmrr_10hz_db` [not_covered]: formula 99.317 vs sim 99.122 (+0.19 dB). built from the nodal Acm
- `avdd_10hz_db` [not_covered]: formula -1.5174 vs sim -1.5139 (-0.00 dB). nodal solve -1.517 dB
- `psrr_10hz_db` [not_covered]: formula 67.914 vs sim 67.819 (+0.10 dB). built from nodal Avdd
- `sr_pos_vus` [disagree]: formula 61.069 vs sim 50.594 (+20.7 %). Itail(idle)=62.7 uA, Vov(pair)=0.132 V, Ctot=1026.5 fF, input step 0.200 V; Itail/Ctot alone would give 61.1 V/us
- `sr_neg_vus` [disagree]: formula 61.069 vs sim 46.029 (+32.7 %). same inputs as sr_pos_vus
- `ts_rise_s` [disagree]: formula 9.9402e-09 vs sim 8.5207e-09 (+16.7 %). follower f3dB=3.529e+04 Hz, A_loop=2.09e+03, tau=2.16 ns, tail-limited slew ignored | adds the slew limit (SR from the row above) to the linear response (Sedra 2.8.3: slewing then exponential) -> corrected prediction 1.012e-08 vs sim 8.5207e-09

## Known limits / risks
- TT corner, 25 C only; no mismatch or Monte Carlo (SAED90 has no mismatch model here).
- Hand sizing: not optimised, frozen.
- Only the positive supply is ripple-tested; no noise deck for this class.
- Settling and SR decks are single large-signal runs; max dV/dt can include dynamic overshoot of the mirror/gate currents.
- Cascode bias pins vbn/vbp are ideal DC voltages; the balanced no-servo point is not used as primary because of the very high gain.
