# Full run report: every benchmark run, every prompt version

Generated 2026-11-21 12:54 by `scripts/full_report.py`. 37 batch folders, 225 benchmark runs (3 candidates each), all re-scored from the saved HSPICE files with the fixed parser (no HSPICE or LLM calls). Hand reference: DA 42.58 dB / 70 MHz / 63.6 deg / PSRR 72.4 dB / Vos -1.6 mV / 0.161 mW (FCO and TSO in `23_Model_Benchmark_Report.md`).

**Definitions.** *Clean majority* = at least 2 of the 3 candidates pass the sanity rules (no failed `.meas`, values in range) and agree within 5 %. *Accuracy* = metrics of the winning cluster within 10 % of the hand reference. *Draft fallbacks* = tests where the model output did not run and the script draft was used. *Done* = the run finished; it says nothing about a majority.

## 1. Versions

| Version | What it is |
|---|---|
| v1 | v1 old prompts (Turkish stage goals, no manual rules), code v0.1-v0.2, parser bug present when run |
| v2 | v2 manual (English goals, 8 measure rules, 3 pitfalls), code v0.3.0 |
| v3 | v3 pitfalls (v2 + 6 measure + 4 stimulus pitfalls), parser fixed, code v0.3.1+ |

Other changes between the versions: parser fix for failed `.meas` (commit 070b21b, 2026-10-27, scores recomputed); drafts-first pipeline (v0.2.0); `cli:*` backends added 2026-11-20 (not used in any run).

Excluded: `failed_start_20261029_ui_down` (54 runs refused connection, UI server was down after a reboot).

## 2. Every batch

