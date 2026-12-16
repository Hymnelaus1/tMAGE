# cm_ac_rout_basic

**Purpose:** Rout by AC.

**Setup rules**
- AC 1 V on the output voltage source; Iref DC only
- Rout = 1/im(vo) (current of the source)

**Working testbench:** `tb_cm_ac_rout_basic.sp` (run with `tools/run_tb.py`)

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
- 1.164 MOhm at 1 kHz (same as DC slope)

**Pitfalls an LLM would hit**
- `im(i(vo))` is a syntax error: use `im(vo)`.
- Do not put AC on the Iref source.
