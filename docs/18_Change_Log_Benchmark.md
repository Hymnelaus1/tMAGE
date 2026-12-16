# Change and operations log (benchmark session)

This note records the operations of the session in order. New entries are added at the bottom. The first day is in [[15_Change_Log_Early]].

## 2026-10-26

- **Health check:** VPN active (tun0 exists, license port reachable, public IP outside the VPN). Jetson Ollama responds, 9 models listed, none loaded. No batch running. 22 uncommitted changes in git.
- **Decision (user):** Download new models: `qwen2.5-coder:7b`, `deepseek-coder:6.7b`, and the Q8 versions of the 4B models. Measurement scope: full (3 runs x 3 candidates). Models below 4B (granite4:3b, qwen2.5-coder:3b) and `gemma4:e2b-it-qat` (effectively ~2B) are not used.
- **Code:** the `--voters` and `--agent` options were added to `engine/batch.py` (each model can be run on its own).
- **Script:** `scripts/model_bench.sh` added. For each model DA, FCO, TSO x 3 runs x 3 candidates; output `<outdir>/<model>/`, progress log `<outdir>.log`.
- **Server:** the UI server was started with `./run.sh` (the batch needs it). Log: `runs/server.log`.
- **Download:** a pull request for 4 models was sent to the Jetson (`bench/pull.log`). The Q8 tag names were guesses; they would be corrected if they failed.
- **Pending:** `scripts/model_bench.sh` to be started when the downloads finish.
- **Verilog-A:** `gcc` and `glibc-devel` were installed by the user. Smoke test in `work/va_test/`: `.hdl gain.va` + an `X` instance, HSPICE `.meas` gain 20.0 dB for `A=10` (as expected). The Verilog-A compile chain works; it is not wired into the flow yet.
- **Notes:** [[19_Agent_Prompts]] (prompts generated from the config) and [[20_Observed_Errors]] (error/fix table) added.
- **Download:** `qwen2.5-coder:7b`, `deepseek-coder:6.7b`, `qwen3:4b-instruct-2507-q8_0` done; `qwen3.5:4b-q8_0` in progress.
- **Prompts translated to English:** all `goal` fields in `config/stages.json` and the baseline system prompt in `engine/handoff.py` were translated to English. The agent is now named by its stage id instead of the Turkish `label`. Backup: `config/stages.json.bak`. The remaining Turkish was only in UI `label` fields (not sent to the LLM).
- **PDF:** `~/Downloads/hspice_sa.pdf` = HSPICE User Guide: Simulation and Analysis, 1024 pages, 14 MB.
- **Manual extraction:** `hspice_sa.pdf` was converted to text (`knowledge/manual/hspice_sa.txt`, must not be committed). 8 rules and 3 error/fix entries from the `.MEASURE` chapter were added to the `measure` agent in `config/agent_prompts.json` (backup: `agent_prompts.json.bak`). The Verilog-A rules are in [[21_HSPICE_Manual_Notes]], not wired into the flow yet. [[19_Agent_Prompts]] was regenerated.
- **Warning:** the manual is B-2008.09, the installed HSPICE is X-2025.06-SP2. New rules must be verified with HSPICE before measuring.
- **Downloads complete:** all four models (`qwen2.5-coder:7b`, `deepseek-coder:6.7b`, `qwen3:4b-instruct-2507-q8_0`, `qwen3.5:4b-q8_0`).
- **Verification (HSPICE X-2025.06):** the new `.meas` forms worked in `work/meas_test/`: `max vdb`, `trig at=1 targ vdb val=0 fall=1` (ugf 1.5919 GHz, theory 1.59 GHz), `find vp when vdb=0`, `param='gain-3'`, `trig/targ rise=1`, `deriv ... when`. On the first try ugf was "failed" because the sweep ended at 1 GHz (not a syntax problem); this confirmed the rule "0/failed = the measure did not run".
- **Benchmark started:** `scripts/model_bench.sh batch/model_bench_20261026` (DA/FCO/TSO x 3 runs x 3 candidates, each model on its own). Order: qwen3:4b-instruct, qwen3.5:4b, qwen2.5:7b, qwen2.5-coder:7b, qwen3:4b-instruct-2507-q8_0, qwen3.5:4b-q8_0, command-r7b, ministral-3:8b, deepseek-coder:6.7b. Progress: `batch/model_bench_20261026.log`.
- **Prompt versions kept:** `config/prompt_versions/v1_old` (old) and `v2_manual` (improved with the manual, used in the measurement). To go back, copy the two JSON files in v1_old into `config/`. `config/` is not changed while a measurement runs (prompts are read on every call).
- **Decision (user):** the measurement will be completed even if it takes about 20 hours; it is critical for seeing the errors in the data.
- **Error analysis (read only):** the failure of qwen2.5:7b FCO runs 1/2 has two parts: (A) `sim.py read_measures()` mixes up a failed `.meas` result with the `temper`/`alter#` column and produces a fake 25.0/1.0 value (code bug), (B) the model's offset `.meas at=0.6` is outside the `.dc` range (-0.05..0.05) (model/prompt error). Details in [[20_Observed_Errors]]. The proposed pitfalls are in `config/prompt_versions/v3_pending_pitfalls.json`, **not active**; they will be added to `agent_prompts.json` when the measurement is over. The `sim.py` fix will also be made then.
- **Automatic findings log (user decision: "log automatically, decide afterwards"):** `scripts/scan_findings.py` (read only) scans the benchmark folder and produces `docs/22_Benchmark_Findings.md`: run status, majority, fake 25.0/1.0 values, number of failed `.meas`, tests that fell back to drafts, the most frequent problems. `scripts/scan_loop.sh` runs it every 30 minutes and does a final scan when the benchmark ends. It does not touch the measurement, `config/` or `engine/`. The decisions (adding pitfalls, the `sim.py` fix, recomputation) come after the measurement.

