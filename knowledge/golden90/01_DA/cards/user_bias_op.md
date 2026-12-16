# user_bias_op

**Purpose:** Evidence of finding F1.

**Setup rules**
- user values VCM 0.6 V, VBIAS 0.5 V, CL 1 pF

**Working testbench:** `tb_user_bias_op.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout) at=10
.meas ac ugf_hz when vdb(vout)=0 cross=1
.meas ac bw3db_hz when vdb(vout)='ad_db-3.0103' cross=1
.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 cross=1
```

**Expected (golden)**
- m2 Linear (Vds 94.4 mV < Vdsat 123.4 mV, Id 135.6 uA); Ad 38.79 dB, UGF 136.2 MHz, BW 1.57 MHz

**Pitfalls an LLM would hit**
- Do not copy this bias; EXPECT_SAT omits m2 on purpose.
