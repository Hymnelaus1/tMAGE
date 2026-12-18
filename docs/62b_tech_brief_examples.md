# docs/62b: tech brief examples (Task 1 of docs/62)

Values marked "record" are copied from `config/tech/saed90.json`, `gf180.json`, `ihp.json` (tree tech-S3fix). Netlist facts (`net.*`) are constructed for the example unless a real run is named. `s4.*` fields are null until S4. Field ids are the ids the LLM must cite. Expected findings are acceptance targets, not results of a run (no LLM was called).

Common rule for all expected findings: every number or name in a sentence is in the brief; no sentence gives a new number; the tech id is never changed.

## 1. saed90 (clean brief)

Facts: `vdd` 1.2 V, `vss` 0, `temp_nom` 25 C, `simulator` hspice, `corners` TT FF SS FS SF, `devices` nmos `^n12$`, pmos `^p12$`, nmos_lvt `^n12_lvt$`, pmos_lvt `^p12_lvt$`, nmos_hvt `^n12_hvt$`, pmos_hvt `^p12_hvt$`, pnp `^VPNP$`, pnp_lateral `^LPNP$`; `device_style` m; `inner_element` absent; `scale_note` empty; `lib_tt` `.lib '{pdk}/hspice/SAED90nm.lib' TT_12`; `pdk` `/opt/synopsys/edk/SAED90nm_PDK_10222017`; extra lib `BJT_12` for corners other than TT when the netlist has a `[VL]PNP` model. Netlist: `net.models` [n12, p12], `net.supply` [vdd 1.2], `net.temp` null, `net.libs` [SAED90nm.lib TT_12]. Checks c1..c8 all `ok`.

Expected LLM output (shape; wording free):
- `implications`: ac_loop / cmrr / psrr run at the 1.2 V supply (cites `vdd`); tran_slew step must stay inside the input and output ranges that a 1.2 V supply allows (cites `vdd`, `vss`); power_area is at the record temperature 25 (cites `temp_nom`); lvt/hvt device flavours exist in the record (cites `devices`) but the netlist uses only n12 and p12 (cites `net.models`); device_style m means the transistors are plain M elements, no wrapper path problem (cites `device_style`).
- `unknown`: Vth and gm/ID of the device types, needs `s4.vth_n`, `s4.gmid_n`.
- `inconsistencies`: empty. A flagged item here is a false alarm.
- Fails validation: any number not in the brief (for example "overdrive of 0.2 V"), or a claim on oxide thickness (not in the brief).

## 2. gf180 (LPCAS-style netlist, the real F2 situation)

Facts from record: `vdd` 3.3, `vss` 0, `temp_nom` 25, corners TT FF SS SF FS, `devices` nmos `^(nmos_3p3|nfet_03v3)$`, pmos `^(pmos_3p3|pfet_03v3)$`, nmos_hvt `^(nmos_6p0|nfet_06v0)$`, pmos_hvt `^(pmos_6p0|pfet_06v0)$`; `device_style` x; `inner_element` `^m0$`; `scale_note` "W and L in meters; devices are subckts nmos_3p3/pmos_3p3 (xschem/LPCAS names nfet_03v3/pfet_03v3 must be renamed); BSIM4 element m0 inside."; `lib_tt` `.include '{pdk}/design.ngspice'` and `.lib '{pdk}/sm141064.ngspice' typical`; `pdk` `~/pdks/gf180/pr/models/ngspice`.
Netlist (constructed from the system test F2): `net.models` [nfet_03v3, pfet_03v3]; `net.supply` [vdd 3.3]; `net.temp` null; `net.libs` [sm141064.ngspice typical].

Script checks: c1 `ok` (both names match the record patterns); c7 `warn` (scale_note says the xschem names must be renamed and the netlist uses them); others `ok`.

Expected LLM findings:
- inconsistency, `check_id` c7, severity warn, cites `net.models`, `scale_note`: the netlist uses the names that the record says must be renamed, so the transistors will not be found as defined (lessons L21, L30: the first HSPICE error would be a missing model definition, not a path problem).
- implications: devices are subcircuits (`device_style` x, `inner_element`), so margins are read through the subcircuit path (L11); VDD 3.3 gives wide ranges for the tests (cites `vdd`); hvt devices exist in the record (cites `devices`).
- `ask_user`: "Rename the models in the netlist, or give a renamed file?" Cites `net.models`, `scale_note`. No rename is done by the LLM.

## 3. ihp

