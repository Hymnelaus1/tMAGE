# op

**Purpose:** DC operating point at the golden bias: Vout, tail current, power; every MOSFET must be in saturation (|Vds| >= |Vdsat|).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`, `vbn vbn 0 1.1`, `vbp vbp 0 0.61`; `vcm cm 0 0.79` (ICMR midpoint).
- Both inputs at VCM (vid = 0); CL = 1 pF on vout. Use `.op` plus a single-point `.dc vcm` for the `.meas dc` values.
- Check the `.op` region of every device: the line `* EXPECT_SAT:` in the deck lists them.

**Working testbench:** `tb_op.sp` in `knowledge/golden_da/14_DA_CASC/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.79 0.79 0.1
.meas dc vout_v find v(vout) at=0.79
.meas dc itail_a find par('abs(i(vdd))') at=0.79
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.79
```

**Expected (golden)**
- Vout 0.8182 V, Itail 64.5 uA, P 77.4 uW; VCM = 0.79 V (ICMR 0.6-0.98 V)

**Pitfalls an LLM would hit**
- Taking VCM = VDD/2 by habit instead of the ICMR midpoint.
- Reading the region label only: also compare |Vds| with |Vdsat| (a device can say Saturation with no margin).
- Supply current is `abs(i(vdd))`: i(vdd) is negative by the SPICE sign convention.
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
