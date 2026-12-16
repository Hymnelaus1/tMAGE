.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/tso/tso1_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 0.35
xota vin vout vout vdd vss tso1_90
cl vout 0 1e-12
.op
.dc vin 0.35 0.35 0.1
.meas dc vo find v(vout) at=0.35
.end
