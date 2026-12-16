# op

**Purpose:** operating point (VCM=0.75 V) + devices saturated.

**Setup rules**
- X line follows pin order: `xota vdd vss vinn vinp vout fco_sedra`.
- Close the loop at DC with `lfb vout vinn 1g` (unity follower; L is a short at DC) so Vout settles at VCM without offset-induced saturation.
- VCM must lie inside ICMR (0.58-1.55 V sat. criterion): 0.6 V would put the tail Q11 at the triode edge.
- All of mq1..mq11 must be Saturation (`--expect-sat xota.mq1,...`). Element names must start with `m` (HSPICE: `q*` = BJT).

**Working testbench:** `tb_op.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.op
.dc vcm 0.75 0.75 0.1
.meas dc vout_v find v(vout) at=0.75
.meas dc vos_v param='vout_v-0.75'
```

**Expected (golden)**
- vout = 0.7499 V, Vos = -0.144 mV, Vgs1 = 0.523 V

**Pitfalls an LLM would hit**
- `.meas ... at=0` on a `.op`-only deck fails: add a degenerate `.dc` for dc measures.
- A 2-pin `lfb` of 1 kH (instead of huge) is fine for .op but not for ac.
