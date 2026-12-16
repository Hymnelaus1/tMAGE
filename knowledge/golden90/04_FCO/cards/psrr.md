# psrr

**Purpose:** PSRR+ and PSRR-.

**Setup rules**
- Three instances: xd (signal Ad), xp (VDD pin driven by a 1.2 V dc + 1 V ac source, inputs ac 0), xn (VSS pin driven by 0 V dc + 1 V ac).
- PSRR = Ad(dB) - Aps(dB); CL tied to AC ground (not to VSS) in all instances so vout is measured to ground.
- VDD/VSS of the signal instances are plain DC.

**Working testbench:** `tb_psrr.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.meas ac psrr_p_1k_db param='ad_1k_db-aps_p_1k_db'
.meas ac psrr_n_1k_db param='ad_1k_db-aps_n_1k_db'
```

**Expected (golden)**
- PSRR+ 67.7 dB, PSRR- 69.5 dB at 1 kHz; at 1 MHz 67.7 / 69.0 dB

**Pitfalls an LLM would hit**
- Putting CL to VSS in the VSS-PSRR run makes Vout follow VSS at HF (PSRR- -> 41 dB at 1 MHz): a tb artifact.
