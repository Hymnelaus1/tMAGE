# 70 - Unseen-circuit generalization benchmark (v5.1, baseline)

Date 2026-12-23. Engine: v5.1 (68a75bc) unchanged. Protocol: `validation/unseen/PROTOCOL.md`, written and committed before any run (commit 3ca0c80). Scripts: `validation/unseen/{adapt,run_unseen,score}.py`, manifest `validation/unseen/manifest.json`, numbers `validation/unseen/results.json`. Third-party netlists stay in `~/tmagev3/runs/unseen/` (gitignored).

## Headline

**tMAGE measured 2 of 5 circuits it had never seen, and 11 of the 11 metrics it measured are within the tolerance of the author's key (11 of 29 key metrics when not-measured counts as a miss).**
Script mode and LLM mode (qwen3:8b, RTX 4060) give the same numbers: the LLM did not change any outcome (it never rescued a stopped circuit, and it never moved a measured value). In LLM mode every stage that could stop a run stopped identically.

Honest reading: N = 5 is small. Where the engine understood the circuit (two plain two-stage Miller op-amps in gf180, both with a clean ground and a diode-connected bias), the agreement with the author's own key was within 1 dB / 3 % / 1 deg, better than the pre-agreed tolerances. The failures are all in the front end (netlist understanding, supply convention, hierarchy), not in the measurement physics.

## Protocol summary
- Inclusion: netlist exists or mechanically exportable; PDK in saed90/sky130/gf180/ptm130 with every device in our local HSPICE copy; the author published numeric keys.
- Adaptation: mechanical only (model names, ngspice to HSPICE, bench to DUT subckt, expression evaluation); no sizing change. Logged per circuit in `runs/unseen/<name>/ADAPT.md`.
- Conditions from the key (VDD, CL, ibias, VCM where given). The engine was not told the key results.
- Tolerances (empirical, argued in the protocol): gain +-3 dB, UGF +-20 %, PM +-10 deg, SR +-25 % (engine min edge vs key min edge), power +-20 %, CMRR/PSRR +-6 dB.

## Circuits
Included (N = 5): 2amlogic (gf180), prathik (gf180), nithin (sky130), rohinthram (sky130), rodovalho (gf180, 6 V devices).
Extra, no key (not scored): rajinthan (sky130).
Excluded: umaz (sky130 5 V devices not in our HSPICE copy), edwards (xschem .sch only, xschem not installed), nguyen (SAED90, no netlist published), tdextrous (xschem only, spec limits only), aundip (ideal dummy DUT). The only SAED90 candidate has no netlist, so the benchmark has no SAED90 circuit and no PTM130 circuit; this is a coverage gap, not a result.

## Table (script mode; LLM mode identical). "tMAGE vs key", OK = within tolerance
| circuit | gain dB | UGF MHz | PM deg | SR V/us | power uW | CMRR dB | PSRR dB |
|---|---|---|---|---|---|---|---|
| 2amlogic | 95.8 vs 96.0 OK | 16.3 vs 16.4 OK | 76.5 vs 77.6 OK | 16.0 vs 16.15 OK | 266 vs 274 OK | 100.8 vs 100.6 OK | not in key |
| prathik | 79.0 vs 79.0 OK | 32.0 vs 31.8 OK | 78.7 vs 78.6 OK | 19.1 vs 18.0 OK | 423 vs 420 OK | not in key | not in key |
| nithin | not measured (stop: autocard / VCM) | n/m | n/m | n/m | n/m | n/m | - |
| rohinthram | not measured (run rejected by verifier) | n/m | n/m | n/m | n/m | n/m | - |
| rodovalho | not measured (stop: no MOSFET in subckt) | n/m | n/m | - | n/m | n/m | n/m |

Extra: rajinthan stopped at the precheck (bias pin).
For rohinthram the engine simulated all metrics but discarded them (see below). The discarded raw values, not shown to a user and not scored: gain 61.1 dB (key 31.55, OUT), UGF 105 MHz (key 46, OUT), CMRR 41.6 dB (key 41.4, would be IN), SR 169 V/us (key 180, would be IN), power 571 uW (key 17, OUT), PM garbage (351.7 deg).

Timing (one HSPICE job, script / LLM on the 4060): about 3.7 min / 5.7-7.9 min for a measured circuit; a stopped circuit costs 0.3-49 s.
LLM decisions on the measured circuits: 2amlogic 9 agree with the script default, 0 picks, 0 rejected; prathik: the LLM precheck failed on a canary question (`canary2_evidence_contradicts_default`), so the run continued as script mode ("LLM not used" in its report); rohinthram 12 agree, 1 rejected, 1 script default.

## Failure analysis
Ranked by circuits blocked (each cause blocks one scored circuit; the counts below add the unscored extra where it applies).

