* offset follower
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_nmos_res.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 0.87
xf vdd 0 in out out da5_nmos_res
cl out 0 1p
.op
.dc vin 0.86 0.88 0.001
.meas dc vos find par('v(out)-v(in)') at=0.87
.meas dc pwr find par('-1.2*i(vdd)') at=0.87
.end
