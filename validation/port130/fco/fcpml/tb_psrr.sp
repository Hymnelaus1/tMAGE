.option post=2 measdgt=7 nomod
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vdd_ac vddp 0 dc 1.2 ac 1
vss_ac vssn 0 dc 0 ac 1
vb1 vcm1 0 0.58
vb2 vcm2 0 0.64
vpd pd 0 dc 0.72 ac 1
lfd vod nxd 1g
cfd nxd 0 1g
xd pd nxd vod vdd 0 vcm1 vcm2 fcpml_90
cld vod 0 1p
vpp pp 0 dc 0.72
lfp vop nxp 1g
cfp nxp 0 1g
xp pp nxp vop vddp 0 vcm1 vcm2 fcpml_90
clp vop 0 1p
vpn pn 0 dc 0.72
lfn von nxn 1g
cfn nxn 0 1g
xn pn nxn von vdd vssn vcm1 vcm2 fcpml_90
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
