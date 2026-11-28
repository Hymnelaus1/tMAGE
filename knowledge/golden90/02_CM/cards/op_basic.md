# op_basic

**Purpose:** Basic mirror bias.

**Setup rules**
- ideal Iref 20 uA INTO din pin; Vout source holds iout pin; `xi0 din vo 0 cm_basic` (pin order iref iout vss)

**Working testbench:** `tb_op_basic.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vo 0.6 0.6 0.1
.meas dc iout_a find par('-i(vo)') at=0.6
.meas dc ratio_v_v param='iout_a/20u'
.meas dc vref_node_v find v(din) at=0.6
```

**Expected (golden)**
- Vgs 0.549 V, Vov 0.151 V, Iout 20.04 uA at Vout 0.6 V

**Pitfalls an LLM would hit**
- Current source direction: `iref 0 din dc 20u` pushes into the node.
- Iout is -i(vo).
