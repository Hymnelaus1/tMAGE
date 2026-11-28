* 10_BIO psrr: three copies (own supplies, own Ibias). Inputs both at VREF (AC 0) except xd.
*  xd : differential signal  -> Ad ;  xp : 1 V AC on VDD -> Avdd ;  xn : 1 V AC on VSS -> Avss (Ibias and VREF are the ideal references, NOT rippled)
* PSRR = Ad(dB) - Asupply(dB)
* EXPECT_SAT: xd.xota.m1,xd.xota.m2,xd.xota.m3,xd.xota.m4,xd.xota.m5,xd.xota.m6,xd.xota.m7,xd.xota.m8,xp.xota.m1,xp.xota.m2,xp.xota.m3,xp.xota.m4,xp.xota.m5,xp.xota.m6,xp.xota.m7,xp.xota.m8,xn.xota.m1,xn.xota.m2,xn.xota.m3,xn.xota.m4,xn.xota.m5,xn.xota.m6,xn.xota.m7,xn.xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vss vss 0 0
vdd vdd 0 1.2
vref vref 0 0.4
ibd ibd vss 20u
vepd epd vref 0 ac 0.5
vend end vref 0 ac -0.5
xd epd end vod vdd vss vref ibd bio
cld vod 0 1p
vddp vddp 0 1.2 ac 1
ibp ibp vss 20u
xp vref vref vop vddp vss vref ibp bio
clp vop 0 1p
vssn vssn 0 0 ac 1
vddn vddn 0 1.2
ibn ibn vssn 20u
xn vref vref von vddn vssn vref ibn bio
cln von 0 1p
.op
.ac dec 20 1 100k
.meas ac ad_100hz_db find vdb(vod) at=100
.meas ac avdd_100hz_db find vdb(vop) at=100
.meas ac avss_100hz_db find vdb(von) at=100
.meas ac psrr_p_100hz_db param='ad_100hz_db-avdd_100hz_db'
.meas ac psrr_n_100hz_db param='ad_100hz_db-avss_100hz_db'
.meas ac ad_1khz_db find vdb(vod) at=1k
.meas ac avdd_1khz_db find vdb(vop) at=1k
.meas ac avss_1khz_db find vdb(von) at=1k
.meas ac psrr_p_1khz_db param='ad_1khz_db-avdd_1khz_db'
.meas ac psrr_n_1khz_db param='ad_1khz_db-avss_1khz_db'
.meas ac ad_10khz_db find vdb(vod) at=10k
.meas ac avdd_10khz_db find vdb(vop) at=10k
.meas ac avss_10khz_db find vdb(von) at=10k
.meas ac psrr_p_10khz_db param='ad_10khz_db-avdd_10khz_db'
.meas ac psrr_n_10khz_db param='ad_10khz_db-avss_10khz_db'
.end
