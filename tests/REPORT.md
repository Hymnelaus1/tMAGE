# Tests of the tech-independence methods (S0c, S1, S2, S3a, gate tooling)

Worktree `~/tmagev3-tests` (branch `tech-tests`, from tag `tech-S3a`). Nothing committed. Only test files were added; `engine/` and `app/` are untouched.
Files: `tests/common.py`, `tests/test_s0c.py`, `test_s1.py`, `test_s2.py`, `test_s3a.py`, `test_gate.py`, `test_s3b.py` (skipped placeholders), `test_hspice.py` (layer 2),
`tests/run_tests.py` (summary table), `tests/run_all.sh`, `tests/fixtures/captab_tso.lis.txt` (real captab block). Registered next to the S1 runner as
`validation/tech/S1/run_selftests_and_tests.sh OUTDIR [--hspice]` (runs the unchanged `run_selftests.sh`, then the tests; adds a `tests rc=` line to SUMMARY.txt).
Other fixtures are built in code (`common.optable`, `common.captab`) from the real `.lis` layout; the baseline cards in `validation/tech/baseline/*.card.json` (tracked) serve as the 15 SAED90 cards.

Run: `tests/run_all.sh` (layer 1, ~1 s) or `tests/run_all.sh --hspice` (adds layer 2, ~70 s; `source config/env.sh` is done by the script; VPN needed). `TMAGE_TESTS_NO_HSPICE=1` skips layer 2 even when selected.
Layer 2 skips cleanly when HSPICE or the licence is missing (a licence failure is retried once, then the test is skipped). Exit code 1 on any failure or on an expected failure that starts to pass.

## Results (this tree, 2026-12-18)
| module | method | cases | pass | xfail | skip | fail |
|---|---|---|---|---|---|---|
| test_s0c | S0c (parse_cout, cout_probe_deck, slew_numerators, slew_limit_ctot, slew_limit_problems, Agent.measure_cout fallback) | 48 | 48 | 0 | 0 | 0 |
| test_s1 | S1 (tech.py, handoff.lib_line, provenance.set_temp, sim no-MOSFET, generate_card guards) | 60 | 59 | 1 | 0 | 0 |
| test_s2 | S2 (mospath, cardgen map/classify/detect/flatten/split_shorted/no_mosfet/run_hspice, guards.margins) | 62 | 62 | 0 | 0 | 0 |
| test_s3a | S3a (timescale, methods.build(ts=), Agent pass 2, identity with tag tech-S2) | 63 | 60 | 3 | 0 | 0 |
| test_gate | gate tooling (gate.sh, baseline, norm, false DIFF on a copy) | 21 | 20 | 1 | 0 | 0 |
| test_s3b | S3b placeholders | 4 | 0 | 0 | 4 | 0 |
| layer 1 total | | 258 | 249 | 5 | 4 | 0 |
| test_hspice | layer 2: S0c 2, S1/S2 no-MOSFET 4, S2 GF180 wrapper 1, S3a slow follower 2 | 9 | 9 | 0 | 0 | 0 |

Run time: layer 1 0.6 s, layer 2 68 s (HSPICE decks of a 5T OTA, IHP, GF180).

