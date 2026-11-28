# psrr

**Purpose:** Gain from the positive supply and PSRR+ (PSRR = Ad - Avdd in dB).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_pmos` (vinp = non-inverting, vinn = inverting).
- Twin DUT in ONE deck: xi0 sits on a supply node `vddn` with AC 1 (inputs DC at VCM), xi1 on the quiet supply `vdd` is differentially driven for Ad.
- Only the positive supply is ripple-tested.

**Working testbench:** `tb_psrr.sp` in `knowledge/golden_da/11_DA_PMOS/`

**Analysis + .meas pattern**
```
.op
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout2) at=10
.meas ac avdd_10hz_db find vdb(vout) at=10
.meas ac avdd_1khz_db find vdb(vout) at=1k
.meas ac avdd_1mhz_db find vdb(vout) at=1meg
.meas ac ad_1khz_db find vdb(vout2) at=1k
.meas ac ad_1mhz_db find vdb(vout2) at=1meg
.meas ac psrr_10hz_db param='ad_db-avdd_10hz_db'
.meas ac psrr_1khz_db param='ad_1khz_db-avdd_1khz_db'
.meas ac psrr_1mhz_db param='ad_1mhz_db-avdd_1mhz_db'
```

**Expected (golden)**
- Avdd(10 Hz) -0.06 dB, PSRR+(10 Hz) 37.60 dB (1 MHz 37.59 dB)

**Pitfalls an LLM would hit**
- Putting the AC source in series with VDD of both DUTs (the Ad reference then also carries ripple).
- Quoting PSRR as the negative of Avdd instead of Ad - Avdd.
- The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.
- The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.
