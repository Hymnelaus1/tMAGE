# Roadmap

Status: `done`, `running`, `next`, `later`. Order inside a section is priority. Current version: v5.7 (tag). Plan date: 2026-12-24.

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
- [x] Verilog-A toolchain smoke test
- [x] GitHub repository (private), tags, automatic backup

## v5.8 (next)

unseen3 has been seen, so anything gained on it from now on is a development result, not held-out evidence.

* `next` **WP1 FD differential reading:** optional `vout_n` pin role; AC, CMRR and PSRR read differentially; refuse a half-circuit number when a second output is detected but not given.
* `next` **WP2 tail classify:** follow the tail through series devices to a rail and allow parallel stacks, so that telescopic circuits are recognised.
* `next` **WP3 output DC target:** keep the DC output inside the swing (sign-check retry ladder, servo only when the plain output would be out of range or saturation). Touches every AC result, so it is checked offline first and integrated last.
* `next` **GF180 05v0:** device models, technology record entries and `.lib` corner cards.
* `next` **Power boundary:** headline power counts the DUT supply pins; bias sources added by tMAGE go to a separate row. Switched only if no in-tolerance key goes out.
* `next` Smaller items: triode nulling-resistor exemption, loop-gain fields in all reports, faster pair search on large netlists, rule labels.
* `next` Milestone: full regression, gate, Golden90 >= 19/27 and none farther, development sets at least as good as v5.7. If only WP3 fails, v5.8 ships without it.

## After v5.8

* `next` **unseen4:** a new held-out set (18-22 circuits: fully differential, telescopic, GF180 05v0, non-SKY130 cards, low gain), sourced and ported apart from development, no designer core reused, locked by hash, run once on v5.8.
* `next` LLM fixes (citation format, start-up check, recommendation validity), then the on/off run again. Default ON is reconsidered only if those checks pass.
* `later` BGR (temperature and supply sweeps, PSRR, start-up) against the Golden90 reference.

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
