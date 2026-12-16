# power_area

**Purpose:** static power and area.

**Setup rules**
- Supply current is the sum over the OTA and its bias network (Ibias branch + 4 mirror branches = 82 uA); Sedra counts only 2 IB.
- Area = sum W*L*m from netlist (W in HSPICE BSIM4 is the total width with nf fingers).

**Working testbench:** `tb_power_area.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vcm 0.75 0.75 0.1
.meas dc i_vdd find i(vdd) at=0.75
.meas dc power_w param='1.2*idd_a'
```

**Expected (golden)**
- Idd 282.0 uA, P 0.338 mW, gate area 63.4 um2

**Pitfalls an LLM would hit**
- `i(vdd)` is negative (current flows out of the source): use `-i(vdd)` for power.
