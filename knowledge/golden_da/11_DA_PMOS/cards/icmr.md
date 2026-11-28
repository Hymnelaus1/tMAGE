# icmr

**Purpose:** Input common-mode range: the VCM interval over which every device stays saturated; its midpoint is the golden VCM.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_pmos` (vinp = non-inverting, vinn = inverting).
- Per-VCM `.op` (one deck, `.alter`) with vid = 0: ICMR = VCM range where every MOSFET is Saturation and |Vds| >= |Vdsat| (10 mV grid, 0-1.2 V).
- `tb_icmr.sp` plots Ad versus VCM (gain-based, for information); the region criterion decides.
- A second sweep with the unity follower gives the follower saturation range used to pick the slew step.

**Working testbench:** `tb_icmr.sp / tools/sweep_icmr.py` in `knowledge/golden_da/11_DA_PMOS/`

**Analysis + .meas pattern**
```
.ac dec 1 10 10 sweep vcmp 0.0 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
```

**Expected (golden)**
- ICMR 0.18-0.62 V, midpoint -> VCM 0.4 V; follower saturation range 0.18-0.62 V

**Pitfalls an LLM would hit**
- Taking the VCM of maximum gain: gain alone is not the ICMR criterion.
- Taking VCM = VDD/2 by habit.
- The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.
- The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.
