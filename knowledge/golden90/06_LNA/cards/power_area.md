# power_area

**Purpose:** DC power and area.

**Setup rules**
- Supply current includes Iref (330 uA) and the M1/M2 branch.
- A damping resistor must be AC-coupled (series 10 pF) or it draws 11 mA from the tank node.

**Working testbench:** `tb_power_area.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vdd 1.2 1.2 0.1
.meas dc i_vdd find i(vdd) at=1.2
.meas dc power_w param='1.2*idd_a'
```

**Expected (golden)**
- Idd 8.44 mA, P 10.12 mW, MOS gate area 49.2 um2

**Pitfalls an LLM would hit**
- `i(vdd)` is negative: use -i(vdd).
