* 01_DA offset : unity-gain follower DC, systematic Vos = Vout - Vin (no mismatch in the nominal model)
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m4,xi0.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vin vinp 0 dc 0.9
xi0 vbias vdd vout vinp vout vss diffamp_basic
cl vout 0 1p
.op
.dc vin 0.7 1.05 0.01
.meas dc vos_vcm090_v find par('v(vout)-v(vinp)') at=0.9
.meas dc vos_vcm070_v find par('v(vout)-v(vinp)') at=0.7
.meas dc vos_vcm100_v find par('v(vout)-v(vinp)') at=1.0
.end
