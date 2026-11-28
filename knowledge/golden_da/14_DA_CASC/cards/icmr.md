# icmr

**Purpose:** Input common-mode range: the VCM interval over which every device stays saturated; its midpoint is the golden VCM.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- Per-VCM `.op` (one deck, `.alter`) with vid = 0: ICMR = VCM range where every MOSFET is Saturation and |Vds| >= |Vdsat| (10 mV grid, 0-1.2 V).
- `tb_icmr.sp` plots Ad versus VCM (gain-based, for information); the region criterion decides.
- A second sweep with the unity follower gives the follower saturation range used to pick the slew step.

**Working testbench:** `tb_icmr.sp / tools/sweep_icmr.py` in `knowledge/golden_da/14_DA_CASC/`

**Analysis + .meas pattern**
```
.ac dec 1 10 10 sweep vcmp 0.0 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
```

**Expected (golden)**
- ICMR 0.6-0.98 V, midpoint -> VCM 0.79 V; follower saturation range 0.64-0.88 V

**Pitfalls an LLM would hit**
- Taking the VCM of maximum gain: gain alone is not the ICMR criterion.
- Taking VCM = VDD/2 by habit.
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
