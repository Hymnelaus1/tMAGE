# Card `cmrr` (10_BIO, analysis_id `cmrr`)

**Purpose:** CMRR at 50 Hz, 60 Hz, 1 kHz: symmetric (mis=0, unrealistic) and 1 % C1 mismatch (realistic) variants

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** three copies: differential drive, CM drive (mis=0), CM drive (mis=0.01), each with its own Ibias. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xd.xota.m1,xd.xota.m2,xd.xota.m3,xd.xota.m4,xd.xota.m5,xd.xota.m6,xd.xota.m7,xd.xota.m8,xc0.xota.m1,xc0.xota.m2,xc0.xota.m3,xc0.xota.m4,xc0....`.

**Working .meas pattern / golden values:**
- `ad_50hz_db` = 39.864 dB   (`.meas ac ad_50hz_db find vdb(vod) at=50`)
- `ad_60hz_db` = 39.8654 dB   (`.meas ac ad_60hz_db find vdb(vod) at=60`)
- `ad_1khz_db` = 39.8686 dB   (`.meas ac ad_1khz_db find vdb(vod) at=1k`)
- `acm_sym_50hz_db` = -53.3022 dB   (`.meas ac acm_sym_50hz_db find vdb(voc0) at=50`)
- `acm_sym_60hz_db` = -53.3021 dB   (`.meas ac acm_sym_60hz_db find vdb(voc0) at=60`)
- `acm_sym_1khz_db` = -53.2967 dB   (`.meas ac acm_sym_1khz_db find vdb(voc0) at=1k`)
- `acm_mis_50hz_db` = -37.446 dB   (`.meas ac acm_mis_50hz_db find vdb(voc1) at=50`)
- `acm_mis_60hz_db` = -37.4481 dB   (`.meas ac acm_mis_60hz_db find vdb(voc1) at=60`)
- `acm_mis_1khz_db` = -37.4525 dB   (`.meas ac acm_mis_1khz_db find vdb(voc1) at=1k`)
- `cmrr_sym_50hz_db` = 93.1662 dB   (`.meas ac cmrr_sym_50hz_db param='ad_50hz_db-acm_sym_50hz_db'`)

**Pitfalls (LLM-style mistakes):** Reporting only the symmetric number (93 dB) hides that capacitor mismatch limits CMRR to ~77 dB; the CM Cin must exclude the bootstrapped Cgs.

**Deck:** `tb_cmrr.sp` (this folder); values from `runs/tb_cmrr/result.json`.
