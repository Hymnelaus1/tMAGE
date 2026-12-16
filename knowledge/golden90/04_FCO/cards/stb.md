# stb

**Purpose:** unity-gain follower stability (primary PM).

**Setup rules**
- Follower: `vbrk vout vinn 0` (0 V source in the loop), AC 1 on vinp, `.lstb mode=single vsource=vbrk` after `.ac`.
- `.meas lstb pm_deg phase_margin`, `ugf_hz unity_gain_freq`, `gm_db gain_margin` (these three names work in HSPICE X-2025.06).

**Working testbench:** `tb_stb.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 1k 10g
.lstb mode=single vsource=vbrk
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
.meas lstb gm_db gain_margin
```

**Expected (golden)**
- PM 80.24 deg, UGF 114.5 MHz, GM 27.0 dB

**Pitfalls an LLM would hit**
- Agrees with the open-loop PM within 0.15 deg here because the feedback network is a wire (no loading).
