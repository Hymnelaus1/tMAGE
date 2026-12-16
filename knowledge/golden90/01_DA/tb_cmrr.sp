* 01_DA cmrr : xi0 = common-mode drive (AC 1 on both inputs in phase), xi1 = differential drive (+-0.5) with identical DUT/load; CMRR = Ad - Acm
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m4,xi0.m5,xi1.m2,xi1.m0,xi1.m6,xi1.m4,xi1.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vcm cm 0 dc 0.9 ac 1
vinp vinp cm dc 0
vinn vinn cm dc 0
xi0 vbias vdd vinn vinp vout vss diffamp_basic
cl vout 0 1p
vcm2 cm2 0 0.9
vinp2 vinp2 cm2 dc 0 ac 0.5
vinn2 vinn2 cm2 dc 0 ac -0.5
xi1 vbias vdd vinn2 vinp2 vout2 vss diffamp_basic
cl2 vout2 0 1p
.op
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout2) at=10
.meas ac acm_10hz_db find vdb(vout) at=10
.meas ac acm_1khz_db find vdb(vout) at=1k
.meas ac acm_1mhz_db find vdb(vout) at=1meg
.meas ac ad_1khz_db find vdb(vout2) at=1k
.meas ac ad_1mhz_db find vdb(vout2) at=1meg
.meas ac cmrr_10hz_db param='ad_db-acm_10hz_db'
.meas ac cmrr_1khz_db param='ad_1khz_db-acm_1khz_db'
.meas ac cmrr_1mhz_db param='ad_1mhz_db-acm_1mhz_db'
.end
