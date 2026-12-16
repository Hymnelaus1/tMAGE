# Card `op` (10_BIO, analysis_id `op`)

**Purpose:** DC operating point, both electrodes and VREF at 0.4 V; all 8 OTA devices saturated, input nodes at VREF

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** electrodes tied to DC 0.4 V; ibias 20 uA sink. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xb.xota.m1,xb.xota.m2,xb.xota.m3,xb.xota.m4,xb.xota.m5,xb.xota.m6,xb.xota.m7,xb.xota.m8`.

**Working .meas pattern / golden values:**
- `vout_v` = 0.400316 V   (`.meas dc vout_v find v(vout) at=0.4`)
- `vninn_v` = 0.400878 V   (`.meas dc vninn_v find v(xb.ninn) at=0.4`)
- `vninp_v` = 0.400863 V   (`.meas dc vninp_v find v(xb.ninp) at=0.4`)
- `itot_a` = 0.000141371 A   (`.meas dc itot_a find par('-i(vdd)') at=0.4`)

**Pitfalls (LLM-style mistakes):** Using tight convergence options is mandatory: with default abstol/reltol HSPICE returns a wrong DC state for the TOhm input nodes (0.42 V instead of the true state).

**Deck:** `tb_op.sp` (this folder); values from `runs/tb_op/result.json`.
