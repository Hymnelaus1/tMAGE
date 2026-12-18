# LLM memory: development lessons (tMAGE)

These are lessons learned while building the engine. Each one is written so the LLM can recognise the situation on a new circuit and decide which script or rule to use. The LLM never computes the numbers; the named script does (see docs/60, docs/recommendations_log.md).

Each lesson has these fields:
- **Trigger:** what the LLM sees.
- **Meaning:** what it was.
- **Action:** which script or rule to use.
- **Source:** book, page or measurement.
- **Breaks when:** the assumptions under which the rule fails.
- **Applies to:** the topologies (`ota5t`, `tso`, `fco`, `all`), so the context can be filtered for qwen3:8b.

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

## L16 Planner: no `git commit -a` while a worker edits the tree
- Trigger: a planner log commit while an engine worker is active in the same checkout.
- Meaning: `-a` stages the worker's half-done engine edits under an unrelated message (happened 2026-12-18, S3-fix edits landed in two log commits).
- Action: the planner commits only named paths (`git add <file>`); engine workers use their own worktree when the planner keeps committing.
- Source: process lesson, no textbook.
- Breaks when: never; always name paths.
