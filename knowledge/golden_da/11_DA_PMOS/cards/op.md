# op

**Purpose:** DC operating point at the golden bias: Vout, tail current, power; every MOSFET must be in saturation (|Vds| >= |Vdsat|).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_pmos` (vinp = non-inverting, vinn = inverting).
- Bias sources: `vbias vbias 0 0.8`; `vcm cm 0 0.4` (ICMR midpoint).
- Both inputs at VCM (vid = 0); CL = 1 pF on vout. Use `.op` plus a single-point `.dc vcm` for the `.meas dc` values.
- Check the `.op` region of every device: the line `* EXPECT_SAT:` in the deck lists them.

**Working testbench:** `tb_op.sp` in `knowledge/golden_da/11_DA_PMOS/`

**Analysis + .meas pattern**
```
.op
.dc vcm 0.4 0.4 0.1
.meas dc vout_v find v(vout) at=0.4
.meas dc itail_a find par('abs(i(vdd))') at=0.4
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.4
```

**Expected (golden)**
- Vout 0.5079 V, Itail 51.2 uA, P 61.5 uW; VCM = 0.4 V (ICMR 0.18-0.62 V)

**Pitfalls an LLM would hit**
- Taking VCM = VDD/2 by habit instead of the ICMR midpoint.
- Reading the region label only: also compare |Vds| with |Vdsat| (a device can say Saturation with no margin).
- Supply current is `abs(i(vdd))`: i(vdd) is negative by the SPICE sign convention.
- The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.
- The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.
