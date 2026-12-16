.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/tso/tso2_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vinp 0 0.375 ac 1
xota vinp vinn vout vdd vss tso2_90
lfb vout vinn 1meg
cfb vinn 0 1meg
cl vout 0 1e-12
.op
.ac dec 40 1 10g
.meas ac a0_db find vdb(vout) at=10
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac bw3db_hz when vdb(vout)='a0_db-3.0103' fall=1
.meas ac phase_ugf find vp(vout) when vdb(vout)=0 fall=1
.meas ac phase_dc find vp(vout) at=10
.meas dc ivdd find i(vdd) at=0
.end
