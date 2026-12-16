# 35. Slew rate and settling: why the textbook check disagrees in the golden DA classes

Date 2026-11-29. SAED90 `TT_12`, 25 C, VDD 1.2 V, HSPICE X-2025.06-SP2. Classes: `knowledge/golden_da/11_DA_PMOS`, `12_DA_RES`, `13_DA_DIODE`, `14_DA_CASC`, `15_DA_DEGEN` (unity-gain follower, CL = 1 pF, 100 ps edges).
Nothing in `knowledge/`, `engine/`, `config/` was changed. All decks, scripts and raw outputs are in
`/tmp/claude-1000/-home-user/50252637-6c05-4ed6-88cd-ee5c118ab46a/scratchpad/slew_diag/` (class folders copied there, `diag.py` harness, `an*.py`, `qs*.py`, `hand*.py`, `settle.py`, `pz*.py`, `lut/`). The scratch copy of numpy was installed with `pip --user` for the analysis only.

Convention for deviations in this note: `(prediction / simulation - 1)`. "Golden" = the stored `golden.json` value (max dV/dt over the window, 1 fF derivative sensor).

## 1. Summary

| Row | Textbook check (book_check) | Sim (golden) | Confirmed cause | Refined prediction | Refined deviation |
|---|---|---|---|---|---|
| 11 SR- | 51.5, -24.7 % (sim larger) | 68.4 | H2: a +31 uA displacement pulse of the PMOS tail node during the first ~0.5 ns (pair drain currents exceed the tail current). Sustained slope after 1 ns is 49.9 V/us | 48.9 (steered current of the old-state tail current, LUT) | -2 % vs sustained 49.9; -28 % vs the golden max (the max is a spike, not slewing) |
| 11 SR+ (context) | 51.5, +6.5 % | 48.4 | tail-node charging, small | 51.3 | +6 % |
| 13 SR- | 48.2, +63.6 % | 29.5 | H1: initial Vid is only -0.046 V, not the 0.14 V step, because the low-gain follower (A_loop 1.8) leaves Vout_hi 0.086 V below Vin_hi. The pair is far from fully steered | 29.3 (LUT steering at Vid0 = Vin_new - Vout_old, minus the diode-load current at the old state) | -0.7 % |
| 13 SR+ (context) | 21.4, +10.7 % | 19.3 | steering curve is flatter than the square law (velocity saturation, body effect) | 18.8 (LUT) | -2.7 % |
| 14 SR+ / SR- | 61.1, +20.7 / +32.7 % | 50.6 / 46.0 | H1 (dynamic form): follower feedback shrinks Vid while the cascode-mirror current is still building (mirror pole 255 MHz, mirror node about 0.34 pF), plus a steering curve that is 6 % below the square law at Vid = 1.5 Vov. Not H2, not H3 on the output node. With a large fixed Vid the SR reaches 59.2 / 60.2 (textbook -3 % / -1.5 %) | 49.6 / 51.0 (small ODE, LUT steering + mirror lag) | -2.0 % / +10.8 % (fall asymmetry of -9 % in the simulation is not explained) |
| 15 SR+ / SR- | 45.9, +16.6 / +22.5 % | 39.4 / 37.5 | H1 with degeneration: full steering needs about Vov(Itail) + Rs*Itail = 0.19 + 0.18 = 0.37 V but only 0.26 V is available; the textbook used a formula without Rs | 39.5 / 38.6 (ODE with LUT steering incl. Rs, mirror lag); 42.5 / 42.1 for the static formula | +0.4 % / +3.0 % (ODE); +8 % / +12 % (static) |
| 12 settling | 14.9, -29.3 % | 21.04 | first-order pole taken at the balanced operating point (tau 3.23 ns) but the 1 % tail is governed by the final state (tau 3.67 ns, +14 %), and the load-limited slew phase (41 uA available against 102 uA the linear model assumes) adds about 4 ns | 18.9 (small ODE) or 20.6 (ODE on the DC I(V) sweep of the DUT) | -10 % or -2.1 % |
| 14 settling | 9.9, +16.7 % | 8.52 | the closed loop is not first order: mirror pole fpm 255 MHz and zero 2 fpm turn the follower into an over-damped pair with poles at 96 and 196 MHz, faster than the single pole at fu | 8.41 (Sedra 10.6 pole/zero, textbook inputs only, linear) / 8.0 (.pz of the real follower) / 7.9 (ODE) | -1.3 % / -5.8 % / -7.3 % |

