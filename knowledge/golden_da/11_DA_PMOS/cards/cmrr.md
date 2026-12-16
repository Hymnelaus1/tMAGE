# cmrr

**Purpose:** Common-mode gain and CMRR (CMRR = Ad - Acm in dB).

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_pmos` (vinp = non-inverting, vinn = inverting).
- Twin DUT in ONE deck: xi0 = common-mode drive (AC 1 on both inputs, in phase), xi1 = differential drive (+-0.5 V) with an identical DUT and load.
- The two DUTs share the bias sources, so their operating points are identical.

**Working testbench:** `tb_cmrr.sp` in `knowledge/golden_da/11_DA_PMOS/`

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
- Acm(10 Hz) -42.47 dB, CMRR(10 Hz) 80.01 dB (1 kHz 80.01 dB, 1 MHz 80.00 dB)

**Pitfalls an LLM would hit**
- Measuring Ad and Acm in two runs with different operating points.
- Using AC 1 V on one input only for Acm (that is Ad/2 + Acm-like mixed).
- Quoting CMRR as a ratio when a dB number is expected (and the opposite).
- The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.
- The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.
