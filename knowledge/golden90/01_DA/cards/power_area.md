# power_area

**Purpose:** Static power; area from netlist.

**Setup rules**
- P = |V(vdd)*I(vdd)|, .dc single point
- area = sum W*L = 9.6 um^2 (netlist-derived)

**Working testbench:** `tb_power_area.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vcm 0.9 0.9 0.1
.meas dc idd_a find par('abs(i(vdd))') at=0.9
.meas dc ibias_a find par('abs(i(vbias))') at=0.9
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.9
```

**Expected (golden)**
- P 195.5 uW = 1.2 V x 162.9 uA

**Pitfalls an LLM would hit**
- VBIAS source carries no current (gate).
