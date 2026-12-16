* 03_TSO cmrr: two identical OTA copies, both with DC servo (L=1MH, C=1MF on vinn).
*  xd : differential drive  -> vinp ac 1, vinn (via C) ac 0          => Ad
*  xc : common-mode drive   -> vinp ac 1 AND vinn (via C) ac 1       => Acm
* CMRR = Ad/Acm (both from the SAME 1 V input; NO 6 dB error from a 0.5 V split excitation).
* EXPECT_SAT: xd.m1,xd.m2,xd.m3,xd.m4,xd.m5,xd.m6,xd.m7,xd.m8,xc.m1,xc.m2,xc.m3,xc.m4,xc.m5,xc.m6,xc.m7,xc.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut_bulk.inc'
.param vcm=0.4
vdd vdd 0 1.2
vss vss 0 0
ibd ibd vss 20u
ibc ibc vss 20u
* differential copy
vind vipd 0 'vcm' ac 1
xd vipd vind_n vod vdd vss ibd tso
ld vod vind_n 1meg
cd vind_n 0 1meg
cld vod 0 1p
* common-mode copy
vinc vipc 0 'vcm' ac 1
xc vipc vinc_n voc vdd vss ibc tso
lc voc vinc_n 1meg
cc vinc_n vinc_ac 1meg
vcmx vinc_ac 0 0 ac 1
clc voc 0 1p
.op
.ac dec 20 1 1g
.meas ac ad_db find vdb(vod) at=100
.meas ac acm_100_db find vdb(voc) at=100
.meas ac cmrr_100hz_db param='ad_db-acm_100_db'
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac acm_1k_db find vdb(voc) at=1k
.meas ac cmrr_1khz_db param='ad_1k_db-acm_1k_db'
.meas ac ad_10_db find vdb(vod) at=10
.meas ac acm_10_db find vdb(voc) at=10
.meas ac cmrr_10hz_db param='ad_10_db-acm_10_db'
.meas ac ad_100k_db find vdb(vod) at=100k
.meas ac acm_100k_db find vdb(voc) at=100k
.meas ac cmrr_100khz_db param='ad_100k_db-acm_100k_db'
.meas ac ad1_100_db find vdb(xd.n1) at=100
.meas ac acm1_100_db find vdb(xc.n1) at=100
.meas ac cmrr1_100hz_db param='ad1_100_db-acm1_100_db'
.end
