# tMAGE V3

Isolated development copy with analysis-scoped generation, restart checkpoints and readable SPICE diagnostics.

See [the V3 implementation and verification notes](docs/44_TmageV3_Implementation.md). Main UI defaults to port 8865 and DA Lab to 8866.

# tMAGE: testbench Multi-Agent Generation Engine

GTU ELM491 graduation project. Given an analog op-amp netlist, tMAGE builds a circuit card (pin roles, topology, input range, bias point) and **script-built, physics-checked HSPICE measurement decks** (gain/BW/PM, CMRR, PSRR, slew rate, offset, power). An LLM planning layer chooses a few numeric parameters per test, and that layer is **measured, not assumed to help**. Sizing and optimisation are out of scope.

**What is and is not claimed (docs/56 independent review, 2026-12-17):**

* Defensible: (1) a script pipeline that derives the card from a netlist and generates self-checking decks, validated on 15 circuits against hand-made decks (DA 162/162, TSO/FCO slew and gain rules, docs/46-49); (2) a measured negative result: small local models (4-8 B, Phase 0, docs/51) add nothing when the script's suggestion is shown (0 independent decisions in 174 values, docs/52) and choose non-physical operating points when it is hidden (for example qwen3:8b vcm 0.84 V on a folded cascode: gain 49 dB against about 63 dB).
* Not claimed: that LLM agents generate the testbenches better than the script, or that **majority voting verifies results**. Voting is implemented (earlier benchmark, docs/23) but not shown to add anything beyond the script's validators; same-model candidates at T = 0.2 are identical. The DA "162/162" is the score of the script's suggestions.
* The validators are not yet a sufficient safety net for LLM freedom (a 15 dB error passes every runtime check, docs/56 C2). Open gaps are in the table below.

Students: Orhan Haluk Tascioglu, Nisa Bekci. Advisor: Prof. Dr. Engin Afacan.

## Status

Work in progress, **results are preliminary**. The model benchmark (9 models x 3 circuits x 3 runs x 3 voted candidates) is finished: [docs/23_Model_Benchmark_Report.md](docs/23_Model_Benchmark_Report.md). Next: mixed-model voting, see [ROADMAP.md](ROADMAP.md).

| | |
|---|---|
| Circuits with script drafts | DA (diff amp), FCO (folded-cascode OTA), TSO (two-stage op-amp) |
| Circuits without drafts yet | BGR (bandgap), LNA |
| Not supported yet | COMP, OSC (flat netlists, no `.subckt`; OSC needs harmonic balance) |
| Technology | SAED 90 nm, HSPICE X-2025.06-SP2 |
| LLM runtime | Ollama on a Jetson Orin Nano (8 GB), models of 4B parameters or more |
| UI | Local web UI, stdlib Python only (its texts are still Turkish; translation is planned) |

## How it works

```
job.json -> context.json -> spec -> scenario -> [DUT precheck]
         -> N candidates { stimulus -> measure -> HSPICE } -> verify (rules; vote available) -> report
```

Design rules that came out of testing small models:

* Everything deterministic is done by **script** (spec, scenario, testbench and `.meas` drafts); the LLM only refines.
* The model gets a **verified draft** plus matching real examples from the kit (RAG) and a short English prompt with a list of known errors and fixes.
* Wrong outputs are meant to be caught by **runtime checks** (sanity ranges, saturation, slew-vs-I/C band). These checks are known to be incomplete (docs/56 C2, gap R1); voting across candidates is available but unproven. A failing test falls back to the script draft and is flagged (the report shows the model's own contribution).
* Everything is English (prompts, context, logs, reports, documents) except the UI texts, code comments and `config/` labels, which are being translated.

## Plan at a glance

✅ done · 🔄 running · ❌ not done yet. Details and order: [ROADMAP.md](ROADMAP.md).

| | Stage |
|---|---|
| ✅ | Local web UI (circuit, topology, technology, analyses, LLM and voting settings) |
| ✅ | HSPICE with the university license through a split-tunnel VPN |
| ✅ | Netlist adaptation to SAED 90 nm |
| ✅ | Script-first pipeline: spec, scenario, testbench and `.meas` drafts, RAG, JSON schema, English prompts |
| ✅ | Candidate voting code, sanity rules, batch runner, full logging (voting is implemented but **not shown to verify anything**, see Open gaps) |
| ✅ | End-to-end runs on DA, FCO and TSO |
| ✅ | Model benchmark on the Jetson (9 models, 3 circuits, 3 runs each) |
| ✅ | Verilog-A toolchain works (smoke test) |
| ✅ | Golden90 ground truth (SAED90 DUTs, golden values, textbook check) and the DA lab (`./run_da_lab.sh`) |
| ✅ | Script-built CMRR, PSRR, slew-rate and offset decks with validators (`engine/detdecks.py`, `rag.detdecks`, default `slots` for DA90), see `docs/39` |
| ✅ | GitHub repository, versions as tags, automatic local and GitHub backup |
| ✅ | Failed-`.meas` parsing bug fixed, all scores recomputed |
| 🔄 | Mixed-model voting (command-r7b, qwen3:4b-instruct, deepseek-coder:6.7b) |
| ❌ | RAG over books and papers (modular RAG study) |
| ❌ | Ablation of the improvements (script-first, drafts, RAG, schema, prompts, language) |
| ❌ | BGR and LNA drafts; COMP and OSC through a `.subckt` wrapper |
| ❌ | Corners x temperature x supply (PVT) and Monte Carlo |
| ❌ | Verilog-A inside the pipeline |
| ❌ | Optional LLM explanation in the report (numbers only from the verify output) |
| ❌ | Per-agent model defaults in the UI, VPN on/off button |
| ❌ | SKY130 / ngspice fallback plan |
| ❌ | Final report and presentation |

## Open gaps (docs/56 review, plan in docs/57)

Status 2026-12-17. Provenance and the topology label (R3) are fixed in this change; the rest is open.

| Id | Gap | Status |
|---|---|---|
| R1 | LLM operating-point errors (15 dB) pass the runtime checks; need saturation-by-margin and a gain-plateau check | open (W17) |
| R2 | Slew validation used the same 1 fF cap sensor as the engine (not independent); runtime band 0.85 vs the 0.90 rule | open (analysis W18, then engine) |
| R3 | Copied suggestions counted as "Agent plan"; report said "Topology: DA" for TSO/FCO; README/ROADMAP claimed voting verifies; docs/47-48 said "independent" | fixed: provenance class `copied_suggestion`, topology label from the card, this README, errata in docs/47-48 |
| R4 | CMRR/Vos/PSRR are systematic only (no mismatch) and graded like real specs; 25 vs 27 degC | open (W17) |
| R5 | Per-edge FCO slew limit (E17) | open (W15) |
| R6 | No hold-out set: TSO/FCO rules were fitted on 6 circuits; one corner only | open (needs at least 4 human-made circuits) |
| R7 | Overnight regression (docs/54) | open |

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
