# stb

**Purpose:** Phase margin of the unity-gain follower with `.lstb` (primary PM).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- Break the loop at vout -> vinn with a 0 V probe source (`vprobe vfb vout dc 0 ac 1`) and `.lstb mode=single vsource=vprobe`.
- Both `.meas lstb pm_deg_lis phase_margin` and `.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1` work in this HSPICE.

**Working testbench:** `tb_stb.sp` in `knowledge/golden_da/14_DA_CASC/`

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
- PM 77.4 deg, follower loop gain 66.16 dB at 10 Hz, UGF 70.7 MHz

**Pitfalls an LLM would hit**
- lstb(ph) is already the phase margin at the unity crossing: do not add 180.
- The follower loop gain differs from the open-loop Ad because the output sits at VCM, not at the balanced level.
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
