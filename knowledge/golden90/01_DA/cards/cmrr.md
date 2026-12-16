# cmrr

**Purpose:** Acm and CMRR.

**Setup rules**
- AC 1 V on BOTH inputs in phase (source on the common node), identical second DUT xi1 driven +-0.5 V for Ad in the same deck
- CMRR = Ad(dB) - Acm(dB) (Sedra Eq 2.14)

**Working testbench:** `tb_cmrr.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout2) at=10
.meas ac acm_10hz_db find vdb(vout) at=10
.meas ac acm_1khz_db find vdb(vout) at=1k
.meas ac acm_1mhz_db find vdb(vout) at=1meg
.meas ac ad_1khz_db find vdb(vout2) at=1k
.meas ac ad_1mhz_db find vdb(vout2) at=1meg
.meas ac cmrr_10hz_db param='ad_db-acm_10hz_db'
.meas ac cmrr_1khz_db param='ad_1khz_db-acm_1khz_db'
.meas ac cmrr_1mhz_db param='ad_1mhz_db-acm_1mhz_db'
```

**Expected (golden)**
- Acm -38.05 dB (10 Hz), CMRR 74.54 dB at 10 Hz and 1 kHz, 74.54 dB at 1 MHz

**Pitfalls an LLM would hit**
- Applying 0.5 V AC on both inputs gives Acm 6 dB too low (CMRR 6 dB too high) - finding F7.
- Measuring CMRR at the user VCM 0.6 V gives 47.2 dB (tail in triode): 27 dB loss.
