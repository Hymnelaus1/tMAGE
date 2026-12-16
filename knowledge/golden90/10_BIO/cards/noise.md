# Card `noise` (10_BIO, analysis_id `noise`)

**Purpose:** differential input-referred noise: spot 10 Hz-10 kHz, 1 Hz-10 kHz integral, NEF

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** vid source with two E sources (+-0.5) so inoise is per volt of Vid; NEF from the supply current. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xb.xota.m1,xb.xota.m2,xb.xota.m3,xb.xota.m4,xb.xota.m5,xb.xota.m6,xb.xota.m7,xb.xota.m8`.

**Working .meas pattern / golden values:**
- `itot_a` = 0.000141371 A   (`.meas dc itot_a find par('-i(vdd)') at=0.4`)
- `vn_in_10hz_v_rthz` = 2.97462e-06 V/rtHz   (`.meas ac vn_in_10hz_v_rthz find par('inoise') at=10`)
- `vn_in_100hz_v_rthz` = 8.94797e-07 V/rtHz   (`.meas ac vn_in_100hz_v_rthz find par('inoise') at=100`)
- `vn_in_1khz_v_rthz` = 2.81821e-07 V/rtHz   (`.meas ac vn_in_1khz_v_rthz find par('inoise') at=1k`)
- `vn_in_10khz_v_rthz` = 9.01839e-08 V/rtHz   (`.meas ac vn_in_10khz_v_rthz find par('inoise') at=10k`)
- `vint2_v2` = 8.27472e-10    (`.meas ac vint2_v2 integ par('inoise*inoise') from=1 to=10k`)
- `vn_in_int_vrms` = 2.87658e-05 Vrms   (`.meas ac vn_in_int_vrms param='sqrt(vint2_v2)'`)
- `nef` = 132.286    (`.meas ac nef param='vn_in_int_vrms*sqrt(2*itot_a/(3.14159265*ut*4*kt*bw))'`)

**Pitfalls (LLM-style mistakes):** HSPICE has no .meas noise (use .meas ac par(inoise)); NEF uses total supply current incl. Ibias and the band 1 Hz-10 kHz.

**Deck:** `tb_noise.sp` (this folder); values from `runs/tb_noise/result.json`.
