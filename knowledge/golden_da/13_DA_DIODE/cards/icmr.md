# icmr

**Purpose:** Input common-mode range: the VCM interval over which every device stays saturated; its midpoint is the golden VCM.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_diode` (vinp = non-inverting, vinn = inverting).
- Per-VCM `.op` (one deck, `.alter`) with vid = 0: ICMR = VCM range where every MOSFET is Saturation and |Vds| >= |Vdsat| (10 mV grid, 0-1.2 V).
- `tb_icmr.sp` plots Ad versus VCM (gain-based, for information); the region criterion decides.
- A second sweep with the unity follower gives the follower saturation range used to pick the slew step.

**Working testbench:** `tb_icmr.sp / tools/sweep_icmr.py` in `knowledge/golden_da/13_DA_DIODE/`

**Analysis + .meas pattern**
```
.ac dec 1 10 10 sweep vcmp 0.0 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
```

**Expected (golden)**
- ICMR 0.6-0.96 V, midpoint -> VCM 0.78 V; follower saturation range 0.62-0.78 V

**Pitfalls an LLM would hit**
- Taking the VCM of maximum gain: gain alone is not the ICMR criterion.
- Taking VCM = VDD/2 by habit.
- The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.
- The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.
