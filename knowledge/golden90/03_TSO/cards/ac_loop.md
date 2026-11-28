# Card `ac_loop` (03_TSO, analysis_id `ac_loop`)

**Purpose:** open-loop gain via DC servo (L=1 MH, C=1 MF): A0, 3 dB bandwidth, unity-gain frequency, PM from open-loop phase

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** servo L from vout to vinn + C from vinn to ground, AC source on vinp only; use huge values (1MH/1MF). Devices that must be saturated: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `a0_db` = 84.9829 dB   (`.meas ac a0_db find vdb(vout) at=10`)
- `ugf_hz` = 4.16017e+07 Hz   (`.meas ac ugf_hz when vdb(vout)=0 fall=1`)
- `bw3db_hz` = 2356.57 Hz   (`.meas ac bw3db_hz when vdb(vout)='a0_db-3.0103' fall=1`)
- `phase_ugf_deg` = -97.2111 deg   (`.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 fall=1`)
- `pm_deg` = 82.7889 deg   (`.meas ac pm_deg param='180+phase_ugf_deg'`)
- `phase_dc_deg` = -0.13358 deg   (`.meas ac phase_dc_deg find vp(vout) at=10`)

**Pitfalls (LLM-style mistakes):** A 1 kH/1 kF servo is not large enough in HSPICE .ac (gain at 1 Hz reads 59.7 dB instead of 85.9 dB); PM = 180 + phase(vp) at the 0 dB crossing, not -phase; do not break the feedback and leave the DC point floating.

**Deck:** `tb_ac_loop.sp` (this folder). All values come from `runs/tb_ac_loop/result.json`.
