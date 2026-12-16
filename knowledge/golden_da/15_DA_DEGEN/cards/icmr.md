# icmr

**Purpose:** Input common-mode range: the VCM interval over which every device stays saturated; its midpoint is the golden VCM.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- Per-VCM `.op` (one deck, `.alter`) with vid = 0: ICMR = VCM range where every MOSFET is Saturation and |Vds| >= |Vdsat| (10 mV grid, 0-1.2 V).
- `tb_icmr.sp` plots Ad versus VCM (gain-based, for information); the region criterion decides.
- A second sweep with the unity follower gives the follower saturation range used to pick the slew step.

**Working testbench:** `tb_icmr.sp / tools/sweep_icmr.py` in `knowledge/golden_da/15_DA_DEGEN/`

**Analysis + .meas pattern**
```
.ac dec 1 10 10 sweep vcmp 0.0 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
```

**Expected (golden)**
- ICMR 0.71-1.2 V, midpoint -> VCM 0.96 V; follower saturation range 0.71-1.04 V

**Pitfalls an LLM would hit**
- Taking the VCM of maximum gain: gain alone is not the ICMR criterion.
- Taking VCM = VDD/2 by habit.
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
