# cm_ac_rout_casc

**Purpose:** Rout by AC (cascode).

**Setup rules**
- as basic, Vout bias 1.0 V

**Working testbench:** `tb_cm_ac_rout_casc.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 10 10 1g
.meas ac im_1khz_a find im(vo) at=1k
.meas ac rout_ohm param='1/im_1khz_a'
.meas ac im_100khz_a find im(vo) at=100k
.meas ac rout_100khz_ohm param='1/im_100khz_a'
.meas ac im_10meg_a find im(vo) at=10meg
.meas ac rout_10meg_ohm param='1/im_10meg_a'
```

**Expected (golden)**
- 248.3 MOhm at 1 kHz, 2.9 MOhm at 10 MHz (cap limited)

**Pitfalls an LLM would hit**
- Pick a frequency well below the cap pole (<100 kHz).
