* 14_DA_CASC icmr : Ad vs VCM (10 mV steps, balanced open loop, vid = 0 DC). Saturation-region ICMR comes from sweep_icmr.py (per-VCM .op)
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vbn vbn 0 1.1
vbp vbp 0 0.61
.param vcmp=0.79
vcm cm 0 vcmp
vinp vinp cm dc 0 ac 0.5
vinn vinn cm dc 0 ac -0.5
xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc
cl vout 0 1p
.ac dec 1 10 10 sweep vcmp 0.0 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
.end
