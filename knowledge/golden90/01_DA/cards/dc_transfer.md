# dc_transfer

**Purpose:** Open-loop Vout vs Vid (swing, input-referred systematic offset).

**Setup rules**
- Vid via two VCVS (+-0.5*vd) around VCM 0.9 V; sweep vd -0.3..0.3 V in 0.5 mV
- Do not use a follower here

**Working testbench:** `tb_dc_transfer.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vid -0.3 0.3 0.5m
.meas dc vout_max_v max v(vout)
.meas dc vout_min_v min v(vout)
.meas dc vout_at_vid0_v find v(vout) at=0
.meas dc vid_for_vout_eq_vcm_v when v(vout)=0.9 cross=1
.meas dc vout_swing_v param='vout_max_v-vout_min_v'
```

**Expected (golden)**
- Vout 0.232 .. 1.198 V (swing 0.966 V); Vid = +4.13 mV puts Vout at VCM; Vout(Vid=0) = 0.6747 V

**Pitfalls an LLM would hit**
- Fine .dc step needed: transition region is ~ 20 mV wide (Ad 67 V/V).
- Swing limit is a large-signal triode limit, not the saturation edge (0.48..0.97 V).
