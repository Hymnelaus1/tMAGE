# Card `psrr` (03_TSO, analysis_id `psrr`)

**Purpose:** PSRR+ and PSRR- from three open-loop copies (signal / ripple on VDD / ripple on VSS)

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** ripple source in series with the supply of a separate copy, input DC only; Ibias referenced to the local VSS rail. Devices that must be saturated: `xd.m1,xd.m2,xd.m3,xd.m4,xd.m5,xd.m6,xd.m7,xd.m8,xp.m1,xp.m2,xp.m3,xp.m4,xp.m5,xp.m6,xp.m7,xp.m8,xn.m1,xn.m2,xn.m3,xn.m4,xn.m5,xn.m6,xn.m7,xn.m8`.

**Working .meas pattern / golden values:**
- `ad_db` = 84.9752 dB   (`.meas ac ad_db find vdb(vod) at=100`)
- `avdd_100_db` = -11.6088 dB   (`.meas ac avdd_100_db find vdb(vop) at=100`)
- `avss_100_db` = -0.944983 dB   (`.meas ac avss_100_db find vdb(von) at=100`)
- `psrr_p_100hz_db` = 96.584 dB   (`.meas ac psrr_p_100hz_db param='ad_db-avdd_100_db'`)
- `psrr_n_100hz_db` = 85.9202 dB   (`.meas ac psrr_n_100hz_db param='ad_db-avss_100_db'`)
- `ad_1k_db` = 84.2639 dB   (`.meas ac ad_1k_db find vdb(vod) at=1k`)
- `avdd_1k_db` = -12.32 dB   (`.meas ac avdd_1k_db find vdb(vop) at=1k`)
- `avss_1k_db` = -0.795298 dB   (`.meas ac avss_1k_db find vdb(von) at=1k`)
- `psrr_p_1khz_db` = 96.5839 dB   (`.meas ac psrr_p_1khz_db param='ad_1k_db-avdd_1k_db'`)
- `psrr_n_1khz_db` = 85.0592 dB   (`.meas ac psrr_n_1khz_db param='ad_1k_db-avss_1k_db'`)

**Pitfalls (LLM-style mistakes):** Referencing the ripple to the output of a closed-loop follower (gain 1) instead of dividing Ad by A_supply; forgetting that Ibias must follow VSS or the diode bias shifts.

**Deck:** `tb_psrr.sp` (this folder). All values come from `runs/tb_psrr/result.json`.