Two items are not fully closed: the fall/rise asymmetry of 14 (SR- is 8 to 10 % below SR+ also at large Vid, 56.4 vs 61.8), and the max-dV/dt overshoot of 12 SR- (+7 to +9 %) which is a smaller version of the 11 spike.

## 2. Method

1. `diag.py` rebuilds each `tb_tran_slew.sp` (same DUT, levels, CL), replaces the output list by `.probe` of all device drain currents of the DUT, the mirror gate node, `i(vder)` and uses `.option delmax` so the waveform is dense. The golden values were reproduced first (11: 48.4/-68.0, 12: 44.1/-49.7, 13: 19.5/-29.5, 14: 51.1/-46.4, 15: 39.2/-37.5 V/us at delmax 5 ps; the value changes by at most 1 to 2 % between delmax 5 ps and 1 ns, 5 % for 12 SR+). The golden `.meas` therefore does not depend on the HSPICE step choice.
2. Open-loop step sweeps: vinn held at a fixed DC level and vinp stepped by 0.05 to 0.6 V, early slope measured (tests H1 without feedback).
3. Closed-loop amplitude sweeps and edge-time sweeps (100 ps, 1 ns, 3 ns), time-gated maxima (tests H1 and H2).
4. `.op` of each class at the old and new plateau states, `.ac` of the closed follower at both plateaus and `.pz v(vout) vin` (poles and zeros) (tests H3, H4).
5. DC sweep of the follower output node forced by a source (`I(vout)` of the DUT at the new input level). Integrating `C dv/dt = I(v)` gives the quasi-static large-signal response; adding a first-order lag on the current gives the mirror pole (QS and QS+lag below).
6. gm/Id lookup table: `lut/` (n12 L = 0.3, 0.5; p12 L = 0.3, 0.5; Vgs 0 to 1.2 V step 10 mV; Vsb 0 to 0.4 V step 0.1; Id, gm, gmb, Vth, Vdsat per micron width; `lut_*.csv`). It is used to invert the pair equations (I1 + I2 = Itail, Vgs1 - Vgs2 + Rs (I1 - I2) = Vid) with the real device curves.

## 3. H1: incomplete current steering

### 3.1 What is wrong with "steered current at Vid = input step"

The check used Vid = step and the idle tail current of the low state. Three things are different in the simulation.

1. The initial differential voltage is Vid0 = Vin_new - Vout_old, not the step. Vout_old is the static follower output, which differs from Vin_old by the follower error. For a high-gain DA the difference is a few mV. For 13 (A_loop 1.8) it is large:

| class | Vin lo/hi (V) | Vout lo / hi (V) | Vid0 rise | Vid0 fall | step |
|---|---|---|---|---|---|
| 11 | 0.22 / 0.58 | 0.2258 / 0.5792 | +0.354 | -0.359 | 0.36 |
| 12 | 0.62 / 1.00 | 0.6651 / 0.9411 | +0.335 | -0.321 | 0.38 |
| 13 | 0.64 / 0.78 | 0.6008 / 0.6861 | +0.179 | **-0.046** | 0.14 |
| 14 | 0.66 / 0.86 | 0.6601 / 0.8599 | +0.200 | -0.200 | 0.20 |
| 15 | 0.74 / 1.00 | 0.7409 / 0.9918 | +0.259 | -0.252 | 0.26 |

