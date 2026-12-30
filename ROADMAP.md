# Roadmap

Status: `done`, `running`, `next`, `later`. Order inside a section is priority. Current version: v5.9a (tag). Plan date: 2026-12-31.

## Current framing

The contribution is a **script-based, physics-checked testbench generator** (card from netlist, self-checking decks) with an **LLM layer whose value is measured**: D4 diagnosis gains one case (10/12 against 9/12); topology recognition does not (the LLM anchors on the script default); an on/off run changed no engineering decision, so LLM decisions are off by default (2026-12-24); voting was implemented and measured (no gain, 4-20x slower) and is off by default. The script computes every number and the topology label; the LLM picks inside script ranges and is re-checked. Accuracy comes before new features. HSPICE is the only simulator.

## Done

- [x] Web UI, pipeline, logging, docs (`v0.1.0`); script-first drafts, batch runner (`v0.2.0`); English prompts, benchmark tooling (`v0.3.0`)
- [x] Model benchmark (9 models, 81 runs, `docs/23_Model_Benchmark_Report.md`)
- [x] Golden90 ground truth, deterministic CMRR/PSRR/slew/offset decks
- [x] v4.1 to v5.5: decision field, recommendations and similar_runs (docs/68, 69), noise/swing/spec compliance (docs/73), block library and netlist understanding (docs/71), voting measured and kept off (docs/72), unseen benchmark (docs/70), context-fill guard
- [x] v5.6: power over the full supply span, rule-audit fixes, phase unwrap, low-frequency DC gain read, ICMR restart, user VCM, test tiers, diff explainer
- [x] v5.6 one-shot held-out run (unseen2 test split): 7/8 circuits, 39/47 keys (39/44 of the measured ones)
- [x] v5.7: new report fields (slew variants, per-rail PSRR, loop gain, VCM source), complementary-input block, technology records; milestone passed (regress27 1432 metrics, 0 differences; Golden90 19/27, none farther)
- [x] v5.7 one-shot held-out run (unseen3): 49/71 strict (supported 49/65), 49/57 measured, 13/17 circuits
- [x] LLM on/off run on the development sets: default stays OFF
- [x] v5.8: fully differential reading, tail classification, output DC level, GF180 5 V, power boundary, designer VCM, slew limit and oscillation check (full tests run twice, same results)
- [x] v5.8 one-shot held-out run (unseen4): 77/103 strict (supported 77/94), 77/80 measured, 18/25 circuits
- [x] LLM diagnosis with a verified lesson database, two pre-registered rounds: did not beat the rules, stays OFF
- [x] v5.9: evidence path for unnamed topologies, source-side bias current, slew rate of fully differential circuits, IHP high-voltage transistors (regress27 2162 metrics, 0 differences; unseen4 as development set 94/103)
- [x] v5.9 one-shot held-out run (unseen5): 30/66 strict, 30/35 measured, 10/18 circuits; IHP 0/16
- [x] v5.9a: v5.9.1 plus new analyses (optional rejection, closed-loop and settling analyses, noise and swing on request, licence retry); full test on the merge gave the same scores as v5.9.1
- [x] v5.9.1: IHP resistors and capacitors, bias current through an enable switch, clearer message for a missing transistor model (106 cards of the isolation check: no change outside IHP except one refusal text; full tests give the same scores as v5.9)
- [x] Verilog-A toolchain smoke test
- [x] GitHub repository (private), tags, automatic backup

## After v5.9

* `running` New optional analyses (off by default) and a wider check of noise and output swing.
* `running` BGR in stages with a gate after each: SAED90 (at least 95 % of the reference values), SKY130, GF180. First locked SAED90 exam: 7/80, failed (mainly no 2.5 V transistors and unknown core structures). Second locked exam: 37/73, failed (gate 70): all 37 measured keys right, but 4 of 8 healthy circuits were refused because the engine does not recognise their structure. The SAED90 gate is not passed; Sky130 has not started.
* `next` Review of thresholds without a textbook source. New engine rules need a source and a person's decision; no rule is added to match a single published number, and nothing is added automatically.

## Later

* `later` Corners x temperature x supply (PVT) and Monte Carlo.
* `later` LNA (S-parameters) drafts.
* `later` COMP and OSC through a `.subckt` wrapper step; OSC needs harmonic balance.
* `later` Verilog-A: choose the use case (ideal behavioural blocks in testbenches first), wire it into the pipeline and UI (rules: `docs/21_HSPICE_Manual_Notes.md`).
* `later` UI texts, code comments and `config/` labels translated to English.
* `later` Per-agent model defaults and saved profiles in the UI, VPN on/off button.
* `later` Final report, presentation, result tables generated automatically, README polish, release tag.

## Dropped

* SKY130 / ngspice fallback plan: HSPICE is the only simulator.
* Mixed-model voting: done and measured (docs/72), no gain, off by default.
* RAG over books and papers: dropped in favour of recommendations with rationale plus similar_runs (docs/68).
