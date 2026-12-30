# tMAGE V3

Isolated development copy with analysis-scoped generation, restart checkpoints and readable SPICE diagnostics.

See [the V3 implementation and verification notes](docs/44_TmageV3_Implementation.md). Main UI defaults to port 8865 and DA Lab to 8866.

# tMAGE: testbench Multi-Agent Generation Engine

GTU ELM491 graduation project. Given an analog op-amp netlist, tMAGE builds a circuit card (pin roles, topology, input range, bias point) and **script-built, physics-checked HSPICE measurement decks** (gain/BW/PM, CMRR, PSRR, slew rate, offset, power). An LLM planning layer chooses a few numeric parameters per test, and that layer is **measured, not assumed to help**. Sizing and optimisation are out of scope.

> **Note:** This public repository is a cleaned copy; PDK model files, third-party benchmark netlists and course material were removed; see the private project for full validation data.
> Some links, file references and tests below point to removed files. Licence: MIT, see [LICENSE](LICENSE).

**What is and is not claimed (status 2026-12-31, v5.9a):**

* Defensible: (1) a script pipeline that derives the card from a netlist and generates self-checking decks; the full tests of the v5.9 and v5.9.1 tags gave the same 2162 metrics as the reference on the classic 27 circuits (0 differences), and v5.6 to v5.9 were each run once on held-out circuits (see Evidence); (2) a measured LLM role (see LLM role).
* Not claimed: that LLM agents generate the testbenches better than the script, that the LLM improves any measured number, or that **majority voting verifies results** (measured in v5.4, docs/72: no gain over a single model, 4-20x slower, off by default). The DA "162/162" is the score of the script's suggestions.
* Held-out results below are one-shot, script-mode runs. Development scores are labelled as such and are not proof. A held-out set counts once: unseen2 to unseen5 have now been seen, so later results on them are development results only. "In tolerance" means agreement with the designer's testbench, not proof that a value is right.

Students: Orhan Haluk Tascioglu, Nisa Bekci. Advisor: Prof. Dr. Engin Afacan.

## Status

