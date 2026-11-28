* 03_TSO offset: unity-gain follower DC operating point; Vos,sys = Vout - Vin (input-referred = output error since gain 1).
* Also the open-loop-equivalent: Vos = (Vout-Vin)/(1 - 1/A)~Vout-Vin.
* EXPECT_SAT: xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 0.4
ib ibias vss 20u
xota vin vout vout vdd vss ibias tso
cl vout 0 1p
.op
.dc vin 0.4 0.4 0.1
.meas dc vos_v find par('v(vout)-v(vin)') at=0.4
.meas dc vn1_v find v(xota.n1) at=0.4
.meas dc vd1_v find v(xota.d1) at=0.4
.meas dc i6_a find par('-i(vdd)') at=0.4
.end
