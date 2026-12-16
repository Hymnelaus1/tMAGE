# Port of 130 nm differential amplifiers to SAED90 (ported by worker)

HSPICE X-2025.06-SP2, SAED90 TT_12 (n12/p12), VDD 1.2 V, VSS 0, 25 C, CL 1 pF. Files: `~/tmagev3/circuits/da130/{amp_90,wide_amp_fdiff_90}.inc` and `.card.json` (same format as `circuits/da5/*.card.json`). Pin order of both subckts: `vinp vinn vout vdd vss`. Decks, logs and `results.json`/`summary.json` are in `amp/` and `fdiff/` here (`measure.py`, `icmr.py`, `report.py`, `lib.py` generate them).

## Diff of the three sources
| source | topology | notes |
|---|---|---|
| amp.sp | PMOS pair m1/m2, NMOS mirror load m5(diode)/m6, PMOS tail m4 mirrored from m3 (diode), bias by resistor Rb to vss, CL 0.5 pF | VDD 1.2 V, VCM 0.6 |
| diff_amp_pm.sp | identical netlist to amp.sp (only formatting, sizes, and a +/-0.8 V split supply differ) | **SKIPPED: same topology as amp.sp, only different sizes.** Covered by amp_90. |
| wide_amp_fdiff.sp | same, but m6 is diode connected too (both branches diode loaded), CL 0.2 pF on both outputs, output = v(7)-v(6) | **fully differential**; ported, see below. VDD +/-0.6 V |

Versus the existing DAs: amp_90 is the same 5T PMOS-input / NMOS-mirror / 1:N PMOS tail-mirror topology as `da5_pmos_ref`; the only difference is the bias generator in the source (resistor Rb from the mirror diode to vss). I kept it as a port (not skipped) because the circuit as a whole (resistor-biased, 1:1 mirror, other sizes) is not in da5; after applying the internal-ideal-reference rule it becomes electrically the same family as `da5_pmos_ref` (iref 25 uA, 1:2 mirror vs 40 uA, 1:2). Drop it if you consider that a duplicate. wide_amp_fdiff (diode loads) is new, not in da5 or golden90/01_DA.

## Bias and sizing
- Bias: `iref nbp vss 25u` into PMOS diode `mref`, tail `mt` is 1:2 (Itail 49.8 uA). The source's Rb is removed (source had no external bias pin either; Rb only set the mirror current).
- amp_90: pair m1/m2 12u/0.4u nf=2, tail mt 12u/0.4u, mref 6u/0.4u, mirror load m3/m4 3u/0.4u. (130 nm L of 1.0-1.6 um shortened to 0.4 um; W/L ratios kept in the same range.) wide_amp_fdiff_90: same sizes; cdn 0.2 pF kept inside on node dn.
- VCM 0.34 V (ICMR midpoint). ICMR found from a 25 mV follower sweep (fdiff: both inputs swept together), all MOS Saturation with |Vds|-|Vdsat| >= 50 mV: **0.175-0.50 V** for both. Lower edge m1/m4 (fdiff m1/m2), upper edge mt.
- At VCM, minimum Vds-Vdsat margin: amp_90 197 mV (m1), wide_amp_fdiff_90 197 mV; all six devices Saturation in both (op in `*/results.json`, `op`).
- Ratio of 1.2 V rescale: source 0.6-1.2 V (and +/-0.8 V in diff_amp_pm) -> single 1.2 V / 0 V.
- Warning from HSPICE (both): "Acde may be too small in BSIM4 model" for mref (w=6u, l=0.4u); simulation unaffected, same warning type as with other da5 DUTs of this style.

## amp_90 results (VCM 0.34 V, single-ended output, open loop with DC servo, Vid 1 V as +/-0.5)
| metric | measured | textbook prediction | ratio / delta | flag |
|---|---|---|---|---|
| Ad (Sedra 9.5 / Razavi 5.3: gm1/(gds2+gds4)); gm1 305.8 uS, gds2 1.597 uS, gds4 1.917 uS | 38.74 dB | 38.79 dB | -0.05 dB | ok |
| BW 3 dB, (gds2+gds4)/(2 pi Cout), Cout = CL+cdtot2+cdtot4 = 1.013 pF | 549 kHz | 552 kHz | 0.995 | ok |
| UGF (gm1/(2 pi Cout)) | 47.6 MHz | 48.0 MHz | 0.99 | ok |
| PM | 88.4 deg open-loop (beta=1), 88.2 deg .lstb follower | single pole, expect about 90 | | ok |
| SR = Itail/Ctot, Itail 49.85 uA | follower, 0.18 -> 0.50 V step (ICMR edge to edge), peak dV/dt inside 20-80 %: +45.3 / -47.5 V/us, **min 45.3 V/us** | 49.2 V/us | 0.92 | ok |
| Vos (follower, vout - vcm) | 1.34 mV | 0 | | |
| CMRR (Ad - Acm, 1 Hz) | 55.7 dB (Acm -17.0 dB) | Sedra Acm = gds_tail/(2 gm3) -> Acm -45.4 dB, CMRR 84.2 dB | -28 dB | **FLAG, outside range; unresolved** |
| PSRR+ (Ad - Avdd) | 78.0 dB at 1 Hz and at 1 MHz | no textbook formula for the mirror-biased case | | measured only |
| PSRR- (Ad - Avss) | 37.5 dB (Avss = +1.23 dB) | about Ad expected (VSS ripple enters through the NMOS mirror) | | measured only |
| Power | 89.8 uW (Idd 74.8 uA = 25 uA ref + 49.8 uA tail) | | | |

