# Card `power_area` (03_TSO, analysis_id `power_area`)

**Purpose:** quiescent supply current / power at VCM=0.4 V; gate area from netlist

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** -i(vdd) includes the Ibias branch. Devices that must be saturated: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `itot_a` = 0.000141375 A   (`.meas dc itot_a find par('-i(vdd)') at=0.4`)
- `ptot_w` = 0.000169649 W   (`.meas dc ptot_w find par('-i(vdd)*1.2') at=0.4`)
- `area_um2` = 56    (`.meas dc area_um2 param='gate_area_um2'`)

**Pitfalls (LLM-style mistakes):** Forgetting that Ibias flows through the DUT supply (itot = Ibias + I5 + I7).

**Deck:** `tb_power_area.sp` (this folder). All values come from `runs/tb_power_area/result.json`.