| Batch                                                    | Prompts | Configuration (voters)                                        | Circuit | Runs | Done | Clean majority | Accuracy | Avg time | Draft fallbacks |
| -------------------------------------------------------- | ------- | ------------------------------------------------------------- | ------- | ---- | ---- | -------------- | -------- | -------- | --------------- |
| 20261025_204154                                          | v1      | qwen3:4b-instruct + qwen2.5:7b + command-r7b:latest           | DA      | 3    | 2    | 2              | 12/12    | 917 s    | 3               |
| 20261025_204154                                          | v1      | qwen3:4b-instruct + qwen2.5:7b + command-r7b:latest           | FCO     | 1    | 0    | 0              | 0/0      | 2469 s   | 0               |
| 20261025_220928_v2                                       | v1      | qwen3:4b-instruct + qwen2.5:7b + command-r7b:latest           | DA      | 3    | 3    | 2              | 12/12    | 1020 s   | 4               |
| mixed_vote_20261027/DA                                   | v3      | qwen3:4b-instruct + command-r7b:latest + deepseek-coder:6.7b  | DA      | 3    | 3    | 1              | 6/6      | 1389 s   | 5               |
| mixed_vote_20261027/FCO                                  | v3      | qwen3:4b-instruct + command-r7b:latest + deepseek-coder:6.7b  | FCO     | 3    | 3    | 3              | 15/15    | 1228 s   | 5               |
| mixed_vote_20261027/TSO                                  | v3      | qwen3:4b-instruct + command-r7b:latest + deepseek-coder:6.7b  | TSO     | 3    | 3    | 3              | 15/15    | 1261 s   | 3               |
| model_bench_20261026/command-r7b_latest                  | v2      | command-r7b:latest                                            | DA      | 3    | 3    | 3              | 12/15    | 1269 s   | 1               |
| model_bench_20261026/command-r7b_latest                  | v2      | command-r7b:latest                                            | FCO     | 3    | 3    | 2              | 8/8      | 1203 s   | 7               |
| model_bench_20261026/command-r7b_latest                  | v2      | command-r7b:latest                                            | TSO     | 3    | 3    | 3              | 12/12    | 977 s    | 0               |
| model_bench_20261026/deepseek-coder_6.7b                 | v2      | deepseek-coder:6.7b                                           | DA      | 3    | 3    | 2              | 12/12    | 2049 s   | 2               |
| model_bench_20261026/deepseek-coder_6.7b                 | v2      | deepseek-coder:6.7b                                           | FCO     | 3    | 3    | 2              | 8/8      | 1772 s   | 0               |
| model_bench_20261026/deepseek-coder_6.7b                 | v2      | deepseek-coder:6.7b                                           | TSO     | 3    | 3    | 0              | 0/0      | 1319 s   | 4               |
| model_bench_20261026/ministral-3_8b                      | v2      | ministral-3:8b                                                | DA      | 3    | 2    | 0              | 0/0      | 2355 s   | 22              |
| model_bench_20261026/ministral-3_8b                      | v2      | ministral-3:8b                                                | FCO     | 3    | 3    | 0              | 0/0      | 1449 s   | 9               |
| model_bench_20261026/ministral-3_8b                      | v2      | ministral-3:8b                                                | TSO     | 3    | 1    | 0              | 0/0      | 2178 s   | 12              |
| model_bench_20261026/qwen2.5-coder_7b                    | v2      | qwen2.5-coder:7b                                              | DA      | 3    | 3    | 1              | 6/6      | 1445 s   | 0               |
| model_bench_20261026/qwen2.5-coder_7b                    | v2      | qwen2.5-coder:7b                                              | FCO     | 3    | 3    | 0              | 0/0      | 1504 s   | 0               |
| model_bench_20261026/qwen2.5-coder_7b                    | v2      | qwen2.5-coder:7b                                              | TSO     | 3    | 2    | 2              | 10/10    | 1471 s   | 0               |
| model_bench_20261026/qwen2.5_7b                          | v2      | qwen2.5:7b                                                    | DA      | 3    | 3    | 1              | 6/6      | 780 s    | 0               |
| model_bench_20261026/qwen2.5_7b                          | v2      | qwen2.5:7b                                                    | FCO     | 3    | 1    | 0              | 0/0      | 2258 s   | 4               |
| model_bench_20261026/qwen2.5_7b                          | v2      | qwen2.5:7b                                                    | TSO     | 3    | 3    | 0              | 0/0      | 785 s    | 2               |
| model_bench_20261026/qwen3.5_4b                          | v2      | qwen3.5:4b                                                    | DA      | 3    | 3    | 0              | 0/0      | 951 s    | 1               |
| model_bench_20261026/qwen3.5_4b                          | v2      | qwen3.5:4b                                                    | FCO     | 3    | 3    | 0              | 0/0      | 598 s    | 0               |
| model_bench_20261026/qwen3.5_4b                          | v2      | qwen3.5:4b                                                    | TSO     | 3    | 3    | 0              | 0/0      | 1070 s   | 6               |
| model_bench_20261026/qwen3.5_4b-q8_0                     | v2      | qwen3.5:4b-q8_0                                               | DA      | 3    | 3    | 0              | 0/0      | 1261 s   | 2               |
| model_bench_20261026/qwen3.5_4b-q8_0                     | v2      | qwen3.5:4b-q8_0                                               | FCO     | 3    | 3    | 0              | 0/0      | 1139 s   | 1               |
| model_bench_20261026/qwen3.5_4b-q8_0                     | v2      | qwen3.5:4b-q8_0                                               | TSO     | 3    | 3    | 0              | 0/0      | 1763 s   | 1               |
| model_bench_20261026/qwen3_4b-instruct                   | v2      | qwen3:4b-instruct                                             | DA      | 3    | 3    | 3              | 18/18    | 644 s    | 2               |
| model_bench_20261026/qwen3_4b-instruct                   | v2      | qwen3:4b-instruct                                             | FCO     | 3    | 3    | 3              | 15/15    | 926 s    | 5               |
| model_bench_20261026/qwen3_4b-instruct                   | v2      | qwen3:4b-instruct                                             | TSO     | 3    | 3    | 3              | 15/15    | 716 s    | 8               |
| model_bench_20261026/qwen3_4b-instruct-2507-q8_0         | v2      | qwen3:4b-instruct-2507-q8_0                                   | DA      | 3    | 3    | 2              | 12/12    | 796 s    | 18              |
| model_bench_20261026/qwen3_4b-instruct-2507-q8_0         | v2      | qwen3:4b-instruct-2507-q8_0                                   | FCO     | 3    | 3    | 3              | 15/15    | 644 s    | 12              |
| model_bench_20261026/qwen3_4b-instruct-2507-q8_0         | v2      | qwen3:4b-instruct-2507-q8_0                                   | TSO     | 3    | 3    | 3              | 15/15    | 689 s    | 9               |
| model_bench_new_20261028/gemma4_e4b                      | v3      | gemma4:e4b                                                    | DA      | 3    | 3    | 0              | 0/0      | 606 s    | 3               |
| model_bench_new_20261028/gemma4_e4b                      | v3      | gemma4:e4b                                                    | FCO     | 3    | 1    | 0              | 0/0      | 479 s    | 1               |
| model_bench_new_20261028/gemma4_e4b                      | v3      | gemma4:e4b                                                    | TSO     | 3    | 0    | 0              | 0/0      | 653 s    | 2               |
| model_bench_new_20261028/glm4_9b                         | v3      | glm4:9b                                                       | DA      | 3    | 2    | 1              | 6/6      | 2094 s   | 2               |
| model_bench_new_20261028/glm4_9b                         | v3      | glm4:9b                                                       | FCO     | 3    | 3    | 1              | 5/5      | 1507 s   | 6               |
| model_bench_new_20261028/glm4_9b                         | v3      | glm4:9b                                                       | TSO     | 3    | 3    | 1              | 5/5      | 1987 s   | 5               |
| model_bench_new_20261028/llama3.1_8b                     | v3      | llama3.1:8b                                                   | DA      | 3    | 3    | 3              | 18/18    | 750 s    | 5               |
| model_bench_new_20261028/llama3.1_8b                     | v3      | llama3.1:8b                                                   | FCO     | 3    | 3    | 1              | 5/5      | 1183 s   | 5               |
| model_bench_new_20261028/llama3.1_8b                     | v3      | llama3.1:8b                                                   | TSO     | 3    | 3    | 2              | 10/10    | 1061 s   | 4               |
| model_bench_new_20261028/nemotron-3-nano_4b              | v3      | nemotron-3-nano:4b                                            | DA      | 3    | 1    | 0              | 0/0      | 844 s    | 12              |
| model_bench_new_20261028/nemotron-3-nano_4b              | v3      | nemotron-3-nano:4b                                            | FCO     | 3    | 0    | 0              | 0/0      | 1303 s   | 5               |
| model_bench_new_20261028/nemotron-3-nano_4b              | v3      | nemotron-3-nano:4b                                            | TSO     | 3    | 1    | 0              | 0/0      | 795 s    | 8               |
| model_bench_new_20261028/qwen3_8b                        | v3      | qwen3:8b                                                      | DA      | 3    | 3    | 3              | 18/18    | 1589 s   | 18              |
| model_bench_new_20261028/qwen3_8b                        | v3      | qwen3:8b                                                      | FCO     | 3    | 3    | 2              | 10/10    | 1215 s   | 19              |
| model_bench_new_20261028/qwen3_8b                        | v3      | qwen3:8b                                                      | TSO     | 3    | 3    | 2              | 10/10    | 1124 s   | 18              |
| model_bench_new_20261028/yi-coder_9b                     | v3      | yi-coder:9b                                                   | DA      | 3    | 3    | 1              | 6/6      | 1416 s   | 0               |
| model_bench_new_20261028/yi-coder_9b                     | v3      | yi-coder:9b                                                   | FCO     | 3    | 2    | 1              | 5/5      | 1438 s   | 0               |
| model_bench_new_20261028/yi-coder_9b                     | v3      | yi-coder:9b                                                   | TSO     | 3    | 2    | 0              | 0/0      | 1514 s   | 2               |
| model_bench_v3_old4_20261120/command-r7b_latest          | v3      | command-r7b:latest                                            | DA      | 3    | 3    | 3              | 16/16    | 969 s    | 0               |
| model_bench_v3_old4_20261120/command-r7b_latest          | v3      | command-r7b:latest                                            | FCO     | 3    | 3    | 3              | 12/12    | 854 s    | 0               |
| model_bench_v3_old4_20261120/command-r7b_latest          | v3      | command-r7b:latest                                            | TSO     | 3    | 3    | 3              | 12/12    | 1217 s   | 1               |
| model_bench_v3_old4_20261120/deepseek-coder_6.7b         | v3      | deepseek-coder:6.7b                                           | DA      | 3    | 1    | 0              | 0/0      | 1488 s   | 1               |
| model_bench_v3_old4_20261120/deepseek-coder_6.7b         | v3      | deepseek-coder:6.7b                                           | FCO     | 3    | 3    | 0              | 0/0      | 1789 s   | 4               |
| model_bench_v3_old4_20261120/deepseek-coder_6.7b         | v3      | deepseek-coder:6.7b                                           | TSO     | 3    | 3    | 1              | 2/5      | 1652 s   | 4               |
| model_bench_v3_old4_20261120/qwen3_4b-instruct           | v3      | qwen3:4b-instruct                                             | DA      | 3    | 3    | 3              | 18/18    | 683 s    | 6               |
| model_bench_v3_old4_20261120/qwen3_4b-instruct           | v3      | qwen3:4b-instruct                                             | FCO     | 3    | 3    | 3              | 15/15    | 665 s    | 6               |
| model_bench_v3_old4_20261120/qwen3_4b-instruct           | v3      | qwen3:4b-instruct                                             | TSO     | 3    | 3    | 3              | 15/15    | 625 s    | 2               |
| model_bench_v3_old4_20261120/qwen3_4b-instruct-2507-q8_0 | v3      | qwen3:4b-instruct-2507-q8_0                                   | DA      | 3    | 3    | 3              | 18/18    | 670 s    | 11              |
| model_bench_v3_old4_20261120/qwen3_4b-instruct-2507-q8_0 | v3      | qwen3:4b-instruct-2507-q8_0                                   | FCO     | 3    | 0    | 0              | 0/0      | 33 s     | 0               |
| model_bench_v3_old4_20261120/qwen3_4b-instruct-2507-q8_0 | v3      | qwen3:4b-instruct-2507-q8_0                                   | TSO     | 3    | 3    | 3              | 15/15    | 685 s    | 10              |
| random_triples_20261028/T1/DA                            | v3      | llama3.1:8b + qwen3:8b + deepseek-coder:6.7b                  | DA      | 3    | 3    | 2              | 12/12    | 1033 s   | 12              |
| random_triples_20261028/T1/FCO                           | v3      | llama3.1:8b + qwen3:8b + deepseek-coder:6.7b                  | FCO     | 3    | 3    | 1              | 5/5      | 1553 s   | 9               |
| random_triples_20261028/T1/FCO_interrupted_20261109      | v3      | llama3.1:8b + qwen3:8b + deepseek-coder:6.7b                  | FCO     | 2    | 2    | 0              | 0/0      | 1369 s   | 6               |
| random_triples_20261028/T1/TSO                           | v3      | llama3.1:8b + qwen3:8b + deepseek-coder:6.7b                  | TSO     | 3    | 3    | 0              | 0/0      | 1092 s   | 8               |
| random_triples_20261028/T2/DA                            | v3      | deepseek-coder:6.7b + qwen3:4b-instruct-2507-q8_0 + qwen3:8b  | DA      | 3    | 3    | 1              | 6/6      | 1579 s   | 8               |
| random_triples_20261028/T2/FCO                           | v3      | deepseek-coder:6.7b + qwen3:4b-instruct-2507-q8_0 + qwen3:8b  | FCO     | 3    | 3    | 2              | 10/10    | 1203 s   | 8               |
| random_triples_20261028/T2/TSO                           | v3      | deepseek-coder:6.7b + qwen3:4b-instruct-2507-q8_0 + qwen3:8b  | TSO     | 3    | 3    | 0              | 0/0      | 1256 s   | 9               |
| random_triples_20261028/T3/DA                            | v3      | qwen3:8b + command-r7b:latest + qwen3:4b-instruct-2507-q8_0   | DA      | 3    | 3    | 3              | 14/14    | 984 s    | 9               |
| random_triples_20261028/T3/FCO                           | v3      | qwen3:8b + command-r7b:latest + qwen3:4b-instruct-2507-q8_0   | FCO     | 3    | 3    | 3              | 13/13    | 1083 s   | 9               |
| random_triples_20261028/T3/TSO                           | v3      | qwen3:8b + command-r7b:latest + qwen3:4b-instruct-2507-q8_0   | TSO     | 3    | 3    | 1              | 4/4      | 916 s    | 7               |
| random_triples_20261028/T4/DA                            | v3      | qwen3:4b-instruct-2507-q8_0 + llama3.1:8b + qwen3:4b-instruct | DA      | 3    | 1    | 1              | 6/6      | 816 s    | 4               |
| random_triples_20261028/T4/FCO                           | v3      | qwen3:4b-instruct-2507-q8_0 + llama3.1:8b + qwen3:4b-instruct | FCO     | 3    | 3    | 0              | 0/0      | 469 s    | 0               |
| random_triples_20261028/T4/TSO                           | v3      | qwen3:4b-instruct-2507-q8_0 + llama3.1:8b + qwen3:4b-instruct | TSO     | 3    | 3    | 3              | 15/15    | 762 s    | 4               |

