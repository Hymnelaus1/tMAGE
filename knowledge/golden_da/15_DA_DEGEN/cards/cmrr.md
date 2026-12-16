# cmrr

**Purpose:** Common-mode gain and CMRR (CMRR = Ad - Acm in dB).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- Twin DUT in ONE deck: xi0 = common-mode drive (AC 1 on both inputs, in phase), xi1 = differential drive (+-0.5 V) with an identical DUT and load.
- The two DUTs share the bias sources, so their operating points are identical.

**Working testbench:** `tb_cmrr.sp` in `knowledge/golden_da/15_DA_DEGEN/`

**Analysis + .meas pattern**
```
.op
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout2) at=10
.meas ac acm_10hz_db find vdb(vout) at=10
.meas ac acm_1khz_db find vdb(vout) at=1k
.meas ac acm_1mhz_db find vdb(vout) at=1meg
.meas ac ad_1khz_db find vdb(vout2) at=1k
.meas ac ad_1mhz_db find vdb(vout2) at=1meg
.meas ac cmrr_10hz_db param='ad_db-acm_10hz_db'
.meas ac cmrr_1khz_db param='ad_1khz_db-acm_1khz_db'
.meas ac cmrr_1mhz_db param='ad_1mhz_db-acm_1mhz_db'
```

**Expected (golden)**
- Acm(10 Hz) -41.75 dB, CMRR(10 Hz) 74.36 dB (1 kHz 74.36 dB, 1 MHz 74.30 dB)

**Pitfalls an LLM would hit**
- Measuring Ad and Acm in two runs with different operating points.
- Using AC 1 V on one input only for Acm (that is Ad/2 + Acm-like mixed).
- Quoting CMRR as a ratio when a dB number is expected (and the opposite).
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
