# offset

**Purpose:** Systematic input-referred offset of the unity-gain follower: Vos = Vout - Vin (no mismatch in the nominal model).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_pmos` (vinp = non-inverting, vinn = inverting).
- Follower DC sweep of Vin, `.meas dc ... find par('v(vout)-v(vinp)')` at the golden VCM and at two other points inside the follower range.
- The simulator model has no mismatch; the offset is purely systematic.

**Working testbench:** `tb_offset.sp` in `knowledge/golden_da/11_DA_PMOS/`

**Analysis + .meas pattern**
```
.op
.dc vin 0.15 0.65 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.4
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.3
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=0.5
```

**Expected (golden)**
- Vos 1.33 mV at VCM 0.4 V; 3.03 mV at 0.3 V, 0.0786 mV at 0.5 V

**Pitfalls an LLM would hit**
- Measuring offset from the open-loop output at vid = 0 (that gives the balanced Vout, not an input-referred offset).
- The value depends on the loop gain of the follower: low-gain classes show tens of mV.
- The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.
- The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.
