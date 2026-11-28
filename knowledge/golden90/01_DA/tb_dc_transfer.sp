* 01_DA dc_transfer : open-loop Vout vs Vid (swing, systematic offset, max dc slope) at VCM=0.9
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vcm cm 0 0.9
vid vd 0 dc 0
ep vinp cm vd 0 0.5
en vinn cm vd 0 -0.5
xi0 vbias vdd vinn vinp vout vss diffamp_basic
cl vout 0 1p
.op
.dc vid -0.3 0.3 0.5m
.meas dc vout_max_v max v(vout)
.meas dc vout_min_v min v(vout)
.meas dc vout_at_vid0_v find v(vout) at=0
.meas dc vid_for_vout_eq_vcm_v when v(vout)=0.9 cross=1
.meas dc vout_swing_v param='vout_max_v-vout_min_v'
.end
