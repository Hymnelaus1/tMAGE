# 48. Daily report 2026-12-13

## Done
1. **Slew-rate method fixed** (details docs/47). Definition: peak dV/dt inside 20-80 % of the output swing reached, rising and falling edge,
   SR = min; follower, input across the whole ICMR, 10 ps edges. Check without golden: SR / (I_tail/C_L) in 0.85-1.2 (tail device found
   from the netlist, current from HSPICE), input pair fully switched. 20-80 % average kept as a second value (`sr_avg`).
   - The 20-80 % average (tried first) reached >= 0.90 x I/C on 1/9 DAs only; rejected. The golden DA testbench uses the same peak definition.
   - Lab template `knowledge/inputs/amp_llm.sp`: 20-80 % with a rail step, commented out, needs +-1.2 V; not usable on 0/1.2 V.
2. **Manual validation decks** (independent of the engine): `validation/manual_tb/slew_manual.py`, `slew_ratio_check.py`,
   `validation/slew_compare.py` (rebuilds the manual deck at each run's own step); 9-metric references regenerated at each card's bias.
3. **E6 closed** (DAI90 slew): disappeared with the new definition and the 80 uA bias.
4. **E8 fixed**: slew check uses the slew deck's own I_tail (the probe's I_tail was at another input level); DA90_small no longer ends as default.
5. **E7 fix A**: vcm kept 10 % away from the ICMR edges, flo <= 1 kHz, cl fixed by the card (removed from the model's schema).
6. A slew wording I added ("use the whole input range") made qwen3:4b-instruct move vcm to the edges for all tests; wording scoped to slew.
7. Runner fixes: unique matrix folder names (two runners in the same second crashed one).

## Results (Jetson, 9 DAs x 2 repeats, qwen3:4b-instruct + qwen3:8b)
| Run set | Runs | Metrics correct | Slew vs manual deck | SR / (I_tail/C_tot) |
|---|---|---|---|---|
| `_slewpk` (new slew) | 36/36 | slew ok, CMRR/PSRR/vos edge cases (wording) | max 0.67 % | 0.899-1.07 |
| `_e7` (E7 A + E8), qwen3:4b-instruct | 18/18 | **162/162 (100 %)** | max 0.67 % | 0.899-1.07 |
| `_e7`, qwen3:8b | 18/18 | **152/162 (94 %)** | max 0.67 % | 0.899-1.07 |

Manual slew references (V/us): DA90 153.6, half 36.4, small 126.2, DAX90 116.9, DAP90 26.3, DAI90 148.6, da5_nmos_ref 95.2, da5_pmos_ref 71.6,
da5_nmos_res 94.8; golden DA testbench 148.95 (smaller 0.7->1.0 V step).

## Open (start here tomorrow)
| # | Problem | Recommended |
|---|---|---|
| E9 | qwen3:8b puts CMRR/PSRR vcm exactly on the new limits (DAX90 0.692/1.108 -> CMRR 59.7 vs 74.5 dB) and turns servo on; the margin only moved the edge | **C**: vcm fixed at the card's balanced point for CMRR/PSRR/offset (like cl), then **B**: port V2 devcheck |
| - | da5_pmos_ref SR ratio 0.899 (just under 0.90) | accept, or more input overdrive for PMOS input |
| - | 4060 Ollama (100.105.14.59:11434) unreachable all day, machine answers ping | restart Ollama on the 4060 |
| TSO | slew limit is I_tail/Cc (Sedra 13.1.6), not I_tail/C_L; check must find Cc in the netlist | next |
| FCO | slew limit I_tail/C_L (Sedra Eq. 13.70) fits the current check; tail = mq11 | next |
| - | agentic: qwen3 models copy suggestions; skill registry | later |

## Tomorrow
1. E9 (C), re-run qwen3:8b part.
2. TSO90 and FCO90: manual reference decks (9 metrics + slew), topology-aware slew limit (Cc for TSO), matrix runs, manual check.
