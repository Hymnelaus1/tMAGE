# Card `dc_transfer` (03_TSO, analysis_id `dc_transfer`)

**Purpose:** follower DC sweep 0..1.2 V: ICMR edges (tracking error 100 uV; m1 and m5 saturation edges)

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** .dc vin 0 1.2 5 mV; error = vout - vin. Devices that must be saturated: `none`.

**Working .meas pattern / golden values:**
- `vos_at_vcm_v` = 1.55291e-05 V   (`.meas dc vos_at_vcm_v find par('v(vo)-v(vin)') at=0.4`)
- `icmr_lo_v` = 0.163176 V   (`.meas dc icmr_lo_v when par('v(vo)-v(vin)')=100u fall=1`)
- `icmr_hi_v` = 0.712338 V   (`.meas dc icmr_hi_v when par('v(vo)-v(vin)')=100u rise=1`)
- `icmr_hi_m5sat_v` = 0.623377 V   (`.meas dc icmr_hi_m5sat_v when par('v(vdd)-v(xf.tail)')=0.1733 cross=1`)
- `icmr_lo_m1sat_v` = 0.0820192 V   (`.meas dc icmr_lo_m1sat_v when par('v(xf.tail)-v(xf.d1)')=0.1371 rise=1`)

**Pitfalls (LLM-style mistakes):** The follower couples input and output limits; use tb_dc_swing for output swing.

**Deck:** `tb_dc_transfer.sp` (this folder). All values come from `runs/tb_dc_transfer/result.json`.
