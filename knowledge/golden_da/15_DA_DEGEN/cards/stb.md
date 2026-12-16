# stb

**Purpose:** Phase margin of the unity-gain follower with `.lstb` (primary PM).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- Break the loop at vout -> vinn with a 0 V probe source (`vprobe vfb vout dc 0 ac 1`) and `.lstb mode=single vsource=vprobe`.
- Both `.meas lstb pm_deg_lis phase_margin` and `.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1` work in this HSPICE.

**Working testbench:** `tb_stb.sp` in `knowledge/golden_da/15_DA_DEGEN/`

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
- PM 91.8 deg, follower loop gain 25.43 dB at 10 Hz, UGF 26.7 MHz

**Pitfalls an LLM would hit**
- lstb(ph) is already the phase margin at the unity crossing: do not add 180.
- The follower loop gain differs from the open-loop Ad because the output sits at VCM, not at the balanced level.
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
