# p1db

**Purpose:** 1 dB compression (single tone).

**Setup rules**
- 12 LNA instances in one deck driven at -40...-10 dBm available power: Vs_pk = sqrt(8*50*Pavs), source resistor 50 ohm, load 50 ohm.
- Fundamental amplitude from `.meas integ` of v*sin and v*cos over 24 whole cycles; G = 20 log(2A/Vs_pk) (same as S21).
- `.option accurate=1 reltol=1e-5` and `.tran 1p` are required: default tolerances give 19.2 dB instead of 19.8 dB.
- P1dB found by linear interpolation of the 12 gain points (script).

**Working testbench:** `tb_p1db.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.option accurate=1 reltol=1e-5
.tran 1p 30n
.meas tran is0_v integ par('v(out0)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a0_v param='2/10n*sqrt(is0_v*is0_v+ic0_v*ic0_v)'
```

**Expected (golden)**
- small-signal 19.80 dB, P1dB(in) -13.4 dBm, P1dB(out) 5.3 dBm

**Pitfalls an LLM would hit**
- HB (.hb with sin source) returned zero output in this setup and was not used.
- IIP3 (two-tone) was not done.
