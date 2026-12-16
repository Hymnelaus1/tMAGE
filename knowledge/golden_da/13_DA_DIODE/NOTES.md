# 13_DA_DIODE - da_diode (NMOS differential pair with diode-connected PMOS loads, single-ended output) golden notes

**Status:** `golden_candidate` (every deck runs, no saturation violation in any `EXPECT_SAT` deck; book-check: 18 rows, 15 agree, 2 explainable, 1 disagree, 0 not_covered). `accepted_golden` needs a human review.
**Book coverage:** Razavi 10.4 (Eq 10.164, diode-connected loads), 7.2.3, Sedra 9.1.5.

## DUT and bias
- `dut.inc`: `.subckt da_diode vbias vdd vinn vinp vout vss`. NMOS pair m0/m6, NMOS tail m2, diode-connected PMOS loads m5 (dummy side) and m4 (output side); the output is the shared drain/gate/drain node of m6/m4.
- Bias: VDD 1.2 V, VSS 0, 25 C, CL 1 pF; vbias = 0.5 V (ideal DC sources); VCM = 0.78 V = ICMR midpoint (0.6-0.96 V).
- Sizing: hand-sized for Vov of about 0.1-0.2 V at about 64 uA tail current, L >= 0.3 um, then frozen (sizing and optimisation are outside tMAGE). Ideal elements: bias sources, CL, input sources, the servo L/C.
- Every `EXPECT_SAT` deck was checked: all listed MOSFETs have region Saturation and |Vds| >= |Vdsat|.

## Which operating point each open-loop number refers to (finding G2)
- Primary open-loop numbers (`tb_ac_loop`, `tb_cmrr`, `tb_psrr`): **balanced point (vid = 0 DC, no servo; vout set by the load)**: the amplifier is gain-limited enough that the balanced operating point is reproducible; a servo is not needed.
- `tb_ac_loop_alt.sp` repeats Ad at the **DC servo point**: 4.36 dB vs 4.50 dB at the primary point (difference 0.13 dB).
- `tb_stb` (follower) loop gain 4.68 dB is the open-loop gain at the follower point (vout = vin): it need not equal either number above.

## Golden metrics (VCM 0.78 V)
Ad 4.50 dB (1.678 V/V) - BW_3dB 21.8 MHz - UGF 29.4 MHz - PM 125.6 deg (.lstb follower, primary), 126.5 deg (open loop, beta = 1) - Acm -30.81 dB - CMRR 35.31 dB (10 Hz; 1 MHz 35.31 dB) - Avdd -0.00 dB, PSRR+ 4.50 dB - SR+ 19.3 V/us / SR- 29.5 V/us (max dV/dt; 20-80 %: 8.4 / 12.6) - 1 % settling 19.14 ns - Vos(follower) -0.09386 V - P 77.3 uW (Itail 64.5 uA) - gate area 5.26 um^2 - Vout(balanced) 0.5195 V - follower saturation range 0.62-0.78 V.

## Definition notes (against naive / LLM setups)
1. VCM is the ICMR midpoint (0.78 V), not 0.6 V by habit.
2. Ad: +-0.5 V AC (Vid = 1 V), one single-ended output; `vdb(vout)` = Ad at 10 Hz.
3. CMRR = Ad - Acm in ONE deck with a twin DUT; PSRR likewise (supply AC 1 on xi0 only).
4. PM: primary is the `.lstb` follower (probe vout -> vinn); the open-loop beta = 1 phase is also stored.
5. SR: primary = max |dVout/dt| (1 fF derivative sensor); 20-80 % uses the measured plateau levels. The follower step is 0.64-0.78 V, inside the follower saturation range, so SR here is the large-signal slope of a step that fits the class, not necessarily Itail/CL (see book-check).
6. Vos: systematic follower offset Vout - Vin (no mismatch in the model).
7. Area: sum of W*L*m of the MOSFETs from the netlist (resistors are ideal and not counted).

## Book-check (18 rows: 15 agree, 2 explainable, 1 disagree, 0 not_covered)
- `acm_10hz_db` [explainable_deviation]: formula -29.093 vs sim -30.812 (+1.72 dB). gm_load=136.8 uS, Rss=103.1 kOhm | exact CM half-circuit: Acm = -gm (1/gm_load)/(1 + 2 (gm+gmb) Rss); the book form drops the body-effect term gmb -> corrected prediction -30.737 vs sim -30.812
- `cmrr_10hz_db` [explainable_deviation]: formula 33.591 vs sim 35.311 (-1.72 dB). Ad(formula)=4.50 dB at the tb_ac_loop op | exact CM half-circuit: Acm = -gm (1/gm_load)/(1 + 2 (gm+gmb) Rss); the book form drops the body-effect term gmb -> corrected prediction 35.236 vs sim 35.311
- `sr_neg_vus` [disagree]: formula 48.233 vs sim 29.49 (+63.6 %). same inputs as sr_pos_vus

## Known limits / risks
- TT corner, 25 C only; no mismatch or Monte Carlo (SAED90 has no mismatch model here).
- Hand sizing: not optimised, frozen.
- Only the positive supply is ripple-tested; no noise deck for this class.
- Settling and SR decks are single large-signal runs; max dV/dt can include dynamic overshoot of the mirror/gate currents.
- No UGF/PM issue: the loop gain is low; PM above 90 deg only reflects a first-order loop with a few dB of gain.
