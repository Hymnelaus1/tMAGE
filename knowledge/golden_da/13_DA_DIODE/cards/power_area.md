# power_area

**Purpose:** Static power at the golden bias (area is derived from dut.inc).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_diode` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`; `vcm cm 0 0.78` (ICMR midpoint).
- P = VDD * |I(VDD)|; the bias pins are voltage sources with no load.

**Working testbench:** `tb_power_area.sp` in `knowledge/golden_da/13_DA_DIODE/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.78 0.78 0.1
.meas dc idd_a find par('abs(i(vdd))') at=0.78
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.78
```

**Expected (golden)**
- P 77.3 uW (Itail 64.5 uA); gate area 5.26 um^2 (netlist-derived, resistors not counted)

**Pitfalls an LLM would hit**
- Using `i(vdd)` without `abs` (negative power).
- Counting the 1 pF CL or the sources in area.
- The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.
- The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.