1. **Hierarchical netlist is not descended (netlist understanding / autocard), blocks rodovalho.**
   - Problem: "no MOSFET found in subckt lpopamp"; run stops in 0.3 s.
   - Cause: all 1040 MOSFETs sit in the sub-subckt `lpopamp_slice`; the DUT subckt body only has two instances and 15 capacitors. The engine scans the DUT body only. (The mechanical wrapper I added for vsub adds one more level, but the author's own `lpopamp` has the same structure, so the wrapper is not the cause.)
   - Options: (a) flatten nested subckts before the autocard (script, mechanical); (b) let the user pick the leaf subckt; (c) mark hierarchical macros as unsupported with a clear message. Also open: 6 V device class and en pin as vbias, and a 1000-device netlist may exceed the card search time; untested.
2. **Source-side current pin not supported / pin role ambiguity (netlist understanding), blocks rajinthan (extra).**
   - Problem: pin Iref marked bias_current, but no diode-connected MOSFET sits on it.
   - Cause: Iref reaches the source of a pass transistor (EN gate) that feeds the diode M1; the card search drives current only into a diode node. The engine's own message gives the options (put the source inside, or use a bias voltage pin).
   - Options: trace through a pass device (script); LLM-assisted pin role proposal; user supplies the diode node.
3. **Supply and bias convention not resolvable from netlist plus key (VCM stage), blocks nithin.**
   - Problem: "no VCM saturates all signal-path MOSFETs (output held at 0.90 V); best VCM 0.77 V has 1 non-saturated device (xm5, the tail)".
   - Cause: the author's bench powers the amplifier from +1.8 V and -1.8 V (3.6 V on 1.8 V devices) with VCM 1.2 V; the README key says VDD 1.8 V. I followed the key (VDD 1.8, VSS 0), so the 30 uA reference and the tail mirror do not give a working operating point at mid-supply. This is a protocol-level ambiguity, recorded in the manifest, but it also shows that the engine has no way to try a second supply convention.
   - Options: (a) the user states the dual supply (tMAGE accepts a vss value; not tried, would be a post-hoc variant); (b) the engine tries VSS = -VDD when the single-supply scan finds no saturated VCM; (c) report it as a design that needs a different supply. Not done here by rule (no engine change, no re-adaptation after seeing results).
4. **One implausible metric discards the whole run (check / verifier), blocks rohinthram.**
   - Problem: the report shows "Measured" for 4 tests but no value at all; warning W1 "No candidate passed the sanity rules".
   - Cause: topology was not recognised ("Topology: None", confidence 0.97; a two-stage amplifier without Miller capacitor and with a resistor-biased reference), the AC loop returned phase margin 351.7 deg (outside 0..180, the phase wrapped because the open-loop has several poles below the unity-gain frequency), and the verifier rule rejects the single candidate, so gain, CMRR, SR and power are dropped even though CMRR (41.6 vs 41.4 dB) and SR (169 vs 180 V/us) were right. Power 571 uW vs key 17 uW and gain 61 vs 31.5 dB differ because the key is for a 1 kOhm load and a +-1 V bench; this circuit is a weak reference (flagged in the catalog) and would not score well even if shown.
   - Options: (a) per-metric salvage: keep metrics that pass their own plausibility rule and flag only PM; (b) unwrap the phase before the PM rule; (c) classify open-loop PM > 180 as "wrapped, recompute with unwrapped phase".

Stage summary: netlist understanding 2 (rodovalho, rajinthan-extra), VCM/supply 1 (nithin), check/verifier 1 (rohinthram), bias 0, testbench build 0, measurement 0 (for the circuits that got that far the measurements agreed with the keys).

## Input for item 2 (LLM-assisted netlist understanding)
Concrete misses to fix, in order of benefit per effort:
1. Descend or flatten nested subckts (rodovalho): a script step, then the LLM only picks the pin roles.
2. Pin role help for source-side or pass-gated bias pins (rajinthan Iref/EN): the pin carries the role of "bias current through a switch"; a menu built by the script (trace path) with an LLM pick would work.
3. Supply convention: when no VCM saturates, offer a script-built menu "single supply / VSS = -VDD / ask user" (nithin).
4. Verifier salvage per metric (rohinthram): not an LLM task, a script rule change.
The LLM made no difference in this benchmark because every blocking decision happens before the LLM stages (pin roles come from the user's pin map, VCM and the sanity verifier are script).

## Caveats
- N = 5, two PDKs (gf180, sky130); no SAED90 or PTM130 circuit exists in public sources with netlist and key.
- Keys come from ngspice runs of the authors (2amlogic, prathik) or from READMEs without conditions (nithin, rohinthram): a miss against a weak key is not necessarily an engine error.
- Temperature: the engine ran 25 C (PDK default), the authors 27 C; not corrected.
- Both measured circuits are the simplest case (external or internal diode bias, plain two-stage Miller, gf180 3.3 V). The hits show that measurement physics generalises; they do not show that topology understanding does.

## Cross-family point (Jetson, qwen3:8b at http://127.0.0.1:11434)
Run in parallel as an optional second LLM baseline. Only 2amlogic finished (1500 s, about 4 times slower than the 4060): same measured values as the script and 4060 runs (gain 95.8 dB, all six key metrics within tolerance). The remaining Jetson runs (prathik, rohinthram, nithin, rodovalho) were stopped by PID for time and are not scored; the four circuits that stop before the LLM stages would not change with the host. Host of every scored result: script mode = no LLM; LLM mode = qwen3:8b on the RTX 4060 at http://127.0.0.1:11434.
