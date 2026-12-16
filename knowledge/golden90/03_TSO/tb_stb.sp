* 03_TSO stb: unity-gain follower, .lstb loop gain (Middlebrook-style) with 0V break source in feedback path
* EXPECT_SAT: xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.param vcm=0.4
vdd vdd 0 1.2
vss vss 0 0
vin vinp 0 'vcm' ac 1
ib ibias 0 20u
xota vinp vinn vout vdd vss ibias tso
vbrk vout vinn 0
cl vout 0 1p
.op
.ac dec 40 1 10g
.lstb mode=single vsource=vbrk
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
.meas lstb gm_db gain_margin
.meas lstb lg0_db loop_gain_minifreq
.end
