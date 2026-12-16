# op

**Purpose:** DC operating point.

**Setup rules**
- X line follows pin order: `xlna vdd vss rfin rfout lna_cs_casc`; RF ports are DC-blocked inside the DUT, terminate them with 50 ohm to ground for .op.
- M1,M2,M3 must be Saturation. Mirror: Id1 = 20 x 330 uA x (1 + CLM correction) = 8.1 mA (not 6.6 mA).

**Working testbench:** `tb_op.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.op
.dc vdd 1.2 1.2 0.1
.meas dc vg1_v find v(xlna.g1) at=1.2
```

**Expected (golden)**
- Vg1 0.396 V, Vd1 0.662 V, Id1 8.11 mA, gm1 119 mS, Cgs1 210 fF

**Pitfalls an LLM would hit**
- Hierarchical node names for a .meas: `v(xlna.g1)`.
