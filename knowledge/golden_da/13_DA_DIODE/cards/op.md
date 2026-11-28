# op

**Purpose:** DC operating point at the golden bias: Vout, tail current, power; every MOSFET must be in saturation (|Vds| >= |Vdsat|).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_diode` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.5`; `vcm cm 0 0.78` (ICMR midpoint).
- Both inputs at VCM (vid = 0); CL = 1 pF on vout. Use `.op` plus a single-point `.dc vcm` for the `.meas dc` values.
- Check the `.op` region of every device: the line `* EXPECT_SAT:` in the deck lists them.

**Working testbench:** `tb_op.sp` in `knowledge/golden_da/13_DA_DIODE/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.78 0.78 0.1
.meas dc vout_v find v(vout) at=0.78
.meas dc itail_a find par('abs(i(vdd))') at=0.78
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.78
```

**Expected (golden)**
- Vout 0.5195 V, Itail 64.5 uA, P 77.3 uW; VCM = 0.78 V (ICMR 0.6-0.96 V)

**Pitfalls an LLM would hit**
- Taking VCM = VDD/2 by habit instead of the ICMR midpoint.
- Reading the region label only: also compare |Vds| with |Vdsat| (a device can say Saturation with no margin).
- Supply current is `abs(i(vdd))`: i(vdd) is negative by the SPICE sign convention.
- The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.
- The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.
