# Card `cl_gain` (03_TSO, analysis_id `cl_gain`)

**Purpose:** non-inverting gain of 2 (Rf=Rg=20k): gain error and closed-loop bandwidth

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** Rg to ground, vinp at VCM=0.4 V -> vout DC = 0.8 V (inside the output swing). Devices that must be saturated: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `gain_lf_db` = 6.01733 dB   (`.meas ac gain_lf_db find vdb(vout) at=1k`)
- `gain_err_db` = -0.00327453 dB   (`.meas ac gain_err_db param='gain_lf_db-6.0205999'`)
- `bw3db_hz` = 2.57748e+07 Hz   (`.meas ac bw3db_hz when vdb(vout)='gain_lf_db-3.0103' fall=1`)
- `peaking_db` = 6.01733 dB   (`.meas ac peaking_db max vdb(vout)`)
- `ugf_hz` = 4.22923e+07 Hz   (`.meas ac ugf_hz when vdb(vout)=0 fall=1`)
- `phase_ugf_deg` = -82.1931 deg   (`.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 fall=1`)

**Pitfalls (LLM-style mistakes):** Choosing VCM so that 2*VCM exceeds the output swing; reporting gain error in percent from dB with a wrong formula.

**Deck:** `tb_cl_gain.sp` (this folder). All values come from `runs/tb_cl_gain/result.json`.
