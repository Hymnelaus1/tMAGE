# LLM memory: development lessons (tMAGE)

These are lessons learned while building the engine. Each one is written so the LLM can recognise the situation on a new circuit and decide which script or rule to use. The LLM never computes the numbers; the named script does (see docs/60, docs/recommendations_log.md).

Each lesson has these fields:
- **Trigger:** what the LLM sees.
- **Meaning:** what it was.
- **Action:** which script or rule to use.
- **Source:** book, page or measurement.
- **Breaks when:** the assumptions under which the rule fails.
- **Applies to:** the topologies (`ota5t`, `tso`, `fco`, `da`, `all`), so the context can be filtered for qwen3:8b. From L17 each lesson also names the technologies (`tech:` in the heading; `any` = not technology specific). L16 is a process lesson for the planner and is kept out of LLM retrieval (applies_to: process).

Machine-readable copy: `lessons.json`.

---

### L01: Slew ratio below band, rising towards 1 when C_L grows (all)
- **Trigger:** the slew ratio is less than 0.9 at C_L = 1 pF, and gets closer to 1 when C_L is raised.
- **Meaning:** the limit divided by C_L only. The output node also carries device capacitance. On fcpml_90 that was 0.19 pF: the drain of a 99 µm wide m16 plus the gate of the input device, which follows the output in a follower.
- **Action:** use the limit I / C_out,tot, with C_out,tot from HSPICE `.option captab` at the follower's mid-step `.op`. The engine does this since S0c (`methods.cout_probe_deck`, `topo.slew_limit_ctot`).
- **Source:**
  - Allen & Holberg 2e, Sec. 5.2, p.193, Eq. 5.2-36: "Slew rate = Iss/C", where C is the capacitance from the output node to ac ground.
  - Razavi, Design 2e, Example 9.22.
  - Measurement: `validation/fcpml_slew`.
- **Breaks when:** C_out is strongly voltage dependent; on fcpml it is 0.18 pF at the 20 % point and 0.63 pF at the 80 % point, when a device enters triode. A peak slope matches the mid-swing capacitance; an average slope sees more capacitance.

### L02: One edge much slower than the other (fco, tso)
- **Trigger:** sr_fall is 5–10 times smaller than sr_rise, or the reverse, and the ratio is low on that edge only. The slow edge is the same for every step size and step centre, and it scales with the bias current.
- **Meaning:** this is real circuit behaviour. It is not a measurement error and not a bad step.
  - On LPCAS (GF180), the PMOS output cascode cuts off during the fall.
  - Only a small sink of 1.2 µA discharges the 50 pF load, which gives 0.024 V/µs. KCL at the output closes.
- **Action:**
  - Report SR per edge (S3b).
  - Compare each edge with its own limit: the current the output branch can actually deliver on that edge, divided by C_out,tot.
  - Do not "fix" it by changing the step.
  - Published SR figures are often the rising edge only; check which edge a reference means.
- **Source:**
  - Allen & Holberg 2e, Example 6.6-1, p.319–321: positive SR 10 V/µs, negative −6.7 V/µs, "limited current available to discharge the 10 pF load", (95 − 20) µA.
  - Razavi, Design 2e, Sec. 10.6, p.434, Example 10.8.
  - Measurement: `validation/lpcas_fall`.
- **Breaks when:** the output branch currents are not readable, e.g. in an unresolved hierarchy (MosPathError). Then report the edges and say the limit is unknown.

### L03: pair_steer high on one edge only (fco)
- **Trigger:** pair_steer is above 0.2 on the slow edge.
- **Meaning:** this can be a consequence of an internal node collapsing, not a cause of the slow edge. On LPCAS the source node of the pair is held low.
- **Action:** read the device currents during that edge before blaming the step.
- **Source:** measurement, `validation/lpcas_fall`.

### L04: Saturation margin negative at the slew-step ends (all)
- **Trigger:** devices at |Vds| − |Vdsat| < 0 at the follower's step levels.
- **Meaning:** this is expected. A slew step drives the output to its swing edges on purpose (large signal).
- **Action:**
  - The follower margin is measure-only (user decision, docs/58 item 6).
  - Apply the 50 mV guard only to the small-signal tests: ac_loop, cmrr, psrr and power.
