# Answer pool: sources behind the tMAGE rules and constants

Date: 2026-12-18. Scope: rules in docs/60 sec 3, engine/guards.py, engine/topo.py, engine/timescale.py. Machine copy: answer_pool.json (same rows).

Page convention: pages are printed page numbers. `~` = derived from the nearest page headers of the OCR text (+-1). 'page not verified' is stated where I could not check. Quotes are shortened, OCR noise cleaned; they are not copied character for character from the OCR.

Sources used:
- Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt)
- Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt)
- Sansen, Analog Design Essentials (Springer 2006) (PDF in ~/Downloads; printed page = page header)
- Baker, CMOS Circuit Design, Layout and Simulation 3e (~/Downloads PDF)
- TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params)
- TI Green, Op Amp Stability Part 2 (docs/ti_green_opamp_stability_spice)
- Tian et al, IEEE Circuits & Devices Jan 2001 (docs/tian_cd2001_small_signal_stability)
- TI SBOA626 (docs/ti_sboa626_stability)
- TI SLYT858 (docs/ti_slyt858_stability)
- TI SLOA035D Amplifiers and Bits (docs/ti_sloa035_opamp_selection) (new download)
- TI 'Understanding Op Amp Parameters' SLOD006A ch 11 (docs/ti_e2e_understanding_opamp_params, new download; same text as SLOA011B, not cited separately)
- Sabry, Omran, Dessouky, Microelectronics Journal 75 (2018) 87-96 (~/Downloads/Systematic_design_and_optimization_of_op.pdf)

ADI MT-0xx: attempts to analog.com failed (timeout, 3 tries); ADI is not used (a search snippet about MT-046 was not verified, not cited).

## Rule 1. Slew rate definition, test circuit, step size, per-edge SR, window

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| SR = max output-voltage rate, positive or negative (per-edge) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 5.2, p.193, Eq 5.2-36 | Slew rate (SR) is defined as the maximum output-voltage rate, either positive or negative. | agrees |
| SR is a large-signal, current-limited effect; feedback does not change it during slewing | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 9.6.1, ~p.682, Eq 9.127 | the slew rate of the amplifier is the same whether feedback is applied or not. | agrees |
| SR is measured in a unity-gain follower with the load connected; unity gain is the worst case | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.317, Fig 6.6-14 | The output loading of the op amp should be present during the settling-time and slew-rate measurements. | agrees |
| Unity-gain configuration is the worst case for SR and stability | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.317 | The unity-gain configuration places the severest requirements on stability and slew rate | agrees |
| Datasheet SR is specified at gain 1 | TI SLOA035D Amplifiers and Bits (docs/ti_sloa035_opamp_selection) | Sec 5, pdf p.9 | The slew rate specified for an operational amplifier is the maximum SR it will pass and is generally specified with a gain of 1. | agrees |
| Step must be large enough to slew; small step (<0.5 V) gives linear response only | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.317 | If the input step is sufficiently small (<0.5 V), the output should not slew and the transient response will be a linear response. | agrees |
| SR and settling should be measured separately (different step sizes) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.317 | For best accuracy, the slew rate and settling time should be measured separately. | qualifies (engine measures SR and tracking on one pulse; settling not graded there) |
| Full slew needs an input error larger than a few Vov; MOS input needs 1-3 V error in op-amp examples | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.13, p.17 | This can be as high as 1 V to 3 V for a JFET or MOSFET input. | agrees |
| Slope measured during the rise or fall of the output; per-edge slopes differ (positive vs negative SR) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.317; example p.~322 | slew rate is determined from the slope of the output waveform during the rise or fall of the output. | agrees |
| Steepest slope of the output defines SR (supports peak dV/dt) | Sansen, Analog Design Essentials (Springer 2006) | Ch 6, p.202 | This SR limits the steepest possible slope at the output of the opamp. | agrees |
| Formal SR definition is an AVERAGE rate over the step (not a peak derivative) | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Terminology table, pdf p.23 | The average time rate of change of the closed-loop amplifier output voltage for a step-signal input. | qualifies (engine uses peak dV/dt inside a 20-80 % window; no book defines this window) |
| Rise time is defined 10 %-90 % (a different quantity from SR) | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Terminology table, pdf p.23 | The time required for an output voltage step to change from 10% to 90% of its final value. | qualifies (engine window is 20-80 %) |

