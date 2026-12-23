# tMAGE V3

Isolated development copy with analysis-scoped generation, restart checkpoints and readable SPICE diagnostics.

See [the V3 implementation and verification notes](docs/44_TmageV3_Implementation.md). Main UI defaults to port 8865 and DA Lab to 8866.

# tMAGE: testbench Multi-Agent Generation Engine

GTU ELM491 graduation project. Given an analog op-amp netlist, tMAGE builds a circuit card (pin roles, topology, input range, bias point) and **script-built, physics-checked HSPICE measurement decks** (gain/BW/PM, CMRR, PSRR, slew rate, offset, power). An LLM planning layer chooses a few numeric parameters per test, and that layer is **measured, not assumed to help**. Sizing and optimisation are out of scope.

**What is and is not claimed (status 2026-12-23, v5.5):**

* Defensible: (1) a script pipeline that derives the card from a netlist and generates self-checking decks; the classic 27 circuits reproduce 1405 metrics with 0 differences across v4.1 to v5.5, and unseen third-party op-amps are measured (see Evidence); (2) a measured LLM role: the LLM adds value only where it was measured to (D4 diagnosis, recommendation rationale, report comments), and adds nothing to topology recognition (see LLM role).
* Not claimed: that LLM agents generate the testbenches better than the script, or that **majority voting verifies results**. Voting is implemented and measured (v5.4, docs/72): no gain over a single model, 4-20x slower, off by default. The DA "162/162" is the score of the script's suggestions.
* Numbers marked "v5.6 (dev)" come from development work after the v5.5 tag and are not held-out results. The held-out run has not been done yet. Open gaps are listed below.

Students: Orhan Haluk Tascioglu, Nisa Bekci. Advisor: Prof. Dr. Engin Afacan.

## Status

Work in progress. Current version: **v5.5** (git tag). Every change set is tagged and checked by a fast suite per step and a full regression (gate and regress27) at each milestone.

| Tag | What changed |
|---|---|
| v4.1 | Classic engine, no LLM decisions (gate 339/90, regress27 1405 metrics, 0 differences) |
| v5.0 | Decision field and skills |
| v5.1 | Recommendations with rationale, similar_runs; a missing bias never stops the run |
| v5.2 | Phase wrap, per-metric rejection, user VSS, temperatures, canary retry |
| v5.3 | Noise, output swing, spec compliance (30 new decks) |
| v5.4 | Block library, netlist understanding, nested subcircuits, LOADBench rules, voting (off) |
| v5.5 | Context-fill guard; unseen circuits: VCM restart, series stacks, DUT extraction, slew pulse |

| | |
|---|---|
| Circuits | DA (diff amp), FCO (folded-cascode OTA), TSO (two-stage op-amp) families, plus unseen third-party op-amps |
| Not supported yet | BGR, LNA drafts; COMP, OSC (flat netlists, no `.subckt`; OSC needs harmonic balance) |
| Technologies | SAED90, SKY130, PTM130, GF180 |
| Simulator | HSPICE X-2025.06-SP2 only |
| LLM runtime | Ollama (Jetson Orin Nano or RTX host); LLM decisions are off by default (`TMAGE_DECISIONS=1` turns them on) |
| UI | Local web UI, stdlib Python only (its texts are still Turkish; translation is planned) |

## Evidence

* Classic 27 circuits: 1405 metrics, 0 differences across v4.1 to v5.5 (regress27); gate 369 files compared, same 120 differing files as v5.4.
* Netlist understanding: LOADBench topology 100/101 (script).
* Unseen third-party op-amps (5 circuits, v5.5, stated keys): strict (all devices saturated) 3 circuits 13/16 in tolerance; accept_unsaturated 2 circuits 7/12; total 20/28.
* Corrected-key layer (proven key errors corrected, stated keys kept; v5.6 dev, not held-out): 23/25. The five circuits were also used for fixing, so this is a development score, not proof.
* Reference-testbench benchmark: 17 circuits keyed by running the designers' own testbenches in HSPICE, with a locked split of 8 held-out circuits and 9 dev circuits (seed 20261223, fixed before any tMAGE run). The held-out run is pending and will be done once, after the freeze. Caveat: most circuits are one family (3-stage, one source).
* Rule audit: 84 rules with numeric constants; 47.5 % of the circuit and measurement rules have a verified method source. The rest are labelled "deneysel" (empirical) in the code.

## LLM role

* Measured value: D4 error diagnosis +1 case (10/12 against 9/12 for the script alone), the recommendation rationale, and report comments.
* Topology recognition: no added value. The LLM anchors on the script default: 48/50 with the default shown, 22/50 without the scores (script alone: 49/50), docs/71.
* Voting is implemented and measured (9-10/12, 4-20x slower, docs/72) and is off by default.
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
| done | Script-first pipeline, web UI, HSPICE through VPN, Golden90 ground truth, deterministic CMRR/PSRR/slew/offset/noise/swing decks, block library, v4.1 to v5.5 tags |
| done | LLM role measured (D4, recommendations, topology, voting); voting off |
| next | **v5.6 milestone**: power over the full supply span (done on dev branch), rule-audit fixes, PM phase unwrap, DC gain read at low frequency, ICMR restart, user VCM outside the script range |
| next | Test-key audit, then the one-shot held-out run on the locked 8 circuits |
| next | v5.7: servo vs plain open-loop criterion, margin sensitivity (50 mV), risky constants, new held-out set (GF180, 1-/2-stage, folded cascode) |
| later | PVT and Monte Carlo, BGR and LNA, COMP and OSC wrapper, Verilog-A in the pipeline, UI translation, final report and presentation |

## Open gaps

Status 2026-12-23. The earlier review items R1-R7 (docs/56, docs/57) are superseded by the list below: R3 (provenance, topology label) was fixed, R6 (no hold-out set) now has a locked hold-out split, R7 (overnight regression) became the milestone regression (gate and regress27). R1, R2, R4 and R5 were not re-verified here; see docs/57.

| Gap | Note |
|---|---|
| Gain on two shuttle dev circuits reads above the reference (+5 to +6 dB) after the low-frequency read fix | root cause open |
| PM for 3-stage circuits: `.option unwrap` and the low-frequency sweep are on different branches; unstable references need an instability flag | merge pending |
| One dev circuit regressed to "no candidate passed the sanity rules" in v5.6 | being fixed |
| Servo vs plain open loop was never compared against Golden90 for TSO90/FCO90 | v5.7 |
| 50 mV saturation margin has no sensitivity study | v5.7 |
| Risky constants: swing band 0.7-1.3, probe offsets, first-order settling, VOV floor | v5.7 |
| Held-out set is narrow (7 of 8 circuits are 3-stage SKY130); keys are our own HSPICE ports and need an audit before the run | caveat, audit pending |
| Slew-rate definition differs from the designers' half-step definition | counted as a miss |
| Rule inventory incomplete; some constants still lack a book source | ongoing |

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

1. `git clone git@github.com:Hymnelaus1/tMAGE.git` (you need to be invited to the private repository).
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

`.ovpn` files, `config/env.sh`, `config/jetson.env`, run outputs and logs are git-ignored. License and site IDs must not be committed. Keep this repository **private**.
