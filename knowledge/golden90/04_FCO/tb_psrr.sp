* 04_FCO psrr: PSRR+ = Ad/Aps(vdd), PSRR- = Ad/Aps(vss); each from its own instance (same DC servo/VCM)
* EXPECT_SAT: xd.mq1,xd.mq2,xd.mq3,xd.mq4,xd.mq5,xd.mq6,xd.mq7,xd.mq8,xd.mq9,xd.mq10,xd.mq11
* xd: signal 1 V ac on vinp (Ad, open loop). xp: 1 V ac superimposed on VDD, inputs ac 0 -> Aps+ = vout/vdd_ac.
* xn: 1 V ac on VSS (vss pin driven by a source: dc 0, ac 1), inputs ac 0 -> Aps- = vout/vss_ac.
* PSRR defined as Ad/Aps (gain from the input to the output over the gain from the supply to the output). CL to AC ground in all instances.
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vdd_ac vddp 0 dc 1.2 ac 1
vss_ac vssn 0 dc 0 ac 1
* Ad reference instance
vpd pd 0 dc 0.75 ac 1
lfd vod nxd 1g
cfd nxd 0 1g
xd vdd 0 nxd pd vod fco_sedra
cld vod 0 1p
* supply (+) instance
vpp pp 0 dc 0.75
lfp vop nxp 1g
cfp nxp 0 1g
xp vddp 0 nxp pp vop fco_sedra
clp vop 0 1p
* supply (-) instance
vpn pn 0 dc 0.75
lfn von nxn 1g
cfn nxn 0 1g
xn vdd vssn nxn pn von fco_sedra
cln von 0 1p
.op
.ac dec 10 1 1g
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac aps_p_1k_db find vdb(vop) at=1k
.meas ac aps_n_1k_db find vdb(von) at=1k
.meas ac psrr_p_1k_db param='ad_1k_db-aps_p_1k_db'
.meas ac psrr_n_1k_db param='ad_1k_db-aps_n_1k_db'
.meas ac ad_1meg_db find vdb(vod) at=1meg
.meas ac aps_p_1meg_db find vdb(vop) at=1meg
.meas ac aps_n_1meg_db find vdb(von) at=1meg
.meas ac psrr_p_1meg_db param='ad_1meg_db-aps_p_1meg_db'
.meas ac psrr_n_1meg_db param='ad_1meg_db-aps_n_1meg_db'
.end