- **Source:**
  - W21 measurement: blocking would reject 14 of 15 good plans.
  - Razavi p.354: "some margin must be included", with no number. Gray 4e p.483 uses 100 mV. The 50 mV value has no source; it is decided in S3d.

### L05: Bias-chain devices in triode at the DC point (fco, low-power designs)
- **Trigger:** a few small devices in the bias generator show large negative margins. On LPCAS these are xm15, xm17, xm19 and xm20, at −250 to −144 mV. Every other metric matches the published values.
- **Meaning:** this can be the design's own choice, e.g. self-biased low-voltage cascode bias. A margin rule meant for signal-path devices does not fit them.
- **Action:** decide which devices the saturation criterion applies to (S3d). Do not reject the circuit on bias-chain devices alone.
- **Source:** S2 and S3a measurements on LPCAS.

### L06: The time constants come from the circuit, not from 90 nm habits (all)
- **Trigger:**
  - a new technology or a slow circuit, e.g. LPCAS at 0.26 V/µs with 50 pF;
  - the output does not move within the pulse;
  - or the engine reports "pulse shorter than slew + settling".
- **Meaning:** the fixed SAED90 pulse of 20–100 ns is far too short.
- **Action:**
  - `timescale.py` derives PW = t_slew + ln(1000)·τ, with t_slew = dv / (0.9·SR_pred) and τ = 1/(2π·UGF_pred).
  - If the measured SR is slower than predicted, pass 2 rebuilds the deck.
- **Source:**
  - Allen & Holberg 2e, Sec. 6.1, p.248, Fig. 6.1-7: settle "to within a few tenths of a percent".
  - Allen & Holberg 2e, Sec. 6.6, p.317, Fig. 6.6-14.
- **Breaks when:**
  - the slope shrinks near the end of the edge, so the first-window slope overestimates the rest;
  - the probe is implausible (gm/ID > q/kT); then the old constants are used.

### L07: The step must fit both the input range and the output range in a follower (all)
- **Trigger:** the planned step goes beyond the output swing. On LPCAS the step was 0.67–3.3 V while the output swing is 0.42–3.21 V.
- **Meaning:** in a unity follower, input = output, so the step must lie inside BOTH the ICMR and the output range.
- **Action:** use the S3b step window from the card's ICMR and output range.
  - Two-stage: h = 3.54·max(Vov_in, 0.075 V), clipped to the window.
- **Source:**
  - Razavi, Design 2e, Eq. 4.14, p.108: full switching at √2 times the equilibrium overdrive.
  - Allen & Holberg 2e, p.316–317: a step that is too small does not slew.
  - The factors 0.4 and 3.54 have no source.

### L08: vcm choice changes the gain by 2 dB (tso, fco)
- **Trigger:** the gain depends on vcm, and the plateau probe shows the best saturated vcm is elsewhere.
- **Meaning:** no fixed fraction of the input range works for every circuit. Measured references sat at 0.46–0.62 of the range (E14); FCO90 was off by +1.87 dB and fcpml by +2.37 dB.
- **Action:**
  - This is a real LLM decision area.
  - Use the plateau probe (`guards.probe_points`): the script computes the points, the LLM picks among saturated ones and explains why.
- **Source:** E14; the rules collected in `validation/r6_research/README.md`.

### L09: HSPICE silently creates 0 MOSFETs (all, new PDKs)
- **Trigger:** the `.lis` shows `# mosfets = 0` although the netlist has transistors; Idd is around 0; the results look like leakage.
- **Meaning:** the PDK models are not in HSPICE format, e.g. ngspice/OSDI models (IHP as shipped).
- **Action:** the engine stops with the "no MOSFET" error. Use the HSPICE-converted copy named in `config/tech/<id>.json`.
- **Source:** W24 and S1 measurement.

