# Card `op` (03_TSO, analysis_id `op`)

**Purpose:** unity-gain follower DC operating point at VCM=0.4 V; all 8 devices saturated

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** Ibias=20 uA sunk from the ibias pin to vss; follower; .op; require all devices Saturation. Devices that must be saturated: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `vout_v` = 0.400016 V   (`.meas dc vout_v find v(vout) at=0.4`)
- `vtail_v` = 0.842035 V   (`.meas dc vtail_v find v(xota.tail) at=0.4`)
- `vn1_v` = 0.441736 V   (`.meas dc vn1_v find v(xota.n1) at=0.4`)
- `itot_a` = 0.000141375 A   (`.meas dc itot_a find par('-i(vdd)') at=0.4`)

**Pitfalls (LLM-style mistakes):** Putting the Ibias source to the wrong pin (it must pull current OUT of the m8 diode node); VCM above ~0.6 V pushes the tail m5 into triode.

**Deck:** `tb_op.sp` (this folder). All values come from `runs/tb_op/result.json`.
