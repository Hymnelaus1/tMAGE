# stb

**Purpose:** Phase margin of the unity-gain follower with `.lstb` (primary PM).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_res` (vinp = non-inverting, vinn = inverting).
- Break the loop at vout -> vinn with a 0 V probe source (`vprobe vfb vout dc 0 ac 1`) and `.lstb mode=single vsource=vprobe`.
- Both `.meas lstb pm_deg_lis phase_margin` and `.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1` work in this HSPICE.

**Working testbench:** `tb_stb.sp` in `knowledge/golden_da/12_DA_RES/`

**Analysis + .meas pattern**
```
.op
.ac dec 20 10 10g
.lstb mode=single vsource=vprobe
.probe ac lstb(db) lstb(ph)
.meas ac loopgain_10hz_db find par('lstb(db)') at=10
.meas ac ugf_hz when par('lstb(db)')=0 cross=1
.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1
.meas lstb pm_deg_lis phase_margin
```

**Expected (golden)**
- PM 109.9 deg, follower loop gain 9.30 dB at 10 Hz, UGF 33.8 MHz

**Pitfalls an LLM would hit**
- lstb(ph) is already the phase margin at the unity crossing: do not add 180.
- The follower loop gain differs from the open-loop Ad because the output sits at VCM, not at the balanced level.
- Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.
- The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.
