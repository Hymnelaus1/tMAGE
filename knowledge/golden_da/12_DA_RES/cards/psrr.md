# psrr

**Purpose:** Gain from the positive supply and PSRR+ (PSRR = Ad - Avdd in dB).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_res` (vinp = non-inverting, vinn = inverting).
- Twin DUT in ONE deck: xi0 sits on a supply node `vddn` with AC 1 (inputs DC at VCM), xi1 on the quiet supply `vdd` is differentially driven for Ad.
- Only the positive supply is ripple-tested.

**Working testbench:** `tb_psrr.sp` in `knowledge/golden_da/12_DA_RES/`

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
- Avdd(10 Hz) -0.00 dB, PSRR+(10 Hz) 9.56 dB (1 MHz 9.56 dB)

**Pitfalls an LLM would hit**
- Putting the AC source in series with VDD of both DUTs (the Ad reference then also carries ripple).
- Quoting PSRR as the negative of Avdd instead of Ad - Avdd.
- Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.
- The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.