CMRR flag: the formula assumes an ideal mirror load and Rss = ro of tail. In the simulation the tail node follows 0.84 of the input CM and the output moves 0.141 V per 1 V CM (checked in a separate debug AC run, vt = 0.842, vd1 = 4.2 mV). I did not isolate why the net error current (about 0.5 uA per V CM against 1.9 uA per branch) is so much larger than the (gds1+gds3)/gm3 mirror mismatch; no hypothesis is proven. The Ad/BW/UGF/SR checks are unaffected.

## wide_amp_fdiff_90 results
**Source is fully differential (out = v(7)-v(6)); tMAGE's tests are single-ended**, so the DA exposes node 7 as `vout`; node 6 (`dn`) is internal (0.2 pF kept). Because both loads are diode connected, the gain is below 0 dB: there is no unity-gain frequency and no phase margin, and the follower is not a meaningful slew/offset test (loop gain -4.8 dB). tMAGE's gain/UGF/PM tests will not give meaningful output for this DUT; BW, power, CMRR, PSRR, and the open-loop-step SR do.

| metric | measured | textbook | ratio | flag |
|---|---|---|---|---|
| Ad differential v7-v6: gm1/(gm_load+gds2+gds4) (gm_load 370 uS) | -1.77 dB | -1.77 dB | 0.00 dB | ok |
| Ad single-ended (vout/Vid) = half | -7.79 dB | -7.79 dB | 0.00 dB | ok |
| BW single-ended, (gm_load+gds2+gds4)/(2 pi Cout), Cout 1.014 pF | 58.1 MHz | 58.7 MHz | 0.99 | ok |
| BW differential (node dn has 0.2 pF vs vout 1 pF; unequal poles) | 90.4 MHz | not predicted | | info |
| UGF / PM | none (gain < 0 dB) | | | n/a |
| SR, open-loop differential step 0.18/0.50 V swapped between the inputs, peak dV/dt in 20-80 % of the output swing | +48.4 / -22.2 V/us, **min 22.2 V/us** | Itail/Ctot = 49.2 V/us | 0.45 | **FLAG** |
| SR, follower step 0.18 -> 0.50 V (as the instruction asks; loop gain < 1 so the output only moves 0.36 -> 0.47 V) | +32.2 / -19.5 V/us | 49.2 | 0.40 | **FLAG** |
| CMRR single-ended (Ad - Acm; Acm -46.9 dB) | 39.1 dB | no textbook formula for diode-loaded pair | | measured only |
| PSRR+ / PSRR- | 39.1 dB / -7.8 dB (Avss = 0 dB, ripple on vss passes 1:1 through the diode loads) | | | measured only |
| Vos (v7 - v6, both inputs at VCM) | 0 mV (both branches symmetric) | | | |
| Power | 89.8 uW (Idd 74.8 uA) | | | |

SR flag: a diode-loaded stage never "slews" in the classic sense (the load conducts and the output node moves exponentially with a signal-dependent time constant); Itail/Ctot is only an upper bound reached on the fast edge (+48.4, ratio 0.98). The falling edge is slower (-22.2 V/us); the asymmetry is observed, the cause was not isolated (hypothesis: the NMOS diode load gm drops as its current is turned off).

## Notes and limits
- tMAGE-style op check at VCM, ICMR, AC, tran decks all ran with HSPICE; no VPN problem.
- Slew edge window uses the 20/80 % levels of the settled step (high level taken at 215 ns, low at 15 ns); 1 fF derivative sensor on vout.
- PSRR measured with three extra copies (vdd ripple, vss ripple, plus differential and CM copies) in one deck `ac.sp`; DC servo L=1 GH / C=1 GF on amp, plain VCM on the fdiff inverting side.
- Noise, settling, mismatch, corners not run (not requested).
