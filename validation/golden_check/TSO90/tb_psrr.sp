* 03_TSO psrr: three identical open-loop (DC-servo) copies; vinp = vinn(AC) = 0.
*  xd : input ac 1 (signal)                  => Ad
*  xp : AC 1 V on VDD (own supply rail)      => Avdd  (PSRR+ = Ad/Avdd)
*  xn : AC 1 V on VSS (own supply rail)      => Avss  (PSRR- = Ad/Avss)
* Ibias is referenced to the (local) VSS rail so Vgs of m8 is not disturbed by the VSS ripple.
* EXPECT_SAT: xd.m1,xd.m2,xd.m3,xd.m4,xd.m5,xd.m6,xd.m7,xd.m8,xp.m1,xp.m2,xp.m3,xp.m4,xp.m5,xp.m6,xp.m7,xp.m8,xn.m1,xn.m2,xn.m3,xn.m4,xn.m5,xn.m6,xn.m7,xn.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.param vcm=0.4
* signal copy
vddd vddd 0 1.2
ibd ibd 0 20u
vind vipd 0 'vcm' ac 1
xd vipd vnd vod vddd 0 ibd tso
ld vod vnd 1meg
cd vnd 0 1meg
cld vod 0 1p
* vdd-ripple copy
vddp vddp 0 1.2 ac 1
ibp ibp 0 20u
vinp vipp 0 'vcm'
xp vipp vnp vop vddp 0 ibp tso
lp vop vnp 1meg
cp vnp 0 1meg
clp vop 0 1p
* vss-ripple copy
vddn vddn 0 1.2
vssn vssn 0 0 ac 1
ibn ibn vssn 20u
vinn vipn 0 'vcm'
xn vipn vnn von vddn vssn ibn tso
ln von vnn 1meg
cn vnn 0 1meg
cln von 0 1p
.op
.ac dec 20 1 1g
.meas ac ad_db find vdb(vod) at=100
.meas ac avdd_100_db find vdb(vop) at=100
.meas ac avss_100_db find vdb(von) at=100
.meas ac psrr_p_100hz_db param='ad_db-avdd_100_db'
.meas ac psrr_n_100hz_db param='ad_db-avss_100_db'
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac avdd_1k_db find vdb(vop) at=1k
.meas ac avss_1k_db find vdb(von) at=1k
.meas ac psrr_p_1khz_db param='ad_1k_db-avdd_1k_db'
.meas ac psrr_n_1khz_db param='ad_1k_db-avss_1k_db'
.meas ac ad_100k_db find vdb(vod) at=100k
.meas ac avdd_100k_db find vdb(vop) at=100k
.meas ac avss_100k_db find vdb(von) at=100k
.meas ac psrr_p_100khz_db param='ad_100k_db-avdd_100k_db'
.meas ac psrr_n_100khz_db param='ad_100k_db-avss_100k_db'
.end
