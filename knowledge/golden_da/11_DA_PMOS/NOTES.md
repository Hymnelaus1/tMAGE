# 11_DA_PMOS - da_pmos (PMOS-input 5T differential amplifier (NMOS current-mirror load)) golden notes

**Status:** `golden_candidate` (every deck runs, no saturation violation in any `EXPECT_SAT` deck; book-check: 18 rows, 13 agree, 2 explainable, 1 disagree, 2 not_covered). `accepted_golden` needs a human review.
**Book coverage:** Sedra 9.5 (Fig 9.19, device types swapped), Razavi 10.6.

## DUT and bias
- `dut.inc`: `.subckt da_pmos vbias vdd vinn vinp vout vss`. PMOS pair m0/m6, PMOS tail m2 from VDD, NMOS mirror m5 (diode) / m4 to VSS; the output is the drain of m6/m4. vinp is the non-inverting input (m0, diode side), vinn the inverting input (m6, output side).
- Bias: VDD 1.2 V, VSS 0, 25 C, CL 1 pF; vbias = 0.8 V (ideal DC sources); VCM = 0.4 V = ICMR midpoint (0.18-0.62 V).
- Sizing: hand-sized for Vov of about 0.1-0.2 V at about 51 uA tail current, L >= 0.3 um, then frozen (sizing and optimisation are outside tMAGE). Ideal elements: bias sources, CL, input sources, the servo L/C.
- Every `EXPECT_SAT` deck was checked: all listed MOSFETs have region Saturation and |Vds| >= |Vdsat|.

## Which operating point each open-loop number refers to (finding G2)
- Primary open-loop numbers (`tb_ac_loop`, `tb_cmrr`, `tb_psrr`): **balanced point (vid = 0 DC, no servo; vout set by the load)**: the amplifier is gain-limited enough that the balanced operating point is reproducible; a servo is not needed.
- `tb_ac_loop_alt.sp` repeats Ad at the **DC servo point**: 38.25 dB vs 37.54 dB at the primary point (difference 0.71 dB).
- `tb_stb` (follower) loop gain 38.26 dB is the open-loop gain at the follower point (vout = vin): it need not equal either number above.

## Golden metrics (VCM 0.4 V)
Ad 37.54 dB (75.33 V/V) - BW_3dB 629 kHz - UGF 47.4 MHz - PM 88.9 deg (.lstb follower, primary), 89.1 deg (open loop, beta = 1) - Acm -42.47 dB - CMRR 80.01 dB (10 Hz; 1 MHz 80.00 dB) - Avdd -0.06 dB, PSRR+ 37.60 dB - SR+ 48.4 V/us / SR- 68.4 V/us (max dV/dt; 20-80 %: 37.4 / 36.5) - 1 % settling 16.95 ns - Vos(follower) 1.33 mV - P 61.5 uW (Itail 51.2 uA) - gate area 11.60 um^2 - Vout(balanced) 0.5079 V - follower saturation range 0.18-0.62 V.

## Definition notes (against naive / LLM setups)
1. VCM is the ICMR midpoint (0.4 V), not 0.6 V by habit.
2. Ad: +-0.5 V AC (Vid = 1 V), one single-ended output; `vdb(vout)` = Ad at 10 Hz.
3. CMRR = Ad - Acm in ONE deck with a twin DUT; PSRR likewise (supply AC 1 on xi0 only).
4. PM: primary is the `.lstb` follower (probe vout -> vinn); the open-loop beta = 1 phase is also stored.
5. SR: primary = max |dVout/dt| (1 fF derivative sensor); 20-80 % uses the measured plateau levels. The follower step is 0.22-0.58 V, inside the follower saturation range, so SR here is the large-signal slope of a step that fits the class, not necessarily Itail/CL (see book-check).
6. Vos: systematic follower offset Vout - Vin (no mismatch in the model).
7. Area: sum of W*L*m of the MOSFETs from the netlist (resistors are ideal and not counted).

## Book-check (18 rows: 13 agree, 2 explainable, 1 disagree, 2 not_covered)
- `acm_10hz_db` [explainable_deviation]: formula -40.374 vs sim -42.474 (+2.10 dB). gm3=gm(m5)=307.1 uS, Rss=170.0 kOhm | Eq 9.137 neglects the body effect: the pair also draws gmb*vs, so the CM transconductance is reduced by gm/(gm+gmb)=0.848 (-1.43 dB) -> corrected prediction -41.807 vs sim -42.474
- `cmrr_10hz_db` [explainable_deviation]: formula 77.932 vs sim 80.014 (-2.08 dB). Ad(formula)=37.56 dB at the tb_ac_loop op | Eq 9.137 neglects the body effect: the pair also draws gmb*vs, so the CM transconductance is reduced by gm/(gm+gmb)=0.848 (-1.43 dB) -> corrected prediction 79.365 vs sim 80.014
- `avdd_10hz_db` [not_covered]: formula -0.087217 vs sim -0.061496 (-0.03 dB). nodal solve -0.087 dB
- `psrr_10hz_db` [not_covered]: formula 37.645 vs sim 37.601 (+0.04 dB). built from nodal Avdd
- `sr_neg_vus` [disagree]: formula 51.501 vs sim 68.398 (-24.7 %). same inputs as sr_pos_vus

## Known limits / risks
- TT corner, 25 C only; no mismatch or Monte Carlo (SAED90 has no mismatch model here).
- Hand sizing: not optimised, frozen.
- Only the positive supply is ripple-tested; no noise deck for this class.
- Settling and SR decks are single large-signal runs; max dV/dt can include dynamic overshoot of the mirror/gate currents.