Gaps:
- 20-80 % window and peak-derivative measure (no book/vendor defines it; IEEE-style definition is average rate; TI lists 10-90 % for rise time)
- Rule 'SR = min(rise,fall)': only implied by per-edge limits (Allen Ex 6.6-1), not stated as a rule

## Rule 2. Slew limits per topology

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| 5T / single-stage diff pair: SR = I_ss / C, C = total capacitance at the output node | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 5.2, p.193, Eq 5.2-36 | where C is the total capacitance connected to the output node. | agrees |
| Diff pair SR = Iss/CL, when one input device turns off all of Iss charges C_L | Baker, CMOS Circuit Design, Layout and Simulation 3e (~/Downloads PDF) | Sec 22.1.6, p.727, Eq 22.34 | when either M1 or M2 turns off, the total current available to charge a load capacitance is Iss. | agrees |
| Two-stage Miller: SR = I5/Cc (first-stage tail current into Cc) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.3, p.270, Eq 6.3-1 | Slew rate SR = I5/Cc (equation only; text quote page not verified) | agrees |
| Two-stage Miller: SR = 2 I1 / C (tail current over compensation cap) | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 9.6.1, ~p.682, Eq 9.127 | Eq 9.127: dVo/dt = 2I1/C (text; I_tail = 2 I1) | agrees |
| Two-stage: internal SR (tail/Cc) vs external SR (output stage/CL); the smaller limits; must be verified | Sansen, Analog Design Essentials (Springer 2006) | Ch 6, p.204 | Normally, it is the internal Slew Rate which establishes the limit. However, it can also be the external Slew Rate. | agrees (supports min of two terms) |
| Negative slew of a two-stage can be load-limited: output-stage current minus the current taken by Cc | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6 Ex 6.6-1, ~p.322 (page not verified) | the current remaining to discharge the load capacitor is 95 uA minus 20 uA or 70 uA. | qualifies (engine uses I_out/C_out,tot with Cc inside C_out,tot; the KCL form is I_out - I_Cc over C_L) |
| Telescopic cascode: SR+ = I_tail/C_L and SR- = -I_tail/C_L (KCL example) | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 9.6.4, Ex, ~p.687-688, Eq 9.143 | Hence, the negative slew rate is the opposite of the value in (9.143) | agrees |
| Single-stage telescopic AND folded cascode: max output current equals the tail current | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 9.6.4, ~p.687 | The maximum output current is equal to the tail current in these op amps. | qualifies (engine uses min(I_tail, I_fold) and per-edge fold balance; Gray gives tail only, which is the same when fold >= tail) |
| Folded cascode per-edge limit I_foldB - max(0, I_foldA - I_tail)  (engine cites Sedra 13.2.5) | Sedra, Microelectronic Circuits (not available locally) | not verified | no source found locally | no source found |
| Total output-node capacitance with feedback broken (loop open during slewing) = C_L + all loading | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 9.6.4, ~p.688, Eq 9.144 | With the feedback loop broken, the total capacitance seen from the output to ground is | agrees (supports C_out,tot from captab rather than C_L alone) |

Gaps:
- Folded-cascode per-edge fold current balance (Sedra 13.2.5 not available locally)
- Two-stage min(I_tail/Cc, I_out/(C_L+Cc)) as a single formula: only the two terms and the KCL form are sourced

