* 04_FCO cmrr: CMRR = Ad / Acm (both open-loop gains, each from its own instance; same servo)
* EXPECT_SAT: xd.mq1,xd.mq2,xd.mq3,xd.mq4,xd.mq5,xd.mq6,xd.mq7,xd.mq8,xd.mq9,xd.mq10,xd.mq11
* Instance xd: differential drive (vinp +0.5, vinn -0.5 -> vid = 1 V ac). Instance xc: common-mode drive
* (vinp = vinn = +1 V ac). Both biased at VCM = 0.75 V DC by the series-source + L/C servo.
* Normalisation: Ad = vout/vid, Acm = vout/vcm.  Using vout alone (not divided by the applied amplitude) would be wrong.
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
* differential instance
vpd pd 0 dc 0.75 ac 0.5
lfd vod nxd 1g
cfd nxd 0 1g
xd vdd 0 dnn pd vod fco_sedra
vsd dnn nxd dc 0 ac -0.5
cld vod 0 1p
* common-mode instance
vpc pc 0 dc 0.75 ac 1
lfc voc nxc 1g
cfc nxc 0 1g
xc vdd 0 cnn pc voc fco_sedra
vsc cnn nxc dc 0 ac 1
clc voc 0 1p
.op
.ac dec 10 1 1g
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac acm_1k_db find vdb(voc) at=1k
.meas ac cmrr_1k_db param='ad_1k_db-acm_1k_db'
.meas ac ad_1_db find vdb(vod) at=1
.meas ac acm_1_db find vdb(voc) at=1
.meas ac cmrr_dc_db param='ad_1_db-acm_1_db'
.meas ac ad_1meg_db find vdb(vod) at=1meg
.meas ac acm_1meg_db find vdb(voc) at=1meg
.meas ac cmrr_1meg_db param='ad_1meg_db-acm_1meg_db'
.end
