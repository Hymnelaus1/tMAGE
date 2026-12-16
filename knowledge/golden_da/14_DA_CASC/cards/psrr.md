# psrr

**Purpose:** Gain from the positive supply and PSRR+ (PSRR = Ad - Avdd in dB).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- Twin DUT in ONE deck: xi0 sits on a supply node `vddn` with AC 1 (inputs DC at VCM), xi1 on the quiet supply `vdd` is differentially driven for Ad.
- Only the positive supply is ripple-tested.
- Both DUTs are closed at DC by the 1 G servo.

**Working testbench:** `tb_psrr.sp` in `knowledge/golden_da/14_DA_CASC/`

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
- Avdd(10 Hz) -1.51 dB, PSRR+(10 Hz) 67.82 dB (1 MHz 60.39 dB)

**Pitfalls an LLM would hit**
- Putting the AC source in series with VDD of both DUTs (the Ad reference then also carries ripple).
- Quoting PSRR as the negative of Avdd instead of Ad - Avdd.
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
