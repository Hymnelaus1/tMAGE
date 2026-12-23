# 70: noise, output swing and spec pass/fail (v5.3 item 3)

Branch v53-meas (base v5.1 68a75bc). Code: `engine/extras.py` (noise, swing), `engine/specs.py` (spec check), report rows in `engine/report.py`, fix rows in `engine/recommend.py`. Tests: `tests/test_extras.py`.

## What runs
For every op-amp run (topology id starting with DA, TSO or FCO, all four PDKs) the pipeline runs two extra tests after the six method tests, in each candidate. They are script tests, no LLM. `TMAGE_EXTRAS=0` or `context.json "extras": false` switches them off. A test that cannot be built or fails is reported as "not measured" with the reason (summary row, Section 4 row, spec table); it never stops the run (`extras.run_all` catches every error except the licence error).

### noise
One DUT copy with differential drive and the DC servo of the ac_loop decision, HSPICE `.noise v(out) vp` from 1 Hz to 1 GHz. Script choices:
- spot densities at 1 kHz and at 1 MHz (a decade below UGF/3 when the UGF is lower, minimum 10 kHz);
- integrated input noise over 1 Hz to 100 kHz (or the UGF when lower), `.meas integ` of inoise^2, square root. Band source: A&H 2e Example 7.5-1 p.407-408;
- thermal floor = minimum of the density between 1 kHz and the UGF; 1/f corner = where the density squared is twice the floor squared (definition of the corner: A&H Eq. 7.5-12).

Book check (script arithmetic from the `.op` table of the same deck): thermal floor against e_eq^2 = 2 e_n1^2 [1 + mean(gmL/gm1 (1+etaL)/(1+eta1))], e_n^2 = 8kT(1+eta)/(3 gm); accepted ratio 0.5 to 2.5 (deneysel). 1/f slope of e^2 between 10 and 100 Hz must lie in -1.5 to -0.6 when the 1 kHz density is above the floor (book: e^2 = B/(W L f), slope -1; window deneysel).

### swing
Inverting amplifier around the DUT (Rin = Rf = 1 Mohm, gain -1, non-inverting input at the card VCM), DC sweep of the input over twice the supply span, 600 points. The output range is the region around mid supply where the closed-loop incremental gain stays within 10 % of its mid value (deneysel; the book says "the linear part of the transfer curve"). The mid gain must be between -0.7 and -1.3, otherwise the test says "loop not working" and is not measured.

Book check: high end against VDD minus the sum of |Vdsat| of the PMOS stack on the output node, low end against VSS plus the NMOS stack, Vdsat from the `.op` table at VCM. When the stack contains an input-pair device (5T) its source node is set by the input, so the limit is VCM -/+ (|Vgs| - |Vdsat|) (Eq. 5.2-12). Accepted difference 150 mV (deneysel).

## Book sources (local texts, pages from the running headers; the OCR page numbers are checked against both neighbouring headers)
| Used for | Source | Page status |
|---|---|---|
| input-referred thermal noise of the diff pair | A&H 2e Sec. 5.2 Eq. 5.2-39, 5.2-41 | p.194, verified (header "194 CMOS AMPLIFIERS" precedes the equations) |
| 1/f input noise of the diff pair | A&H 2e Sec. 5.2 Eq. 5.2-40 | p.194, verified |
| MOS noise generators, (1+eta) | A&H 2e Sec. 3.2 Eq. 3.2-12, 3.2-13 | p.86, inferred (headers 85 and 87 bound the page) |
| op-amp low-noise model, 1/f, thermal, corner | A&H 2e Sec. 7.5 Eq. 7.5-5, 7.5-6, 7.5-8, 7.5-11, 7.5-12 | p.405-406, verified (headers 405, 406) |
| noise band 1 Hz to 100 kHz | A&H 2e Example 7.5-1 | p.407-408, verified |
| PMOS input has less 1/f noise, cascode M8/M9 for PSRR | A&H 2e Sec. 7.5 Fig. 7.5-1 and text | p.403, verified (the heading is printed "7.9" in the local OCR, the numbering is 7.5) |
| Razavi cross-check In^2 = 4kT gamma gm | Razavi 2e Ch.7 Eq. 7.28 | page to be checked (the local text has no page marks) |
| swing measurement method | A&H 2e Sec. 6.6 Fig. 6.6-11 | p.315, verified |
| swing limit VDD - VSD,sat, input-pair limit | A&H 2e Sec. 5.2 Eq. 5.2-12, 5.2-13 | p.185, verified |
| output device sized from the output-range spec | A&H 2e Sec. 6.3 Eq. 6.3-20 | p.272, inferred (headers 271, 273) |
| two-stage relations SR, A_v1, A_v2, GB | A&H 2e Sec. 6.3 Eq. 6.3-1 to 6.3-6 | p.270, verified |
| CMRR | A&H 2e Sec. 5.2 Eq. 5.2-28 | p.191, verified |
| PSRR definition | A&H 2e Sec. 6.4 Eq. 6.4-1 | p.287, verified |
| Cc and gm6 for phase margin | A&H 2e Sec. 6.2 Eq. 6.2-20, 6.2-22 | p.261-262 (the exact page of the pair is not separable) |
| nulling resistor | A&H 2e Sec. 6.2 | p.264, inferred |
| power check | A&H 2e Table 6.3-2 last steps | p.275-276, page to be checked |
| cascode gain | A&H 2e Sec. 5.3 | page to be checked |

## Specs
Flat dict, key = metric_unit_direction: `gain_db_min, ugf_mhz_min, pm_deg_min, bw_khz_min, cmrr_db_min, psrr_db_min, sr_vus_min, vos_mv_max, power_uw_max, noise_1k_nv_max, noise_hf_nv_max, noise_int_uv_max, swing_v_min`.
Entry points: `job.json "specs"` (the UI has a JSON field in the pin panel; the server stores the body as it is), copied to `context.json "specs"` by `handoff.build_context`; `TMAGE_SPECS` (JSON) in the environment for the runners (`run_case.py`, `run_saed.py`, `run_llm.py`, regress27 all go through `Pipeline`, so they read it).
`engine/specs.py evaluate()`: pass / fail / not measured with margin (value - limit for a minimum, limit - value for a maximum) and percent; an unknown key or a non-number is listed as ignored. Offset is compared as |vos| and labelled systematic. The report has "4b. Spec compliance" (only when specs were given), the user limit is added to the "Expected / limit" cell of the measurement row, and every failed spec is an open item `SP#` of Section 7b with fixes from `FIX_TABLE` (`spec_gain_low, spec_ugf_low, spec_pm_low, spec_sr_low, spec_cmrr_low, spec_psrr_low, spec_noise_high, spec_swing_low, spec_power_high, spec_offset_high`, each with book sources or "deneysel"). The LLM never decides pass or fail: the table is script text and the recommendation menu only lets it pick among the script's fixes.

## Not done / limits
- Noise and swing use the script's default servo and VCM, not the values the LLM agent picked for ac_loop.
- The thermal estimate counts only devices whose drain sits on a pair drain; for a telescopic cascode (no such device) it is a lower bound and says so.
- The swing estimate follows a single series stack per side; a stack with a diode-connected or multi-branch output is "not checked".
- The gate builder (`validation/tech/build_decks.py`) now also writes `<circuit>__noise.asm.sp` and `<circuit>__swing.asm.sp` (servo off, no probe): they appear as EXTRA files against the S3 baseline; the baseline was not regenerated.