## 3. Each model alone, by prompt version

Clean majorities out of the runs made (9 = 3 circuits x 3 runs). `*` marks a result affected by an infrastructure error (see section 6).

| Model | v1 | v2 | v3 |
|---|---|---|---|
| command-r7b:latest | - | 8/9 (32/35 acc, 1150 s) | 9/9 (40/40 acc, 1013 s) |
| qwen3:4b-instruct | - | 9/9 (48/48 acc, 762 s) | 9/9 (48/48 acc, 658 s) |
| qwen3:4b-instruct-2507-q8_0 | - | 8/9 (42/42 acc, 709 s) | 6/9* (33/33 acc, 462 s) |
| qwen3:8b | - | - | 7/9 (38/38 acc, 1309 s) |
| llama3.1:8b | - | - | 6/9 (33/33 acc, 998 s) |
| deepseek-coder:6.7b | - | 4/9 (20/20 acc, 1713 s) | 1/9 (2/5 acc, 1643 s) |
| qwen2.5-coder:7b | - | 3/9 (16/16 acc, 1473 s) | - |
| glm4:9b | - | - | 3/9 (16/16 acc, 1863 s) |
| yi-coder:9b | - | - | 2/9 (11/11 acc, 1456 s) |
| qwen2.5:7b | - | 1/9 (6/6 acc, 1274 s) | - |
| ministral-3:8b | - | 0/9 (0/0 acc, 1872 s) | - |
| qwen3.5:4b | - | 0/9 (0/0 acc, 873 s) | - |
| qwen3.5:4b-q8_0 | - | 0/9 (0/0 acc, 1388 s) | - |
| gemma4:e4b | - | - | 0/9 (0/0 acc, 580 s) |
| nemotron-3-nano:4b | - | - | 0/9 (0/0 acc, 981 s) |