2. The tail current of the edge's starting state is the right quantity, not the low-state idle current (11: 52.0 uA at lo, 49.5 uA at hi; 12: 62.2 / 65.5; 15: 61.5 / 65.1).
3. Full steering needs |Vid| > sqrt(2) Vov for the square law, and the real device is more gradual (Section 3.3). With Rs the requirement is Vid_full = sqrt(2 Itail/k) + Rs Itail.

### 3.2 Evidence

* 13 SR-: closed-loop amplitude sweep (lo level fixed at 0.64 V, hi = lo + A): fall max dV/dt 20.2, 36.8, 43.3, 48.9, 52.3 V/us for A = 0.1 to 0.5 V (golden A = 0.14 gives 29.5). The textbook value 48.2 is reached only with A >= 0.4. Open-loop with fixed vinn: 11.0 (Vid -0.05), 20.0 (-0.1), 26.1 (-0.15), 29.9 (-0.2), 34.0 (-0.3), 39.3 V/us (-0.6). The step is dominated by Vid0 = -0.046 V: the pair delivers about 64 uA - 2*(m0 current), only about 30 uA reaches CL.
* 14: the golden step is 0.2 V = 1.5 Vov, which is not enough. Amplitude sweep: SR+ = 30.5, 50.7, 58.9, 61.2, 61.8 V/us for A = 0.1 to 0.5 V (textbook 61.1: reached to +1 %); SR- = 28.3, 46.4, 54.3, 56.1, 56.4. Open-loop with fixed Vid: 22.1, 39.5, 50.2, 55.5, 58.7, 59.2, 59.2 (Vid 0.05 to 0.6). The mirror output current at the peak (m8 - m7) is 5 uA below m0 - m6 because the mirror node is still moving (0.76 V vs 0.82 V idle).
* 15: A = 0.1 to 0.5 V gives SR+ 15.4, 30.6, 44.5, 55.5, 61.3 V/us (Itail/C = 60.8). The golden step 0.26 V sits on the rising part of the curve. Open-loop: 8.4, 16.8, 25.0, 32.9, 47.3, 57.8, 63.3.
* 11 SR+ saturates at 48.9 V/us for A >= 0.4 (Itail(hi)/Ctot = 49.1).

### 3.3 Does a gm/Id (device-curve) steering model fix H1?

Square law versus the lookup-table inversion for the 14 pair (n12 3u/0.3u, Itail 62.7 uA, simulated open-loop m0 - m6 in brackets), Vid 0.05 / 0.10 / 0.15 / 0.20 V:
* square law with k = gm^2/(2 Id): 23.1 / 43.6 / 58.3 / 62.7 uA
* LUT inversion: 22.7 / 41.2 / 53.1 / 59.1 uA
* simulation: 22.8 / 41.7 / 54.1 / 60.6 uA

The local power-law exponent from the table is 1.4 to 1.5 (n12, L = 0.3 um) and 1.4 to 1.7 (p12), i.e. velocity-saturated (Toh et al.; alpha-power between 1 and 2), so the square-law steering curve is too sharp near full steering. The LUT cuts the steering error from +8 % to about -2 %. It fixes the static part of H1 (13: square law -8 % / +7 % -> LUT -0.7 % / -2.7 %; 15: +21 / +26 % -> +8 / +12 %). It does not fix the dynamic part (Vid shrinking while the output moves, mirror lag): 14 stays at +14 / +29 % with the static LUT and needs the lag ODE of Section 6.

Static refined values (LUT, Vid0, old-state tail, old-state load current, divided by Ctot of book_check):

