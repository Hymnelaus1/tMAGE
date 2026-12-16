* 12_DA_RES op : golden bias point VCM=0.9 V (ICMR midpoint), CL=1p, inputs at VCM (balanced, vid=0)
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vcm cm 0 0.9
vinp vinp cm dc 0
vinn vinn cm dc 0
xi0 vbias vdd vinn vinp vout vss da_res
cl vout 0 1p
.op
.dc vcm 0.9 0.9 0.1
.meas dc vout_v find v(vout) at=0.9
.meas dc itail_a find par('abs(i(vdd))') at=0.9
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.9
.end
