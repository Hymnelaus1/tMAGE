# ac_loop

**Purpose:** Differential gain Ad, 3 dB bandwidth, unity-gain frequency and open-loop phase margin.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vdd vinn vinp vout vss da_degen` (vinp = non-inverting, vinn = inverting).
- vinp AC +0.5 and vinn AC -0.5 (1 V differential) so vdb(vout) = Ad directly.
- No servo is needed: the operating point is the balanced point set by the load (vid = 0 DC). `tb_ac_loop_alt.sp` gives the same measurement at the servo point for comparison.
- Measure Ad at 10 Hz.

**Working testbench:** `tb_ac_loop.sp (+ tb_ac_loop_alt.sp)` in `knowledge/golden_da/15_DA_DEGEN/`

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
- Ad 32.62 dB (42.74 V/V) at the balanced point (vid = 0 DC, no servo); the same Ad at the other operating point: 25.43 dB (finding G2)
- BW_3dB 638 kHz, UGF 27.3 MHz, open-loop PM 90.1 deg (primary PM is tb_stb: 91.8 deg)

**Pitfalls an LLM would hit**
- HSPICE prints 1e6 as `x`; parsers must decode it.
- PM = 180 + vp(vout) at the 0 dB crossing; vp is referred to the differential input and starts at 0 deg.
- The 0 dB crossing needs `cross=1` and `when vdb(vout)=0`.
- AC 1 on a single input gives the same Ad; AC 1 on both inputs in phase gives Acm instead.
- The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.
- ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.
- Open-loop gain at the balanced point and at the follower (servo) point differ by several dB because the mirror load is near triode at the follower output: state which one is quoted (finding G2).
- The degeneration resistors are inside the DUT: do not add source resistors in the testbench.
