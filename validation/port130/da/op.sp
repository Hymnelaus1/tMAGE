* op follower
.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/da130/amp_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vcm vinp 0 0.4
xdut vinp vout vout vdd vss amp_90
cl vout 0 1p
.op
.end