| class | edge | Vid0 (V) | Itail old (uA) | LUT SR | square-law SR | golden max | sustained (>1 ns) |
|---|---|---|---|---|---|---|---|
| 11 | rise | +0.35 | 52.0 | 51.3 | 51.5 | 48.4 | 48.4 |
| 11 | fall | -0.36 | 49.5 | 48.9 | 49.1 | 68.4 | 49.9 |
| 12 | rise | +0.33 | 62.2 | 41.0 | 41.0 | 43.2 | 35.7 |
| 12 | fall | -0.32 | 65.5 | 45.4 | 45.5 | 48.9 | 40.9 |
| 13 | rise | +0.18 | 61.1 | 18.8 | 20.6 | 19.3 | 14.8 |
| 13 | fall | -0.05 | 64.1 | 29.3 | 27.1 | 29.5 | 21.0 |
| 14 | rise | +0.20 | 62.7 | 57.5 | 61.1 | 50.6 | 50.7 |
| 14 | fall | -0.20 | 65.0 | 59.5 | 63.3 | 46.0 | 46.4 |
| 15 | rise | +0.26 | 61.5 | 42.5 | 47.5 | 39.4 | 36.9 |
| 15 | fall | -0.25 | 65.1 | 42.1 | 47.1 | 37.5 | 36.9 |

For 12 and 13 the "sustained" value is lower because the available current decays within 1 ns (the load current falls, Vid shrinks); the peak at 0.1 to 0.2 ns is physical there, see Section 4.

## 4. H2: feedthrough and spikes

Edge-time sweep, max dV/dt (V/us) and max after the input edge plus 1 ns:

| class | edge | tr 100 ps (max / after 1 ns) | tr 1 ns | tr 3 ns | time of the max at 100 ps |
|---|---|---|---|---|---|
| 11 | fall | 67.8 / 49.9 | 55.8 / 55.5 | 49.9 / 49.9 | 0.29 ns |
| 11 | rise | 48.4 / 48.4 | 48.1 | 47.1 | 1.4 ns |
| 12 | rise | 43.4 / 35.7 | 38.0 / 33.3 | 33.5 / 28.3 | 0.10 ns |
| 12 | fall | 48.6 / 40.9 | 42.6 / 42.3 | 37.7 / 37.7 | 0.19 ns |
| 13 | rise | 18.6 / 14.7 | 16.2 / 13.3 | 13.2 / 10.7 | 0.10 ns |
| 13 | fall | 28.0 / 20.9 | 24.6 / 24.6 | 18.6 / 18.6 | 0.22 ns |
| 14 | rise | 50.7 / 50.7 | 50.0 | 44.5 | 1.6 ns |
| 14 | fall | 46.4 / 46.4 | 45.8 | 42.4 | 2.1 ns |
| 15 | rise | 39.1 / 36.9 | 38.0 / 34.4 | 33.4 / 29.3 | 0.6 ns |
| 15 | fall | 37.3 / 36.9 | 36.4 | 32.5 | 0.9 ns |

* 11 SR- is confirmed as feedthrough. At the edge (170.29 ns) m0 carries 68.8 uA and the mirror 68.1 uA while the tail current is only 55.7 uA: the PMOS tail node (m2 drain, Cgs of m0/m6, about 70 fF) falls 0.36 V in 0.1 ns and dumps its charge through the pair. The mirror gate node jumps from 0.505 to 0.609 V and relaxes to 0.57 V within 1 ns, and dV/dt relaxes from 67.8 to 49.7 V/us in 1 ns. The sum of the pair drain currents minus the tail current is a +31 uA (11 fall), -31 uA (11 rise) pulse; the net charge is about 1 fC (1 mV on CL), so the output voltage is not affected, only the derivative. The spike grows with the amplitude: fall max 47.0, 61.2, 71.7, 78.0 V/us for A = 0.2 to 0.5 V, while the value after 1 ns saturates at 38.9, 48.1, 50.4, 50.9 (Itail(hi)/Ctot = 49.1). At tr = 3 ns the spike is gone (49.9). A 1 ns edge is not enough (55.8).
* The same pulse exists for 12 (peak +-22 uA), small for 13/14/15 (4 to 10 uA). In 12 and 13 the peak at 0.1 to 0.2 ns also contains real current, so a fixed gate of 1 ns cuts physical slewing there (13 fall 29.5 -> 21.0). The quasi-static model (without capacitive currents) predicts 40.1 / 45.0 (12) and 17.95 / 28.7 (13), i.e. the max-dV/dt excess due to feedthrough is +5 / +9 % (12) and +4 / 0 % (13): small.
* This is the same mechanism as the TSO finding F6 (54 V/us Cgd/Cc spike, continuous slope 34 to 36 V/us, 20-80 % 32.4): the max of the derivative sensor is not the slope of the slewing segment when the capacitive displacement is comparable to the device current.

