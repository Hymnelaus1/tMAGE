# ac_loop

**Purpose:** Differential gain Ad, 3 dB bandwidth, unity-gain frequency and open-loop phase margin.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_diode` (vinp = non-inverting, vinn = inverting).
- vinp AC +0.5 and vinn AC -0.5 (1 V differential) so vdb(vout) = Ad directly.
- No servo is needed: the operating point is the balanced point set by the load (vid = 0 DC). `tb_ac_loop_alt.sp` gives the same measurement at the servo point for comparison.
- Measure Ad at 10 Hz.

**Working testbench:** `tb_ac_loop.sp (+ tb_ac_loop_alt.sp)` in `knowledge/golden_da/13_DA_DIODE/`

**Analysis + .meas pattern**
```
.op
.ac dec 20 10 10g
.meas ac ad_db find vdb(vout) at=10
.meas ac ad_v_v find par('vm(vout)/vm(vinp,vinn)') at=10
.meas ac bw3db_hz when vdb(vout)='ad_db-3.0103' cross=1
.meas ac ugf_hz when vdb(vout)=0 cross=1
.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 cross=1
.meas ac pm_deg param='180+phase_ugf_deg'
.meas ac gbw_hz param='ad_v_v*bw3db_hz'
```

**Expected (golden)**
- Ad 4.50 dB (1.678 V/V) at the balanced point (vid = 0 DC, no servo); the same Ad at the other operating point: 4.36 dB (finding G2)
- BW_3dB 21.8 MHz, UGF 29.4 MHz, open-loop PM 126.5 deg (primary PM is tb_stb: 125.6 deg)

**Pitfalls an LLM would hit**
- HSPICE prints 1e6 as `x`; parsers must decode it.
- PM = 180 + vp(vout) at the 0 dB crossing; vp is referred to the differential input and starts at 0 deg.
- The 0 dB crossing needs `cross=1` and `when vdb(vout)=0`.
- AC 1 on a single input gives the same Ad; AC 1 on both inputs in phase gives Acm instead.
- The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.
- The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.
- Open-loop and follower operating points differ (Vout differs), but the gain stays within a fraction of a dB because the load is passive.
- Gain, bandwidth and UGF are all of the same order: UGF is close to the 3 dB frequency and the open-loop PM is above 90 deg.