Work in progress. Current version: **v5.9a** (git tag): v5.9.1 plus optional analyses; its full test gave the same scores as v5.9.1. v5.9.1 is v5.9 plus fixes made after its held-out run (IHP items and a bias value given under the pin's own name). Every change set is tagged and checked by a fast suite per step and a full regression (gate and regress27) at each milestone.

| Tag | What changed |
|---|---|
| v4.1 | Classic engine, no LLM decisions (gate 339/90, regress27 1405 metrics, 0 differences) |
| v5.0 | Decision field and skills |
| v5.1 | Recommendations with rationale, similar_runs; a missing bias never stops the run |
| v5.2 | Phase wrap, per-metric rejection, user VSS, temperatures, canary retry |
| v5.3 | Noise, output swing, spec compliance (30 new decks) |
| v5.4 | Block library, netlist understanding, nested subcircuits, LOADBench rules, voting (off) |
| v5.5 | Context-fill guard; unseen circuits: VCM restart, series stacks, DUT extraction, slew pulse |
| v5.6 | Dual-supply power, bias edge grid, phase unwrap, DC gain read at low frequency, ICMR restart ladder, user VCM, plausibility bounds, test tiers, diff explainer |
| v5.7 | New report fields (slew variants, per-rail PSRR, loop gain via .LSTB, VCM source), complementary-input block, technology records; milestone passed, rule audit with 0 WRONG |
| v5.8 | Designer VCM as input (sensitivity band when not given), fully differential reading (`vout_n`), GF180 5 V record, stacked and parallel tails, output DC level and sign-check ladder, separate rows for circuit power and external bias power, slew limit from the peak tail current, measured-oscillation check |
| v5.9 | Pair and tail found from circuit evidence when the topology has no name, bias current entering at a source terminal, slew rate of fully differential circuits, IHP high-voltage transistors, thin saturation margins shown as information, checks that refuse a non-finite or railed result |
| v5.9.1 | IHP resistors and capacitors, bias pin behind an enable switch, a missing transistor model is named first, a bias value given under the pin's own name is used; cards and decks of the other technologies unchanged |
| v5.9a | v5.9.1 plus optional analyses: rejection, closed-loop and settling analyses, noise and swing on request, licence retry. All full-test scores equal v5.9.1 |

| | |
|---|---|
| Circuits | DA (diff amp), FCO (folded-cascode OTA), TSO (two-stage op-amp) families, plus unseen third-party op-amps |
| Not supported yet | BGR, LNA drafts; COMP, OSC (flat netlists, no `.subckt`; OSC needs harmonic balance) |
| Technologies | SAED90, SKY130, PTM130, GF180; IHP SG13G2 only in part (transistors; resistors and capacitors are missing) |
| Simulator | HSPICE X-2025.06-SP2 only |
| LLM runtime | Ollama (Jetson Orin Nano or RTX host); LLM decisions are off by default (`TMAGE_DECISIONS=1` turns them on) |
| UI | Local web UI, stdlib Python only (its texts are still Turkish; translation is planned) |

## Evidence

v5.9 and v5.9.1 full tests (2026-12-30, on each tag; scores are the same for both unless a line says otherwise):

* Classic 27 circuits: 2162 metrics, 0 differences to the reference.
* Golden90: 27/27 in tolerance when the designer's VCM is given, 19/27 when it is not.
* Fast suite (smoke): v5.9 1051 tests, 1050 pass, 1 expected failure; v5.9.1 1063 tests, 1062 pass, 1 expected failure. Block recognition 67/67 in every variant; LOADBench topology 100/101. Injected faults: 10/11.
* Development scores (these circuits were also used for fixing): unseen4 94/103 (held-out with v5.8: 77/103), unseen3 69/71, unseen2 dev split 43/47, old unseen op-amps 22/25.

Held-out runs (keys from the designers' own testbenches, split locked before the run, one shot, script mode, nothing tuned afterwards):

| Set | Engine | Circuits measured | Keys in tolerance (not measured = miss) | Keys in tolerance / measured |
|---|---|---|---|---|
| unseen2 test split | v5.6 | 7/8 | 39/47 | 39/44 |
| unseen3 | v5.7 | 13/17 | 49/71 (supported subset 49/65) | 49/57 |
| unseen4 | v5.8 | 18/25 | **77/103** (supported subset 77/94) | **77/80** |
| unseen5 | v5.9 | 10/18 | **30/66** | **30/35** |

* unseen2: 4 keys pre-registered as not comparable. Misses: one circuit not run (adapter gap), 4 slew-rate keys (likely a definition difference, not verified), 1 PSRR.
* unseen3: single-ended circuits 47/60, fully differential 2/11. Misses: 8 keys measured out of tolerance (mostly differential outputs read single-ended, plus one power-boundary and one CMRR case) and 14 not measured (two engine stops at precheck, unsupported GF180 05v0 devices). Causes are being analysed; see [ROADMAP.md](ROADMAP.md).
* unseen4: 25 circuits, 103 keys. Misses: 3 keys out of tolerance (one gain, two CMRR) and 23 not measured (9: devices without a technology record; 8: topology not recognised; 3: unsupported bias pin; 3: slew and PSRR of fully differential circuits). In the unsupported-topology and bias cases tMAGE stopped with a reason instead of giving a number.
* One unseen4 CMRR miss was examined afterwards: the designer's bench gives 72.1 dB at its output level and 92.9 dB at the level tMAGE uses, so both values are right at their own point. The score was not changed.
* unseen5: 18 circuits, 66 keys, the weakest strict score so far. 21 keys were not measured: 16 on the four IHP circuits (no resistor and capacitor models; bias pin behind an enable switch) and 5 on one circuit whose input pair was not found. 5 keys were out of tolerance: 3 because the designer's bench uses another output level, and 2 because of an engine fault (a given bias voltage was ignored; fixed afterwards, the score was not changed). 3 more circuits need the option that accepts transistors outside saturation; that separate row is 10/10 and is not part of the 30.
* The sets contain different circuits, so the percentages are not a before/after comparison.

## LLM role

**LLM decisions are OFF by default** (decided 2026-12-24, after an on/off run on the development sets with v5.6).

* On/off run, 29 circuits: the LLM overrode no engineering decision (D1-D5); its only picks were report recommendations. Metrics were the same in 28 of 29 circuits, and the median run took 407 s longer. 5 of the 29 circuits fell back to script mode at the start-up check.
* Recommendation validity was 74.5 % against a target of 90 %.
* D4 error diagnosis: 10/12 against 9/12 for the script alone.
* Topology recognition: no added value. The LLM anchors on the script default: 48/50 with the default shown, 22/50 without the scores (script alone: 49/50), docs/71.
* Numbers come from the script; the LLM picks inside script ranges and its numbers are re-checked.

## How it works

```
job.json -> context.json -> spec -> scenario -> [DUT precheck]
         -> N candidates { stimulus -> measure -> HSPICE } -> verify (rules; vote available) -> report
```

Design rules that came out of testing small models:

* Everything deterministic is done by **script** (spec, scenario, testbench and `.meas` drafts); the LLM only refines.
* The model gets a **verified draft** plus matching real examples from the kit (RAG) and a short English prompt with a list of known errors and fixes.
* Wrong outputs are meant to be caught by **runtime checks** (sanity ranges, saturation, slew-vs-I/C band). These checks are known to be incomplete (docs/56 C2, see Open gaps); voting across candidates is available but off by default. A failing test falls back to the script draft and is flagged (the report shows the model's own contribution).
* Everything is English (prompts, context, logs, reports, documents) except the UI texts, code comments and `config/` labels, which are being translated.

## Plan at a glance

Done, running, next. Details and order: [ROADMAP.md](ROADMAP.md).

| | Stage |
|---|---|
| done | Script-first pipeline, web UI, HSPICE through VPN, Golden90 ground truth, deterministic CMRR/PSRR/slew/offset/noise/swing decks, block library, v4.1 to v5.9 tags |
| done | LLM role measured (D4, recommendations, topology, voting, on/off); LLM and voting off by default |
| done | Held-out runs: v5.6 (39/47), v5.7 (49/71), v5.8 (77/103) and v5.9 (30/66) |
| done | v5.8: fully differential reading, tail classification, output DC level, GF180 5 V, power boundary |
| done | LLM diagnosis with a lesson database, measured on newly injected faults: did not beat the rules, stays off |
| done | v5.9.1: IHP passives and enable-switch bias, without any change for other technologies |
| running | BGR on SAED90: the first locked exam failed (7/80 keys, gate 76); the second locked exam failed (37/73, gate 70): the engine refuses structures it does not recognise; the SAED90 gate is not passed and Sky130 has not started |
| running | BGR in stages: SAED90 first, then SKY130, then GF180 |
| later | PVT and Monte Carlo, LNA, COMP and OSC, final report and presentation |

## Open gaps

Status 2026-12-30.

| Gap | Note |
|---|---|
| IHP resistors and capacitors have no model in the technology record | next version |
| A bias current that reaches its mirror through an enable switch is not supported | next version |
| The input pair of some fully differential circuits is not found; tMAGE stops with a reason | being analysed |
| Source and drain written in reversed order can hide the input pair | open |
| Offset of fully differential circuits is not measured | later |
| CMRR can depend strongly on the output DC level (20 dB within 10 mV in one matched circuit) | read it together with the operating point |
| Slew-rate definition differs from some designers' definitions | shown as separate rows |
| Rows can be marked "Failed" by the saturation-margin guard although a value is reported | do not read them as passing design checks |
| Loop-gain fields are missing in some batch runner reports | runner test list |
| Some constants have no book source | labelled "deneysel" |

Textbook check exists for the single-stage DA only; for TSO/FCO it is "no formula" in the report.

## Architecture

![System overview](docs/images/architecture.png)

![Pipeline and verification](docs/images/pipeline.png)

![Project node map](docs/images/project_map.png)

Project node map: every script and module, what it does and how they connect (also as an editable Obsidian Canvas: `docs/26_Project_Map.canvas`, generated by `scripts/make_project_map.py`).

Vector versions: [architecture.svg](docs/images/architecture.svg), [pipeline.svg](docs/images/pipeline.svg). They are generated by `scripts/make_figures.py` (render PNGs with `rsvg-convert -w 1500 docs/images/<name>.svg -o docs/images/<name>.png`).

## Repository layout

| Path | Content |
|---|---|
| `app/` | Web UI (`server.py`, `static/index.html`) |
| `config/` | topology/technology/analysis catalog, stage schemas, agent prompts, `prompt_versions/` |
| `engine/` | pipeline, context hand-off, RAG and script drafts, Ollama client, HSPICE runner, batch runner |
| `scripts/` | VPN service, model benchmark, mixed-model voting, ranking, findings scanner |
| `docs/` | Obsidian vault: design notes, change log, observed errors, prompts, HSPICE manual notes |

Included: the kit netlists and parameter files (`knowledge/inputs`, `knowledge/examples`) and the SkyWater device models (Apache-2.0), because the RAG step and the batch runner read them.

Not in the repository (git-ignored, see `.gitignore`): Synopsys tools, PDK and manual, the VPN helper, vendor process models (`130nm.txt`, `inductor.txt`, `mimcap.txt`; get them from the university kit), simulator output files, run outputs (`runs/`, `batch/`) and local config (`config/env.sh`, `config/jetson.env`).

## Quick start

```bash
cp config/env.sh.example config/env.sh      # tool paths and license server
cp config/jetson.env.example config/jetson.env
source config/env.sh
./run.sh                                    # UI at http://127.0.0.1:8765
python3 engine/batch.py --only DA --reps 3 --n 3 --voters qwen3:4b-instruct,qwen3:4b-instruct,qwen3:4b-instruct --agent qwen3:4b-instruct
```

Requires Python 3.9 (standard library only), HSPICE X-2025.06-SP2 with a reachable license (university VPN), the SAED 90 nm PDK and an Ollama server with the models you select.

## Setting up as a collaborator

1. `git clone https://github.com/Hymnelaus1/tMAGE.git`
2. Copy `config/env.sh.example` to `config/env.sh` and `config/jetson.env.example` to `config/jetson.env`, then fill in your own paths, license server and Ollama address. These files stay local.
3. Put the files that are not shared (vendor process models, Synopsys PDK/tools) in place from the university kit.
4. Optional automatic backup: `scripts/install_backup.sh` (git post-commit hook plus a 2-hourly timer; local copy in `/data/tmage_backups`, push to `origin`).
5. Do not commit run outputs, credentials or local config. Check `git status` before every commit.

## Versions

Every version is tagged; `git log --oneline` and the GitHub tags/releases list them.

| Tag | What it is |
|---|---|
| `v0.1.0` | First version: UI, pipeline, logging, docs |
| `v0.2.0` | Improved mode: script-first spec/scenario, drafts, RAG, batch runner |
| `v0.3.0` | English prompts, HSPICE-manual rules, benchmark and findings tooling, prompt versions |
| `v0.3.1` | Pitfalls aggregated from the first benchmark logs (proposed, not yet active) |

Earlier prompt sets are kept as files in `config/prompt_versions/` (`v1_old`, `v2_manual`, `v3_pending_pitfalls.json`).

## Known issues

* Voting is not a verifier: same-model candidates are identical at T = 0.2 and models that deviate from the script err in the same direction (docs/56).
* Models of different families rarely agree on small circuits without script drafts; see the benchmark report.
* Sizes come from 130 nm kit netlists, so results validate the flow, not a real 90 nm design.
* `gpt-oss:20b` crashes Ollama on the 8 GB Jetson.
* Small models never wrote a working CMRR, PSRR or slew-rate deck; for DA90 the script now writes the cmrr, psrr, tran_slew and offset decks (`rag.detdecks`, default `slots`; `off` restores the old behaviour) and the model only fills VCM, VBIAS, CL and pulse levels. The model still writes ac_loop and power_area. A correct CMRR/PSRR/SR/offset therefore no longer measures the model (docs/39).
* The old sanity range for CMRR/PSRR (0..220 dB) accepts 0 dB and 0.129 dB results; the validators in `engine/detdecks.py` only run for the script-built tests.

## Documentation

`docs/` also opens as an Obsidian vault (Obsidian > *Open folder as vault* > `docs/`).

Latest state (2026-12-17): `docs/56_Independent_Review_2026-12-17.md` (what the evidence supports), `docs/57_Plan_Review_Fixes_2026-12-17.md` (fix plan R1-R7), `docs/recommendations_log.md` (E-items), `docs/52_Handoff_2026-12-16.md`, `docs/53_Sansen_Review_2026-12-16.md`.

Earlier state (2026-12-02): `docs/39_Deterministic_Decks_and_Prompt_Runs_2026-12-02.md` (why CMRR/PSRR/slew decks are now written by the script, the method, results of 12 LLM runs on two hosts) and `docs/38_Weekly_Breakage_Log_2026-12-02.md` (what was broken).

Start with `docs/17_Handoff_for_new_chat.md` (project state, access, lessons) and `docs/18_Change_Log_Benchmark.md` (chronological change log).

All run logs and the error/fix table: `docs/24_All_Runs_Log.md`. Model results: `docs/23_Model_Benchmark_Report.md`.
Session notes (rules, decisions, open items, plans): `docs/25_Session_Notes_2026-10-26_to_28.md`.

## Privacy

`.ovpn` files, `config/env.sh`, `config/jetson.env`, run outputs and logs are git-ignored. Licence files, site IDs, PDK model files and third-party benchmark netlists are not part of this public copy.
