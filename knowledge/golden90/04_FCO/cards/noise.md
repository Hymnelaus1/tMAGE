# noise

**Purpose:** input-referred noise.

**Setup rules**
- `.ac dec 20 1 100meg` then `.noise v(vout) vinp 20`; measure with `.meas ac x find inoise at=...` (`.meas noise` is invalid in HSPICE).
- Open loop with servo so inoise = onoise/|Ad|. Integral of PSD: `integ par('inoise*inoise')` then sqrt - integrating inoise itself is wrong.

**Working testbench:** `tb_noise.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 20 1 100meg
.noise v(vout) vinp 20
.meas ac inoise_1k_v_rthz find inoise at=1k
.meas ac inpsd_int_100k_v2 integ par('inoise*inoise') from=1 to=100k
.meas ac inoise_int_100k_vrms param='sqrt(inpsd_int_100k_v2)'
```

**Expected (golden)**
- 450 nV/rtHz @1 kHz, 46.4 nV/rtHz @100 kHz, 12.2 nV/rtHz @10 MHz, 48.4 uVrms (1 Hz-100 kHz)

**Pitfalls an LLM would hit**
- 1/f noise dominates up to ~1 MHz: a single thermal-noise formula will be 40x off at 1 kHz.
