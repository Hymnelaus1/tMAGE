# cm_dc_casc

**Purpose:** Ratio, DC Rout, compliance (cascode).

**Setup rules**
- plateau reference at Vout 1.0 V; sweep to 1.25 V

**Working testbench:** `tb_cm_dc_casc.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vo 0 1.25 2m
.meas dc vref_node_v find v(din) at=1.0
.meas dc iout_ref_a find par('-i(vo)') at=1.0
.meas dc ratio_at_vref_node_v_v find par('-i(vo)/20u') at=vref_node_v
.meas dc ratio_at_plateau_v_v param='iout_ref_a/20u'
.meas dc i_plus_a find par('-i(vo)') at=1.05
.meas dc i_minus_a find par('-i(vo)') at=.95
.meas dc rout_dc_ohm param='0.1/(i_plus_a-i_minus_a)'
.meas dc vcomp_v when par('-i(vo)')='0.99*iout_ref_a' cross=1
```

**Expected (golden)**
- ratio 0.99983 at 0.997 V and at 1.0 V, Rout 248 MOhm, 1 % compliance 0.324 V, all-saturated 0.52 V

**Pitfalls an LLM would hit**
- Using 0.6 V as reference gives a meaningless plateau.
- 1 % band lies far below the saturation compliance.