## 2026-10-27

- **Decision (user):** when the benchmark is over, look at the table and run mixed-model majority voting with the 3 best LLMs for each circuit; the aim is to see whether diverse voting gives results.
- **Preparation (read only / new files):** `scripts/rank_models.py` (ranking per circuit: clean majority 60 %, reference accuracy 30 %, speed 10 %; a candidate with a `failed` measure does not count as clean) and `scripts/mixed_vote.sh <out> DA=a,b,c FCO=... TSO=...` (3 different models, one model per candidate). Not run yet. Ranking and the mixed run come after the `sim.py` fix.
- **Git (user decision: keep the old versions):** two commits were made. `b818932` holds the previous session's work; `engine/handoff.py` and `config/stages.json` stand there **in their old Turkish form**. The next commit adds the English prompts, the manual rules, `prompt_versions/`, the benchmark scripts and docs 18-22. `batch/` and `work/` were added to `.gitignore`. The license server IP was removed from the log. No remote yet, nothing pushed.
- **GitHub preparation (user request):** `README.md` (rewritten in English, keeping the Obsidian/Python/privacy notes of the original Turkish README, whose old version is in git history) and `ROADMAP.md` added. Version tags: `v0.1.0`, `v0.2.0`, `v0.3.0`, `v0.3.1`.
- **GitHub (user request):** private repository `Hymnelaus1/tMAGE` (SSH key `~/.ssh/id_ed25519`; the GitHub host key was checked against its published fingerprint and added to `known_hosts`). `main` and the tags were pushed; after the push anonymous access returns 404 (private). A pre-publication check is needed before making it public (history scan, `docs/17` cleanup, `LICENSE`, advisor approval).
- **Automatic backup (user request):** `scripts/backup.sh` makes a local snapshot in `/data/tmage_backups` (a different physical disk) and a git bundle, then pushes committed work to GitHub. `scripts/install_backup.sh` installs a git `post-commit` hook and a 2-hourly systemd user timer.
- **History rewrite (user request, no contributor or co-author on GitHub):** the `Co-Authored-By` trailers and a session link were removed from all commits with `git filter-branch`, and `scripts/vpn.sh` was removed from the history. The old history is kept only locally (`refs/original`, `/data/tmage_backups/pre_rewrite_20261027.bundle`). The rewritten history was force-pushed by the user.
- **Shared files (user request):** the kit netlists, parameter files and SkyWater models (Apache-2.0) were added for the collaborator. Left out: Synopsys material, the VPN helper, the HSPICE manual, simulator outputs, the UMC process models and `130nm.txt`.
- **README figures:** the Mermaid diagrams were replaced by generated images (`docs/images/`, drawn by `scripts/make_figures.py`), plus a plan table and a roadmap checklist.
- **English-only project (user request):** the documents were translated and the files renamed (`docs/00_Home.md` ... `docs/22_Benchmark_Findings.md`). The code comments, UI texts and `config/` labels are translated after the benchmark finishes, because the running benchmark executes those files.

