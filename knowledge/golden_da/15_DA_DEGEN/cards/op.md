# op

**Purpose:** DC operating point at the golden bias: Vout, tail current, power; every MOSFET must be in saturation (|Vds| >= |Vdsat|).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`; `vcm cm 0 0.96` (ICMR midpoint).
- Both inputs at VCM (vid = 0); CL = 1 pF on vout. Use `.op` plus a single-point `.dc vcm` for the `.meas dc` values.
- Check the `.op` region of every device: the line `* EXPECT_SAT:` in the deck lists them.

**Working testbench:** `tb_op.sp` in `knowledge/golden_da/15_DA_DEGEN/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.96 0.96 0.1
.meas dc vout_v find v(vout) at=0.96
.meas dc itail_a find par('abs(i(vdd))') at=0.96
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.96
```

**Expected (golden)**
- Vout 0.78 V, Itail 64.9 uA, P 77.9 uW; VCM = 0.96 V (ICMR 0.71-1.2 V)

**Pitfalls an LLM would hit**
- Taking VCM = VDD/2 by habit instead of the ICMR midpoint.
- Reading the region label only: also compare |Vds| with |Vdsat| (a device can say Saturation with no margin).
- Supply current is `abs(i(vdd))`: i(vdd) is negative by the SPICE sign convention.
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