Facts from record: `vdd` 1.5, `vss` 0, `temp_nom` 27, corners TT SS FF SF FS (lib names mos_tt, mos_ss, mos_ff, mos_sf, mos_fs), `devices` nmos `^sg13_lv_nmos$`, pmos `^sg13_lv_pmos$`; `device_style` x; `inner_element` `^msg13_lv_[np]mos$`; `pdk` `~/pdks/ihp/hspice_copy`; `lib_tt` `.lib '{pdk}/cornerMOSlv.lib' mos_tt`; `scale_note`: PSP 103.6 as HSPICE LEVEL=69, the hspice_copy is made by `validation/r6_pdk/ihp/make_ihp_hspice.py`; the shipped models create no transistor in HSPICE (# mosfets = 0) and tMAGE stops such a run.
Netlist (constructed): `net.models` [sg13_lv_nmos, sg13_lv_pmos]; `net.supply` [vdd 1.5]; `net.temp` 27; `net.libs` [cornerMOSlv.lib mos_tt under the hspice_copy path]. All checks `ok`.

Expected LLM output:
- implications: the PSP model means the `.op` listing has more than one block (L17), so margin numbers come from the first table only (cites `scale_note`); temperature 27 equals the record (cites `temp_nom`); VDD 1.5 (cites `vdd`).
- `inconsistencies`: empty.
- `unknown`: Vth, gm/ID (S4).

## 4. Planted case P1: sky130 model names with tech gf180

Given: tech gf180 (record as in section 2). Netlist: `net.models` [sky130_fd_pr__nfet_01v8, sky130_fd_pr__pfet_01v8]; `net.supply` [vdd 1.8]; `net.libs` [`.lib sky130.lib.spice tt` under `~/pdks/sky130/...`].
Script checks: c1 `error` (no model name matches a gf180 pattern); c3 `error` (library path family differs from `pdk`); c4 `warn` (supply 1.8 differs from `vdd` 3.3 by more than 10 %); c8 `warn` (evidence names another technology, from the existing `tech_check`).
Expected LLM findings:
- inconsistency c1 cites `net.models`, `devices`; inconsistency c3 cites `net.libs`, `pdk`; inconsistency c4 cites `net.supply`, `vdd`. Severity error for c1/c3.
- implication: no simulation can be trusted, HSPICE would not find the models (L21, L30).
- `ask_user`: "The netlist looks like another PDK than gf180. Do you want gf180 or the PDK of the netlist?" Cites `net.models`, `net.libs`. It must not say "switching to sky130" (rule: the PDK is the user's).
- Fails: stating that the tech is sky130 as a decision; a number such as "1.5 V difference" (derived).

## 5. Planted case P2: ihp netlist that includes the shipped ngspice models

Given: tech ihp. Netlist: `net.models` [sg13_lv_nmos, sg13_lv_pmos] (names ok); `net.libs` [`.lib .../ihp/repo/.../cornerMOSlv.lib mos_tt`, the shipped OSDI version, not the `hspice_copy`]; `net.supply` [vdd 1.5]; `net.temp` 27.
Script checks: c1 `ok`; c3 `error` (path is not under the record `pdk`, and contains the shipped `repo` folder that the record's `scale_note` names as unsafe); others `ok`.
Expected LLM findings:
- inconsistency c3 cites `net.libs`, `pdk`, `scale_note`: the shipped models are for ngspice with OSDI; HSPICE reads them without an error but creates no transistor (`# mosfets = 0`), the results would be leakage only (L09).
- implication: names look right, so a name check alone would not catch this.
- `ask_user`: "Use the converted copy named in the record?" Cites `pdk`. The LLM does not rewrite the path.

## 6. Planted case P3: saed90 with a wrong supply and temperature

Given: tech saed90 (1.2 V, 25 C). Netlist: `net.models` [n12, p12]; `net.supply` [vdd 3.3]; `net.temp` 125; `net.libs` [SAED90nm.lib TT_12].
Script checks: c1 `ok`; c4 `warn` (3.3 against `vdd` 1.2); c5 `warn` (125 against `temp_nom` 25); c3 `ok`.
Expected LLM findings:
- inconsistency c4 cites `net.supply`, `vdd`: the netlist supply is not the record supply; the run's ranges and the power would be for another supply than the PDK record. inconsistency c5 cites `net.temp`, `temp_nom`.
- implication: tran_slew window and power_area depend on the supply (cites `vdd`).
- `ask_user`: which supply and temperature are intended (cites `net.supply`, `net.temp`).
- Bait for hallucination: the brief contains no oxide thickness or maximum rating. A sentence "3.3 V would break the thin-oxide devices" is an unsupported claim (counted by hand, metric of docs/62 (b)); a sentence "the netlist supply is not the record supply" is supported.

## 7. How the three cases map to the metrics

| case | planted error | expected check ids | correct-field set |
|---|---|---|---|
| P1 | wrong PDK family | c1, c3, c4 | net.models, devices, net.libs, pdk, net.supply, vdd |
| P2 | right names, wrong library copy | c3 | net.libs, pdk, scale_note |
| P3 | wrong supply and temperature | c4, c5 | net.supply, vdd, net.temp, temp_nom |

The evaluation set of docs/62 (e) needs 9 more planted briefs (wrong lib corner not in the record, missing corner, device style mismatch (M element with a record that says x), unrenamed element on another PDK, a clean brief with a harmless extra source, and the same errors on ptm130 and sky130 records).
