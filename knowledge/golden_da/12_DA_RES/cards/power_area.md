# power_area

**Purpose:** Static power at the golden bias (area is derived from dut.inc).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_res` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`; `vcm cm 0 0.9` (ICMR midpoint).
- P = VDD * |I(VDD)|; the bias pins are voltage sources with no load.

**Working testbench:** `tb_power_area.sp` in `knowledge/golden_da/12_DA_RES/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.9 0.9 0.1
.meas dc idd_a find par('abs(i(vdd))') at=0.9
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.9
```

**Expected (golden)**
- P 78.2 uW (Itail 65.2 uA); gate area 2.76 um^2 (netlist-derived, resistors not counted)

**Pitfalls an LLM would hit**
- Using `i(vdd)` without `abs` (negative power).
- Counting the 1 pF CL or the sources in area.
- Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.
- The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.
