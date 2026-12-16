# stb

**Purpose:** Unity-gain follower stability with .lstb (primary PM).

**Setup rules**
- vprobe between vout and vinn (the loop break), AC 1 on the probe, `.lstb mode=single vsource=vprobe`
- lstb(db)/lstb(ph) can be measured with .meas ac and par('lstb(ph)')

**Working testbench:** `tb_stb.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 10 10g
.lstb mode=single vsource=vprobe
.meas ac loopgain_10hz_db find par('lstb(db)') at=10
.meas ac ugf_hz when par('lstb(db)')=0 cross=1
.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1
```

**Expected (golden)**
- loop gain 29.76 dB at 10 Hz (lower than open-loop 36.5 because Vout=0.9 V reduces ro4), UGF 143.8 MHz, PM 87.77 deg

**Pitfalls an LLM would hit**
- Open-loop Ad at balanced Vout is NOT the follower loop gain.
- Both meas forms work in HSPICE X-2025.06: `.meas lstb <name> phase_margin|unity_gain_freq|gain_margin` (e.g. `.meas lstb pm_deg phase_margin`) and `.meas ac ... par('lstb(db)')` / `par('lstb(ph)')`.
