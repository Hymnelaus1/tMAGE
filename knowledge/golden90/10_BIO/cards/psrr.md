# Card `psrr` (10_BIO, analysis_id `psrr`)

**Purpose:** PSRR+ and PSRR- at 100 Hz, 1 kHz, 10 kHz

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** ripple 1 V ac on VDD (or VSS) of a separate copy, inputs held at VREF; PSRR = Ad(dB) - Asupply(dB). Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xd.xota.m1,xd.xota.m2,xd.xota.m3,xd.xota.m4,xd.xota.m5,xd.xota.m6,xd.xota.m7,xd.xota.m8,xp.xota.m1,xp.xota.m2,xp.xota.m3,xp.xota.m4,xp.xota....`.

**Working .meas pattern / golden values:**
- `ad_100hz_db` = 39.8675 dB   (`.meas ac ad_100hz_db find vdb(vod) at=100`)
- `avdd_100hz_db` = -56.2112 dB   (`.meas ac avdd_100hz_db find vdb(vop) at=100`)
- `avss_100hz_db` = -45.6345 dB   (`.meas ac avss_100hz_db find vdb(von) at=100`)
- `psrr_p_100hz_db` = 96.0787 dB   (`.meas ac psrr_p_100hz_db param='ad_100hz_db-avdd_100hz_db'`)
- `psrr_n_100hz_db` = 85.502 dB   (`.meas ac psrr_n_100hz_db param='ad_100hz_db-avss_100hz_db'`)
- `ad_1khz_db` = 39.8686 dB   (`.meas ac ad_1khz_db find vdb(vod) at=1k`)
- `avdd_1khz_db` = -56.21 dB   (`.meas ac avdd_1khz_db find vdb(vop) at=1k`)
- `avss_1khz_db` = -44.8241 dB   (`.meas ac avss_1khz_db find vdb(von) at=1k`)
- `psrr_p_1khz_db` = 96.0786 dB   (`.meas ac psrr_p_1khz_db param='ad_1khz_db-avdd_1khz_db'`)
- `psrr_n_1khz_db` = 84.6927 dB   (`.meas ac psrr_n_1khz_db param='ad_1khz_db-avss_1khz_db'`)

**Pitfalls (LLM-style mistakes):** Letting VREF or Ibias ripple with the supply (they are ideal references here).

**Deck:** `tb_psrr.sp` (this folder); values from `runs/tb_psrr/result.json`.