## 4. Votes with different models per candidate

| Batch | Prompts | Voters | DA | FCO | TSO |
|---|---|---|---|---|---|
| 20261025_204154 | v1 | qwen3:4b-instruct + qwen2.5:7b + command-r7b:latest | 2/3 | 0/1 | - |
| 20261025_220928_v2 | v1 | qwen3:4b-instruct + qwen2.5:7b + command-r7b:latest | 2/3 | - | - |
| mixed_vote_20261027 | v3 | qwen3:4b-instruct + command-r7b:latest + deepseek-coder:6.7b | 1/3 | 3/3 | 3/3 |
| random_triples_20261028/T1 | v3 | llama3.1:8b + qwen3:8b + deepseek-coder:6.7b | 2/3 | 1/3 | 0/3 |
| random_triples_20261028/T2 | v3 | deepseek-coder:6.7b + qwen3:4b-instruct-2507-q8_0 + qwen3:8b | 1/3 | 2/3 | 0/3 |
| random_triples_20261028/T3 | v3 | qwen3:8b + command-r7b:latest + qwen3:4b-instruct-2507-q8_0 | 3/3 | 3/3 | 1/3 |
| random_triples_20261028/T4 | v3 | qwen3:4b-instruct-2507-q8_0 + llama3.1:8b + qwen3:4b-instruct | 1/3 | 0/3 | 3/3 |

