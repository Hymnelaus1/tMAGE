# noise

**Purpose:** Input-referred noise.

**Setup rules**
- .ac decade sweep AND `.noise v(vout) vinp 1`; vinp carries AC 1
- .meas must be `.meas ac ... find inoise at=...` (no `noise` meas type); avoid names starting with inoise_

**Working testbench:** `tb_noise.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 1 1g
.noise v(vout) vinp 1
.meas ac vn_in_1khz_v_rthz find inoise at=1k
.meas ac vn_in_100khz_v_rthz find inoise at=100k
.meas ac vn_in_10mhz_v_rthz find inoise at=10meg
.meas ac vn_out_1khz_v_rthz find onoise at=1k
.meas ac vn_sq_int_v2 integ par('inoise*inoise') from=1 to=100k
.meas ac vn_int_1_100khz_vrms param='sqrt(vn_sq_int_v2)'
```

**Expected (golden)**
- 1 kHz 409 nV/rtHz (flicker), 100 kHz 41.4 nV/rtHz, 10 MHz 7.75 nV/rtHz, 1 Hz-100 kHz integral 44.0 uVrms

**Pitfalls an LLM would hit**
- `.noise` with a `dec` sweep keyword is a syntax error in HSPICE.
- Integral uses 20 pt/dec trapezoid; refine the .ac grid for better accuracy.
- Books give no MOS noise formula (partial coverage).