### L10: Fewer devices in the .op table than in the netlist (all)
- **Trigger:** the transistor count in the `.op` table is less than in the netlist.
- **Meaning:** HSPICE drops dummy devices whose four terminals sit on one node. On LPCAS that is 13 of 33.
- **Action:** count them as accounted (`auto.shorted_devices`). This is not an error.
- **Source:** S2 measurement.

### L11: Devices wrapped in subcircuits (GF180, SKY130, IHP)
- **Trigger:** the device path is not `xdut.m2` but `xdut.xm2.m0`; HSPICE cuts long names in the table.
- **Meaning:** the PDK wraps each transistor in a subcircuit.
- **Action:**
  - `mospath.resolve` finds the real path from the `.op` table plus the tech record's `inner_element`.
  - Never match table rows by netlist order: the table order differs from the netlist order.
- **Source:** S2.

### L12: Compare like with like when judging a change (all)
- **Trigger:** a before/after table shows big changes on circuits that pass in the real runs.
- **Meaning:** the table was built with default parameters, not the parameters actually executed. In S0c this showed DAX90 at 0.449 while its real run gave 1.054.
- **Action:**
  - Rebuild comparisons from the executed run's own params (`validation/tech/S0c/run_slew.py --runs`).
  - Check that the old values reproduce the stored ones before reading the new ones.
- **Source:** S0c review.

### L13: Offline deck identity is not the whole truth (all)
- **Trigger:** `gate.sh` says 0 differences, but the engine with HSPICE probe data builds different decks.
- **Meaning:** builders that depend on measured circuit data (time scales, C_out) emit the old constants when there is no data.
- **Action:** for data-dependent changes, also check the engine path with probes on all 15 circuits.
- **Source:** S3a.

### L14: The model copies script suggestions (all)
- **Trigger:** the provenance shows copied_suggestion or agent_plan equal to the suggestion on every test.
- **Meaning:** the LLM made no independent decision in any run so far, so majority voting would only count copies.
- **Action:**
  - Give the LLM real decisions: vcm among plateau points (L08), which edge or limit applies (L02), and whether a rule's assumptions hold (L04, L05).
  - The script still computes every number.
- **Source:** docs/55, 56, 58 provenance counts.

### L15: A measurement artefact can look like a circuit property (all)
- **Trigger:** a slope that is too high by 15–31 % against an independent reference.
- **Meaning:** a 1 fF current sensor under trapezoidal integration inflated the derivative (E21/E22).
- **Action:** measure deriv(v(out)) with `.option method=gear`, and compare against an independent reference before trusting a new method.
- **Source:** W15; slew now within 2.2 % of the reference on 15 circuits.

### L16: Planner commits name their paths; no `git commit -a` while a worker edits the tree (process; tech: any)
- Trigger: a planner log commit while an engine worker is active in the same checkout.
- Meaning: `-a` stages the worker's half-done engine edits under an unrelated message (happened 2026-12-18, S3-fix edits landed in two log commits).
- Action: the planner commits only named paths (`git add <file>`); engine workers use their own worktree when the planner keeps committing.
- Source: process lesson, no textbook.
- Breaks when: never; always name paths.

### L17: A PSP .op listing has two blocks; the second must not overwrite the first (all; tech: ihp, any PSP/LEVEL=69 PDK)
- **Trigger:** every PMOS shows a saturation margin near -1 V (IHP: xm3/xm4 -1048 mV) while the .op table says region Saturation, vds -726 mV and vdsat -322 mV; five of six tests fail the 50 mV guard; ICMR is only 0.21 V and SR is 160 times the limit.
- **Meaning:** the HSPICE listing of PSP models prints a second block headed `PSP official released Operation Point Output Information`. A parser that keeps reading takes vds (positive, block 2) with vdsat (negative, block 1). The circuit was fine (true margin +405 mV).
- **Action:** Treat an identical, implausible sign on all devices of one polarity as a parser symptom first, not a circuit property. The script reads only the first table of each column group (S3-fix N1, `scripts/score_golden.py parse_op`, `mospath.rows`). If the symptom reappears on a new PDK, ask the script for the raw `.op` rows and compare with the region column; do not let the model reason about the margin number.
- **Source:** no source / tool behaviour (validation/system_1218 F14, N1; validation/tech/S3fix item 2). Sign convention of PMOS Vds/Vdsat: textbook page to be checked.
- **Breaks when:** the PDK prints a different second block (not 'PSP official'); then the parser needs a new header rule and a test on a saved listing.

