.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/tso/tso2_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 0.375
xota vin vout vout vdd vss tso2_90
cl vout 0 1e-12
.op
.dc vin 0.375 0.375 0.1
.meas dc vos find par('v(vout)-v(vin)') at=0.375
.end
