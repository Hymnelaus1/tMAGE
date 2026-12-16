# ac_loop

**Purpose:** Ad, BW_3dB, UGF, PM.

**Setup rules**
- Instance line must follow pin order: `xi0 vbias vdd vinn vinp vout vss diffamp_basic` (vinp = non-inverting, m0 side).
- vinp AC +0.5, vinn AC -0.5 (1 V differential) so vdb(vout) = Ad directly; AC 1 on one input only gives the same number, AC 1 on both in phase gives Acm
- measure at 10 Hz, not 1 Hz-1 MHz band

**Working testbench:** `tb_ac_loop.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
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
- Ad 36.50 dB (66.8 V/V), BW_3dB 2.24 MHz, UGF 148.8 MHz, open-loop PM 86.6 deg (PM primary value is tb_stb: 87.77 deg)

**Pitfalls an LLM would hit**
- HSPICE prints UGF as `148.8x` (x = 1e6): parsers must decode.
- PM = 180 + vp(vout) at UGF; vp is differential-referred here, phase starts at 0 deg.
- The 0 dB crossing needs `cross=1` and `when vdb(vout)=0`.