### L18: A card is refused only because dummy or bias-chain devices are counted (fco, tso, all; tech: gf180, ptm130, sky130)
- **Trigger:** autocard stops with `pin-role confidence 0.60 is below 0.65 | open question: no VCM saturates all MOSFETs (output held at mid-supply)` and names few devices (LPCAS 4: xm15, xm17, xm19, xm20) or very many (kburp 70). Every pin role found is plausible.
- **Meaning:** the saturation criterion for the VCM search counts every transistor: tied-off dummies (all pins on a rail, multi-finger layouts) and self-biased bias-chain devices that are in triode by design (see L05). The 0.60 is a fixed value returned whenever this open question exists, not a measured confidence about the pin roles.
- **Action:** Separate the two questions: (1) pin-role confidence, (2) bias saturation of the signal path. The decision menu in docs/62 offers: `accept_card_with_warning`, `exclude_listed_devices` (only devices the script lists as dummy or bias-chain) or `ask_user`. The LLM may not widen the exclusion list beyond the script's candidates. Open script item: S3d.
- **Source:** no source / tool behaviour (validation/system_1218 F3, F9, F20, N3); related L05, L10. Why a bias chain may sit in triode: textbook page to be checked.
- **Breaks when:** the excluded device really is in the signal path (a mirror leg, an input device); then excluding it hides a bad bias point.

### L19: A VCM far from the design point when the circuit has a systematic offset (tso, fco; tech: ptm130, any)
- **Trigger:** the card VCM is at the edge of the supply (BAIcO FC: VCM 2.32 V, ICMR [2.30, 2.34]) while the designer's VCM is much lower (1.65 V); gain is 22.7 dB at the card VCM and 88.4 dB at the designer's VCM. The open-loop output at the designed VCM is far from mid-supply (1.18 V).
- **Meaning:** the ICMR / VCM search holds the output at mid-supply. A circuit with a systematic offset (the output sits away from mid-supply at the right input voltage) is in saturation only at an accidental point of that sweep. The search finds a wrong VCM and everything measured there is real but meaningless.
- **Action:** Menu: `use_card_vcm`, `use_user_vcm` (the user gives VCM in the pin panel, provenance 'VCM from user'), `servo_sweep` (script re-runs the sweep with a servo), `ask_user`. Evidence the script shows: VCM, ICMR width, open-loop Vout at VCM, gain at VCM, and the designer's value if the netlist testbench has one. The model never computes a VCM.
- **Source:** Allen & Holberg 2e (knowledge/books_extra/allen_holberg_2e.txt), printed page 186 (ICMR defined by the input voltage at which a device leaves saturation); Gray, Hurst, Lewis, Meyer 4e (knowledge/books_extra/gray_hurst_4e.txt), printed page 428 (Sec. 6.3, systematic offset results from the design and is present with perfectly matched devices). Evidence: validation/system_1218 F11, N4.
- **Breaks when:** the circuit has no systematic offset; then a mid-supply output hold is fine.

### L20: A bias-current pin on the source side of a diode (all; tech: ptm130, any)
- **Trigger:** the user marks a pin `bias_current`, but no MOSFET has gate and drain on that pin; the pin reaches only the source of a diode (BAIcO FC: ibias into the source of xmpm0). Before S3-fix the run died with `list index out of range`.
- **Meaning:** the card generator needs the diode node (gate = drain) to inject the bias current. A source-side pin is a current source feeding a diode from the other side; it is not supported by the engine.
- **Action:** The engine now stops with Problem / Cause / What to do (S3-fix N2). Offer the user: (a) put the current source inside the circuit and drop the pin, or (b) mark the pin `bias_voltage` and give its value. The LLM may explain which option fits; it may not change the pin role itself (pins come from the user).
- **Source:** Allen & Holberg 2e (knowledge/books_extra/allen_holberg_2e.txt), printed page 134 (Sec. 4.4, current mirror: the input device is diode-connected, Fig. 4.4-1); evidence validation/system_1218 F8, N2; validation/tech/S3fix G5.
- **Breaks when:** source-side pins get supported (S5 candidate); then (b) becomes automatic.