## 5. H3: total capacitance

* Output node: the effective capacitance from the small-signal conductance and the closed-loop pole (`.pz`) is Ceff = -dI/dV / (2 pi f_pole): 999 / 999 (11 lo / hi), 1007 / 1005 (12), 1020 / 1021 (13), 998 / 998 (15) fF. The values used in book_check are 1009 / 1003 / 1022 / 1011 fF: within 1.2 %. The gate of the feedback device (m6, 9 to 34 fF) does not add (bootstrapped by the tail node). H3 for the output node is rejected; 14 is different only because its dynamic pole is not the DC conductance over C (Section 6.2).
* Mirror node (H3 second part): 11: 37 fF (cgtot m4 + m5 + drains), 1.38 GHz pole: no effect; 15: about 75 fF, 845 MHz: -8 % on SR; 14: cgtot(m4) + cgtot(m5) = 0.317 pF + drains = 0.34 pF, mirror pole 255 MHz (book_check; `.pz` complex pair 221 +- j183 MHz): this is the lag that removes 15 % of the static value in 14 (57.5 -> 49.6). It does not limit the falling edge differently from the rising one in the model (49.6 / 51.0), so the 8 to 10 % asymmetry of the simulation remains open.

## 6. H4: settling

### 6.1 Numbers

Closed-loop dominant poles (`.pz`, small signal) and measured tail time constants agree with the DC conductance for all classes except 14:

| class | f_pole at lo / hi (MHz) | -dI/dV / Ctot at lo / hi (MHz) | measured tail tau rise / fall (ns) | 1/(2 pi f_pole(final)) (ns) |
|---|---|---|---|---|
| 11 | 47.7 / 48.0 | 47.3 / 47.5 | 3.32 / 3.36 | 3.32 / 3.34 |
| 12 | 48.4 / 43.3 | 48.6 / 43.4 | 3.90 / 3.36 | 3.67 / 3.29 |
| 13 | 53.6 / 40.0 | 53.5 / 39.9 | 4.03 / 2.95 | 3.98 / 2.97 |
| 14 | 101.5 / 100.3 | 72.4 / 72.3 | 1.54 / 1.29 | 1.59 / 1.57 |
| 15 | 27.9 / 29.7 | 27.6 / 29.3 | 5.40 / 5.69 | 5.36 / 5.70 |

1 % settling (from the input 50 % point), ns:

| Row | sim | textbook | final-state first order | piecewise (slew + final-state tau) | .pz linear (final state) | 2-pole + zero (Sedra 10.6) | small ODE (LUT, lag where mirror) | ODE on DUT DC sweep (+lag) |
|---|---|---|---|---|---|---|---|---|
| 11 rise / fall | 16.95 / 16.88 | 15.14 | 15.58 / 15.60 | 16.70 / 16.89 | 15.21 / 15.29 | - | 16.52 / 17.23 | 17.09 / 17.23 (16.74 / 16.88) |
| 12 rise | 21.04 | 14.87 | 15.97 | 16.55 | 16.91 | none (p2 5 GHz) | 18.92 | **20.60** |
| 12 fall | 16.82 | 14.87 | 15.60 | 16.16 | 15.13 | - | 17.25 | 17.29 |
| 13 rise / fall | 19.14 / 13.49 | 17.81 | 17.86 / 14.01 | breaks down: Vid_f > the linear range | 18.33 / 13.68 | - | 18.75 / 13.43 | 19.07 / 13.59 |
| 14 rise | 8.52 | 9.94 | 10.04 | 10.56 | 8.03 | **8.41** | 7.90 | 10.66 (7.74 with lag) |
| 14 fall | 8.25 | 9.94 | 10.11 | 10.57 | 7.95 | 8.41 | 7.52 | 10.66 (7.75) |
| 15 rise / fall | 25.33 / 26.24 | 22.72 | 23.89 / 24.05 | 24.00 / 24.19 | 24.83 / 26.39 | - | 23.98 / 26.05 | 25.49 / 26.64 (24.81 / 25.95) |

