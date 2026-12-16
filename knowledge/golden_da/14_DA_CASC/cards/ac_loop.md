# ac_loop

**Purpose:** Differential gain Ad, 3 dB bandwidth, unity-gain frequency and open-loop phase margin.

**Setup rules**
- Instance line must follow the pin order: `xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc` (vinp = non-inverting, vinn = inverting).
- vinp AC +0.5 and vinn AC -0.5 (1 V differential) so vdb(vout) = Ad directly.
- The output is high-impedance: close the DC loop with the servo `lfb vout vinn 1g` and inject the AC drive through `cfb vacn vinn 1g` (vacn = cm with AC -0.5). A 1 kH / 1 uF servo loads the output and reads far too low a gain.
- Measure Ad at 10 Hz.

**Working testbench:** `tb_ac_loop.sp (+ tb_ac_loop_alt.sp)` in `knowledge/golden_da/14_DA_CASC/`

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
- Ad 66.31 dB (2067 V/V) at the DC servo point (L = C = 1 G, vout = vcm); the same Ad at the other operating point: 62.78 dB (finding G2)
- BW_3dB 35.3 kHz, UGF 71.3 MHz, open-loop PM 77.2 deg (primary PM is tb_stb: 77.4 deg)

**Pitfalls an LLM would hit**
- HSPICE prints 1e6 as `x`; parsers must decode it.
- PM = 180 + vp(vout) at the 0 dB crossing; vp is referred to the differential input and starts at 0 deg.
- The 0 dB crossing needs `cross=1` and `when vdb(vout)=0`.
- AC 1 on a single input gives the same Ad; AC 1 on both inputs in phase gives Acm instead.
- Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.
- The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).
- The stack tail + pair + cascode + cascode + mirror leaves little headroom: ICMR and output swing are narrow, so the follower step must stay inside the follower-saturation range.
- The slew step is limited by the narrow output range, not by the tail current: SR from a small step is not Itail/CL.