## Test list (module, class, what it checks, layer)
### S0c (test_s0c.py, layer 1)
- `ParseCout` (12): the real TSO captab block (2.1421 pF); table absent; the one-space header variant; unit suffixes f, p, n, u, m, meg/MEG, k, a, plain, 1e-12, 1.0E-12; node `out` missing; look-alike nodes `out2`, `outx`, `xout`, `1:out` (not top level) never match and the right `0:out` is still found after them; `0:x:out`; another node name; zero and negative values are returned as read (the reader does not judge them); `+` sign; second table ignored; the "maximum nodal capacitance ... 0:out" line is not used as a value.
- `CoutProbeDeck` (8): vin frozen at 0.5*(vl+vh) only on the `vin vin 0` line (not on `vinx`, `vin2 vin 0`); `.tran/.dc/.meas/.measure/.end` removed, `.option captab`, `.op`, one `.end`, captab not duplicated; case/spacing; swapped and negative levels; missing level raises; round trip on all 15 baseline cards.
- `SlewNumerators` (4), `SlewLimitCtot` (8): none/5T/TSO/FCO expressions; 5T I/C_out,tot (sign-free); missing or zero current gives None; TSO: Cc is not counted twice (limit = I_out/C_out,tot, not I_out/(C_out,tot+Cc)), tail term binds when smaller; FCO single and per edge (ratio = min over edges, limit = slewrate/ratio); invalid per-edge inputs give None; `cout=0` raises ZeroDivisionError (callers guard).
- `SlewLimitProblems` (8): uses C_out,tot when measured; fallback text "I_tail/C_L (C_L only, parasitics not measured)"; band edges 0.90/1.20; too fast; no current; `cout_tot=0` treated as not measured; negative cout still gives a problem; pair_steer.
- `MeasureCoutFallback` (9, HSPICE mocked): measured; no table; node out missing; out below C_L; zero and negative values; 0.05 % below C_L accepted (tolerance 0.1 %); simulator exception; C_L = 0; the fallback label "C_L only (parasitics not measured)", the reason and exactly one warning in every fallback case.
### S1 (test_s1.py, layer 1)
- `Records`: every record in `config/tech` loads and has vdd, temp_nom, pdk, TT lines, valid regexes, `inner_element` for X-style; the five ids; unknown id (None / TechError naming the id); catalog fallback; path-traversal id (xfail, bug 1).
- `VddTemp`: user value wins; record value; missing/zero/garbage vdd raises (no silent 1.2 V); `temp_nom` 0 and negative are values; missing raises.
- `LibLines`: `{pdk}` substitution (trailing slash, override, empty pdk); corner case-insensitive; missing corner gives [] and a clear TechError naming the corner and the record file; sky130/ptm130 TT-only; `deck_header` temps (record, override, 0, -40, 27.5); extra libs only when the DUT matches (`\b[VL]PNP\b`, word boundary); `context_lib_line` forms; `lib_files`; `role_of_model` (case, anchoring, bad regex skipped).
- `Saed90Identity` (9): record lines, `handoff.lib_line` (old formula of tag tech-S0), deck header and extra BJT lines equal the old catalog/hard-coded text byte for byte, for all five corners, trailing-slash pdk, empty pdk; catalog conversion equals the record.
- `SetTemp` (5): default 25; from temp_nom (int stays int); fractional/negative/zero; string accepted, None rejected without changing the state; label not stale after a failed call.
- `NoMosfet` (17): fires only with `# mosfets = 0` AND an M element or an X line with a MOSFET-like subckt name or a record regex; not with mosfets > 0; not for a passive-only deck; comments, directives, continuation lines and `$` comments ignored; short M line; no statistics line; max over several blocks; missing `.sp`; message text; error order; `.lis` missing; non-zero rc.
- `CardgenRecordGuards` (3): `generate_card` raises for no vdd, a missing corner, no temp_nom, before opening any file.
### S2 (test_s2.py, layer 1)
- `Rows`/`PathResolution`: bare M; X wrapper with inner m0; wrapper with several MOSFETs resolved by `inner_element` (and MosPathError with no/incompatible regex or two matches); device absent; `xm1` vs `xm10`; bare `m0` next to wrapper `xm2.m0`; element cut by the table (bare); HSPICE-truncated inner name (`msg13_lv` -> `msg13_lv_nmos`) completed from a model file in a temp PDK; ambiguous prefix left cut (no guess); include following, comment lines ignored, include loops end.
- `TableOrder`: table order different from netlist order, with distinct values per row (each device gets its own row); resolve independent of request order; mixed bare and wrapped; unresolved device left out with a reason; no table.
- `Hierarchy` (kburp-like, cut names `xdut.xbg.x` / `msky130_`): `mos_path` and `keyed` raise MosPathError (never a guess); `resolve` builds the path from the netlist only when the multiset of cut names equals the table's, the row is then unknown (`in_table` False, values None); mismatch (missing or extra row) gives errors and no paths, `read_devices` returns {}; no model name; non-unique inner name; `guards.margins` raises instead of returning wrong numbers.
- `Keys`, `Margins`: `dev_key`/`rel`/`full`; margin signs for NMOS/PMOS/reversed Vds/zero Vdsat; wrapper keys are DUT-level; without `mos_paths` two wrapper devices collapse to `m0` (documented reason the card carries `mos_paths`); worst of two copies; empty input; `margin_problems` (4 listed + count; exactly 50 mV passes), `worst`.
- `ModelMapping`: `map_model` identity for GF180/IHP for any name (also `n12`, `nmos`, sky130 names); n12/p12 only on the SAED90 adapt path (record None or saed90), unchanged names for n12/p12_lvt/n25/unknown; `classify_model` by record regex only (no name guessing) for another technology; SAED90 heuristics unchanged; empty/None name.
- `Netlists`: `flatten` with a record counts X wrappers (typ n/p, `wrapper` True), ignores unknown X lines and lists them, needs exactly 4 nodes; `split_shorted` lists the dummies (all four terminals on one node) and not three-of-four; `detect_tech`; `emit_dut` keeps model names for the user's technology and converts only on the SAED90 path; wrapper lines untouched.
- `NoMosfetCardgen`: `no_mosfet` on deck text, on an `.inc` file, with a missing include, with a passive DUT; `cardgen.run_hspice` (simulator mocked) raises SimError "no MOSFET" with `# mosfets = 0`, passes with mosfets > 0, no listing, licence message.
### S3a (test_s3a.py, layer 1)
- `Derived`, `SlewTimes`, `AcStop`: formulas; None/zero/missing sr, ugf, dv give None / the old constants exactly; variant B max for durations, min for edge, never below the old values over a 4x4x3 grid; pure variant equals derived and may shorten; pure variant has no point cap (documented); LPCAS-like 0.15 V/us gives PW 5..50 us; NPTS_MAX cap (tstop/step <= 1e6) for slow circuits and the old 1 ps step kept below 1 us; AC limit decade rounding (exact powers of ten 1e1..1e12, 1.0001e6 -> 1e8), B = max(old, derived), pure can shrink.
- `Passes`: `pulse_pw` (plain numbers read, SPICE suffixes and parameters give None); `too_short` boundary and all "nothing to compare" inputs; `with_measured_sr` never raises SR and does not mutate its input.
- `Predict` (hand-made `.op` + captab listing on the baseline 5T/TSO/FCO cards): 5T numbers; pair gm averaged; implausible probe (gm/ID > 1.1 q/kT) returns `why` and no numbers (the old constants are then used); boundary at 1.09/1.11 q/kT; zero tail current; missing rows; empty listing; no captab / captab below C_L / zero / negative uses C_L and says so; TSO min(I_tail/Cc, I_out/C_out,tot) with Cc not added twice and UGF with C_dom = Cc; FCO min(I_tail, I_fold)/C_out,tot.
- `BuildWithTs`: slow circuit pulse equals `derived` pw, the vout_hi/vout_lo sample times and `.tran` stop are consistent with the pulse, the 1 ps step is dropped; fast circuit keeps the old pulse in B; ts with zero values equals no ts for 3 cards x 4 tests; AC upper limit text (`10g`, `1e+11`, `1g`) for ac_loop/cmrr/psrr/probe, pure shrinks it; offset and power ignore ts; rail deck identical when nothing changes, different on a slow circuit.
- `Saed90WithoutTsReproducesOldDecks`: for 15 baseline cards x every test, probe, both rail decks, the S3a engine with ts=None gives the same text as the engine at tag tech-S2 (extracted with `git archive`, run in a subprocess); skipped if the tag is missing.
- `AgentPass2` (HSPICE and the measure/guard helpers mocked): no pass when the measured SR is as predicted or faster; pass 2 triggers when measured SR < predicted (longer pulse, `obs.timescale_passes`); stops after two passes (3 simulations at most, even with ever-falling SR) and reports "pulse width ... is still shorter than the measured slew time plus settling: the edge may not be complete"; no pass without ts, with failed `.meas`, or with SR 0; `scales()` falls back with a warning on a probe failure, re-raises a licence failure, caches per rounded level.
### Gate tooling (test_gate.py, layer 1)
- `GateScript`: `gate.sh` copied into a scratch tree with a stub builder: identical -> `differing 0`, rc 0, scratch removed; DIFF, MISSING, EXTRA, `.ERR` count; build failure rc 2; baseline manifest mismatch; ENGINE_ROOT argument; only `*.sp/*.card.json/*.ERR` compared.
- `RealBaseline`: manifest verifies (`sha256sum -c`), 339 files, no `.ERR`, no `~` in cards, `bash -n gate.sh`.
- `Normalisation`: `norm()` of `build_decks.py` (extracted from the source): ROOT/OUT/WORK replacement, longest prefix first, idempotent; `/repo2/x` is rewritten to `<ROOT>2/x` (limitation of plain `str.replace`).
- `FalseDiffOnCopy`: documents S2 Problem 5: on a copy the absolute source path becomes `<ROOT>/knowledge/...` while the baseline has the relative form (one xfail).
### Layer 2 (test_hspice.py)
1. `CoutProbe`: SAED90 `da5_nmos_ref` and the IHP converted 5T OTA (card built by `cardgen.generate_card`, `mos_paths` on the card): `cout_probe_deck` + `parse_cout` give a capacitance above C_L (and below 5x / 20x C_L).
2. `NoMosfetReal`: IHP models as shipped give "no MOSFET" through `sim.lis_problems` and through `cardgen.run_hspice`; the converted copy and SAED90 do not.
3. `Gf180Wrapped`: four X-wrapped devices (`nmos_3p3` x3 with different load resistors, `pmos_3p3`), netlist order different from table order: `mospath.resolve` gives `xmN.m0`, Vds/Vdsat/Vth/gm/Id are read, and the Id of each row equals the resistor current computed from the node voltage within 0.2 % (independent attribution check; PMOS Id negative).
4. `SlowFollower`: 200 pF follower: probe -> `timescale.predict` -> `methods.build(ts=)` gives a pulse of 1 us to 1 ms, HSPICE completes both edges (no failed `.meas`, f80 after t80, swing > 0.3 V, slew/limit within 0.8..1.3); contrast: the old constants do not complete the edge.