### L21: A later HSPICE message hides the real error (all; tech: gf180, any)
- **Trigger:** the report says `inner MOSFET name of nfet_03v3 is not unique in the model files (not found)` or `device paths could not be read (0 of 20)`.
- **Meaning:** the first `**error**` line of the .op run was `Definition of model/subckt "nfet_03v3" is not found for the element "xdut.xm9"`. The later message is a consequence. (GF180 defines nmos_3p3/pmos_3p3; the netlist used the xschem names.)
- **Action:** Read the first `**error**` line of the listing before any derived message. The engine now puts it first (S3-fix N6c, `cardgen.discover_paths`). In the tech brief check (docs/62 Task 1) compare the netlist model names with the record's `devices` patterns before any run.
- **Source:** no source / tool behaviour (validation/system_1218 F2, N6c). Checked on a mocked listing only; the real LPCAS file was not rerun.
- **Breaks when:** HSPICE prints the first error in a form the script does not match; then the first `**error**` rule needs the new pattern.

### L22: The input is a schematic only, no netlist (all; tech: ihp, any)
- **Trigger:** only an xschem `.sch` (JKU 5T, JKU improved) is given; `parse_netlist` returns 0 subckts; `detect_tech` returned saed90 because `name=p12` matched inside the file.
- **Meaning:** xschem files hold placements and attributes, not a SPICE netlist. Words inside attributes are not model names. Without an exported netlist the engine has nothing to simulate.
- **Action:** Stop with a clear message: export a netlist (xschem/ngspice not installed here) or give a flat netlist. Never transcribe a schematic by hand inside the run. `detect_tech` counts only M/X element model names, `.model` cards and `.lib/.inc` lines (S3-fix N6a). The LLM does not guess a netlist.
- **Source:** no source / tool behaviour (validation/system_1218 F16, F17, N6a).
- **Breaks when:** an xschem netlist export becomes part of the tool chain (S5).

### L23: The first subcircuit is not the DUT (all; tech: sky130, any)
- **Trigger:** the netlist holds several subcircuits (kburp: `biasgen` with 6 ports, then `fc_diffamp` with 9) and the run measures the first one; the pin map names another.
- **Meaning:** the pipeline used the first `.subckt` as the DUT and ignored `pin_map["subckt"]`.
- **Action:** The DUT is the sub-circuit the user names in the pin map (case-insensitive); an unknown name stops the run and lists the sub-circuits (S3-fix N6b). Without a name the first one is used, and the report must say so. The LLM never picks the DUT.
- **Source:** no source / tool behaviour (validation/system_1218 F19, N6b).
- **Breaks when:** the UI does not send the chosen sub-circuit (it sends the first one today).

### L24: A multi-finger input pair breaks pair detection (fco, tso, da; tech: sky130, any layout-extracted netlist)
- **Trigger:** WARN `time scales: not derived (no input pair / tail device found in the card)` and `saturation margin unavailable`; kburp netlist has about 70 fingers/dummies; a folded cascode is guessed as DA.
- **Meaning:** `topo.classify` needs exactly two input devices sharing a source. A magic-extracted netlist splits each device into fingers, so the pair appears as 2N devices and the topology guess is wrong.
- **Action:** Group fingers by (gate, drain, source, model) before classifying (open item S2/S3a follow-up). Until then the old time constants are used and the report says so (S3-fix F24 visibility). Topology is a menu decision (docs/62 section c): the script offers the candidates with evidence, the LLM or the user picks, 'ask the user' is valid.
- **Source:** no source / tool behaviour (validation/system_1218 F19, F21; S3-fix open item 2). Textbook on matched finger layout: page to be checked.
- **Breaks when:** fingers have different drain nodes (not merged parallel devices); then grouping would merge unequal devices.

