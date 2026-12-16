* 03_TSO op: unity-gain follower at VCM=0.4 V (ICMR 0.08..0.62 V), all 8 devices saturated
* EXPECT_SAT: xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.param vcm=0.4
vdd vdd 0 1.2
vss vss 0 0
vin vinp 0 'vcm'
ib ibias vss 20u
xota vinp vout vout vdd vss ibias tso
cl vout 0 1p
.op
.dc vin 0.4 0.4 0.1
.meas dc vout_v find v(vout) at=0.4
.meas dc vtail_v find v(xota.tail) at=0.4
.meas dc vn1_v find v(xota.n1) at=0.4
.meas dc itot_a find par('-i(vdd)') at=0.4
.end
