* 13_DA_DIODE ac_loop : DC servo (L=C=1G) open loop; +0.5/-0.5 V AC => 1 V differential so vdb(vout)=Ad
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m5,xi0.m4
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vcm cm 0 0.78
vinp vinp cm dc 0 ac 0.5
vacn vacn cm dc 0 ac -0.5
xi0 vbias vdd vinn vinp vout vss da_diode
lfb vout vinn 1g
cfb vacn vinn 1g
cl vout 0 1p
.op
.ac dec 20 10 10g
.meas ac ad_db find vdb(vout) at=10
.meas ac ad_v_v find par('vm(vout)/vm(vinp,vinn)') at=10
.meas ac bw3db_hz when vdb(vout)='ad_db-3.0103' cross=1
.meas ac ugf_hz when vdb(vout)=0 cross=1
.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 cross=1
.meas ac pm_deg param='180+phase_ugf_deg'
.meas ac gbw_hz param='ad_v_v*bw3db_hz'
.end
