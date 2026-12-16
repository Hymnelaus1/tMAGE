# Card `bio_band` (10_BIO, analysis_id `bio_band`)

**Purpose:** differential frequency response 1 mHz-10 MHz: midband gain, HPF and LPF corners

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** balanced +-0.5 V ac on the electrodes (Vid = 1 V), outputs referenced to VREF. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xb.xota.m1,xb.xota.m2,xb.xota.m3,xb.xota.m4,xb.xota.m5,xb.xota.m6,xb.xota.m7,xb.xota.m8`.

**Working .meas pattern / golden values:**
- `gain_100hz_db` = 39.8675 dB   (`.meas ac gain_100hz_db find vdb(vout) at=100`)
- `gain_1khz_db` = 39.8686 dB   (`.meas ac gain_1khz_db find vdb(vout) at=1k`)
- `gain_10hz_db` = 39.7554 dB   (`.meas ac gain_10hz_db find vdb(vout) at=10`)
- `gain_1hz_db` = 34.256 dB   (`.meas ac gain_1hz_db find vdb(vout) at=1`)
- `fhp_hz` = 1.62904 Hz   (`.meas ac fhp_hz when vdb(vout)='gain_1khz_db-3.0103' rise=1`)
- `flp_hz` = 418691 Hz   (`.meas ac flp_hz when vdb(vout)='gain_1khz_db-3.0103' fall=1`)
- `gain_phase_1khz_deg` = 179.956 deg   (`.meas ac gain_phase_1khz_deg find vp(vout) at=1k`)

**Pitfalls (LLM-style mistakes):** Single-ended ac drive of one electrode gives the wrong gain (the other electrode path is non-inverting and different); define corners relative to the 1 kHz gain, not to the ideal 40 dB.

**Deck:** `tb_bio_band.sp` (this folder); values from `runs/tb_bio_band/result.json`.
