# icmr

**Purpose:** ICMR: Ad versus VCM; saturation-region limits come from per-VCM .op (sweep_icmr.py).

**Setup rules**
- sweep a .param VCM with .ac ... sweep, 10 mV steps
- report region of ALL five devices, not only gain

**Working testbench:** `tb_icmr.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 1 10 10 sweep vcmp 0.3 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
```

**Expected (golden)**
- all-saturated range 0.65 .. 1.15 V (10 mV grid), midpoint 0.90 V; Ad peaks ~40 dB near VCM 0.4 V where the tail is already triode - gain alone is NOT the ICMR criterion

**Pitfalls an LLM would hit**
- Taking the VCM of maximum gain (0.4 V): tail is Linear there.
- Using VCM = VDD/2 = 0.6 V by habit.
