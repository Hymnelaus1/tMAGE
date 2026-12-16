* 14_DA_CASC offset : unity-gain follower DC, systematic Vos = Vout - Vin (no mismatch in the nominal model)
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m1,xi0.m7,xi0.m3,xi0.m8,xi0.m4,xi0.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vbn vbn 0 1.1
vbp vbp 0 0.61
vin vinp 0 dc 0.79
xi0 vbias vbn vbp vdd vout vinp vout vss da_casc
cl vout 0 1p
.op
.dc vin 0.54 1.04 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.79
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.69
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=0.87
.end
