# Card `bio_offset_tol` (10_BIO, analysis_id `bio_offset_tol`)

**Purpose:** +-300 mV electrode DC offset step with a 10 Hz differential test tone: clipping, recovery time, tone gain after recovery

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** tran 0-50 s; step at 25 s; tone gain by sin/cos synchronous detection; judged against a no-offset reference copy. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xdp.xota.m1,xdp.xota.m2,xdp.xota.m3,xdp.xota.m4,xdp.xota.m5,xdp.xota.m6,xdp.xota.m7,xdp.xota.m8,xdn.xota.m1,xdn.xota.m2,xdn.xota.m3,xdn.xota...`.

**Working .meas pattern / golden values:**
- `vmin_post_dp_v` = 0.378663 V   (`.meas tran vmin_post_dp_v min v(vodp) from=47 to=50`)
- `vmax_post_dp_v` = 0.425514 V   (`.meas tran vmax_post_dp_v max v(vodp) from=47 to=50`)
- `vmean_post_dp_v` = 0.400205 V   (`.meas tran vmean_post_dp_v avg v(vodp) from=47 to=50`)
- `vmin_step_dp_v` = 0.0070617 V   (`.meas tran vmin_step_dp_v min v(vodp) from=25 to=50`)
- `vmax_step_dp_v` = 0.425514 V   (`.meas tran vmax_step_dp_v max v(vodp) from=25 to=50`)
- `vmin_post_dn_v` = 0.378659 V   (`.meas tran vmin_post_dn_v min v(vodn) from=47 to=50`)
- `vmax_post_dn_v` = 0.425515 V   (`.meas tran vmax_post_dn_v max v(vodn) from=47 to=50`)
- `vmean_post_dn_v` = 0.4002 V   (`.meas tran vmean_post_dn_v avg v(vodn) from=47 to=50`)
- `vmin_step_dn_v` = 0.376589 V   (`.meas tran vmin_step_dn_v min v(vodn) from=25 to=50`)
- `vmax_step_dn_v` = 1.19996 V   (`.meas tran vmax_step_dn_v max v(vodn) from=25 to=50`)

**Pitfalls (LLM-style mistakes):** pk-pk is unusable (slow mV wobble of the TOhm nodes); an uninitialised short tran never reaches the true DC state; a 300 mV DIFFERENTIAL offset saturates the output (gain 100) - only recovery is tested.

**Deck:** `tb_bio_offset_tol.sp` (this folder); values from `runs/tb_bio_offset_tol/result.json`.
