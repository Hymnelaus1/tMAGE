# power_area

**Purpose:** Static power at the golden bias (area is derived from dut.inc).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_pmos` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.8`; `vcm cm 0 0.4` (ICMR midpoint).
- P = VDD * |I(VDD)|; the bias pins are voltage sources with no load.

**Working testbench:** `tb_power_area.sp` in `knowledge/golden_da/11_DA_PMOS/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.4 0.4 0.1
.meas dc idd_a find par('abs(i(vdd))') at=0.4
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.4
```

**Expected (golden)**
- P 61.5 uW (Itail 51.2 uA); gate area 11.60 um^2 (netlist-derived, resistors not counted)

**Pitfalls an LLM would hit**
- Using `i(vdd)` without `abs` (negative power).
- Counting the 1 pF CL or the sources in area.
- The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.
- The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.
