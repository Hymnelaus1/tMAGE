.option post=2 measdgt=7 nomod
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vb1 vcm1 0 0.58
vb2 vcm2 0 0.64
vpd pd 0 dc 0.72 ac 0.5
lfd vod nxd 1g
cfd nxd 0 1g
xd pd dnn vod vdd 0 vcm1 vcm2 fcpml_90
vsd dnn nxd dc 0 ac -0.5
cld vod 0 1p
vpc pc 0 dc 0.72 ac 1
lfc voc nxc 1g
cfc nxc 0 1g
xc pc cnn voc vdd 0 vcm1 vcm2 fcpml_90
vsc cnn nxc dc 0 ac 1
clc voc 0 1p
.op
.ac dec 10 1 1g
.meas ac ad_1_db find vdb(vod) at=1
.meas ac acm_1_db find vdb(voc) at=1
.meas ac cmrr_dc_db param='ad_1_db-acm_1_db'
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac acm_1k_db find vdb(voc) at=1k
.meas ac cmrr_1k_db param='ad_1k_db-acm_1k_db'
.meas ac ad_1meg_db find vdb(vod) at=1meg
.meas ac acm_1meg_db find vdb(voc) at=1meg
.meas ac cmrr_1meg_db param='ad_1meg_db-acm_1meg_db'
.end
