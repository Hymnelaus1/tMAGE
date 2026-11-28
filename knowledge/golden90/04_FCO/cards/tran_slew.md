# tran_slew

**Purpose:** SR+/-, 20-80 %, 1 % settling.

**Setup rules**
- Unity-gain follower, step 0.5->0.9 V (inside both ICMR and output swing; 0.7->1.1 V would leave ICMR).
- Primary SR = max dVout/dt: CL carries all the output current, so `i(cl)/CL` is the exact derivative (`.meas tran icl_max max i(cl)`).
- 20-80 % slope reported as secondary (tMAGE definition, F6); 1 % settling = 4 mV band, first crossing (overshoot checked: < 20 uV).

**Working testbench:** `tb_tran_slew.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.tran 20p 200n
.meas tran icl_max_a max i(cl) from=20n to=100n
.meas tran sr_pos_vus param='icl_max_a/1p*1e-6'
.meas tran ts_pos_s trig v(vinp) val=0.7 rise=1 targ v(vout) val='vfin_hi_v-0.004' rise=1
```

**Expected (golden)**
- SR+ 102.8 V/us (Sedra IB/CL = 100.1), SR- -96.6 V/us, 20-80 % 89.2/86.1, settling 6.50/8.27 ns

**Pitfalls an LLM would hit**
- SR = IB/CL (current of Q9/Q10), NOT the tail current I = 117 uA.
- A 20-80 % window under-estimates the slewing rate by ~11 %.
