* 10_BIO cmrr: three identical amplifier copies, each with its own Ibias.
*  xd  : differential drive (elecp ac +0.5, elecn ac -0.5, Vid = 1 V)  -> Ad
*  xc0 : common-mode drive (both electrodes ac 1 V), PERFECTLY SYMMETRIC (mis=0)       -> Acm,sym  (unrealistically high CMRR)
*  xc1 : common-mode drive, 1 % C1 mismatch in the elecn branch (mis=0.01)             -> Acm,mis  (REALISTIC: mismatch-limited CMRR)
* CMRR = Ad(dB) - Acm(dB) at 50 Hz, 60 Hz, 1 kHz.
* EXPECT_SAT: xd.xota.m1,xd.xota.m2,xd.xota.m3,xd.xota.m4,xd.xota.m5,xd.xota.m6,xd.xota.m7,xd.xota.m8,xc0.xota.m1,xc0.xota.m2,xc0.xota.m3,xc0.xota.m4,xc0.xota.m5,xc0.xota.m6,xc0.xota.m7,xc0.xota.m8,xc1.xota.m1,xc1.xota.m2,xc1.xota.m3,xc1.xota.m4,xc1.xota.m5,xc1.xota.m6,xc1.xota.m7,xc1.xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vref vref 0 0.4
ibd ibd vss 20u
ib0 ib0 vss 20u
ib1 ib1 vss 20u
vepd epd vref 0 ac 0.5
vend end vref 0 ac -0.5
xd epd end vod vdd vss vref ibd bio
cld vod 0 1p
vcm0 vcm0 vref 0 ac 1
xc0 vcm0 vcm0 voc0 vdd vss vref ib0 bio
clc0 voc0 0 1p
vcm1 vcm1 vref 0 ac 1
xc1 vcm1 vcm1 voc1 vdd vss vref ib1 bio mis=0.01
clc1 voc1 0 1p
.op
.ac dec 20 1 100k
.meas ac ad_50hz_db find vdb(vod) at=50
.meas ac ad_60hz_db find vdb(vod) at=60
.meas ac ad_1khz_db find vdb(vod) at=1k
.meas ac acm_sym_50hz_db find vdb(voc0) at=50
.meas ac acm_sym_60hz_db find vdb(voc0) at=60
.meas ac acm_sym_1khz_db find vdb(voc0) at=1k
.meas ac acm_mis_50hz_db find vdb(voc1) at=50
.meas ac acm_mis_60hz_db find vdb(voc1) at=60
.meas ac acm_mis_1khz_db find vdb(voc1) at=1k
.meas ac cmrr_sym_50hz_db param='ad_50hz_db-acm_sym_50hz_db'
.meas ac cmrr_sym_60hz_db param='ad_60hz_db-acm_sym_60hz_db'
.meas ac cmrr_sym_1khz_db param='ad_1khz_db-acm_sym_1khz_db'
.meas ac cmrr_mis_50hz_db param='ad_50hz_db-acm_mis_50hz_db'
.meas ac cmrr_mis_60hz_db param='ad_60hz_db-acm_mis_60hz_db'
.meas ac cmrr_mis_1khz_db param='ad_1khz_db-acm_mis_1khz_db'
.end