### 6.2 Causes

* 12 (sim 21.0 vs 14.9): three separate contributions, each measured. (1) The book first-order pole uses the loop gain at the balanced operating point (A_loop 2.93, tau 3.23 ns). The 1 % tail belongs to the final state of the rising edge, where the m6 current has halved: conductance 273 uS instead of 306 uS, pole 43.3 MHz instead of 48.4 MHz, tau 3.67 ns (the measured tail tau is 3.9 ns). Fall (final state = lo) uses 3.29 ns and the book number is only -11.6 % there. (2) The linear small-step response of the real final-state follower is 16.9 ns (`.pz`). (3) The remaining 4.1 ns is the large-signal part: the initial Vid0 = 0.335 V = 2.6 Vov would make the linear model deliver 102 uA, but the load can give only (VDD - Vout)/RD = 41 uA, falling to 20 uA at the final value, so the output spends about 4 to 5 ns in current-limited motion. The piecewise formula with constant SR (16.6 ns) misses because the load-limited current is not constant. Integrating C dv/dt = I(v) with the load law gives 18.9 ns and with the simulated I(v) 20.6 ns. The single pole of the book formula is correct (small-signal poles agree with the sim to 1 %); what is wrong is the choice of operating point and the neglect of the current-limited phase. The book_check "corrected" value 15.96 only adds the slew of the first segment with a constant SR.
* 14 (sim 8.5 vs 9.9): the follower with a cascode mirror is a loop with a mirror pole fpm = 255 MHz and a zero at 2 fpm (Sedra 10.6). With fu = 73.7 MHz the closed loop denominator is s^2/p + s (1 + wu/z) + wu: two real poles at 96 and 196 MHz (`.pz` of the real circuit: 101.5 MHz plus a complex pair at 221 +- j183 MHz and a doublet at 660 MHz). The step response is faster than a single pole at fu: 1 % in 8.41 ns (-1.3 %) with the book numbers only, 8.0 ns with the real `.pz`, 0.5 ns more in the sim from the slew phase. The first-order formula (9.94 ns, f3dB (1 + A) = fu) is wrong because it ignores that a PM of 77 degrees with fpm = 3.6 fu gives an over-damped pair whose dominant pole is above fu. The piecewise slew + first-order formula makes it worse (10.6).

## 7. Which SR definition is comparable to I/C

`I/C` is the current delivered to the output node divided by the total capacitance at that instant. The simulated quantity that corresponds is the maximum of dV/dt after the capacitive pulses of the input edge have died, taken in the part where the slope is carried by the DUT current. Evidence:
* The max over the whole edge is wrong in one direction when feedthrough is large (11 SR-: 68.4 vs 49.9 sustained, a 37 % over-statement), and equal to the physical value in 14 and 15 (peak after 0.6 to 2 ns).
* The 20-80 % slope is not comparable at all with I/C for a follower: the ratio to the sustained maximum is 0.77 (11 rise, 37.4/48.4), 0.50 (12), 0.44 (13), 0.80 (14), 0.50 (15), because the exponential approach to the final value (which starts before 80 %) is inside the window. It is the average output speed of the whole transition and is right only for step amplitudes well beyond the linear range. This confirms the F6 observation for FCO/TSO.
* A secant over 1 ns started at the edge mixes the spike with the following slope (11 fall: 54.1).
* The central slope of the slewing segment equals the max after the spike where the circuit slews for several ns (11, 14, 15). Where it slews for less than 1 ns (12, 13) the gated value falls below the physical one.

