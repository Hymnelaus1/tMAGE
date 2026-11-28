# Card `gate_leak` (10_BIO, analysis_id `op`)

**Purpose:** finding F9: DC gate leakage of the frozen TSO input m2 vs VCM (2.2 pA at 0.4 V)

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** follower with swept vin, i(vin) read. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `ileak_040_a` = 2.18447e-12 A   (`.meas dc ileak_040_a find i(vin) at=0.4`)
- `ileak_035_a` = 2.34279e-12 A   (`.meas dc ileak_035_a find i(vin) at=0.35`)
- `ileak_045_a` = 2.05058e-12 A   (`.meas dc ileak_045_a find i(vin) at=0.45`)
- `ileak_010_a` = 4.13142e-12 A   (`.meas dc ileak_010_a find i(vin) at=0.1`)
- `ileak_070_a` = 9.29035e-13 A   (`.meas dc ileak_070_a find i(vin) at=0.7`)
- `gleak_s` = 2.92211e-12 s   (`.meas dc gleak_s param='(ileak_035_a-ileak_045_a)/0.1'`)

**Pitfalls (LLM-style mistakes):** Ignoring leakage: TOhm pseudo-resistors then bias the OTA input at ~0.75 V (outside ICMR).

**Deck:** `tb_gate_leak.sp` (this folder); values from `runs/tb_gate_leak/result.json`.