## 5. Circuits and versions

Share of runs with a clean majority, all configurations pooled (single-model and votes).

| Circuit | v1 runs / clean | v2 runs / clean | v3 runs / clean | Avg time (v3) |
|---|---|---|---|---|
| DA | 6 / 4 (66 %) | 27 / 12 (44 %) | 45 / 25 (55 %) | 1142 s |
| FCO | 1 / 0 (0 %) | 27 / 10 (37 %) | 47 / 20 (42 %) | 1080 s |
| TSO | - | 27 / 11 (40 %) | 45 / 22 (48 %) | 1107 s |

## 6. Incidents that distort individual results

* **qwen3:4b-instruct-2507-q8_0, FCO, prompts v3:** every LLM call returned `HTTP Error 400` within 1 s (9 calls per run, 3 runs) - result 0/3 is not model quality (v2: 3/3). The same 400s hit the Q8 and Q4 candidates in triple T4 FCO. Cause not found yet.
* **Triple T4, DA runs 2-3:** run 2 failed (script draft gave no open-loop gain); run 3 hit the 45-minute cap with no log.
* **Reboot 2026-11-09** interrupted triple T1 (FCO partial kept as `FCO_interrupted_20261109`, rerun on 2026-11-20).
* **Timeouts:** ministral-3:8b (v2) 3 runs hit the 45-minute cap; status stays `running` in the summary.
* **Parser bug before 2026-10-27:** a failed `.meas` was read as 25.0 / 1.0; every score here is re-computed with the fix, v1 numbers from earlier documents are not comparable.
* **Shared drafts:** winners are mostly candidate 0 and parts of every candidate come from the same script drafts, so agreement overstates independence.

