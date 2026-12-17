# 59 — Plan: removing the SAED90 dependency (technology-independent tMAGE)

**Date:** 2026-12-17
**Planner:** Opus 5.5. **Workers:** Sonnet 5.5, one engine step at a time.
**Source audit:** `validation/r6_pdk/README.md`. The IDs used below (A1–A7, B1–B12, C1–C4) are the audit's.
**User decisions (2026-12-17):**
- Step 1: tech record. Step 2: device path read from the `.op` table, option (b), with a tech-record field as a fallback.
- Constants: derive from the circuit's own measured quantities, option (ii); where that is impossible, use a fraction of VDD, option (i).
- Device data: automatic characterisation, plus A_VT from the PDK's mismatch models, plus an "unknown" label when no source exists.
- Pins: tests map them automatically; users map them in the UI.
- Strategy B: step by step with gates. **If a step's gate fails, do not go on to the next step**; report the problem as Problem / Cause / options and let the user decide.

## Working rules (every step)
1. **Acceptance first.** Before the worker changes code, it writes the step's acceptance into `validation/tech/S<n>/CRITERIA.md`. Acceptance is never changed after a run.
2. **Backups.** Run `scripts/backup_version.sh tech-S<n>-once` before the step and `tech-S<n>-sonra` after it. Work on git branch `tech-indep`, which starts from v4 after W21 is accepted. Rollback points: tag `v4.0` and the tag of the previous step.
3. **SAED90 gate.** The SAED90 decks (15 circuits × 6 tests, plus cards) must be byte-identical to the S0 baseline. Any intended difference is listed and explained. A difference that changes a SAED90 number needs a user decision before it is accepted.
4. **Commits.** When a gate passes, the planner reviews the diff, then commits locally and tags `tech-S<n>`. No push without the user. No Claude attribution.
5. **No LLM arithmetic.** Every number comes from a script.
6. **One worker on engine files at a time.** Research and measurement workers may run in parallel.

## S0 — Baseline (no engine change)
**Goal:** freeze the reference outputs.
**Work:**
- Generate every SAED90 deck and card with the accepted v4+W21 engine into `validation/tech/baseline/`.
- Store their sha256 values.
- Record the reg3x metrics (or the W21/broad-test metrics) as the numeric baseline.
- Write `validation/tech/gate.sh`. It builds the decks, compares them with the baseline and prints the differing files.

**Gate:** running `gate.sh` against itself shows 0 differences, and it gives the same result on two runs.

## S1 — Tech record and hard stops (A2, A3, A4, A7, B11, B12, D3 + the "no MOSFET" check)
**Work:**
- Extend the technology entry in `config/catalog.json`. Alternatively use one JSON file per technology in `config/tech/`; the worker proposes which, and the planner decides. The fields are:
  - `id`, `label`, `simulator`, `vdd`, `vss`, `temp_nom`;
  - `lib_lines` per corner (full HSPICE lines with `{pdk}`), `extra_libs` per corner;
  - `devices` (model-name regex per role), `device_style`/`inner_element` (optional, used by S2);
  - `scale_note`;
  - `mismatch` (optional, used by S4).
- Remove the saed90-only stops (`pipeline.py:333`, `autocard.py:124`). Make `lib_line` generic. Have `cardgen` and `batch` take the lib lines from the record.
- VDD has no 1.2 default: it comes from the record or the user, otherwise it is an error.
- `TEMP_C` comes from `temp_nom`.
- Add a post-run check: if the `.lis` shows `# mosfets = 0` while the netlist has transistors, it is an error.
- Write tech records for gf180, sky130 (hspice_copy), ihp (converted copy) and ptm130. The PDK paths are under `~/pdks/`.
- `app/da_lab*` stays SAED90 by design (D1, D2); it is out of scope.

**Gate:**
- SAED90 byte-identical.
- All self-tests pass, apart from the known pre-existing failure.
- For LPCAS GF180 the engine builds and runs a `.op` deck through the pipeline, and its Idd is within 1 % of the W24 value (18.77 µA).
- A deck with the unconverted IHP models is stopped with the "no MOSFET" error.

## S2 — Device path from the `.op` table (A1, A5, A6)
**Work:**
- Add one function, `mos_path(dev)`, that resolves each DUT transistor's real element path from the HSPICE `.op` MOSFET table. Examples: `xdut.m2` for SAED90, `xdut.xm2.m0` for X-wrapped PDKs. When the table is ambiguous, fall back to the tech record's `inner_element`.
- Use `mos_path` everywhere the engine prints, measures or parses: `lx*`/`lv*` prints, `i1()`, `guards.parse_op` and the textbook device reads.
- `map_model` becomes the identity when the netlist already uses the user's technology. The n12/p12 conversion stays only for the old SAED90 adapt path.

