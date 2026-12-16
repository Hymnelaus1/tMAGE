.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/da130/amp_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vp vinp 0 dc 0.34 ac 1
lfb vout s 1g
cfb s 0 1g
vn vinn s dc 0 ac 1
x vinp vinn vout vdd vss amp_90
cl vout 0 1p
.ac dec 1 1 10
.meas ac vo find vm(vout) at=1
.meas ac vt find vm(x.tail) at=1
.meas ac vd find vm(x.d1) at=1
.meas ac vtp find vp(x.tail) at=1
.meas ac vdp find vp(x.d1) at=1
.meas ac vop find vp(vout) at=1
.end
