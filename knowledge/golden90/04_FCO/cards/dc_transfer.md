# dc_transfer

**Purpose:** ICMR and output swing.

**Setup rules**
- Three DUTs in one .dc sweep (vsw 0-1.8 V): (A) follower; (B) inverting gain -1 with inputs pinned at 0.75 V -> output swing; (C) inverting amp with output held at 0.6 V while vc is swept -> ICMR with the output fixed.
- Resistors 2 MOhm: 100 kOhm loads the 1.6 MOhm output (gain error 3 %), 20 MOhm gives 10 mV offset (gate leakage of BSIM4).
- ICMR (book) = saturation criterion via `lv10(xc.mq11)` (Vdsat) and `lv10(xc.mq1)`; the 5 mV output-error criterion gives a wider range.
- Do not use a `.meas` expression that references another `.meas` result (not yet known during the sweep): use E-source error nodes.

**Working testbench:** `tb_dc_transfer.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.meas dc icmr_sat_lo_v when par('v(xc.ns)-lv10(xc.mq11)')=0 rise=1
.meas dc icmr_sat_hi_v when par('v(xc.n1)-v(xc.ns)-lv10(xc.mq1)')=0 fall=1
.meas dc vsw_at_vomax_v when v(ei)=-0.005 rise=1
```

**Expected (golden)**
- ICMR sat 0.580-1.547 V; ICMR (5 mV) 0.366-1.311 V; swing 0.171-0.970 V

**Pitfalls an LLM would hit**
- A follower sweep alone mixes ICMR and swing (0.346-1.005 V).