## 2026-10-27 (benchmark finished)

- **Benchmark finished** (9 models x 9 runs, about 29 h). Decision (user): keep the report for later model tests ("where and why models failed"): `docs/23_Model_Benchmark_Report.md`, generated by `scripts/recompute_scores.py`.
- **`sim.py` fixed:** `parse_measure_file()` reads the name header, then matches values by position; `failed` is dropped instead of becoming the `temper` (25.0) or `alter#` (1.0) column. `read_measures(..., with_failed=True)` also returns the failed names. `pipeline.py`: a test with a failed `.meas` falls back to the script draft (flagged) like a test with HSPICE errors; without a usable draft it becomes a candidate issue. Commit `070b21b`.
- **Recomputed scores** (offline, no HSPICE): clean majority per model of 9 runs: qwen3:4b-instruct 9, command-r7b 8, qwen3 Q8 8, deepseek-coder:6.7b 4, qwen2.5-coder:7b 3, qwen2.5:7b 1, qwen3.5:4b 0, qwen3.5:4b Q8 0, ministral-3:8b 0. The last four were mostly failed `.meas` (qwen3.5: tran_slew and cl_gain measures; ministral: gaincm/gainpsrr/cl_gain) and timeouts. Accuracy of clean winners against the hand reference: qwen3 Q4 48/48, command-r7b 32/35, deepseek 20/20.
- **Pitfalls activated:** 6 measure and 4 stimulus pitfalls from `v3_pending_pitfalls.json` were added to `config/agent_prompts.json`; copy kept in `config/prompt_versions/v3_pitfalls/`. The 25.0/1.0 pitfall was left out (bug fixed). Because prompts changed, the next runs are not directly comparable to the v2 benchmark.
- **Decision (user):** mixed-model voting uses command-r7b, qwen3:4b-instruct (Q4) and deepseek-coder:6.7b (different families, no fake values), even though deepseek is slow.
- **Question (user):** feed books and FCO/TSO papers to the models through (modular) RAG? Added to the ROADMAP as a study; see the chat answer summarised in `ROADMAP.md`, section Knowledge base.

## 2026-10-28

- **All run logs in one place (user request):** `scripts/collect_logs.py` collects every `run.log` (UI runs, early batches, model benchmark, mixed vote; duplicates removed: 106 distinct runs) into `docs/24_All_Runs_Log.md` (group overview, index of all runs, most frequent errors/warnings, table of 25 errors and fixes) and `docs/logs/all_runs_raw.log.gz` (full text, license server and home path scrubbed). Re-run the script to refresh.
- **Mixed vote (qwen3:4b-instruct + command-r7b + deepseek-coder:6.7b) analysed:** 7 of 9 runs had a majority, but deepseek's candidate was dropped in 7 runs (measure stage invalid JSON), so the vote was effectively two models; DA runs 1 and 2 split on `zpower` (7 % vs 5 % tolerance). Open items 19, 21-23 in `24_All_Runs_Log.md`.
- **Session notes (user request):** `docs/25_Session_Notes_2026-10-26_to_28.md` records the rules, work done, results, open items and the RAG idea so a new chat can start from the file instead of the long conversation.
- **Project node map (user request):** `scripts/make_project_map.py` draws one map of all scripts, engine modules, configs, external systems (Ollama, HSPICE, license server, GitHub) and data folders with their connections: `docs/26_Project_Map.canvas` (Obsidian Canvas, editable) and `docs/images/project_map.svg/png`. Edit `GROUPS`/`EDGES` in the script when something is added.
- **Test copy (user request):** the whole project, including ignored data (`runs/`, `batch/`, `config/env.sh`, `work/`), was copied to `~/tmage_teste/` as a test area and extra backup. Its git remote and post-commit hook were removed so it cannot push to GitHub. It is a copy, not a move: the UI, backup timer and hooks keep working in `~/tmage`.

