.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/tso/tso2_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 pulse(0.15 0.6 20n 0.2n 0.2n 1u 2u)
xota vin vout vout vdd vss tso2_90
cl vout 0 1e-12
ebuf nb 0 vout 0 1
cdiff nb nz 1
vdiff nz 0 0
.tran 0.05n 2.1u
.meas tran t20r when v(vout)=0.24 rise=1
.meas tran t80r when v(vout)=0.51 rise=1
.meas tran srp max par('i(vdiff)*1e-6') from=t20r to=t80r
.meas tran t80f when v(vout)=0.51 fall=1
.meas tran t20f when v(vout)=0.24 fall=1
.meas tran srn min par('i(vdiff)*1e-6') from=t80f to=t20f
.meas tran srp2080 param='0.6*0.44999999999999996/(t80r-t20r)*1e-6'
.meas tran srn2080 param='-0.6*0.44999999999999996/(t20f-t80f)*1e-6'
.meas tran vfin find v(vout) at=1.0u
.end
