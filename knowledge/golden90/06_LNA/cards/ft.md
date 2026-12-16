# ft

**Purpose:** transit frequency of M1 (supports book check).

**Setup rules**
- Gate driven by 1 uA ac current through a large L for DC bias (`lg g0 g 1g`), drain at ac ground (0 V source), measure |i(vd)| = 1 uA crossing (Razavi Fig 11.27).

**Working testbench:** `tb_ft.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 40 1g 300g
.meas ac ft_hz when im(vd)=1u
```

**Expected (golden)**
- fT 63.3 GHz

**Pitfalls an LLM would hit**
- `im(vd)` is the ac current magnitude; `abs(i(vd))` is not accepted in `.meas`.
