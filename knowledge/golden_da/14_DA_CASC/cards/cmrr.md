# cmrr

**Purpose:** Common-mode gain and CMRR (CMRR = Ad - Acm in dB).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- Twin DUT in ONE deck: xi0 = common-mode drive (AC 1 on both inputs, in phase), xi1 = differential drive (+-0.5 V) with an identical DUT and load.
- The two DUTs share the bias sources, so their operating points are identical.
- Both DUTs are closed at DC by their own 1 G servo; the AC drive is injected through the 1 G capacitor (cm for xi0, vacn2 for xi1).

**Working testbench:** `tb_cmrr.sp` in `knowledge/golden_da/14_DA_CASC/`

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
- Acm(10 Hz) -32.82 dB, CMRR(10 Hz) 99.12 dB (1 kHz 99.12 dB, 1 MHz 86.52 dB)

**Pitfalls an LLM would hit**
- Measuring Ad and Acm in two runs with different operating points.
- Using AC 1 V on one input only for Acm (that is Ad/2 + Acm-like mixed).
- Quoting CMRR as a ratio when a dB number is expected (and the opposite).
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
