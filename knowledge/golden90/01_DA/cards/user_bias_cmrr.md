# user_bias_cmrr

**Purpose:** CMRR penalty of the triode tail.

**Setup rules**
- same as cmrr at VCM 0.6 V

**Working testbench:** `tb_user_bias_cmrr.sp` (run with `tools/run_tb.py`)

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
- Acm -8.39 dB, CMRR 47.19 dB (vs 74.54 dB golden)

**Pitfalls an LLM would hit**
- Triode tail: Rss = 1/gds = 1.6 kOhm instead of 57 kOhm.