## Expected failures (5, all kept as tests; engine not changed)
| test | reason |
|---|---|
| `test_s1.Records.test_path_traversal_id_reads_outside_tech_dir_BUG` | bug 1 |
| `test_s3a.Derived.test_negative_sr_or_ugf_rejected_BUG` | bug 2 |
| `test_s3a.Derived.test_negative_sr_gives_negative_edge_in_deck_BUG` | bug 2 (consequence in `slew_times`) |
| `test_s3a.AcStop.test_negative_ugf_crashes_BUG` | bug 3 |
| `test_gate.FalseDiffOnCopy.test_gate_on_copy_would_equal_baseline_FALSE_DIFF` | S2 Problem 5, known and unfixed |

## Bugs found (small; none reachable from the normal SAED90 path)
1. `engine/tech.py:41-46` `load(tid)`: `tid` is put into a path without a check. `tech.load("../catalog")` returns `config/catalog.json` as a technology record (a dict without `id`, `vdd`, ...). Input `"../catalog"`; wrong output: a dict instead of None/TechError. The technology id comes from the job/UI, so the id should be validated (`^[A-Za-z0-9_]+$`).
2. `engine/timescale.py:107` `derived()`: the guard is `not ts.get("sr") or not ts.get("ugf")`, so a negative `sr` or `ugf` passes. Input `{"sr": -1e6, "ugf": 1e6}, dv=1.0`; output: negative `t_slew`, `pw`, `td` and `te`. `slew_times` (variant B) then returns `te = min(old, negative)`, i.e. a negative pulse edge time written into the deck. Not reachable through `predict()` (it uses `abs()` everywhere) but `derived`/`slew_times` are public. Fix: `<= 0` in the guard.
3. `engine/timescale.py:132-137` `ac_stop()`: same guard; `ts={"ugf": -1e6}` reaches `math.log10(negative)` and raises ValueError (should return `old`). Same reachability.
Minor, not marked as failures (tests document the behaviour):
- `engine/mospath.py:246` `_resolve`: when one device cannot be resolved and the others can, the error text is the row-count message ("the .op table has 1 MOSFET rows ... the netlist paths give 2"), which does not name the unresolved device (`resolve`'s docstring promises "error text per unresolved device"). The returned paths are correct.
- `engine/timescale.py:141-145` `pulse_pw` reads only plain numbers: a pulse line with SPICE suffixes (`20n`) gives None, so pass 2 would silently not trigger for a hand-written deck. The builders write `_g` numbers, so the engine path is fine.
- `engine/methods.py` `slew_limit_problems` treats `cout_tot <= 0` as follows: 0 counts as "not measured" (C_L-only), a negative value is not rejected explicitly (it ends in the "not current-limited" message). `Agent.measure_cout` never passes such a value.
- `engine/timescale.py` pure variant has no NPTS cap (`derived` step = t_slew/1000 regardless of the run length); only variant B (default) applies it. By design, noted in the test.
- `validation/tech/build_decks.py` `norm()`: `/repo2/x` becomes `<ROOT>2/x` (plain `str.replace`). Harmless today.

## Coverage gaps
- No end-to-end agent run on a non-SAED90 card (LPCAS, kburp, BAIcO): layer 2 covers probe, timescale and mospath separately, not `Agent.evaluate` with HSPICE, nor guards/textbook on a wrapper technology (these are tested only through hand-made tables).
- `textbook.predict` with `mos_paths`, `cardgen.probe_lines/eval_sweep/discover_paths` (device paths in prints), `cardgen.generate_card` for GF180/sky130/ptm130 (only IHP in layer 2) are not covered.
- `handoff.build_context`, `autocard.build`, `pipeline.assemble` with a record (header/temp), `Pipeline.__init__` calling `provenance.set_temp` are not tested (they need a full job); only their building blocks are.
- `batch.py` PDK/VDD from the record, `app/server.py` technology list: not tested.
- The G1 gate itself (`validation/tech/gate.sh` with the real builder, ~13 min, HSPICE) is not part of this suite; only its compare logic and the baseline manifest are. Because of lesson L13 (offline identity is not the whole truth) the SAED90 identity test above compares builders against tag tech-S2 only for `ts=None`; the engine path with probe data (the 8 accepted deck changes) is covered by `BuildWithTs` and layer 2 on one circuit, not on all 15.
- `slew_bounds`/`suggestions`/`why_number_check` (S0/E16 rules) and `detdecks` are not covered here (out of the listed scope; `scripts/*selftest*.py` cover part of them).
- Property tests are grid-based, not randomised.

## S3b: per-edge SR and limit, step window, rail fallback (to be written after S3b lands)
`tests/test_s3b.py` holds four skipped placeholders. Cases to write:
- step outside the output range: with the LPCAS-like numbers (ICMR step 0.67-3.3 V, output swing 0.42-3.21 V) the step must be clipped to ICMR intersect output range, `check_params` must accept a 1 V step inside it and reject one outside, and the step window of a SAED90 card must not change;
- an asymmetric edge (LPCAS-like, fall 0.024 vs rise 0.21 V/us): SR reported per edge, each edge compared with its own limit, the slow edge is not "fixed" by changing the step, `slewrate` stays the minimum;
- the rail fallback trigger: when it fires (follower step cannot be measured in range), that it reuses C_out,tot of the in-range step and says so in `obs["cout"]["note"]`, and that it does not fire for the 15 SAED90 circuits;
- the TSO negative edge: the limit of the falling edge is (I1 - I_SS)/C_L (A&H Ex. 6.6-1, p.319-321: (95 - 20) uA into 10 pF), with the currents read per edge window, and the existing positive-edge TSO limit unchanged;
- also: `FOLLOW_TOL` (S3c) once it is used; the S3b effect on `timescale` (step dv now smaller on LPCAS, pass 2 still stops after two passes).
