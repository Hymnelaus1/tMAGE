# power_area

**Purpose:** Static power at the golden bias (area is derived from dut.inc).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`, `vbn vbn 0 1.1`, `vbp vbp 0 0.61`; `vcm cm 0 0.79` (ICMR midpoint).
- P = VDD * |I(VDD)|; the bias pins are voltage sources with no load.

**Working testbench:** `tb_power_area.sp` in `knowledge/golden_da/14_DA_CASC/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.79 0.79 0.1
.meas dc idd_a find par('abs(i(vdd))') at=0.79
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.79
```

**Expected (golden)**
- P 77.4 uW (Itail 64.5 uA); gate area 52.56 um^2 (netlist-derived, resistors not counted)

**Pitfalls an LLM would hit**
- Using `i(vdd)` without `abs` (negative power).
- Counting the 1 pF CL or the sources in area.
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
