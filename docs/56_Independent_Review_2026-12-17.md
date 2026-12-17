# 56. Independent review (2026-12-17)

Reviewer: independent read-through (analog IC + LLM-agent systems), first contact with the project. Read-only except this file.
Read: README, ROADMAP, docs/46-54, recommendations_log.md, validation/llm_f0/summary.md, engine/agent.py, methods.py, provenance.py,
textbook.py, topo.py (parts), validation/compare.py, manual_tb/*, port130 reports, recs/e18, one Phase 0 run folder in full.
docs/55 (morning report) did not exist at review time; W11/W15/W16 results are not assessed.

## Short answer to the owner's question

The process is unusually honest (criteria written down, WRONG entries kept), and the measurement side is careful. But the project's headline
("small local LLM agents write HSPICE testbenches, verified by majority voting") is **not supported by your own data**. What you have built and
validated is a **deterministic, physics-checked testbench generator** with an LLM that, when it copies the script, adds nothing, and when it
does not copy, is wrong and is mostly **not caught** by the runtime checks. Several "validated" items share artefacts or parameters with the
thing they validate. None of this is fatal; it needs re-framing and a few concrete fixes before v4 and before any voting work.

---

## CRITICAL

### C1. The claimed contribution (LLM-agentic generation) is contradicted by the evidence
- agent.py:30 system prompt: "You never write netlists." The LLM only picks ≤ 4 numeric parameters per test (vcm, flo, servo, vl/vh); card,
  scenario, decks, measures and checks are script (docs/52 "LLM vs script").
- V0 (suggestions shown): 174 values, 138 = suggestion, 36 = servo copied from script feedback; **0 independent decisions** (docs/51, docs/52).
  The DA "162/162 (100 %)" of docs/48-49 is therefore the script's score, not the model's.
- Phase 0 (suggestions hidden): every area is "script area" for both models (llm_f0/summary.md); memory (V2) made it worse (not-worse 3 → 1,
  rounds 30 → 34); 4b omitted 132/280 params and passed 0 circuits.
- Repeats are not samples: T = 0.2, every repeat identical (W7 spread 0; Phase 0 per-run table identical across r1-r3). "3 repeats" = n = 1.
- README still says "small local LLM agents write HSPICE testbenches ... verifies the results by majority voting" and the run report counts
  copied suggestions as "Agent plan" (provenance.py:61-71 has no "copied suggestion" category; FCO90 Phase-0 report: "Agent plan 6").

**Defensible contribution (my view):** (1) a script pipeline that derives a circuit card from an arbitrary op-amp netlist (pin roles,
topology, ICMR/vcm from saturation sweeps, bias search) and builds self-checking measurement decks (slew vs I/C with pair-steering check,
servo decision from a probe, saturation observation), validated on 15 circuits against hand decks; (2) a **negative, well-measured result**:
4-8 B local models add no value in measurement planning, and with freedom choose non-physical operating points (docs/51 Phase 0). That is
publishable as an honest study; "LLM-agentic testbench generation" is not.
**Recommendation:** rewrite README/abstract around (1)+(2) now; add a provenance class `agent_copied` (value == suggestion within 1 %) and
report "LLM decisions = values that differ from the script and pass"; drop "verified by majority voting" from the README until it exists.

### C2. An LLM error of 15 dB passes every runtime check and is reported as valid
runs/v3m_20261216_222947_FCO90f0v1_qwen3-8b_r1/report.md: qwen3:8b chose ac_loop vcm 0.84 (card 0.72). Gain **49.03 dB** (reference ~62-64),
round 1, source `agent_plan`, all sanity ranges ✓ (gain 0…140, CMRR 0…220), `not_saturated: []`, textbook "no formula", no warning.
Same pattern on fcpm (45 vs 74.7) and fcpml (52 vs 84). Without a reference the user would accept these numbers.
Causes: (a) the saturation guard uses HSPICE `region` (agent.py:103-105), which your own port report calls unreliable
(validation/port130/fco/REPORT.md:140, "margin criterion used"); the card sweep uses |Vds| ≥ |Vdsat| with zero margin; (b) no textbook
prediction for tso/fco (E20 pending), (c) sanity ranges are decorative.
This matters more than any 1 dB refinement: it shows the validator layer is **not** a sufficient safety net for LLM freedom, which is the
premise of docs/51 phases 1-3 and of voting.
**Recommendation:** before giving the LLM any range: (i) saturation by margin (|Vds|-|Vdsat| ≥ 50 mV, the same rule the ports used) on the
measured deck; (ii) a gain-plateau check: open-loop gain at the chosen vcm must be within X dB of the card's gain at its own vcm (the card
sweep already has it), else reject; (iii) E20 textbook gain/GBW for tso/fco. Re-run the 18 Phase-0 8b runs offline through the new guards:
criterion = every Phase-0 gain miss > 1 dB is rejected, no V0 run is rejected.

### C3. The slew validation is not independent and the method was tuned on the check that validates it
- docs/47 calls the decks "independent manual validation", but slew_ratio_check.py:23-27 and slew_compare.py:27-30 use the **same 1 fF
  capacitor-current sensor** (cder/vder) as methods.py:303-347. E21 later found that sensor inflates peak slope under trap integration
  (+4-15 % TSO, +61 % fcpml). The "max difference 0.67 %" of docs/47-48 is agreement of two decks with the same artefact. The log notes this
  at the very end ("not independent of this artefact") but docs/47/48 still claim independence.
- The quantity checked (SR / (I_tail/C)) is computed from the same transient, with I_tail averaged inside the same window. It is a useful
  consistency check, but it was also the **selection criterion** for the definition (docs/47: 20-80 % avg rejected because ratio < 0.9) and for
  the step rule (E13 0.15 → E14 0.25 → E15 fail → E16 k=1.0/0.8 → fco ICMR+0.20, each chosen because the ratio fell in the band on the same
  6 circuits). The ratio cannot then be presented as validation of the result.
- Band inconsistency: methods.py:32 SR_BOUND = (0.85, 1.2) and textbook.py SLEW_BAND = (0.85, 1.2) are the **runtime** gate, while the user
  rule and all acceptance criteria are ≥ 0.90 (docs/52, log E13). TSO90 0.876 passed as `agent_plan` at runtime. Upper bound 1.2 accepts
  physically suspicious values (true slew cannot exceed I/C by 20 % without feedthrough/artefact; E21 showed it is the sensor).
**Recommendation:** decide E21 first (v(out) derivative or `.option method=gear`), regenerate docs/47 table with a sensor-free reference,
align SR_BOUND with the 0.90 rule (or document why the gate is looser), and state in the thesis that the ratio band was used for method
selection, so the validation of slew is the hand deck + a held-out set (I1), not the ratio.

---

## IMPORTANT

### I1. No hold-out: every TSO/FCO rule was derived and accepted on the same 6 circuits (effectively 4 designs)
E11 (vcm rule), E13/E14/E15/E16 (slew step), E17 (per-edge limit), E21 (slew definition) all use TSO90, FCO90, tso1/2_90, fcpm/fcpml_90 as
both development and acceptance set. tso1/tso2 share a source topology, fcpm/fcpml are the same netlist with different L
(port130/fco/REPORT.md:7-8). Five step-rule families were tried until one passed (garden of forking paths); "topology 12/12 right" (docs/49)
is on the circuits the classifier was written for. E14 already flags a2 as overfit; the same applies to ICMR+0.20 ("empirical") and k=0.8.
**Recommendation:** freeze the rules, then test once on ≥ 4 unseen op-amps not designed by the project's LLM workers (lab/advisor
circuits, textbook examples re-sized by a student, a published SAED90/GPDK design). Report pass/fail without further tuning. Until then
write "fitted on 6 circuits" next to every TSO/FCO rule.

### I2. Reference independence is weaker than the documents say
- DA manual decks (make_decks.py:13-23) take vcm, vbias, ibias and ICMR **from the engine's card**; slew_compare rebuilds the manual deck
  "at each run's own step". They validate deck construction at a fixed operating point, not the operating-point choice — which is exactly
  where every TSO/FCO error lives (E11, E14, C2).
- Four of the six TSO/FCO DUTs were resized from 130 nm by Sonnet workers (W/L scaled, new bias devices added, port130/fco/REPORT.md:29-31);
  their reference numbers are measured by the same workers / the planner (opus_check) at a vcm the worker picked (0.72, 0.42, 0.375).
  The "1 dB from reference" criterion (E11, E14) is then a distance to another arbitrary vcm; E14 b "passes by construction".
- All authors of engine, references and criteria are the same LLM family. Only Golden90 (TSO90, FCO90, DA90) is human-made.
**Recommendation:** (a) for the vcm question replace "gain within 1 dB of a reference at the reference's vcm" by a physical criterion
(gain at the chosen vcm within 1 dB of the plateau maximum over the margin-saturated range, and all devices ≥ 50 mV margin); (b) have a
human (student/advisor) write 2-3 reference decks independently for TSO/FCO, including their own vcm choice; (c) label ported circuits
"LLM-resized test DUTs".

### I3. CMRR, offset and PSRR are reported and graded as if they were real specs
- CMRR 86-143 dB is systematic-only (no mismatch); SAED90 TT_12 has **no mismatch models** (recs/e18/post.py:27); the Pelgrom MC there
  uses an assumed A_VT (1 mV·µm per nm tox) and gives TSO90 ~80 dB vs 101 dB systematic. Yet compare.py:34-35 and the E14 criterion grade
  CMRR within 1 dB, and the report prints it without a label.
- Vos tolerance 0.5 mV (compare.py:38-39) vs systematic Vos 0.01-0.12 mV: the offset check cannot fail; the report's "spec check |vos| < 10 mV"
  is the same. The "Sansen offset-return CMRR = 3-copy CMRR" agreement (E18) is two linearizations of the same DUT, not an independent check.
- PSRR is PSRR+ only; fcpml PSRR uses ideal bias sources (port130/fco/REPORT.md:143).
**Recommendation:** label "systematic, no mismatch, TT" in every report line; remove CMRR/Vos from pass/fail criteria (keep as information);
if a random estimate is shown, show it as a range with the A_VT source; add PSRR−.

### I4. One corner, one temperature, one supply
All runs TT_12, no `.temp` in the decks (HSPICE default 25 °C) while the technology record says temps "27" (run manifest) and the card says 25.
Rules like "fco step = ICMR + 0.20 V" and "vcm = middle of the saturated range" are corner-sensitive. README/ROADMAP list PVT as not done,
which is honest, but the E-verdicts read as general.
**Recommendation:** fix the temperature inconsistency; before v4 run the frozen rules once at SS/FF × 0/85 °C on the 6 circuits (script only,
no LLM) and report how many verdicts survive.

### I5. Process: the rule works, but the WRONG entries have one pattern, and criteria did move
- WRONG/PARTIAL entries: 20-80 % slew (applied unmeasured), Cpar hypothesis, E11 A, E11 D, E13 A, E13 criterion 0.85, E15, E17 hypothesis,
  E17 "fcpml ringing" reading, plus k=0.8 (no source) and 0.15/0.25 constants (no source, log E15). Almost all are the **planner's first
  hypothesis written before looking at the waveform/op-point**; the root cause each time was the test setup (operating point, step, sensor),
  not the circuit physics. The rule caught them — good — but the planner keeps proposing physics stories first.
- Criteria changes after data: E13 accepted at 0.85, then re-judged at 0.90 (logged as planner error); Phase 0 criterion "corrected once
  BEFORE the run" because the slew clause failed V0 — V0 data already existed, so it was adjusted to known data; E21 lifted the DA freeze;
  E16 k=0.8 was pre-declared but invented. Each is logged honestly, but the thesis must not call these "pre-registered".
- docs/47 and docs/48 were not corrected after E21 (still "independent"); README "Latest state" points to docs/39 (2026-12-02); ROADMAP
  has no E-items, Phase 0 or the voting decision.
**Recommendation:** add a rule "first measure the op point / waveform, then hypothesise"; add an errata line to docs/47/48; keep a single
current status file and regenerate README/ROADMAP from it.

### I6. Phase 0 design flaws (the negative result stands, but state its limits)
- Leak: V1 hides `suggested`, but the card still carries `bias.vcm` and a note "VCM 0.36 V ... middle of that range" (prompt_V1.json), and the
  slew text says "the suggested vl/vh already span the input range" (logged). Copying `bias.vcm` is then not distinguishable from reasoning.
- "Not worse than V0" makes the script the target: an LLM can only be "capable" by matching the script, including the script's own misses
  (FCO90 +1.87). The "improvements listed separately" partly compensate.
- No tool access (vcm_scan) was given, so the models could not have known the tracking range; the test measured prior knowledge, not
  agentic use of tools. 4b V1 incomplete (16/18), 4b V2 not run.
**Recommendation:** keep the conclusion ("free parameters → non-physical choices"), but report it as "without tools, temperature 0.2,
2 models, 6 circuits". If Phase 1 (skills) is pursued, its criterion must be against the physical criterion of I2(a), not against V0.

### I7. Report/UI correctness items that look done but are not
- Phase-0 report header says "Topology: Differential amplifier (DA)" for FCO90 (job.json topology "DA" from the matrix harness); the card
  says folded cascode. Every TSO/FCO matrix report likely has this.
- E12 UI fields (vbias2/3, bias value boxes) never clicked in a browser (docs/46 "UI", docs/52 E12) but the README marks the UI ✅.
- Textbook check exists only for ota5t (textbook.py:34-35); the tso/fco "textbook ok" claims in docs/49 come from worker scripts, not the engine.
  For DA it re-derives gain from gm/gds of the same .op the AC analysis linearises, so it mainly confirms the deck/op point, not the circuit.
**Recommendation:** fix the topology label; do the browser click-through; say "textbook check: DA only" in the README.

---

## MINOR
- Engine files (cardgen.py, methods.py, agent.py) were modified at 23:58-23:59 on 2026-12-16 while the Phase-0 driver had just run its last
  4b runs (23:56). Confirm no Phase-0 run used the new code (the manifests carry code hashes — check them).
- compare.py:43-45 passes slew if within 10 % of EITHER the 20-80 % or the peak reference; with definitions that differ 1.5-4x this is lenient.
  Use the docs/47 definition only.
- Sanity ranges (gain 0-140 dB, CMRR 0-220 dB) never fire; either tighten per topology or stop printing ✓ next to them.
- e14rep run folders without card.json (docs/52) still unexplained.
- ROADMAP "Evidence for the thesis: ablation" is still open; without it the v0.2-v0.3 benchmark claims (script-first, RAG, schema) remain bundled.

---

## Priorities

**Before v4 (in this order)**
1. C2 guards (margin saturation, gain-plateau rejection) + offline replay of Phase-0 runs as acceptance. This is the safety net everything else needs.
2. E21 decision + sensor-free slew reference; errata on docs/47/48; SR_BOUND aligned with 0.90 (C3).
3. Provenance `agent_copied`; README/ROADMAP rewritten around the defensible contribution (C1); fix topology label (I7).
4. Labels: CMRR/Vos/PSRR systematic, TT, 25 °C; remove them from pass/fail (I3); temperature consistency (I4).
5. Freeze rules → hold-out test on ≥ 4 unseen, human-made circuits (I1), plus one SS/FF × temperature pass (I4).
v4 should be tagged as "script generator, validated on N seen + M unseen circuits", not as an agentic system.

**Before multi-model majority voting**
Voting separates candidates only if they differ and if the majority tends to be right. Your data show (a) same model at T = 0.2 gives
identical candidates; (b) when models deviate they are wrong in the same direction (8b vcm near 0.84-0.88 on all folded cascodes);
(c) inside script-bounded, validated ranges every candidate passes, so the vote adds nothing beyond the validator. Before any router/4060 work:
define one task where an LLM can beat the script on a measurable, physical criterion — candidates: pin-role/topology recognition on
**unseen** netlists (today autocard/topoclass, tested only on its own 12-15 circuits), HSPICE error-log diagnosis, or plain-language report
explanation with numbers from the verify output — measure script vs LLM on it, then decide on voting.

**Premature now:** multi-model voting and the router; LoRA / dataset collection; lesson memory (V2 made it worse); Qwen3.5-9B benchmark;
Phase 1-3 skills before C2 guards exist.
