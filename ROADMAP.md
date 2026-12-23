# Roadmap

Status: `done`, `running`, `next`, `later`. Order inside a section is priority. Current version: v5.5 (tag). Plan date: 2026-12-23.

## Current framing

The contribution is a **script-based, physics-checked testbench generator** (card from netlist, self-checking decks) with an **LLM layer whose value is measured**: D4 diagnosis, recommendation rationale and report comments help; topology recognition does not (the LLM anchors on the script default); voting was implemented and measured (no gain, 4-20x slower) and is off by default. The script computes every number and the topology label; the LLM picks inside script ranges and is re-checked. Accuracy comes before new features. HSPICE is the only simulator.

## Done

- [x] Web UI, pipeline, logging, docs (`v0.1.0`); script-first drafts, batch runner (`v0.2.0`); English prompts, benchmark tooling (`v0.3.0`)
- [x] Model benchmark (9 models, 81 runs, `docs/23_Model_Benchmark_Report.md`)
- [x] Golden90 ground truth, deterministic CMRR/PSRR/slew/offset decks
- [x] v4.1 to v5.5: decision field, recommendations and similar_runs (docs/68, 69), noise/swing/spec compliance (docs/73), block library and netlist understanding (docs/71), voting measured and kept off (docs/72), unseen benchmark (docs/70), context-fill guard
- [x] Verilog-A toolchain smoke test
- [x] GitHub repository (private), tags, automatic backup

## v5.6 milestone (next)

* `running` Dev fixes on unseen circuits: DC gain read at low frequency (1 mHz start, flatness check), ICMR restart (small offset first, edge marked), user VCM outside the script range measured with a warning, one regression to fix.
* `next` Power over the full supply span (A&H 2e Eq. 5.2-47; page check pending).
* `next` Rule-audit fixes: remove the IHP-fitted regex, single slew bound, citations into comments, new constants labelled "deneysel".
* `next` PM: `.option unwrap`; PM <= 0 on 3-stage circuits flagged as unstable by Bode.
* `next` Merge of the branches, diff explainer for the milestone (the AC decks change by design), full regression (gate, regress27, 15 SAED90 vs Golden90, 8 faults, blocks, LOADBench), LLM re-check (D4, prompt size).
* `next` Audit of the 8 held-out reference ports (conditions, loads, corner), before the run.
* `next` **One-shot held-out run** on the locked 8 circuits (split fixed with seed 20261223), nothing changed after seeing it, every miss gets a cause. Caveat: 7 of 8 circuits are 3-stage SKY130.

## v5.7 (after the held-out run)

* `next` Servo vs plain open-loop criterion, compared with Golden90 for TSO90/FCO90.
* `next` Sensitivity of the 50 mV saturation margin and the double margin.
* `next` Risky constants: derived swing band, probe offsets scaled with ICMR, two-pole settling, VOV floor vs temperature.
* `next` Three-stage PM (Nyquist note), complementary-input block, CMRR misses on two old unseen circuits.
* `next` New held-out set (15-20 circuits, GF180 and SKY130, 1-/2-stage, folded cascode, telescopic) with the split fixed before any run.
* `later` Rule inventory completion, LLM host robustness, "design observations" report section.

## Later

* `later` Corners x temperature x supply (PVT) and Monte Carlo.
* `later` BGR (temperature and supply sweeps, start-up) and LNA (S-parameters) drafts.
* `later` COMP and OSC through a `.subckt` wrapper step; OSC needs harmonic balance.
* `later` Verilog-A: choose the use case (ideal behavioural blocks in testbenches first), wire it into the pipeline and UI (rules: `docs/21_HSPICE_Manual_Notes.md`).
* `later` UI texts, code comments and `config/` labels translated to English.
* `later` Per-agent model defaults and saved profiles in the UI, VPN on/off button.
* `later` Final report, presentation, result tables generated automatically, README polish, release tag.

## Dropped

* SKY130 / ngspice fallback plan: HSPICE is the only simulator.
* Mixed-model voting: done and measured (docs/72), no gain, off by default.
* RAG over books and papers: dropped in favour of recommendations with rationale plus similar_runs (docs/68).
