# cmrr

**Purpose:** Ad, Acm, CMRR.

**Setup rules**
- Two identical DUT instances in one deck: xd with vid = 1 V (vinp +0.5, vinn -0.5 via series sources), xc with both inputs +1 V ac (same phase).
- Both biased at VCM 0.75 V DC by the series-source + 1 GH/1 GF servo; CMRR = Ad(dB) - Acm(dB), normalised to the applied amplitude (1 V each).
- Using vdb(vout) of the CM run alone, or 0.5 V on one input, mis-normalises by 6 dB (F7).

**Working testbench:** `tb_cmrr.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 10 1 1g
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac acm_1k_db find vdb(voc) at=1k
.meas ac cmrr_1k_db param='ad_1k_db-acm_1k_db'
```

**Expected (golden)**
- Ad 62.04 dB, Acm -25.50 dB, CMRR 87.54 dB (flat to 1 MHz)

**Pitfalls an LLM would hit**
- Referring parameter measures before their dependencies are defined still works in HSPICE (last value) but keep order tidy.
