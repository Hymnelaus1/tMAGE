# offset

**Purpose:** Systematic input-referred offset of the unity-gain follower: Vos = Vout - Vin (no mismatch in the nominal model).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- Follower DC sweep of Vin, `.meas dc ... find par('v(vout)-v(vinp)')` at the golden VCM and at two other points inside the follower range.
- The simulator model has no mismatch; the offset is purely systematic.

**Working testbench:** `tb_offset.sp` in `knowledge/golden_da/14_DA_CASC/`

**Analysis + .meas pattern**
```
.op
.dc vin 0.54 1.04 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.79
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.69
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=0.87
```

**Expected (golden)**
- Vos 0.0155 mV at VCM 0.79 V; 0.0488 mV at 0.69 V, -0.0776 mV at 0.87 V

**Pitfalls an LLM would hit**
- Measuring offset from the open-loop output at vid = 0 (that gives the balanced Vout, not an input-referred offset).
- The value depends on the loop gain of the follower: low-gain classes show tens of mV.
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
