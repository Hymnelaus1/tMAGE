# offset

**Purpose:** Systematic input-referred offset of the unity-gain follower: Vos = Vout - Vin (no mismatch in the nominal model).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_res` (vinp = non-inverting, vinn = inverting).
- Follower DC sweep of Vin, `.meas dc ... find par('v(vout)-v(vinp)')` at the golden VCM and at two other points inside the follower range.
- The simulator model has no mismatch; the offset is purely systematic.

**Working testbench:** `tb_offset.sp` in `knowledge/golden_da/12_DA_RES/`

**Analysis + .meas pattern**
```
.op
.dc vin 0.65 1.15 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.9
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.8
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=1.0
```

**Expected (golden)**
- Vos -0.03104 V at VCM 0.9 V; -4.96 mV at 0.8 V, -0.05894 V at 1.0 V

**Pitfalls an LLM would hit**
- Measuring offset from the open-loop output at vid = 0 (that gives the balanced Vout, not an input-referred offset).
- The value depends on the loop gain of the follower: low-gain classes show tens of mV.
- Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.
- The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.
