# tran_slew

**Purpose:** Slew rate, 20-80 % rate, 1 % settling.

**Setup rules**
- follower: vout tied to vinn, step 0.7 -> 1.0 V (inside ICMR, follower error stays < 12 mV)
- derivative sensor: 1 fF cap + 0 V source, i(vder)/1e-15 = dVout/dt
- SR = max |dVout/dt| (Sedra 2.8.3) is primary; 20-80 % (tMAGE def, F6) reported too

**Working testbench:** `tb_tran_slew.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.tran 5p 350n
.meas tran sr_pos_vus param='sr_pos_raw*1e-6'
.meas tran sr_pos_raw max par('i(vder)/1e-15') from=20n to=100n
.meas tran sr_neg_raw min par('i(vder)/1e-15') from=170n to=250n
.meas tran sr_neg_vus param='abs(sr_neg_raw)*1e-6'
.meas tran t_r2080_s trig v(vout) val=0.76 rise=1 targ v(vout) val=0.94 rise=1
.meas tran sr_pos_2080_vus param='0.18/t_r2080_s*1e-6'
.meas tran t_f2080_s trig v(vout) val=0.94 fall=1 targ v(vout) val=0.76 fall=1
.meas tran sr_neg_2080_vus param='0.18/t_f2080_s*1e-6'
.meas tran vfin_rise_v find v(vout) at=160n
.meas tran ts_rise_s trig v(vinp) val=0.85 rise=1 targ v(vout) val='vfin_rise_v-0.003' rise=1
.meas tran vfin_fall_v find v(vout) at=340n
.meas tran ts_fall_s trig v(vinp) val=0.85 fall=1 targ v(vout) val='vfin_fall_v+0.003' fall=1
.meas tran itail_rise_a max par('abs(i(vss))') from=20n to=100n
.meas tran itail_fall_a max par('abs(i(vss))') from=170n to=250n
.meas tran itail_idle_a find par('abs(i(vss))') at=15n
.meas tran vos_rise_v param='vfin_rise_v-1.0'
.meas tran vos_fall_v param='vfin_fall_v-0.7'
```

**Expected (golden)**
- SR+ 149.0, SR- 141.6 V/us; 20-80 %: 100.4 / 111.2 V/us; 1 % settling 4.91 ns (rise) 4.90 ns (fall)

**Pitfalls an LLM would hit**
- A 1.1 V step leaves ICMR: follower final value 37 mV off, settling band meaningless.
- 20-80 % of a 0.3 V step under-reads SR by 21-33 % because exponential tail is inside the window.
- Settling window must be relative to measured final value, not the ideal step.