### L25: Truncated element names collide in the .op table (all; tech: gf180, sky130)
- **Trigger:** WARN `saturation margin unavailable ... xd.m1 appears twice (cut names such as xd.xota.xm.m1)`, `time scales: not derived (MosPathError)`.
- **Meaning:** HSPICE cuts long hierarchical names in the table; two devices of a nested wrapper get the same short name, and `mospath.keyed()` cannot tell them apart. Related to L11 (wrapped devices).
- **Action:** Do not guess which row belongs to which device. Options: flatten the user's wrapper before the run, or print by element path with `.print` (S2 follow-up). Until then the guard is unavailable and the report says so; a missing margin is not a pass.
- **Source:** no source / tool behaviour (validation/system_1218 F13; S3-fix open item 3); L11.
- **Breaks when:** the hierarchy is shallow enough that names are not cut.

### L26: Two cards of one circuit give different ICMR and slew limits (tso, fco, da; tech: saed90)
- **Trigger:** the same circuit run through two paths (matrix path with the hand-written DA-lab card, UI path with the autocard) differs by 1 to 2 % in limit and ratio; DA90_golden ICMR [0.65, 1.15] vs [0.64, 1.16], tail current 148.2 vs 150.3 uA.
- **Meaning:** the slew step is the ICMR; a larger step ends at another input level and another tail current. Same sizes, same C_out,tot (1.0206 pF), same pulse. This is a card difference, not a method bug.
- **Action:** Compare results only between runs that used the same card. When the card source differs, report both ICMR windows and say which card each number used. Offer the user: accept, make the DA-lab card use the autocard ICMR, or run the matrix through the UI card.
- **Source:** Allen & Holberg 2e (knowledge/books_extra/allen_holberg_2e.txt), printed page 186 (ICMR is defined by saturation limits, so its edges depend on the search resolution); evidence validation/tech/S3fix, 'Extra check from the coordinator'. See also L12.
- **Breaks when:** both paths use one ICMR routine.

### L27: The report says SUCCESS while five of six analyses failed (all; tech: gf180, any)
- **Trigger:** `Run finished: SUCCESS` and all nine numbers shown with sanity 'ok', while five analyses are `failed` and `agent_default` (LPCAS).
- **Meaning:** 'agent_default result kept with open findings' is the design (the run delivers its best numbers). The headline word does not reflect how many analyses passed the guard.
- **Action:** Never read the headline. Read the per-test status and source (agent_plan, copied_suggestion, agent_default). In the decision menu for a failed check the LLM states what the failure means; the script counts failed tests and sets the run verdict. Open: S6 criteria (not approved).
- **Source:** no source / tool behaviour (validation/system_1218 F6, N6d).
- **Breaks when:** the run verdict is changed to count failed tests (S6).

### L28: The LLM changed no result, and failed rounds cost time (all; tech: gf180, ptm130, ihp)
- **Trigger:** provenance of the foreign runs is `Recovered 5` or `copied_suggestion 6`; all LLM rounds of the failing circuits were rejected by the guard text; LPCAS took 491 s with the LLM and 159 s without it.
- **Meaning:** the failures were not parameter problems (card, margin, bias), so no parameter change could fix them; three rounds of about 35 s bought nothing. Extends L14 (copying).
- **Action:** Classify a failed check before retrying: `param_fixable` (the model may revise) or `structural` (card, margin of dummies, missing pin, tech mismatch). For `structural` skip the rounds and show the user the menu answer. Count decisions with the provenance fields.
- **Source:** no source / tool behaviour (validation/system_1218 F23); L14.
- **Breaks when:** a structural failure can be changed by a parameter (e.g. VCM); then the class is wrong.

