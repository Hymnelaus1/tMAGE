# psrr

**Purpose:** Positive-supply PSRR.

**Setup rules**
- AC 1 V on VDD only (inputs DC), reference DUT on quiet supply for Ad
- PSRR = Ad - A_vdd

**Working testbench:** `tb_psrr.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout2) at=10
.meas ac avdd_10hz_db find vdb(vout) at=10
.meas ac avdd_1khz_db find vdb(vout) at=1k
.meas ac avdd_1mhz_db find vdb(vout) at=1meg
.meas ac ad_1khz_db find vdb(vout2) at=1k
.meas ac ad_1mhz_db find vdb(vout2) at=1meg
.meas ac psrr_10hz_db param='ad_db-avdd_10hz_db'
.meas ac psrr_1khz_db param='ad_1khz_db-avdd_1khz_db'
.meas ac psrr_1mhz_db param='ad_1mhz_db-avdd_1mhz_db'
```

**Expected (golden)**
- A_vdd = -0.001 dB (supply feeds output 1:1 through the PMOS mirror), PSRR+ 36.50 dB = Ad

**Pitfalls an LLM would hit**
- A_vdd of ~0 dB is physical, not a bug: m4/m5 gates track VDD.
- Do not AC-drive VSS in the same run.