## 7. Errors seen and their fixes

Status: **fixed** = in code or prompts, **pitfall** = told to the model in `config/agent_prompts.json`, **open** = still to do.

| # | Phase | Error seen in the logs | Cause | Fix | Status |
|---|---|---|---|---|---|
| 1 | early | `{context.analyses[0]...}` placeholders left in netlist or `.meas` | model copied the template | static check (`check_stimulus`, `check_measure`) + pitfall | fixed, pitfall |
| 2 | early | invalid JSON: string concatenation, double-escaped `\\n`, `\n\n\n...` degeneration | small models | repair in `post()`, stop sequence, retry without schema | fixed |
| 3 | early | HTTP 500 with a JSON schema (command-r7b), truncated strings (mistral) | schema + long output | schema only on the first attempt | fixed |
| 4 | early | tests missing from the stimulus (e.g. 1 of 8) | "keep it short" wording; model skips tests | ask for completeness; missing tests come from the script draft and are reported | fixed, pitfall |
| 5 | early | AC source on the input for PSRR (PSRR 560 dB) | wrong test setup | prompt rule + sanity range | fixed |
| 6 | early | `.meas` written as `v(out)(12u)`, `when` for min/max, `fall=last` for settling | invalid HSPICE forms | `find ... at=`, `max/min`, `vfin` + `when ... rise=last` | pitfall |
| 7 | early | CMRR referenced across testbenches (`Undefined parameter gainvv`) | each testbench runs alone | CMRR = gain − gaincm computed by the system | fixed, pitfall |
| 8 | early | dual supply copied from 130 nm examples; FCO −7 dB with VSS = 0 | no circuit-aware supply | `supply_hint` (symmetric ±VDD/2) | fixed |
| 9 | early | a candidate crash dropped the whole run; zombie `pipeline.py` shown as "running" | no isolation | only the candidate is dropped; reaper thread + pid check | fixed |
| 10 | infra | HSPICE waits ~120 s, `Unable to checkout` when the VPN is down | license unreachable | license port pre-check before each run | fixed |
| 11 | infra | `gpt-oss:20b` crashes Ollama on 8 GB | memory | excluded | fixed |
| 12 | infra | Verilog-A compile: no `stdio.h` | missing C headers | `gcc glibc-devel` installed, smoke test passed | fixed |
| 13 | benchmark | fake `vos=25`, `gaincm=25`, `psrr=1`, `vfin=25` (26+ candidates); old "qwen2.5:7b PSRR 1.0 dB" dissent | `sim.py read_measures()` read the `temper`/`alter#` column when a `.meas` printed `failed` | `parse_measure_file()` matches values to names by position and drops `failed`; the test falls back to the script draft (commit `070b21b`) | fixed |
| 14 | benchmark | `Measurement time value specified exceeds analysis limit` (offset `at=0.6` with `.dc -0.05..0.05`; `vfin` after `.tran` end) | `at=` outside the sweep | pitfalls in measure and stimulus agent (v3_pitfalls) | pitfall |
| 15 | benchmark | `Invalid keyword td in .MEASURE Equation Evaluation` (qwen2.5:7b, 12x) | `td=` inside `param=` | pitfall | pitfall |
| 16 | benchmark | `Unable to find referenced node vout#` (qwen2.5:7b, 25x) | invented node names | pitfall: copy node names letter for letter | pitfall |
| 17 | benchmark | `Value of resistance rf ... limited to RESMIN`, `cl_gain = −560 dB` (qwen3.5:4b) | feedback resistor written as 0 | pitfall: Rf, Rg ≥ 1k | pitfall |
| 18 | benchmark | `pulse vin period too small, reset` (qwen3.5:4b) | pulse period < rise + width + fall | pitfall | pitfall |
| 19 | benchmark | `Stage 'measure' did not produce valid output in 3 attempts` (deepseek-coder 10x, qwen2.5-coder 11x) | non-JSON or over-long output | pitfall "compact JSON only"; **deepseek still fails 7 of 9 mixed-vote runs** | open |
| 20 | benchmark | ministral-3:8b runs hit the 45 min cap (3 timeouts); status stayed `running` | too slow on the Jetson | batch cap kept; timeouts reported separately in `23_Model_Benchmark_Report.md` | open (state name) |
| 21 | mixed vote | DA runs 1 and 2 without majority although all metrics agree | `zpower` differs by 7 % (1.726e-4 vs 1.614e-4), tolerance is 5 % | proposal: per-metric tolerance or leave `zpower` out of the clustering | open |
| 22 | mixed vote | cluster compares only the metrics both candidates have (command-r7b has no `phase_margin`) | `cluster()` uses the key intersection | proposal: require a minimum common set | open |
| 23 | mixed vote | winner is always candidate 0; agreement partly comes from the shared script draft | drafts fill missing tests for every candidate | proposal: report the model's own contribution per candidate | open |
| 24 | infra | `LLM call failed: Connection refused` (4x), `Remote end closed connection` (4x) | Ollama restarted / model swap on the Jetson | the stage retries (3 attempts) and the candidate is dropped only after that; the vote goes on | fixed |
| 25 | git | commits carried a co-author trailer and a session link | default attribution | history rewritten, rule saved; commits have no attribution | fixed |


