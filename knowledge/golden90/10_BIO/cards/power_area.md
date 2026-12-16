# Card `power_area` (10_BIO, analysis_id `power_area`)

**Purpose:** quiescent supply current / power; gate area of active devices

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** Itot includes Ibias. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xb.xota.m1,xb.xota.m2,xb.xota.m3,xb.xota.m4,xb.xota.m5,xb.xota.m6,xb.xota.m7,xb.xota.m8`.

**Working .meas pattern / golden values:**
- `itot_a` = 0.000141371 A   (`.meas dc itot_a find par('-i(vdd)') at=0.4`)
- `ptot_w` = 0.000169646 W   (`.meas dc ptot_w find par('-i(vdd)*1.2') at=0.4`)
- `area_um2` = 70.4    (`.meas dc area_um2 param='gate_area_um2'`)

**Pitfalls (LLM-style mistakes):** Forgetting that C1/C2 area (40 pF) dominates the die in a real layout; area here counts only gate area.

**Deck:** `tb_power_area.sp` (this folder); values from `runs/tb_power_area/result.json`.
