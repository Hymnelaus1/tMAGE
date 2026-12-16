# Card `noise` (03_TSO, analysis_id `noise`)

**Purpose:** input-referred noise density (spot) and 1 Hz-100 kHz integral

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** DC-servo open loop; .noise v(vout) vin; input-referred = onoise/gain = inoise. Devices that must be saturated: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `vn_in_1hz_v_rthz` = 8.76136e-06 V/rtHz   (`.meas ac vn_in_1hz_v_rthz find par('inoise') at=1`)
- `vn_in_100hz_v_rthz` = 8.76258e-07 V/rtHz   (`.meas ac vn_in_100hz_v_rthz find par('inoise') at=100`)
- `vn_in_1khz_v_rthz` = 2.77446e-07 V/rtHz   (`.meas ac vn_in_1khz_v_rthz find par('inoise') at=1k`)
- `vn_in_10khz_v_rthz` = 8.88308e-08 V/rtHz   (`.meas ac vn_in_10khz_v_rthz find par('inoise') at=10k`)
- `vn_in_100khz_v_rthz` = 3.13432e-08 V/rtHz   (`.meas ac vn_in_100khz_v_rthz find par('inoise') at=100k`)
- `vint2_v2` = 9.07179e-10    (`.meas ac vint2_v2 integ par('inoise*inoise') from=1 to=100k`)
- `vn_in_int_vrms` = 3.01194e-05 Vrms   (`.meas ac vn_in_int_vrms param='sqrt(vint2_v2)'`)
- `vint2_1_10k` = 7.10708e-10    (`.meas ac vint2_1_10k integ par('inoise*inoise') from=1 to=10k`)
- `vn_in_int_10k_vrms` = 2.66591e-05 Vrms   (`.meas ac vn_in_int_10k_vrms param='sqrt(vint2_1_10k)'`)

**Pitfalls (LLM-style mistakes):** HSPICE has no .meas noise; use .meas ac ... par(inoise); integrate inoise^2, then sqrt.

**Deck:** `tb_noise.sp` (this folder). All values come from `runs/tb_noise/result.json`.