## 8. Reading the evidence (for the decision)

1. **Keep:** command-r7b (9/9 on v3, 40/40 accuracy, about 1013 s per run) and qwen3:4b-instruct Q4 (9/9, 48/48, 658 s) - the only models that never failed a circuit on the final prompts. qwen3:8b (7/9, 1309 s) and llama3.1:8b (6/9) are usable but slower or weaker.
2. **Drop or park:** deepseek-coder:6.7b (4 on v2, 1 on v3, `measure` stage fails most calls), gemma4:e4b and nemotron-3-nano:4b (0 clean majorities, most calls rejected), yi-coder:9b and glm4:9b (2-3 of 9, 1500-1900 s per run), plus the offline v2 models (all at most 3 of 9).
3. **Votes do not beat the best single models:** the best triple (qwen3:8b + command-r7b + Q8) reaches 7 of 9; command-r7b or Q4 alone reach 9 of 9. Weak voters (deepseek) lower a triple. A vote only helps if voters are about as good as the best single model and make independent errors.
4. **Prompt version effect (same model, v2 -> v3):** command-r7b 8 -> 9, Q4 9 -> 9, deepseek 4 -> 1 (the new pitfalls do not rescue a model that cannot produce the JSON); Q8 8 -> 6 is an infrastructure artifact.
5. **Weakest tests for every model:** `tran_slew`, `power_area`, `vos_temp`, `cl_gain`, `offset` (see `28_LLM_Run_Report.md`); the models mostly fall back to the script drafts there. A model with a clean majority can still be largely the script's work.
6. **Open before final conclusions:** rerun Q8 FCO and T4 (cause of the 400s), same-prompt comparison is otherwise complete; fix clustering (per-metric tolerance, minimum common metrics); measure each model's own contribution; ablation (no RAG, no pitfalls, no sanity rules, one candidate vs vote); BGR/LNA/COMP/OSC circuits not run yet.
