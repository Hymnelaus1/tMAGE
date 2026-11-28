# offset

**Purpose:** Systematic input-referred offset of the unity-gain follower: Vos = Vout - Vin (no mismatch in the nominal model).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- Follower DC sweep of Vin, `.meas dc ... find par('v(vout)-v(vinp)')` at the golden VCM and at two other points inside the follower range.
- The simulator model has no mismatch; the offset is purely systematic.

**Working testbench:** `tb_offset.sp` in `knowledge/golden_da/15_DA_DEGEN/`

**Analysis + .meas pattern**
```
.op
.dc vin 0.71 1.21 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.96
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.86
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=1.02
```

**Expected (golden)**
- Vos -5.42 mV at VCM 0.96 V; -1.86 mV at 0.86 V, -0.01041 V at 1.02 V

**Pitfalls an LLM would hit**
- Measuring offset from the open-loop output at vid = 0 (that gives the balanced Vout, not an input-referred offset).
- The value depends on the loop gain of the follower: low-gain classes show tens of mV.
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
