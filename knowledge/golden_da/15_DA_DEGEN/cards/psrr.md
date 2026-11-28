# psrr

**Purpose:** Gain from the positive supply and PSRR+ (PSRR = Ad - Avdd in dB).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- Twin DUT in ONE deck: xi0 sits on a supply node `vddn` with AC 1 (inputs DC at VCM), xi1 on the quiet supply `vdd` is differentially driven for Ad.
- Only the positive supply is ripple-tested.

**Working testbench:** `tb_psrr.sp` in `knowledge/golden_da/15_DA_DEGEN/`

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
- Avdd(10 Hz) -0.00 dB, PSRR+(10 Hz) 32.62 dB (1 MHz 32.61 dB)

**Pitfalls an LLM would hit**
- Putting the AC source in series with VDD of both DUTs (the Ad reference then also carries ripple).
- Quoting PSRR as the negative of Avdd instead of Ad - Avdd.
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
