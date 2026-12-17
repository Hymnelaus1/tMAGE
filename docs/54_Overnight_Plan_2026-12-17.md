# Overnight plan 2026-12-17 (user asleep; morning report on the desk)

User: "many radical changes today; so we do not rely on luck, 3 tests per area for every topology; morning report."

## Order
1. W11 (running): slew rule (tso Sansen k=1.0, fco ICMR+0.20, LLM range layers 1+3) + DA identity + 6-circuit smoke. Opus reviews the diff.
2. W15: E17 per-edge slew limit for fco (user OK). fco only; DA and tso decks identical; recheck the 3 fco circuits.
3. W16 regression: all 15 circuits (9 DA: DA90_golden, DA90_half, DA90_small, DAX90, DAP90, DAI90, da5_nmos_ref, da5_pmos_ref, da5_nmos_res;
   6 TSO/FCO: TSO90, tso1_90, tso2_90, FCO90, fcpm_90, fcpml_90), every test (ac_loop, cmrr, psrr, tran_slew, offset, power_area),
   qwen3:8b on the Jetson, **3 repeats**, same --bias as the earlier runs.
4. Measured only, NOT applied (user decides in the morning): W13 E18 (CMRR random vs systematic), W14 E21 (ringing-robust slew metric).

## Criteria for the regression (written before)
- Every run finishes; no agent_default, no validator error.
- Spread over 3 repeats per circuit and metric reported; spread 0 expected (W7); any nonzero spread is listed.
- DA: every metric equal to the last DA reference runs (docs/48-49 era, E9 runs) except slew where W11/W15 changed nothing for DA -> must be equal too.
- TSO/FCO: gain within 1 dB of the references (E11 table) — known misses FCO90 +1.87, fcpml +2.37 (vcm, E14) listed, not new failures;
  slew 0.90-1.20 and pair_steer <= 0.2 on all 6; UGF/PM/PSRR within 5 % of the after_e11e13 runs; CMRR labelled systematic.
- Backups before and after every engine change (scripts/backup_version.sh).

## Morning report
docs/55_Morning_Report_2026-12-17.md: what changed in the engine, pass/fail table per topology x metric x repeat, open decisions
(E14 vcm, E18, E21, E10), Phase 0 conclusion, next steps (4060 + router).

## After the morning report (user, 2026-12-17 night)
If the morning results are good: commit this state as **v4** (git: commit + tag/branch v4 on GitHub, same pattern as v2/v3), move work to v4,
and start the majority-voting / multi-model work (4060 + router, docs/52 first step) there. v3 stays as the reference.

## Changed (user, 00:30): fix the docs/56 gaps before voting -> order now follows docs/57
W11 -> W15 (per-edge fco + band) -> W17 (guards R1, labels R4) -> W16 regression (3 repeats, + R1 Phase-0 replay). In parallel: W18 (R2 independent
slew reference, analysis), W19 (R3 provenance/labels/README/errata). R6 hold-out needs circuits from the user. v4 and voting: not before R1-R5 pass.
