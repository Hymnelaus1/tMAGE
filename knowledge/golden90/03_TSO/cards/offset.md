# Card `offset` (03_TSO, analysis_id `offset`)

**Purpose:** follower systematic offset Vos = Vout - Vin at VCM

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** DC only; Vos = v(vout) - v(vin) in unity-gain feedback (A0 = 20000: error ~ Vos). Devices that must be saturated: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `vos_v` = 1.55291e-05 V   (`.meas dc vos_v find par('v(vout)-v(vin)') at=0.4`)
- `vn1_v` = 0.441736 V   (`.meas dc vn1_v find v(xota.n1) at=0.4`)
- `vd1_v` = 0.440221 V   (`.meas dc vd1_v find v(xota.d1) at=0.4`)
- `i6_a` = 0.000141375 A   (`.meas dc i6_a find par('-i(vdd)') at=0.4`)

**Pitfalls (LLM-style mistakes):** Using an open-loop sweep with A=20000 where the offset is below the sweep resolution.

**Deck:** `tb_offset.sp` (this folder). All values come from `runs/tb_offset/result.json`.
