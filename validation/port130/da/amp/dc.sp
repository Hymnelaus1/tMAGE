* 
.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/da130/amp_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vcm vinp 0 0.34
xdut vinp vout vout vdd vss amp_90
cl vout 0 1e-12
.op
.dc vcm 0.34 0.34 0.1
.meas dc vout_v find v(vout) at=0.34
.meas dc idd_a find par('abs(i(vdd))') at=0.34
.end