## Rule 3. Settling time

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| Settling time = time to stay within a tolerance of the final value for a step | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.17, p.21 | time required for the output voltage to settle to within a specified percentage of the final value given a step input. | agrees |
| Tolerance 'a few tenths of a percent' for sampled-data circuits | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.1, p.248-249, Fig 6.1-7 | settled to within a few tenths of a percent of its final value | agrees (SETTLE_TOL=0.1 %) |
| 0.1 % settling of a first-order response needs ln(1000) = 6.9 time constants | Sansen, Analog Design Essentials (Springer 2006) | Ch 5-6, p.163 and p.204-205 | For settling within 0.1%, we need to wait ln(1000) or 6.9 time constants. | agrees (N_SETTLE = ln(1/tol)) |
| Settling after slew: total = slew time + ~7 tau; small-signal settling comes from poles/zeros | Sansen, Analog Design Essentials (Springer 2006) | Ch 6, p.205 | The maximum settling time is obtained by addition of the time required to slew ... to the 7 time constants | agrees (engine PW = t_slew + N_SETTLE*tau) |
| Settling is small-signal, SR is large-signal; do not confuse them | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.1, ~p.248 | This is not to be confused with slew rate, which is a large-signal phenomenon. | agrees |
| Settling time is determined by SPICE simulation, closed-loop, with the real load | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 6.1, p.416 | The settling time is usually determined by SPICE simulations. | agrees |
| Settling of the op-amp: finite-bandwidth part is first-order exponential 1/(beta*GBW) | Baker, CMOS Circuit Design, Layout and Simulation 3e (~/Downloads PDF) | Sec 25.3, p.852 | Op-Amp Settling Time ... limitations due to op-amp finite bandwidth (Eq 25.30-25.32) | agrees (tau = 1/(2 pi UGF) for beta=1) |
| Small-step (<0.5 V) unity-gain step gives settling; links to PM (Appendix C) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.317 | The settling time can easily be measured. | agrees |
| Output tracking within 30 mV of both levels (engine check) | - | - | no source found | no source found |

Gaps:
- 30 mV tracking check
- Pulse delay/edge/step ratios (TD_FRAC, EDGE_RATIO, N_STEP): engine already marks no source
- ADI MT-046 (settling) not downloaded (site unreachable)

## Rule 4. Open-loop gain / UGF / PM with DC point held

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| Open-loop measurement with the DC point held: large RC/L-C feedback gives total dc feedback, open at ac | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.311, Fig 6.6-2 | the op amp has total dc feedback, which stabilizes the bias. | agrees |
| Servo corner must lie about A0 times below the dominant pole; true open loop only above that frequency | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.311 | The true open-loop frequency characteristics will not be observed until the frequency is approximately A_v(0) times 1/RC. | qualifies (engine L=1 GH, C=1 GF, valid from 0.1 Hz: check corner <= f_dominant/A0 in script) |
| SPICE loop-gain test: large L keeps dc loop closed; at ac C shorts, L opens; Aol = N2/N1 | TI Green, Op Amp Stability Part 2 (docs/ti_green_opamp_stability_spice) | pdf p.1 and p.3 (Fig 2.0, 2.3) | LT provides a closed-loop circuit for dc since every ac SPICE analysis requires a dc SPICE analysis. | agrees (engine uses L=1GH, C=1GF as Green) |
| Open-loop circuit with the anticipated load connected gives meaningful PM/UGF | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.311 | The designer should connect the anticipated loading at the output in order to get meaningful results. | agrees |
| Open-loop tests characterize gain, dominant pole, UGF and phase margin | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.311 | characterize the open-loop transfer curve, the open-loop output-swing limits, the phase margin, the dominant pole, the unity-gain bandwidth | agrees |
| PM taken at the unity-gain-feedback crossing is the worst case (beta=1) | Sansen, Analog Design Essentials (Springer 2006) | Ch 5, p.158 | for unity-gain feedback, the frequency where we have to check the phase margin is the highest. | agrees (follower PM = open-loop PM with beta=1) |
| Null double injection (Middlebrook) measures loop gain without disturbing dc bias | Tian et al, IEEE Circuits & Devices Jan 2001 (docs/tian_cd2001_small_signal_stability) | pdf p.3-5 | null double injection is numerically stable even when return ratio T approaches zero. | agrees |
| Single injection can be inaccurate; break point must keep dc bias | Tian et al, IEEE Circuits & Devices Jan 2001 (docs/tian_cd2001_small_signal_stability) | pdf p.3-4 (README); exact sentence not re-verified | the dc bias of the original circuit is not disturbed | agrees (qualitative) |
| Phase margin targets: 45 deg lower limit, 60 deg more common | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 9.3, ~p.630 | A typical lower allowable limit for the phase margin in practice is 45 deg, with a value of 60 deg being more common. | agrees |
| PM 45 acceptable, 60 more stable with room for process variation | TI SBOA626 (docs/ti_sboa626_stability) | pdf p.17 (printed page not verified) | a phase margin of 45 deg is acceptable, but 60 deg is more stable | agrees |
| PM from loop gain at 0 dB crossing: PM = 180 deg + phase | TI SBOA626 (docs/ti_sboa626_stability) | pdf p.14 | if the phase shift relative to DC is 170 deg when AOL x beta = 0 dB, then the phase margin is 10 deg. | agrees |
| Monte Carlo shows a nominal 45 deg PM can fall far lower | TI SLYT858 (docs/ti_slyt858_stability) | pdf p.1-2 | Different rules of thumb recommend 30, 45 or even 60 degrees of phase margin | informational |
| AC sweep range: Green example 10 Hz to 10 MHz, 100 points; UGF must lie inside the sweep | TI Green, Op Amp Stability Part 2 (docs/ti_green_opamp_stability_spice) | pdf p.3 | ac analysis is set up to run from 10 Hz to 10 MHz with 100 points of data | qualifies (only an example, no rule 'one decade above UGF_pred') |

