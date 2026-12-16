# Card `dc_swing` (03_TSO, analysis_id `dc_transfer`)

**Purpose:** inverting -1 amplifier (50k/50k) DC sweep: output swing with the inputs fixed at VCM

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** vinp = VCM, vin swept -0.4..0.8 V -> ideal vout = 0.8 - vin. Devices that must be saturated: `none`.

**Working .meas pattern / golden values:**
- `vout_max_v` = 1.18045 V   (`.meas dc vout_max_v max v(vout)`)
- `vout_min_v` = 0.0135528 V   (`.meas dc vout_min_v min v(vout)`)
- `vout_hi_v` = 1.18045 V   (`.meas dc vout_hi_v find v(vout) when par('v(vout)-(2*vcm-v(vin))')=-10m cross=1`)
- `vout_lo_v` = 0.0142707 V   (`.meas dc vout_lo_v find v(vout) when par('v(vout)-(2*vcm-v(vin))')=10m cross=last`)

**Pitfalls (LLM-style mistakes):** Defining swing by saturation edges vs by a 10 mV accuracy criterion gives different numbers (book edge 1.04 V vs 1.18 V).

**Deck:** `tb_dc_swing.sp` (this folder). All values come from `runs/tb_dc_swing/result.json`.
