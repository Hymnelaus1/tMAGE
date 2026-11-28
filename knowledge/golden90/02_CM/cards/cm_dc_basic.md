# cm_dc_basic

**Purpose:** Ratio, DC Rout, compliance (basic).

**Setup rules**
- .dc Vout 0..1.25 V, 2 mV
- compliance = lowest Vout with Iout >= 0.99*Iout(0.6 V); Rout = 0.1 V/(I(0.65)-I(0.55))

**Working testbench:** `tb_cm_dc_basic.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vo 0 1.25 2m
.meas dc vref_node_v find v(din) at=0.6
.meas dc iout_ref_a find par('-i(vo)') at=0.6
.meas dc ratio_at_vref_node_v_v find par('-i(vo)/20u') at=vref_node_v
.meas dc ratio_at_plateau_v_v param='iout_ref_a/20u'
.meas dc i_plus_a find par('-i(vo)') at=.65
.meas dc i_minus_a find par('-i(vo)') at=.55
.meas dc rout_dc_ohm param='0.1/(i_plus_a-i_minus_a)'
.meas dc vcomp_v when par('-i(vo)')='0.99*iout_ref_a' cross=1
```

**Expected (golden)**
- ratio 0.99996 at Vout=VGS(0.549), 1.0022 at 0.6 V, Rout 1.162 MOhm, 1 % compliance 0.399 V, all-saturated 0.16 V

**Pitfalls an LLM would hit**
- 1 % band compliance (0.40 V) is not Vov (0.16 V); state which one.