Gaps:
- AC sweep upper limit = one decade above predicted UGF (AC_MARGIN)
- Tian single-injection impedance condition: exact sentence not re-verified

## Rule 5. CMRR and PSRR; systematic vs random; Pelgrom

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| CMRR = A_dm / A_cm (dB: difference of the two gains) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, ~p.313 | The CMRR in dB could be found by subtracting the common-mode voltage gain in dB from the differential-mode voltage gain in dB. | agrees (CMRR = Ad - Acm) |
| CMRR defined as ratio of differential to common-mode amplification; data sheet = dVcm/dVos, DC | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.10, p.16 | CMRR is defined as the ratio of the differential voltage amplification to the common-mode voltage amplification, ADIF/ACOM. | agrees |
| CMRR seen as the change of Vos per unit change of common-mode input | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 6.2.5, ~p.421, Eq 6.46-6.47 | finite CMRR causing a change in the input offset voltage whenever the common-mode input voltage is changed. | agrees |
| PSRR: supply-to-output gain; kSVR = dVcc/dVos; one supply at a time (PSRR+ and PSRR- separate) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.314, Eq 6.6-4 | The above formula can be applied in the same manner to find the negative power-supply rejection ratio. | qualifies (engine measures PSRR+ only) |
| PSRR of ac supply source in series with VDD, op amp in unity-gain config, ac sweep | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.314-315, Fig 6.6-9 | A small sinusoidal voltage is inserted in series with VDD (VSS) to measure PSRR+ (PSRR-). | agrees |
| Supply rejection definition, data sheet kSVR is a DC parameter like CMRR | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.11, p.16 | kSVR, as published in the data sheet, is a DC parameter like CMRR | agrees |
| Gray PSRR: block diagram with A+ and A- supply gains, PSRR+ and PSRR- | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 6.2.6, ~p.422-423, Eq 6.49 | A+ and A- are the small-signal gains from the positive and negative power supplies to the output | agrees (PSRR+ only in engine) |
| Offset = systematic (design, with identical devices) + random (mismatch) | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 6.3.5, ~p.428 | The former results from the design of the circuit and is present even when all the matched devices in the circuit are identical. | agrees |
| Mismatch is the main reason for high offset, low CMRR and low PSRR | Sansen, Analog Design Essentials (Springer 2006) | Ch 15, p.421 | Mismatch is the main reason for high offset and low CMRR | agrees (engine reports systematic CMRR/PSRR, not graded) |
| Simulators cannot predict device mismatch, so Vos of a nominal netlist is only systematic | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.312 | Interestingly enough, Vos cannot be simulated, The reason is that the input-offset voltage is ... due to device and component mismatches. | agrees |
| Pelgrom-type law: sigma(VT) = A_VT / sqrt(W L); A_VT ~ 10 mV um in 0.5 um CMOS; pMOS ~50 % higher | Sansen, Analog Design Essentials (Springer 2006) | Ch 15, p.423-424 (the name Pelgrom does not appear in the text) | For a nMOST in 0.5 um CMOS, A_VT is about 10 mV um. For a MOST of 20x0.13 um the sigma VT would be about 6.2 mV. | agrees (A_VT value is an older-node figure; 90 nm value: no source in these books) |
| Offset terms scale with (VGS-VT)/2; small Vov or weak inversion lowers beta-mismatch offset | Sansen, Analog Design Essentials (Springer 2006) | Ch 15, p.427 | The offset can now be reduced by designing the transistors with small values of VGS-VT, or by pushing them into weak inversion. | informational |
| Source-coupled pair input offset and mismatch analysis | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 3.5.6.6-3.5.6.7, ~p.236-237 | The mismatch between any two nominally matched circuit parameters is usually small | informational |
| Three-copy test deck (D, C, S copies at one DC point) as a method | - | - | no source found (equivalent in principle to Allen Fig 6.6-7 CM-source approach) | no source found |

