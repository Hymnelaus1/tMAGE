# Modular RAG plan (Golden90 + textbooks) for the three best models

Planned 2026-11-28. Basis: Gao et al., *Modular RAG: Transforming RAG Systems into LEGO-like Reconfigurable Frameworks*, arXiv 2407.21059 (modules and operators, routing / scheduling / fusion, linear-conditional-branching-looping patterns). Decision of 2026-11-28: the Golden90 pack is the reference; the old 130 nm-derived circuits are retired.

## 1. Goal and question

Do retrieved golden testbench cards and textbook definitions make small local models write correct SAED90 testbenches, measured against `golden.json`?

* Models (best three on prompts v3, `32_Full_Run_Report.md`): `command-r7b:latest` (9/9), `qwen3:4b-instruct` Q4 (9/9), `qwen3:8b` (7/9).
* Circuits (Golden90 DUTs): `DA90` = `01_DA/diffamp_basic` (pins vbias vdd vinn vinp vout vss; VBIAS 0.5 V, VCM 0.9 V, CL 1 pF), `TSO90` = `03_TSO/tso` (pins vinp vinn vout vdd vss ibias; IBIAS 20 uA, VCM 0.4 V, CL 1 pF), `FCO90` = `04_FCO/fco_sedra` (pins vdd vss vinn vinp vout; IBIAS 20 uA internal, VCM 0.75 V, CL 1 pF).
* Tests (6): `ac_loop`, `cmrr`, `psrr`, `tran_slew`, `offset`, `power_area`.
* Scored metrics (tMAGE name -> golden key, tolerance from `golden.json`):

| tMAGE metric | DA90 | TSO90 | FCO90 |
|---|---|---|---|
| gain (dB) | ad_db | a0_db | ac_loop.a0_db |
| bw (Hz) | bw3db_hz | bw3db_hz | ac_loop.bw3db_hz |
| ugf (Hz) | ugf_hz | ugf_hz | ac_loop.ugf_hz |
| phase_margin (deg) | pm_deg_open_loop | pm_acloop_deg | ac_loop.pm_deg |
| cmrr (dB) | cmrr_10hz_db | cmrr_100hz_db | cmrr.cmrr_1k_db |
| psrr (dB, positive supply) | psrr_10hz_db | psrr_p_100hz_db | psrr.psrr_p_1k_db |
| slewrate (V/us, max dV/dt, rising) | sr_pos_vus | sr_pos_vus | tran_slew.sr_pos_vus |
| vos (V) | vos_follower_v | vos_v | op.vos_v |
| power (W) | p_w | ptot_w | power_area.power_w |

## 2. Modules (Modular RAG mapping)

| Paper module / operator | tMAGE implementation | File |
|---|---|---|
| Indexing | Cards split into sections (purpose, setup rules, analysis + .meas pattern, pitfalls); **"Expected (golden)" sections and numbers removed** (scoring data never enters a prompt). Golden testbenches indexed by (topology, test). Textbooks indexed per page. | `scripts/golden_index.py` -> `knowledge/golden90/index/*.json` |
| Pre-retrieval (query construction) | Query = (topology family, analysis id, metric names). No LLM rewriting. | `engine/rag90.py` |
| Routing | Stimulus agent -> setup rules + one working testbench; measure agent -> .meas pattern + pitfalls; books -> measure agent definitions only; spec/scenario -> none. | `engine/rag90.py` |
| Retrieval | Deterministic metadata match, **leave-one-out**: never the card of the topology under test. Ranking: same family first (OTA family = DA, TSO, FCO, LDO, BIO). Books: keyword/BM25 over pages with a curated metric -> query map. | `engine/rag90.py` |
| Post-retrieval (rerank, compress) | Hard token budget per call (default 900 tokens of retrieved text), deduplicate rules, cut long testbenches. | `engine/rag90.py` |
| Generation | Prompt v4: compact golden-aligned rules (no VDD/2 habit, servo for open loop, twin DUT for CMRR/PSRR, max dV/dt slew, `-i(vdd)` power, `.op` in every deck), circuit card (pins, roles, bias, ICMR, CL), retrieved knowledge. No 130 nm examples, no old DA format example. | `config/agent_prompts_v4.json`, `engine/handoff.py` |
| Orchestration patterns | Linear by default; loop = existing checker retry (3 attempts); conditional = on a failed attempt add the retrieved pitfalls of that test. | `engine/handoff.py`, `engine/pipeline.py` |
| Judge (not LLM) | Score vs `golden.json` per metric with the golden tolerance; textbooks are a referee in the report, not a prompt filler. | `scripts/score_golden.py` |

