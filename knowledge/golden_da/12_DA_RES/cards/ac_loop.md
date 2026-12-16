# ac_loop

**Purpose:** Differential gain Ad, 3 dB bandwidth, unity-gain frequency and open-loop phase margin.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_res` (vinp = non-inverting, vinn = inverting).
- vinp AC +0.5 and vinn AC -0.5 (1 V differential) so vdb(vout) = Ad directly.
- No servo is needed: the operating point is the balanced point set by the load (vid = 0 DC). `tb_ac_loop_alt.sp` gives the same measurement at the servo point for comparison.
- Measure Ad at 10 Hz.

**Working testbench:** `tb_ac_loop.sp (+ tb_ac_loop_alt.sp)` in `knowledge/golden_da/12_DA_RES/`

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
- Ad 9.56 dB (3.005 V/V) at the balanced point (vid = 0 DC, no servo); the same Ad at the other operating point: 9.24 dB (finding G2)
- BW_3dB 12.4 MHz, UGF 35.2 MHz, open-loop PM 109.4 deg (primary PM is tb_stb: 109.9 deg)

**Pitfalls an LLM would hit**
- HSPICE prints 1e6 as `x`; parsers must decode it.
- PM = 180 + vp(vout) at the 0 dB crossing; vp is referred to the differential input and starts at 0 deg.
- The 0 dB crossing needs `cross=1` and `when vdb(vout)=0`.
- AC 1 on a single input gives the same Ad; AC 1 on both inputs in phase gives Acm instead.
- Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.
- The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.
- CMRR with one drain is only gm*Rss (Sedra Eq 9.90); resistor loads give no mirror cancellation, so do not expect the 5T value.
- Supply gain is 0 dB: the loads hang on VDD, so PSRR+ equals Ad.
