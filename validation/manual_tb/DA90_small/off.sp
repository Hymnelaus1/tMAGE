* offset follower
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/validation/manual_tb/DA90_small.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vin in 0 0.9
xf nb vdd out in out 0 diffamp_basic
cl out 0 1p
.op
.dc vin 0.89 0.91 0.001
.meas dc vos find par('v(out)-v(in)') at=0.9
.meas dc pwr find par('-1.2*i(vdd)') at=0.9
.end
