* 01_DA user_bias_op : the user's own CC bias (VCM=0.6 V, VBIAS=0.5 V) -> finding F1 (tail m2 in triode)
* EXPECT_SAT: xi0.m0,xi0.m6,xi0.m4,xi0.m5   (m2 deliberately NOT listed: it is Linear here = finding F1)
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vcm cm 0 0.6
vinp vinp cm dc 0 ac 0.5
vinn vinn cm dc 0 ac -0.5
xi0 vbias vdd vinn vinp vout vss diffamp_basic
cl vout 0 1p
.op
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout) at=10
.meas ac ugf_hz when vdb(vout)=0 cross=1
.meas ac bw3db_hz when vdb(vout)='ad_db-3.0103' cross=1
.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 cross=1
.end
