* 14_DA_CASC cmrr : xi0 = common-mode drive (AC 1 on both inputs, in phase), xi1 = differential drive (+-0.5) with identical DUT/load; CMRR = Ad - Acm ; both DUTs closed at DC by the 1G servo
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m1,xi0.m7,xi0.m3,xi0.m8,xi0.m4,xi0.m5,xi1.m2,xi1.m0,xi1.m6,xi1.m1,xi1.m7,xi1.m3,xi1.m8,xi1.m4,xi1.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vbn vbn 0 1.1
vbp vbp 0 0.61
vcm cm 0 dc 0.79 ac 1
vinp vinp cm dc 0
xi0 vbias vbn vbp vdd vinn vinp vout vss da_casc
lfb vout vinn 1g
cfb cm vinn 1g
cl vout 0 1p
vcm2 cm2 0 0.79
vinp2 vinp2 cm2 dc 0 ac 0.5
vacn2 vacn2 cm2 dc 0 ac -0.5
xi1 vbias vbn vbp vdd vinn2 vinp2 vout2 vss da_casc
lfb2 vout2 vinn2 1g
cfb2 vacn2 vinn2 1g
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
