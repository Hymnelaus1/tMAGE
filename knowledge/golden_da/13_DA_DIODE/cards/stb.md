# stb

**Purpose:** Phase margin of the unity-gain follower with `.lstb` (primary PM).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_diode` (vinp = non-inverting, vinn = inverting).
- Break the loop at vout -> vinn with a 0 V probe source (`vprobe vfb vout dc 0 ac 1`) and `.lstb mode=single vsource=vprobe`.
- Both `.meas lstb pm_deg_lis phase_margin` and `.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1` work in this HSPICE.

**Working testbench:** `tb_stb.sp` in `knowledge/golden_da/13_DA_DIODE/`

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
- PM 125.6 deg, follower loop gain 4.68 dB at 10 Hz, UGF 20.5 MHz

**Pitfalls an LLM would hit**
- lstb(ph) is already the phase margin at the unity crossing: do not add 180.
- The follower loop gain differs from the open-loop Ad because the output sits at VCM, not at the balanced level.
- The loop gain is only a few dB: the 0 dB crossing is soft and the PM is above 90 deg (not a stability problem).
- The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.
- The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.
