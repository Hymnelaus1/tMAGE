# power_area

**Purpose:** Static power at the golden bias (area is derived from dut.inc).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`; `vcm cm 0 0.96` (ICMR midpoint).
- P = VDD * |I(VDD)|; the bias pins are voltage sources with no load.

**Working testbench:** `tb_power_area.sp` in `knowledge/golden_da/15_DA_DEGEN/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.96 0.96 0.1
.meas dc idd_a find par('abs(i(vdd))') at=0.96
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.96
```

**Expected (golden)**
- P 77.9 uW (Itail 64.9 uA); gate area 7.56 um^2 (netlist-derived, resistors not counted)

**Pitfalls an LLM would hit**
- Using `i(vdd)` without `abs` (negative power).
- Counting the 1 pF CL or the sources in area.
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
