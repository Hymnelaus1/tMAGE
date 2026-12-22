# docs/67: tMAGE report format (report.md), design 2026-12-22 (translated to English 2026-12-22)

Planner: Opus. User decision (2026-12-22): "the LLM may only add its own comments to the report, the values come straight from the script". User decision (2026-12-22, later): the project is English; the whole report is English and the LLM writes English (small local models write poor Turkish). The file name stays.

## Rules

1. The whole report is produced from one data object (`report_data.json`, in the run folder) by a deterministic template. The same data gives the same report, byte for byte.
2. Every number, unit, threshold, status (M/F/N/WARN), cause ranking, option text and observation text shown in the report comes from the **script**. The observation and cause sentences are fixed script text templates (value and threshold are filled in). The LLM cannot write, change or delete these texts.
3. The LLM fills only the **comment fields** (Section 10 and the "LLM comments" column in the tables). Every comment sentence passes docs/62 (b) check 2: every number and name in the sentence must exist in `report_data.json`; derived numbers (difference, ratio, sum) are forbidden. A sentence that fails is dropped; the number of dropped sentences is written in the report. If there is no LLM or it cannot be reached, the section says "LLM not used"; the rest of the report does not change.
4. Language: English headings and fixed texts. Metric names are English with the code name in brackets (e.g. "Gain (gain)"). The LLM writes English. The label of the LLM parts is "LLM comments (written by the model, checked by the script)". Book citations, cause ids, item ids, numbers and sources are unchanged. The labels `deneysel` and `sayfa kontrol edilecek` stay as they are (project rule for rules without a book source).
5. Units: the script formats with SI prefixes (dB, MHz/kHz, °, V/µs, µW/mW, mV, fF/pF, µA). The raw value (SI base, full precision) stays in `report_data.json`. A raw number such as 2.176e+07 is never shown in the report.
6. The source of every input value is written: `user`, `PDK default (config/tech/<id>.json)`, `script search`, `script rule (<rule name>)`, `LLM choice (menu <id>, verified by the script)`, `HSPICE measurement`.
7. The LLM cannot hide a warning: every script warning always appears in Section 6.

8. (Task 2, 2026-12-22) An LLM comment sentence is kept only if it is tied to one of these items and it carries that item's id: warning `W#`, design observation `O#`, diagnosis block `G#`, second VCM measurement `V1`, the test id of a failed/unmeasurable test, a technology check `c#` that is not ok. A sentence about a plain "ok" metric is dropped. A comment under a test must name an item that touches that test.
9. (Changed 2026-12-22) There is no language check any more: the LLM writes English and the old Turkish heuristic (2 Turkish markers, more Turkish than English function words) was removed from `engine/commentcheck.py`, with its drop reason `not_turkish`.
10. A sentence that only restates a value is dropped. Heuristic check (deneysel): next to the id there must be a cause/consequence stem (English list `CAUSE_STEMS` in `engine/commentcheck.py`: because, due to, caused, therefore, leads to, affect, reduc, increas, limit, risk, unreliable, invalid, wrong, shift, may, might, could, ...). Questions are exempt from this rule.
11. A technology-brief implication is allowed only for a test that a check that is not ok touches (`techbrief.CHECK_TESTS`, deneysel); a clean brief has no implications. The brief sentences are English too.
12. Dropped sentences are counted per reason and written in Section 10 of the report ("not tied to a specific item (id): 2; only restates the value (no cause/consequence): 1 ...").

## Sections (fixed order)

### 0. Header
`# tMAGE report: <job name>`, date-time, tMAGE version (short git commit), run folder, LLM: model@endpoint or "LLM not used". A stopped run adds `## 0. Run stopped: <DUT precheck | run error>` with the message; the sections that do not apply say "Not applied".

### 1. Summary (script)
| Test | Status | Main result | Note |
One row per test (ac_loop, cmrr, psrr, tran_slew, offset, power_area); Status: Measured / Failed / Unmeasurable (N) / Measured-warning / Not applied. One line below: "Of 6 tests, X measured, Y with warnings, Z failed."

### 2. Inputs and their sources
| Parameter | Value | Source |
VDD, VSS, temperature, corner, PDK/tech id, DUT subcircuit, pin roles, VCM, bias pins (each), CL, slew step levels, simulator.
If the user gave no VDD/VSS, the value is taken from the tech record and the source says "PDK default (config/tech/<id>.json)".

### 3. Circuit card (script)
Topology class and confidence, ICMR (scan), safe VCM range (the ICMR, 10 % inside the edges; A&H 2e Sec 5.2 p.186; the 10 % is deneysel), output range, PDK passives (model, value measured with HSPICE), bias values and how they were found.

### 4. Measurements
| Measurement | Value | Unit | Expected / limit | Status | Method and source | LLM comments (written by the model, checked by the script) |
Fixed order: Gain, UGF, Phase margin, Bandwidth, CMRR, PSRR, SR+ / SR−, SR ratio (measured / I/C limit, band 0.90–1.20), Input offset, Power. "Expected" is the user specification or the book limit; "—" if there is none. For systematic (no mismatch) values the note is: "info, not graded".
If the user VCM is outside the safe range, the second measurement (the script's VCM) is in a separate sub-table with the same columns.

### 5. Checks (script)
- Saturation margin: | Device | VDS−VDSAT (mV) | 50 mV (FAIL, deneysel) | 100 mV (WARN, Gray 4e p.483) | Status |, signal-path devices only, the worst 3 per test.
- Slew: limit formula and its source (by topology), I, C, ratio, band, pair steering.
- Polarity / convergence checks, servo decision and its rule.

### 6. Warnings (script, cannot be hidden)
Bullet list; every item with its source.

### 7. Failed and unmeasurable tests: diagnosis
Per test: **Problem** (script message) / **Cause** (script ranking, fixed text) / **Options** (2–4, script table) / **Source** / **Evidence** (script numbers, with units). If the LLM chose the cause or there was a fallback, a separate line: "LLM choice: <menu id> (<origin>)", its reason is in Section 8.

### 8. Decisions
| Decision | Question | Script default | Chosen | Origin | Skills called | Reason (LLM, written by the model, checked by the script) |
Origin: user_given / script_default / llm_agree / llm_pick / llm_rejected (reason) / llm_ask_user. Decisions with a user value appear as a "user_given" row and say the LLM was not asked. Source: decisions.json.

### 9. Design observations (script)
"If the measurement is right, a weak design is the designer's problem; these are not FAILs."
| # | Observation (fixed script text) | Value | Threshold | Source |

### 10. LLM comments (labelled, separate box)
Fixed note under the heading: "The LLM wrote this section. The numbers come from the tables above; the script checked every sentence. It is not a measurement or a decision."
LLM output is JSON: `{"genel": "<at most 4 sentences>", "testler": {"<tid>": "<at most 2 sentences>"}, "gozlemler": "<at most 3 sentences>", "kullaniciya_sorular": ["..."]}` (the JSON keys are kept). Dropped sentences: "N sentence(s) failed the check and were dropped".

### 11. Files
Paths of the decks, .lis, diagnostics.json, decisions.json, report_data.json, logs/llm.

Last line: "_This report was produced by the script; the numbers are taken directly from the HSPICE output. The LLM wrote only Section 10 and the 'LLM comments'/'Reason' fields._"
