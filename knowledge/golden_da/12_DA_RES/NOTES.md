# 12_DA_RES - da_res (NMOS differential pair with resistor loads, single-ended output) golden notes

**Status:** `golden_candidate` (every deck runs, no saturation violation in any `EXPECT_SAT` deck; book-check: 18 rows, 15 agree, 2 explainable, 1 disagree, 0 not_covered). `accepted_golden` needs a human review.
**Book coverage:** Razavi 10.3 (resistive-load pair), Sedra 9.1.3-9.1.4, 9.3 (Eq 9.74, 9.89-9.90).

## DUT and bias
- `dut.inc`: `.subckt da_res vbias vdd vinn vinp vout vss`. NMOS pair m0/m6, NMOS tail m2, ideal resistors r0 (dummy side) and r1 (output side) to VDD; the output is the drain of m6 (vinn side). vout/(vinp-vinn) is positive, so vout -> vinn is negative feedback.
- Bias: VDD 1.2 V, VSS 0, 25 C, CL 1 pF; vbias = 0.5 V (ideal DC sources); VCM = 0.9 V = ICMR midpoint (0.6-1.2 V; the upper end is the 1.2 V sweep limit, not a device limit).
- Sizing: hand-sized for Vov of about 0.1-0.2 V at about 65 uA tail current, L >= 0.3 um, then frozen (sizing and optimisation are outside tMAGE). Ideal elements: bias sources, CL, input sources, the servo L/C, resistors.
- Every `EXPECT_SAT` deck was checked: all listed MOSFETs have region Saturation and |Vds| >= |Vdsat|.

## Which operating point each open-loop number refers to (finding G2)
- Primary open-loop numbers (`tb_ac_loop`, `tb_cmrr`, `tb_psrr`): **balanced point (vid = 0 DC, no servo; vout set by the load)**: the amplifier is gain-limited enough that the balanced operating point is reproducible; a servo is not needed.
- `tb_ac_loop_alt.sp` repeats Ad at the **DC servo point**: 9.24 dB vs 9.56 dB at the primary point (difference 0.31 dB).
- `tb_stb` (follower) loop gain 9.30 dB is the open-loop gain at the follower point (vout = vin): it need not equal either number above.

## Golden metrics (VCM 0.9 V)
Ad 9.56 dB (3.005 V/V) - BW_3dB 12.4 MHz - UGF 35.2 MHz - PM 109.9 deg (.lstb follower, primary), 109.4 deg (open loop, beta = 1) - Acm -29.79 dB - CMRR 39.35 dB (10 Hz; 1 MHz 39.35 dB) - Avdd -0.00 dB, PSRR+ 9.56 dB - SR+ 43.2 V/us / SR- 48.9 V/us (max dV/dt; 20-80 %: 21.7 / 26.2) - 1 % settling 21.04 ns - Vos(follower) -0.03104 V - P 78.2 uW (Itail 65.2 uA) - gate area 2.76 um^2 - Vout(balanced) 0.7762 V - follower saturation range 0.56-1.04 V.

## Definition notes (against naive / LLM setups)
1. VCM is the ICMR midpoint (0.9 V), not 0.6 V by habit.
2. Ad: +-0.5 V AC (Vid = 1 V), one single-ended output; `vdb(vout)` = Ad at 10 Hz.
3. CMRR = Ad - Acm in ONE deck with a twin DUT; PSRR likewise (supply AC 1 on xi0 only).
4. PM: primary is the `.lstb` follower (probe vout -> vinn); the open-loop beta = 1 phase is also stored.
5. SR: primary = max |dVout/dt| (1 fF derivative sensor); 20-80 % uses the measured plateau levels. The follower step is 0.62-1.0 V, inside the follower saturation range, so SR here is the large-signal slope of a step that fits the class, not necessarily Itail/CL (see book-check).
6. Vos: systematic follower offset Vout - Vin (no mismatch in the model).
7. Area: sum of W*L*m of the MOSFETs from the netlist (resistors are ideal and not counted).

## Book-check (18 rows: 15 agree, 2 explainable, 1 disagree, 0 not_covered)
- `acm_10hz_db` [explainable_deviation]: formula -28.144 vs sim -29.793 (+1.65 dB). RD=13 kOhm, Rss=165.0 kOhm, gm=479.1 uS | exact CM half-circuit: Acm = -gm (RD||ro)/(1 + 2 (gm+gmb) Rss); the book form drops the body-effect term gmb and ro -> corrected prediction -30.055 vs sim -29.793
- `cmrr_10hz_db` [explainable_deviation]: formula 37.701 vs sim 39.349 (-1.65 dB). Ad(formula)=9.56 dB at the tb_ac_loop op | exact CM half-circuit: Acm = -gm (RD||ro)/(1 + 2 (gm+gmb) Rss); the book form drops the body-effect term gmb and ro -> corrected prediction 39.612 vs sim 39.349
- `ts_rise_s` [disagree]: formula 1.4872e-08 vs sim 2.1043e-08 (-29.3 %). follower f3dB=1.253e+07 Hz, A_loop=2.93, tau=3.23 ns, tail-limited slew ignored | adds the slew limit (SR from the row above) to the linear response (Sedra 2.8.3: slewing then exponential) -> corrected prediction 1.596e-08 vs sim 2.1043e-08

## Known limits / risks
- TT corner, 25 C only; no mismatch or Monte Carlo (SAED90 has no mismatch model here).
- Hand sizing: not optimised, frozen.
- Only the positive supply is ripple-tested; no noise deck for this class.
- Settling and SR decks are single large-signal runs; max dV/dt can include dynamic overshoot of the mirror/gate currents.
