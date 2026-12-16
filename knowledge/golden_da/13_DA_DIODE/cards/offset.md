# offset

**Purpose:** Systematic input-referred offset of the unity-gain follower: Vos = Vout - Vin (no mismatch in the nominal model).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_diode` (vinp = non-inverting, vinn = inverting).
- Follower DC sweep of Vin, `.meas dc ... find par('v(vout)-v(vinp)')` at the golden VCM and at two other points inside the follower range.
- The simulator model has no mismatch; the offset is purely systematic.

**Working testbench:** `tb_offset.sp` in `knowledge/golden_da/13_DA_DIODE/`

**Analysis + .meas pattern**
```
.op
.dc vin 0.53 1.03 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.78
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.68
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=0.76
```

**Expected (golden)**
- Vos -0.09386 V at VCM 0.78 V; -0.05518 V at 0.68 V, -0.08583 V at 0.76 V

**Pitfalls an LLM would hit**
- Measuring offset from the open-loop output at vid = 0 (that gives the balanced Vout, not an input-referred offset).
- The value depends on the loop gain of the follower: low-gain classes show tens of mV.
- The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.
- The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.
