# cm_iref_sweep_casc

**Purpose:** Ratio error vs Iref (cascode).

**Setup rules**
- same with Vout fixed at 1.0 V

**Working testbench:** `tb_cm_iref_sweep_casc.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc iin 2u 100u 2u
.meas dc ratio_trk_20u_v_v find par('i(vt)/iin') at=20u
.meas dc ratio_trk_2u_v_v find par('i(vt)/iin') at=2u
.meas dc ratio_trk_100u_v_v find par('i(vt)/iin') at=100u
.meas dc ratio_fix_20u_v_v find par('-i(vo2src)/iin') at=20u
.meas dc ratio_fix_2u_v_v find par('-i(vo2src)/iin') at=2u
.meas dc ratio_fix_100u_v_v find par('-i(vo2src)/iin') at=100u
.meas dc err_trk_max_ppm max par('abs(i(vt)/iin-1)*1e6')
.meas dc err_fix_max_ppm max par('abs(-i(vo2src)/iin-1)*1e6')
```

**Expected (golden)**
- tracked 171 ppm; fixed Vout 1.0 V: max error 250 ppm, ratio 0.99975 at 100 uA

**Pitfalls an LLM would hit**
