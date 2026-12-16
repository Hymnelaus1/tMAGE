# Card `cmrr` (03_TSO, analysis_id `cmrr`)

**Purpose:** Ad and Acm from identical DC-servo copies (1 V AC), CMRR = Ad/Acm

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** one copy drives vinp only (Ad), the other drives vinp AND vinn (Acm); each copy has its own Ibias source. Devices that must be saturated: `xd.m1,xd.m2,xd.m3,xd.m4,xd.m5,xd.m6,xd.m7,xd.m8,xc.m1,xc.m2,xc.m3,xc.m4,xc.m5,xc.m6,xc.m7,xc.m8`.

**Working .meas pattern / golden values:**
- `ad_db` = 84.9752 dB   (`.meas ac ad_db find vdb(vod) at=100`)
- `acm_100_db` = -8.73157 dB   (`.meas ac acm_100_db find vdb(voc) at=100`)
- `cmrr_100hz_db` = 93.7068 dB   (`.meas ac cmrr_100hz_db param='ad_db-acm_100_db'`)
- `ad_1k_db` = 84.2639 dB   (`.meas ac ad_1k_db find vdb(vod) at=1k`)
- `acm_1k_db` = -9.44286 dB   (`.meas ac acm_1k_db find vdb(voc) at=1k`)
- `cmrr_1khz_db` = 93.7068 dB   (`.meas ac cmrr_1khz_db param='ad_1k_db-acm_1k_db'`)
- `ad_10_db` = 84.9829 dB   (`.meas ac ad_10_db find vdb(vod) at=10`)
- `acm_10_db` = -8.72374 dB   (`.meas ac acm_10_db find vdb(voc) at=10`)
- `cmrr_10hz_db` = 93.7067 dB   (`.meas ac cmrr_10hz_db param='ad_10_db-acm_10_db'`)
- `ad_100k_db` = 52.4261 dB   (`.meas ac ad_100k_db find vdb(vod) at=100k`)

**Pitfalls (LLM-style mistakes):** Sharing one Ibias source between copies halves the bias current (cost: wrong Ad); exciting 0.5 V instead of 1 V per input gives a 6 dB error; CMRR = Ad(dB) - Acm(dB), not their sum.

**Deck:** `tb_cmrr.sp` (this folder). All values come from `runs/tb_cmrr/result.json`.