**Gate:**
- SAED90 byte-identical.
- For LPCAS (GF180), BAIcO (PTM), kburp (SKY130) and one IHP test circuit, every DUT transistor is found, with Vds, Vdsat, Vth, gm and Id read.
- The saturation-margin guard runs on LPCAS.
- Device count equals the netlist count.

## S3 — Absolute constants (B1, B2, B4, B6, B7, B9, B10), one group at a time
For each group, the worker:
1. proposes a formula, using option (ii) "from the circuit's own measured quantities" where possible and option (i) "fraction of VDD" otherwise, with the reasoning and a source if one exists;
2. measures the effect on all 15 SAED90 circuits;
3. reports, per circuit, the old and new values of every changed deck parameter and metric.

If a SAED90 deck changes, stop and let the user decide before adopting the change.

| Group | Constants | Proposed direction |
|---|---|---|
| S3a | B10 time scales: PW, PW_SLEW, TD, TE, tran step, AC upper frequency | slew pulse width derived from the step and the predicted SR (I_tail/C_L) with a margin; AC sweep upper limit from the predicted UGF |
| S3b | B1, B2 slew steps (SLEW_EXT 0.20, SLEW_MIN_STEP, TSO_SLEW_HALF) | fco step from ICMR and output range (card values); fallbacks as fractions of VDD |
| S3c | B4 FOLLOW_TOL | fraction of the step size |
| S3d | B6 guard margin and probe offsets | margin = max(policy floor, x·Vdsat) with x proposed and measured; probe offsets as fractions of the saturated vcm range. The item-6 decision (follower guard) is taken here too |
| S3e | B7 detdecks defaults and ranges | from card ICMR, VDD and output range |
| S3f | B9 cardgen bias search (sweep range, Vov window, target, IBIAS grid, ICMR step) | sweep range from VDD; Vov window from the device characterisation (S4); ICMR step as a fraction of VDD |

**Gate per group:** SAED90 either unchanged or changed exactly as reported and approved, and LPCAS runs that test end to end. For example, after S3a the slew test completes on LPCAS: its SR is 0.26 V/µs, so it needs a pulse of at least 4 µs.

## S4 — Device and process data (C1, C2)
**Work:**
- **Auto-characterisation script.** For each device type of a technology, it runs Id–Vgs and `.op` sweeps at the given L and records Vth, Vdsat, gm/ID and the Vov-to-gm/ID relation into `knowledge/tech/<id>/devices.json`.
- **Mismatch.** Read A_VT from the PDK's mismatch or statistical models where they exist (GF180, IHP; SKY130 if present). SAED90 stays at the current Pelgrom estimate, labelled as an assumption. Where no source exists, write "unknown".
- **Golden90 table.** Keep it for SAED90. Add a test that the auto-characterisation reproduces the SAED90 DEVICE_TABLE.

**Gate:**
- On SAED90, the auto-characterisation is within 5 % of DEVICE_TABLE on Vth and µCox. A larger difference is reported, not tuned.
- The A_VT source is recorded for each technology.
- SAED90 decks are byte-identical.

## S5 — Automatic pin mapping in the test harness (C3)
**Work:** the harness maps pins from the source repos' testbenches. The UI keeps the user's mapping.
**Gate:** all hold-out candidates have complete pin and role maps, and the planner checks them against the source testbenches.

## S6 — Hold-out runs in their own PDKs
**Before running**, the user approves `validation/tech/S6/CRITERIA.md`, written in advance. It holds the comparison tolerances against the published numbers, which the planner proposes:
- **LPCAS GF180** (published): gain 79.8 dB, UGF 381 kHz, PM 89°, CMRR 97 dB, PSRR 78 dB, SR 0.26 V/µs.
- **BAIcO (PTM130):** no published results, so it is a structural and sanity test only.
- **kburp (SKY130):** Vbn forced to 0.7 V; local only, because it has no licence.
- **IHP:** JKU circuits need an xschem export and the sg13cmos5l models, so they are optional.

**Then:**
- Run with qwen3:8b, 3 repeats.
- Report each metric against the published value and against the textbook/check range.
- Report the guard results and the provenance counts.

**Gate:** the approved criteria. Afterwards, the LLM "question → script → plausibility check" flow (docs/55 §8) is tested on these unseen circuits.

## Order and stopping
S0 → S1 → S2 → S3a…S3e → S4 → S3f (needs the S4 characterisation) → S5 → S6. Any failed gate stops the chain. The planner then reports Problem / Cause / 2–4 options, and the user picks.