Gaps:
- Three-copy deck method (equivalent methods exist: Allen Fig 6.6-6/6.6-7)
- A_VT value for 90 nm (books give 0.5 um era 10 mV um)
- Differential +-0.5 V AC drive amplitude

## Rule 6. Input offset measurement

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| Offset = dc input voltage that makes the output zero / specified level | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.2, p.10 | the DC voltage that must be applied between the input terminals to force the quiescent DC output voltage to zero | agrees |
| Offset = differential input voltage required to make output zero | Sansen, Analog Design Essentials (Springer 2006) | Ch 15, p.421-422 | The offset voltage v_os is now by definition the differential input voltage that is required to make the output voltage zero. | agrees |
| Measure Vos with the unity-gain configuration; refer output error to input by dividing by gain | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 6.3.5, ~p.430, Eq 6.68 | To refer the systematic offset voltage to the op-amp input, this difference should be divided by the op-amp gain. | agrees (follower gain = 1) |
| DC input-offset measurement circuit (Fig 6.6-4); amplify small offsets with a divider | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.311 | The dc input-offset voltage can be measured using the circuit of Fig. 6.6-4. | agrees |
| Open-loop transfer curve shows Vos (sweep vin through the transition) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.318, Fig 6.6-15 | From this data, the value of Vos ... can be determined. | informational |

Gaps:
- None beyond definition; no source gives a sweep window of +-50 mV

## Rule 7. Saturation margin

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| Gain insensitive to small shifts of the operating point: |Vds| should exceed overdrive by at least 100 mV | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Ch 6 Problems, p.483 (design exercise) | magnitude of the drain-source voltage for each transistor operating in the active region exceeds the magnitude of its overdrive by at least 100 mV. | qualifies (engine MARGIN_MIN = 50 mV; only textbook number found is 100 mV) |
| Saturation limit: Vdsat is the minimum Vds to stay in saturation (= overdrive for square law) | Sabry, Omran, Dessouky, Microelectronics Journal 75 (2018) 87-96 (~/Downloads/Systematic_design_and_optimization_of_op.pdf) | Sec 3 near Eq 8 (page not verified) | Vdsat is the minimum drain-source voltage required to keep the transistor in saturation | agrees |
| Keep margin from the edge of saturation for the tail source | Sabry, Omran, Dessouky, Microelectronics Journal 75 (2018) 87-96 (~/Downloads/Systematic_design_and_optimization_of_op.pdf) | Sec 4 (page not verified) | To keep some margin from operating the tail current source at the edge of saturation | agrees (qualitative, no value) |
| Safety margin of a factor 3 in Vov (or 10 in current) away from velocity-saturation and the weak/strong transition | Sansen, Analog Design Essentials (Springer 2006) | Ch 1, p.28 | we want to take a safety margin of a factor of three in VGST or ten in current. | qualifies (margin on Vov, not on Vds-Vdsat) |
| ICMR is limited where a transistor is no longer saturated; worst path sets the limit | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 5.2, p.187, Eq 5.2-15 | until one of the transistors in the differential amplifier is no longer saturated. | agrees (devices at the swing edge are marginal) |
| Fraction-of-Vdsat margin; any 50 mV rule | - | - | no source found | no source found |

Gaps:
- 50 mV margin value (only 100 mV found, Gray p.483)
- Any margin as a fraction of Vdsat
- Why a device at the swing edge is marginal: only implied (Allen ICMR path analysis)

