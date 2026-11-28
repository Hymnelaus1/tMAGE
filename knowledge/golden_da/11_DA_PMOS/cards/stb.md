# stb

**Purpose:** Phase margin of the unity-gain follower with `.lstb` (primary PM).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_pmos` (vinp = non-inverting, vinn = inverting).
- Break the loop at vout -> vinn with a 0 V probe source (`vprobe vfb vout dc 0 ac 1`) and `.lstb mode=single vsource=vprobe`.
- Both `.meas lstb pm_deg_lis phase_margin` and `.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1` work in this HSPICE.

**Working testbench:** `tb_stb.sp` in `knowledge/golden_da/11_DA_PMOS/`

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
- PM 88.9 deg, follower loop gain 38.26 dB at 10 Hz, UGF 46.4 MHz

**Pitfalls an LLM would hit**
- lstb(ph) is already the phase margin at the unity crossing: do not add 180.
- The follower loop gain differs from the open-loop Ad because the output sits at VCM, not at the balanced level.
- The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.
- The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.