Switches (environment, all default to today's behaviour): `TMAGE_PROMPT=v3|v4`, `TMAGE_RAG=off|cards|cards_books`, `TMAGE_LOO=1|0`, `TMAGE_DRAFTS=1|0` (script drafts in the prompt), `TMAGE_NUM_CTX` (default 8192).

## 3. Experiment (ablation)

| Config | Prompt | Drafts in prompt | RAG | Purpose |
|---|---|---|---|---|
| C0 | v3 | yes | old examples | today's system on the new circuits |
| C1 | v4 | no | off | effect of compact golden-aligned rules alone |
| C2 | v4 | no | cards (LOO) | effect of golden cards |
| C3 | v4 | no | cards + books (LOO) | effect of textbook definitions |

3 models x 3 circuits x 3 runs x 3 candidates per config (C0-C3: 108 runs, about 27 h on the Jetson).

**Decision 2026-11-28 (user):** old prompts are not run any more; the ablation runs **C1, C2, C3 only** (81 runs). C0 was stopped after 8 runs of command-r7b (kept in `batch/rag_ablation_20261128/C0_stopped_old_prompts/` as a reference: the model's own metrics within golden tolerance were DA90 1/81, TSO90 8/81, FCO90 4/45; the correct values came from the script drafts). `num_ctx` stays 8192 in all four so only RAG changes; a 16K run is a later separate row.

Primary score = metrics within golden tolerance **produced by the model itself** (tests that fell back to a script draft count as failed). Secondary: clean majority, calls cut at the token limit, prompt tokens, time.

### 3.1 Two-layer judge (golden + textbook), added 2026-11-28

Every candidate metric is judged twice, without an LLM:

1. **Golden check:** |value - golden| within the golden tolerance (`circuits/*.json` -> `metrics.<m>.tol`).
2. **Textbook check:** the first-order formula of Razavi / Sedra is evaluated with the candidate's **own** `.op` values (gm, gds, Id, capacitances from the `.lis` operating-point table of its deck; prompt v4 requires `.op` in every deck) and compared with the candidate's measured value. Band = the pack's book-check rule: within 15 % or 1.5 dB -> agree. Formulas per circuit are taken from `knowledge/golden90/<topo>/book_check.json` (the ones marked `agree` there; for FCO the refined A0 with gmb and folding-node loss, the simple Gm*Ro is an `explainable_deviation`). First set: gain, ugf, slewrate (I/C), power (VDD*I) for DA90, TSO90, FCO90.

Reading the pair:

| Golden | Textbook | Meaning |
|---|---|---|
| pass | agree | correct |
| fail | agree | measurement is self-consistent but the circuit sits at another operating point: wrong bias, VCM or load (setup error) |
| fail | disagree | the measurement does not measure what it claims (wrong `.meas`, wrong normalisation such as the 6 dB CMRR error) |
| pass | disagree | first-order formula does not cover it or a coincidence; reported, not counted as failure |
| any | no `.op` | textbook check not possible; reported |

The golden tolerance stays the pass/fail criterion; the textbook check classifies the failures and gives an independent sanity layer that does not depend on the golden numbers.

**Standing decision (user, 2026-11-28):** the golden values and the three textbooks are kept permanently as the verification layer of tMAGE. Every result is judged by both checks; for a new circuit without golden values the textbook check (plus sanity rules and voting) is the judge, and a golden reference is added when the circuit is accepted into the golden set. The textbooks stay local (`knowledge/golden90/books/`, git-ignored, copyrighted).

### 3.2 Corrections after the first smoke test (2026-11-28)

* **Leak fixed:** the circuit-card `notes` (sent to the model) contained golden results (e.g. "33 dB instead of 62 dB" for FCO, "CMRR 74.5 -> 47.2 dB" for DA). Rewritten without result values; a scan finds no golden value of a circuit in its prompt-visible card fields or in other-topology cards (two coincidental number matches checked by hand).
* **Format example:** v4 had dropped the old (retired 130 nm DA) format example; qwen3:4b-instruct then wrote element lines with a leading dot and only one testbench. v4 now carries a shape-only example on a made-up `demo_amp` (no golden circuit, no golden values), about 160 tokens.
* **Reply budget:** with RAG the stimulus reply hit the fixed 2000-token `num_predict` three times. v4 now sets `num_predict` = what is left of `num_ctx` after the prompt (chars/3.5), capped at 3500 (stimulus) / 2500 (measure); a first cap of 5000 let one degenerate reply run 373 s. C0 keeps the v3 settings. This belongs to the v4 design (small prompt -> room for the reply) and is reported with the results.
* **DA gain definition:** the golden DA gain (36.50 dB) is at the balanced operating point without a servo; with a servo at Vout = VCM the same circuit gives 29.7 dB (finding G2 in `34_Old_vs_Golden_Check.md`). The DA card note now says explicitly: balanced drive, no DC servo. A model that uses a servo on DA is scored as failing; the textbook layer will classify it as a setup (operating point) difference.

## 4. Work split (executed by Sonnet agents, reviewed by Opus)

1. **Import and index** (agent 1, first): `knowledge/golden90/` (cards, testbenches, `dut.inc`, `golden.json`, `ref_*.json`, NOTES; PDK path -> `/opt/synopsys/edk/SAED90nm_PDK_10222017`; license address removed; DA `stb` card pitfall about `.meas lstb` corrected - both forms work, see FCO run), circuit cards `knowledge/golden90/circuits/{DA90,TSO90,FCO90}.json`, metric map, `scripts/golden_index.py`, `.gitignore` for `books/`, `runs/`, `cc/`.
2. **RAG engine and prompts** (agent 2): `engine/rag90.py`, `config/agent_prompts_v4.json`, hooks in `engine/handoff.py`, `TMAGE_NUM_CTX` in `engine/llm.py`.
3. **Golden circuits in the pipeline and scoring** (agent 3, parallel with 2): `engine/batch.py` (topologies DA90/TSO90/FCO90, no 130 nm adaptation, card into the job), `engine/pipeline.py` (circuit card bias in precheck/fallback, multi-instance decks accepted, `cmrr` measured in-deck accepted), `config/catalog.json`, `scripts/score_golden.py`, `scripts/rag_ablation.sh`.
4. **Opus**: review, smoke test (one run per config), launch the ablation, report.

Rules for every agent: do not commit or push; no Claude attribution anywhere in git; books and license address never in tracked files; Python 3.9-compatible code; new comments in English; existing behaviour unchanged when the switches are unset.