## Rule 8. ICMR, output swing, choosing VCM

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| ICMR from the unity-gain follower DC sweep; linear unity-slope part = input CM range | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.315, Fig 6.6-10 | The unity-gain configuration is useful for measuring or simulating the input CMR. | agrees |
| ICMR upper/lower limits: Vic(max)=VDD-VSG3+VT1, Vic(min)=VSS+Vds5(sat)+Vgs1 | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 5.2, p.187, Eq 5.2-15, 5.2-17 | Vic(min) = Vss + Vds5(sat) + Vgs1 (Eq 5.2-17) | agrees |
| Typical ICMR is 1-2 V inside the rails | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.1, ~p.248 | Typically, this range is 1-2 V less than VDD and 1-2 V more than VSS. | informational (for 1.2 V supply this is not applicable) |
| Output swing: use a gain configuration with realistic load current; linear part = swing | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.315, Fig 6.6-11 | The amount of current flowing in RL will have a strong influence on the output-voltage swing | agrees |
| Maximum output swing is defined with a stated load; depends on load | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.6, p.14 | VOM depends on the output load. | agrees |
| ICMR is among the most important specs, and shrinks with supply | Sansen, Analog Design Essentials (Springer 2006) | Ch 6, p.197 | one of the most important specifications is the common-mode input range | informational |
| Open-loop output CM is about half the supply range | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.315 | Typically, the open-loop, output CMR is about half the power-supply range. | informational |
| TI: input stage stops working above VCC-0.9 V (bipolar example); VICR is range of guaranteed operation | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.4, p.11 | The common mode input voltage range, VICR, specifies the range over which normal operation is guaranteed. | informational |
| Choosing VCM mid-range / inside the saturated tracking range (engine vcm_track_range, 5-point gain plateau probe) | - | - | no source found (design choice) | no source found |

Gaps:
- Choosing VCM in the middle of the saturated range / 5-point gain-plateau probe (+-20/+-40 mV, 3 dB)
- Output swing criterion for a 1.2 V supply

## Rule 9. Full switching sqrt2*Vov and weak-inversion limit

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| MOS diff pair is fully switched for |Vid| >= sqrt(2) Vov (|I1| ~ 2I1 branch current) | Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt) | Sec 9.6.1, ~p.682 | For a MOS differential pair ... if /Vid/ > sqrt2 /VOV/. (OCR of the radical is garbled; page not verified) | agrees (equivalent to Razavi 10.146) |
| Top of the parabola reached at sqrt(2)(VGS-VT); beyond that iO = IB | Sansen, Analog Design Essentials (Springer 2006) | Ch 3, p.100 and p.102 | For an input voltage equal to sqrt2(VGS-VT) the top of the parabola is reached. | agrees |
| Razavi Eq 10.146 (cited by engine) | Razavi, Fundamentals of Microelectronics (no local copy) | - | not verified, no local copy | no source found locally (Gray/Sansen cover same result) |
| Weak/strong inversion transition VGS-VT = 2nkT/q | Sansen, Analog Design Essentials (Springer 2006) | Ch 1, p.18-19 | the transition value of VGS-VT. It is simply 2nkT/q. | agrees |
| Transition value is usually 70-80 mV | Sansen, Analog Design Essentials (Springer 2006) | Ch 1, p.20 and p.28 | a quantity V_GSt or simply 2nkT/q ... usually between 70 and 80 mV. | agrees (engine floor 0.075 V) |
| Step factor 3.54 = sqrt2/0.4 from a 20-80 % window | - | - | no source found (derived by the engine) | no source found |
| gm/ID = q/(n k T) in weak inversion (plausibility check in timescale.py) | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 3.5, Eq 3.5-5, p.97-99 (cited by engine; not re-read here) | page not verified | not verified |

Gaps:
- Factor 0.4 from the 20-80 % window; 3.54
- Razavi 10.146 (no local copy)

## Rule 10. Power measurement

| claim | source | location | quote | verdict |
|---|---|---|---|---|
| Supply current = quiescent draw with no load; power = VDD x current | TI SLOA011B Karki, Understanding Op Amp Specifications (validation/sources/docs/ti_sloa011_understanding_opamp_params) | Sec 5.12, p.17 | Supply current, IDD, is the quiescent current draw of the op amp(s) with no load. | qualifies (engine includes bias-source currents and measures at the planned vcm) |
| Power dissipation is read from the dc op/output file of the simulated amplifier | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 6.6, p.319, Ex 6.6-1 | power dissipation is 0.806 mW (determined from the output file) | agrees |
| Power for slew/dissipation trade: larger tail current for SR costs power | Allen & Holberg, CMOS Analog Circuit Design 2e (knowledge/books_extra/allen_holberg_2e.txt) | Sec 5.2 design list, ~p.195 | Choose I_ss to satisfy the slew rate knowing C_L or the power dissipation | informational |

Gaps:
- No book gives a rule for including bias-source currents in P (only common sense/TI quiescent)

## Gaps summary

Rules with no source found: see 'Gaps' under each rule.
