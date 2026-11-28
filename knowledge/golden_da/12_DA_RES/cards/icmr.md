# icmr

**Purpose:** Input common-mode range: the VCM interval over which every device stays saturated; its midpoint is the golden VCM.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_res` (vinp = non-inverting, vinn = inverting).
- Per-VCM `.op` (one deck, `.alter`) with vid = 0: ICMR = VCM range where every MOSFET is Saturation and |Vds| >= |Vdsat| (10 mV grid, 0-1.2 V).
- `tb_icmr.sp` plots Ad versus VCM (gain-based, for information); the region criterion decides.
- A second sweep with the unity follower gives the follower saturation range used to pick the slew step.

**Working testbench:** `tb_icmr.sp / tools/sweep_icmr.py` in `knowledge/golden_da/12_DA_RES/`

**Analysis + .meas pattern**
```
.ac dec 1 10 10 sweep vcmp 0.0 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
```

**Expected (golden)**
- ICMR 0.6-1.2 V, midpoint -> VCM 0.9 V; follower saturation range 0.56-1.04 V

**Pitfalls an LLM would hit**
- Taking the VCM of maximum gain: gain alone is not the ICMR criterion.
- Taking VCM = VDD/2 by habit.
- Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.
- The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.