## 2026-10-29

- **Research (user request):** which LLMs are used for analog testbench generation in the literature. AnalogTester (GPT-4o multi-agent), AnalogCoder (GPT-4o, DeepSeek-V2-Coder, Qwen-2-72B, Llama3-70B), SPICEPilot and Masala-CHAI use large or closed models; no 4B-9B result for HSPICE testbenches was found. Six candidates of the same families that fit an 8 GB Jetson were chosen.
- **Decision (user):** only these models are used from now on: qwen3:4b-instruct (Q4 and Q8), command-r7b, deepseek-coder:6.7b and the six new ones (qwen3:8b, llama3.1:8b, gemma4:e4b, nemotron-3-nano:4b, yi-coder:9b, glm4:9b). qwen3.5:4b (Q4/Q8), qwen2.5:7b, qwen2.5-coder:7b and ministral-3:8b are offline (kept installed, not in runs). List: `config/model_status.json`.
- **Plan (running):** `scripts/run_new_models.sh` pulls the new models, benchmarks each alone (DA/FCO/TSO x 3 x 3, prompts v3) in `batch/model_bench_new_20261028`, writes `docs/27_New_Models_Benchmark_Report.md`, then `scripts/random_triples.py` draws 4 random 3-model votes (pool: chosen models with at least 4 of 9 clean majorities) into `batch/random_triples_20261028`.
- **Failed start (2026-10-29 00:42):** the first start of the new-model benchmark produced 54 runs with `Connection refused` in seconds: the machine had rebooted at 23:36 on 10-28 and the UI server (127.0.0.1:8765, which `batch.py` talks to) was not running. The UI server was started again (`source config/env.sh; ./run.sh --no-browser`), the useless output was moved to `batch/failed_start_20261029_ui_down*`, `scripts/random_triples.py` was made robust against models without candidates, and the chain was restarted at 00:42:48. After a reboot: start the UI server and check VPN (`openvpn-client@gtu`) before any batch.

## 2026-11-20 — results published

* New-model benchmark finished (qwen3:8b 7/9, llama3.1:8b 6/9, glm4:9b 3/9, yi-coder:9b 2/9, gemma4:e4b 0/9, nemotron-3-nano:4b 0/9 clean majorities); report `27_New_Models_Benchmark_Report.md`.
* The random-triples stage was interrupted by a machine reboot (2026-11-09): T1 DA done, FCO partial, T2-T4 not run. Needs a restart (start the UI server and check the VPN first).
* `scripts/recompute_scores.py` now resolves relative paths (the first report run crashed on `relative_to`) and knows the six new model names.
* Result summaries of all batches added under `docs/results/`; `24_All_Runs_Log.md` regenerated (166 runs).

## 2026-11-20 — run viewer in the web UI

