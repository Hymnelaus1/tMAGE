# tran_slew

**Purpose:** Slew rate (max dV/dt, primary), 20-80 % rate and 1 % settling of the unity-gain follower.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_diode` (vinp = non-inverting, vinn = inverting).
- Follower: vout tied to vinn; input pulse 0.64 -> 0.78 -> 0.64 V, inside the follower saturation range (0.62-0.78 V); CL = 1 pF.
- Derivative sensor: 1 fF capacitor + 0 V source, i(vder)/1e-15 = dVout/dt (0.1 % of CL).
- SR = max |dVout/dt| (Sedra 2.8.3) is primary; the 20-80 % rate (tMAGE F6) uses levels from the measured plateaus because the low-gain follower does not reach Vin.

**Working testbench:** `tb_tran_slew.sp` in `knowledge/golden_da/13_DA_DIODE/`

**Analysis + .meas pattern**
```
.op
.tran 5p 350n
.meas tran sr_pos_raw max par('i(vder)/1e-15') from=20n to=100n
.meas tran sr_pos_vus param='sr_pos_raw*1e-6'
.meas tran sr_neg_raw min par('i(vder)/1e-15') from=170n to=250n
.meas tran sr_neg_vus param='abs(sr_neg_raw)*1e-6'
.meas tran vlo_v find v(vout) at=15n
.meas tran vfin_rise_v find v(vout) at=160n
.meas tran vfin_fall_v find v(vout) at=340n
.meas tran vstep_v param='vfin_rise_v-vlo_v'
.meas tran t_r2080_s trig v(vout) val='vlo_v+0.2*vstep_v' rise=1 targ v(vout) val='vlo_v+0.8*vstep_v' rise=1
.meas tran sr_pos_2080_vus param='0.6*vstep_v/t_r2080_s*1e-6'
.meas tran t_f2080_s trig v(vout) val='vlo_v+0.8*vstep_v' fall=1 targ v(vout) val='vlo_v+0.2*vstep_v' fall=1
.meas tran sr_neg_2080_vus param='0.6*vstep_v/t_f2080_s*1e-6'
.meas tran ts_rise_s trig v(vinp) val=0.71 rise=1 targ v(vout) val='vfin_rise_v-0.01*vstep_v' rise=1
.meas tran ts_fall_s trig v(vinp) val=0.71 fall=1 targ v(vout) val='vfin_fall_v+0.01*vstep_v' fall=1
.meas tran itail_rise_a max par('abs(i(vss))') from=20n to=100n
.meas tran itail_fall_a max par('abs(i(vss))') from=170n to=250n
.meas tran itail_idle_a find par('abs(i(vss))') at=15n
.meas tran vos_rise_v param='vfin_rise_v-0.78'
.meas tran vos_fall_v param='vfin_fall_v-0.64'
```

**Expected (golden)**
- SR+ 19.3 V/us, SR- 29.5 V/us (max dV/dt); 20-80 %: 8.4 V/us / 12.6 V/us
- 1 % settling 19.14 ns (rise), 13.49 ns (fall)

**Pitfalls an LLM would hit**
- A step larger than the follower saturation range pushes the pair, the load or the tail into triode and the slope is meaningless.
- Fixed 20-80 % levels computed from Vin never get crossed when the follower error is large: use measured plateaus.
- The output step is smaller than the input step by the follower error (Vos).
- The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.
- The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.
