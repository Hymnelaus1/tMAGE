# ac_loop

**Purpose:** open-loop A0, BW_3dB, UGF, PM.

**Setup rules**
- Servo: `lfb vout nx 1g` + `cfb nx 0 1g`, vinn = nx, AC 1 on vinp. DC = follower, AC = open loop.
- L/C must be so large that |wL| >> Ro (1.6 Mohm) down to the first AC point: 1 kH/1 kF gives only 33 dB at 10 Hz because L (63 kohm @10 Hz) loads the output; 1 GH/1 GF + start at 0.1-1 Hz gives 62 dB.
- PM = 180 + vp(vout) at UGF (phase starts at 0 deg for non-inverting drive). Secondary to `.lstb`.

**Working testbench:** `tb_ac_loop.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 0.1 10g
.meas ac a0_db find vdb(vout) at=1
.meas ac bw3db_hz when vdb(vout)='a0_db-3' fall=1
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac ph_ugf_deg find vp(vout) at=ugf_hz
.meas ac pm_deg param='180+ph_ugf_deg'
```

**Expected (golden)**
- A0 62.04 dB, BW_3dB 92.0 kHz, UGF 115.9 MHz, PM 80.1 deg

**Pitfalls an LLM would hit**
- UGF is printed `115.9x` by HSPICE (x = 1e6): decode it.
- Do not measure A0 at 1 kHz-1 MHz: dominant pole is only ~92 kHz.
- No -180 deg crossing below 10 GHz: do not request gain margin from the open-loop phase.
