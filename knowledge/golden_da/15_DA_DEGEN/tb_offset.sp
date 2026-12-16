* 15_DA_DEGEN offset : unity-gain follower DC, systematic Vos = Vout - Vin (no mismatch in the nominal model)
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m4,xi0.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vin vinp 0 dc 0.96
xi0 vbias vdd vout vinp vout vss da_degen
cl vout 0 1p
.op
.dc vin 0.71 1.21 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at=0.96
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at=0.86
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at=1.02
.end
