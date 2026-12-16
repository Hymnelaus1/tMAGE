# op_casc

**Purpose:** Cascode mirror bias.

**Setup rules**
- same pins; Vout 1.0 V (0.6 V would put m4 in triode)

**Working testbench:** `tb_op_casc.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vo 1.0 1.0 0.1
.meas dc iout_a find par('-i(vo)') at=1.0
.meas dc ratio_v_v param='iout_a/20u'
.meas dc vref_node_v find v(din) at=1.0
```

**Expected (golden)**
- stack node 0.997 V, Vov 0.061 V (m1), Iout 19.997 uA at Vout 1.0 V

**Pitfalls an LLM would hit**
- Stack node 0.997 V <= VDD-0.2 V (real PMOS source fits); sizing 3u/4u gives low Vov (0.05-0.06 V).