## 8. Recommendations

### (a) Golden SR definition

1. Keep `sr_pos_vus` / `sr_neg_vus` (max |dV/dt|, 1 fF sensor) as the stored value, because it is what testbench authors measure, and add two fields: `sr_*_sus_vus` = max |dV/dt| for t > edge end + 1 ns, and `sr_*_spike_ratio` = max / sustained. Ratios: 11 SR- 1.37, 12 1.21 / 1.20, 13 1.3 / 1.4, all others about 1.0 to 1.06. The scorer accepts a candidate that is within tolerance of either the max or the sustained value (the sustained value alone would be too low for 12 and 13, where real slewing lasts under 1 ns, and the max alone is wrong for 11 SR-). Keep 20-80 % as a secondary, with its note that it is a transition-average speed.
2. Record in each class `golden.json` the actual `Vid0 = Vin_new - Vout_old` and the old-state tail current, so the checker can reproduce the prediction; in classes with A_loop < 5 (12, 13) the step is not a "large" step and the golden SR depends on Vid0 by construction.
3. Publish the amplitude sweep (SR vs step) of Section 3.2 as a diagnostic file: it shows at which amplitude SR saturates at Itail/C. 11 saturates at 0.4 V, 14 at 0.4 V, 15 above 0.5 V, 13 not below 0.5 V.
4. Specify tr: a spike-free slope needs tr >= 3 ns in 11 but a 3 ns edge reduces the max SR of 12 to 15 by 12 to 30 % (tr 3 ns). The stored testbenches should keep 100 ps and use the gated value, not slow edges.

### (b) Formulas for `book_check.json` / `score_golden.py`

* Steered current: `Vid0 = Vin_new - Vout_old` (use the plateaus `vlo_v`, `vfin_rise_v`, `vfin_fall_v` already measured by the tb), `I_t = Itail` of the starting state from its `.op`. Pair current from the square law `Id = (k Vid/2) sqrt(4 I_t/k - Vid^2)` for `|Vid| <= sqrt(2 I_t/k)` else `I_t` (k = gm^2/(2 Id) from the `.op`); with source degeneration solve `sqrt(2 I1/k) - sqrt(2 I2/k) + Rs (I1 - I2) = Vid`, `I1 + I2 = I_t`. Preferred: invert the lookup table (Id/W, Vgs, Vsb) instead of the square law; it removes the +8 to +26 % bias of 14 and 15.
* Output current: mirror load `I_out = I1 - I2` (mirror gain 1); resistor load `I_out = (VDD - Vout)/RD - I2` (rise) and `I2 - (VDD - Vout)/RD` (fall); diode load use the old-state load current from the `.op` (it equals the old pair current at equilibrium).
* `SR = I_out / Ctot`, Ctot = CL + cdtot of the output devices (already correct within 1.2 %).
* Dynamic correction for mirror loads when the mirror pole is within 10 fu to 20 fu: integrate `C dv/dt = I_f`, `tau_m dI_f/dt = I_out(Vin_new - v) - I_f`, `tau_m = 1/(2 pi fpm)`, `fpm = gm_mirror/(2 pi Cm)` (Sedra 10.6; Cm includes both mirror gates and the drains on the node); the maximum of dv/dt is the predicted SR. This removes the 14 and 15 over-prediction (+14/+29 % and +8/+12 % -> -2/+11 % and +0.4/+3 %). A 10-line loop; no simulator is needed.
* Settling: `ts = t where |v - vf| = 1 % of step` from the same integration. Closed forms when no loop is allowed: `ts = t_slew + tau_f ln(e_x / 0.01)`, `tau_f = Ctot / G_f` at the final state (G_f = gm_s + load conductance for resistive/diode loads, gm for mirror loads, gm/(1 + gm Rs) with degeneration), `e_x = (I_lim/G_f - |Vin - Vout_final|)/step`, `t_slew = (1 - e_x) step / SR`. This is within -8 % of the sim for 11, 15, 12 fall, 13 fall and fails for 12 rise (-21 %, current-limited load), 13 rise (step smaller than the static error: use the final-state first-order value) and 14.
* For a mirror-loaded follower with a PM below 80 degrees or fpm < 5 fu use the closed loop of `s^2/p + s(1 + wu/z) + wu` with `p = 2 pi fpm`, `z = 2p` for the 1 % time (8.4 ns for 14, -1.3 %). Single pole `f_cl = fu` remains valid for classes without internal poles (11, 12, 13, 15 within 5 %).
* Pole position: evaluate at the final state of the edge, not at the balanced bias point (12 rise: +14 % in tau; 13 rise +34 % vs fall).
* Verdict classes: SR rows would be `agree` for 11 SR-, 13, 15, 14 SR+; 14 SR- is `explainable_deviation` (+10.8 %, simulation asymmetry not reproduced). Settling rows: 12 rise `explainable_deviation` (-10 % with the small ODE, the cause is the current-limited phase), 14 `agree`.