* The run card now has three tabs: **Terminal** (live `run.log`), **LLM conversation** (chat bubbles with the prompt sent to every agent and the model's reply, tokens, time, checker errors; read from `logs/llm/*.json`, live while a run goes), **Testbenches** (every generated `.sp`, `.meas` results; "View" shows the text). **Expand** shows the card full screen.
* **Open in WaveView**: the run itself writes no waveforms, so the server re-simulates a copy (`wave_<test>.sp` with `.option post=2` and `.probe`, a few seconds, needs the license) and starts `wv` on this machine (needs `DISPLAY`; start the server after `source config/env.sh`).
* New endpoints in `app/server.py`: `GET /api/run/trace`, `/api/run/files`, `/api/run/filetext`, `POST /api/run/open`; paths are confined to the run directory, only `.sp`/waveform files are launched, no shell.
* Tested on a real run (endpoints, path-traversal refused, WaveView started on `wave_ac_loop.ac0`). The JavaScript was not syntax-checked by a tool (no node here), only exercised through the server.

## 2026-11-20 — LLM run report

* `scripts/llm_run_report.py` (new) writes `28_LLM_Run_Report.md`: how a testbench is produced, what is measured, calls and failure causes per model and agent, script-draft fallbacks per model and test (167 runs, 1715 LLM calls, all prompt versions).

## 2026-11-20 — CLI backends, coverage, PDF

* **CLI backends** (`engine/llm.py`): model names `cli:claude`, `cli:claude:<alias>`, `cli:codex`, `cli:codex:<model>` run the system-installed CLI with the account already logged in there (no key handled by tMAGE). Tools are disabled, cwd is an empty temp dir (no project files, no CLAUDE.md), JSON-only instruction appended, no schema forcing. Registered in `config/catalog.json` as backend `cli`; can be mixed with Ollama models in `--voters`. Smoke-tested: `cli:claude:haiku` answered `{"ok": true}` in 1.8 s. `codex` is not installed here, its branch is untested. Runs with these models use the account's quota.
* `scripts/run_coverage.py` -> `30_Run_Coverage.md` (which model x circuit x prompt-version runs exist, what is missing).
* `29_Golden_Testbenches_and_Modular_RAG.md` (sources for golden testbenches, Modular RAG mapping).
* `scripts/md_to_pdf.py` and `docs/pdf/tMAGE_LLM_Report_2026-11-20.pdf` (29 + 30 + 28). The PDF tool needs Python >= 3.10 and reportlab.

## 2026-11-21 — gaps filled (chain `scripts/run_fill_gaps.sh`, 2026-11-20 00:57 to 20:36)

* **Single-model, v3 prompts, all ten models (clean majorities of 9):** command-r7b 9, qwen3:4b-instruct Q4 9, qwen3:8b 7, qwen3:4b-instruct Q8 6, llama3.1:8b 6, glm4:9b 3, yi-coder:9b 2, deepseek-coder:6.7b 1, gemma4:e4b 0, nemotron-3-nano:4b 0. Earlier v2 results: command-r7b 8, Q4 9, Q8 8, deepseek 4.
* **Random triples (clean majorities per circuit, of 3):** T1 llama3.1+qwen3:8b+deepseek DA 2 / FCO 1 / TSO 0; T2 deepseek+Q8+qwen3:8b 1 / 2 / 0; T3 qwen3:8b+command-r7b+Q8 3 / 3 / 1; T4 Q8+llama3.1+Q4 1 / 0 / 3.
* **Infrastructure problems, not model quality:** (a) qwen3:4b-instruct-2507-q8_0 on FCO with v3 prompts: every LLM call answers `HTTP Error 400: Bad Request` within 1 s (9 calls per run, 3 runs) - the 0/3 and the 3 failed runs come from this, v2 FCO worked 3/3; same 400s hit the Q8 and Q4 candidates in T4 FCO. (b) T4 DA run 2: the script draft gave no open-loop gain (HSPICE returned no value), run 3 hit the 45-minute cap with no log. T4 DA 2-3 and T4 FCO need a rerun after the 400 cause is found.

## 2026-11-21 — full cross-version report

* `scripts/full_report.py` -> `32_Full_Run_Report.md`: every benchmark batch re-scored (37 folders, 225 runs), versions, each model alone by prompt version, votes, circuits, incidents, errors and fixes, reading of the evidence. PDF (with 30 and 28): `docs/pdf/tMAGE_Full_Run_Report_2026-11-21.pdf`.
