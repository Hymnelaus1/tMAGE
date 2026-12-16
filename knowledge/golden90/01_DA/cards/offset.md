# offset

**Purpose:** Follower systematic offset.

**Setup rules**
- follower, DC sweep Vin 0.7..1.05 V
- Vos = Vout - Vin

**Working testbench:** `tb_offset.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vin 0.7 1.05 0.01
.meas dc vos_vcm090_v find par('v(vout)-v(vinp)') at=0.9
.meas dc vos_vcm070_v find par('v(vout)-v(vinp)') at=0.7
.meas dc vos_vcm100_v find par('v(vout)-v(vinp)') at=1.0
```

**Expected (golden)**
- Vos -3.98 mV at 0.9 V; -0.24 mV at 0.7 V; -11.6 mV at 1.0 V

**Pitfalls an LLM would hit**
- Offset is VCM dependent (mirror Vsd mismatch grows when Vout leaves the balanced 0.675 V).
- No mismatch/MC in this nominal model: zero random offset.