### (c) Literature and books (list only)

* Sedra/Smith, section 9.5 and 10.6 (mirror pole/zero, already used), 2.8.3 (slewing then exponential).
* Gray, Hurst, Lewis, Meyer, *Analysis and Design of Analog Integrated Circuits*, op-amp slew and settling chapter (large-signal behaviour, slew rate of differential pairs with degeneration).
* Razavi, *Design of Analog CMOS Integrated Circuits*, chapters on the differential pair large-signal response and on op-amp settling.
* Johns and Martin, *Analog Integrated Circuit Design*, slew rate and settling time of op amps (two-pole and slew/linear split).
* Jespers and Murmann, *Systematic Design of Analog CMOS Circuits* (gm/Id method, inversion coefficient, velocity saturation); open starter kit and pygmid (Apache 2.0) for lookup tables.
* Papers: Kamath, Meyer, Gray, JSSC 1974 (relationship between frequency response and settling time); Wang and Harjani 1995 (improved slewing model for op amps); Toh, Ko, Meyer, JSSC 1988 (alpha-power law / velocity saturation); Berkeley EE240B lecture notes (piecewise slew + linear settling).

## 9. Hypothesis ledger

| Hypothesis | Result |
|---|---|
| H1 incomplete steering | confirmed for 13 SR- (Vid0 = -0.046 V), 15 (degeneration), 14 (Vid collapse + mirror lag); the LUT fixes the static part, the lag ODE the dynamic part |
| H2 feedthrough spike | confirmed for 11 SR- (31 uA tail-node pulse, tr and amplitude dependence), smaller (+4 to +9 %) in 12, 13 SR+; rejected for 13 SR-, 14, 15 |
| H3 wrong Ctot | rejected for the output node (<= 1.2 %); the mirror-node capacitance matters only for 14 (and 15 at -8 %) |
| H4 settling | 12: wrong operating point of the pole + current-limited phase; 14: wrong closed-loop order (two real poles from fpm and 2 fpm); piecewise with constant SR is not enough for 12 |

## 10. Limits of this study

TT corner only; single CL = 1 pF; the LUT is taken at Vds = 0.5 V (no channel-length modulation, so 14 steering is 2 % low), and it uses the complete circuit sizes of the classes as they are. The small ODE uses the pole of the `.pz` for the lag in 11, 15 and the book_check fpm in 14; the 14 fall asymmetry (-8 to -10 %) and the 12 SR- spike excess (+7 to +9 %) are not fully modelled. The golden numbers were not changed.
