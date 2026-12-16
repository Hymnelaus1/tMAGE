# op

**Purpose:** DC operating point at the golden bias: Vout, tail current, power; every MOSFET must be in saturation (|Vds| >= |Vdsat|).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_res` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`; `vcm cm 0 0.9` (ICMR midpoint).
- Both inputs at VCM (vid = 0); CL = 1 pF on vout. Use `.op` plus a single-point `.dc vcm` for the `.meas dc` values.
- Check the `.op` region of every device: the line `* EXPECT_SAT:` in the deck lists them.

**Working testbench:** `tb_op.sp` in `knowledge/golden_da/12_DA_RES/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.9 0.9 0.1
.meas dc vout_v find v(vout) at=0.9
.meas dc itail_a find par('abs(i(vdd))') at=0.9
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.9
```

**Expected (golden)**
- Vout 0.7762 V, Itail 65.2 uA, P 78.2 uW; VCM = 0.9 V (ICMR 0.6-1.2 V)

**Pitfalls an LLM would hit**
- Taking VCM = VDD/2 by habit instead of the ICMR midpoint.
- Reading the region label only: also compare |Vds| with |Vdsat| (a device can say Saturation with no margin).
- Supply current is `abs(i(vdd))`: i(vdd) is negative by the SPICE sign convention.
- Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.
- The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.
