* 13_DA_DIODE offset : unity-gain follower DC, systematic Vos = Vout - Vin (no mismatch in the nominal model)
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m5,xi0.m4
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vin vinp 0 dc 0.78
xi0 vbias vdd vout vinp vout vss da_diode
cl vout 0 1p
.op
.dc vin 0.53 1.03 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.78
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.68
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=0.76
.end
