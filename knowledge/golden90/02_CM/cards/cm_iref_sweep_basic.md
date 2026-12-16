# cm_iref_sweep_basic

**Purpose:** Ratio error vs Iref.

**Setup rules**
- .dc iin 2u 100u 2u; branch xi0 with VCVS-tracked Vout (mismatch-free), xi1 at fixed Vout

**Working testbench:** `tb_cm_iref_sweep_basic.sp` (run with `tools/run_tb.py`)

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
- tracked max error 74 ppm; fixed Vout 0.6 V: ratio 1.0123 at 2 uA, 0.9908 at 100 uA

**Pitfalls an LLM would hit**
- Fixed Vout error is lambda*(Vout-Vgs) and flips sign as Vgs grows with Iref.