### L29: The technology is given by the user; detection is a check only (all; tech: saed90, gf180, ihp, sky130, ptm130)
- **Trigger:** `detect_tech` returns a technology that differs from the user's, or none; a job without technology id used to run as saed90.
- **Meaning:** model-name evidence in the netlist is a hint. The user's PDK decides the record, libs and corners. A silent default hides a wrong PDK until the numbers look odd.
- **Action:** A missing id stops the run; evidence for another technology gives a warning (S3-fix N6a). In the tech brief (docs/62 Task 1) the script lists every netlist model name against the record; the LLM explains what the mismatch means. It never switches the PDK.
- **Source:** no source / tool behaviour (validation/system_1218 N6a; docs/recommendations_log.md 2026-12-18 11:40). Three engine places still default to saed90 (S3-fix open item 4).
- **Breaks when:** the netlist uses names the record does not know yet (a new PDK variant); then the record is extended, not the detection.

### L30: A netlist model name that the PDK record does not know (all; tech: gf180, ihp, sky130)
- **Trigger:** the brief shows `nfet_03v3` in the netlist but the record's `devices` patterns also list `nmos_3p3`; or the netlist uses `sky130_fd_pr__nfet_01v8` with tech gf180.
- **Meaning:** the tool-set record says which names the PDK defines; `scale_note` may say a rename is needed. HSPICE will fail with 'model not found' (L21), or silently create no MOSFET (L09).
- **Action:** Check names against the record before any run (script). The LLM explains the consequence for the six tests and points to the brief field; the fix (rename, other PDK) is the user's decision.
- **Source:** no source / tool behaviour (validation/system_1218 F2; config/tech/gf180.json scale_note; L09, L21).
- **Breaks when:** the PDK defines an alias for the name.

### L31: A hand-written card has no device list, so time scales fall back silently (da; tech: saed90)
- **Trigger:** WARN `agent time scales: not derived (tail/pair rows missing in the .op table (m0, m2, m4, m5, m6))` on DA90_golden/half/small although all rows exist.
- **Meaning:** the DA-lab card has no `auto.devices`, so the pair list was empty and `timescale.predict` found no pair. The table was complete.
- **Action:** Fixed: the pair comes from `topo.classify(card)` when its tail equals the textbook tail (S3-fix F24). The reason is now in `diagnostics.json` and in report.md ('Time scales not derived'). A WARN about derived constants must name the missing piece, not the table.
- **Source:** no source / tool behaviour (validation/system_1218 F24, N5; validation/tech/S3fix item 1).
- **Breaks when:** the card's own tail differs from the textbook tail; then the old constants are used on purpose.

### L32: A collector or checker can read legacy keys and report a false failure (fco; tech: saed90)
- **Trigger:** fcpm_90 ratio 0.866 and fcpml_90 0.823 (below the 0.90 band) in the full_1217 collector, while the engine's per-edge ratios are 0.979/0.915 and 0.985/0.984.
- **Meaning:** the collector read the old C_L-based keys `sr_lim`, `sr_ratio`; the engine now writes `sr_limit_rise/fall` and `sr_ratio_rise/fall`.
- **Action:** When a tool table disagrees with the engine report, compare the keys the tool reads before suspecting the engine (S3-fix F25). Related to L12 (compare like with like).
- **Source:** no source / tool behaviour (validation/system_1218 F25).
- **Breaks when:** keys are renamed again.

### L33: An HSPICE flake in a search step can change a card (all; tech: saed90)
- **Trigger:** one gate run showed 15 extra diffs: `natural-output refinement failed: no sweep data in icmr_nat`, VCM 0.82 instead of 0.88 on da5_nmos_ref; the rerun gave the expected 75.
- **Meaning:** an HSPICE run in the card search returned no data once; the search fell back to a worse point. Cause unknown, not repeated.
- **Action:** Treat a one-off difference in a search-derived value as a flake candidate: rerun once before drawing a conclusion, and keep both logs. Do not let the LLM interpret a single run as a trend.
- **Source:** no source / tool behaviour (validation/tech/S3fix G1, open item 6).
- **Breaks when:** the difference repeats; then it is a real bug.
