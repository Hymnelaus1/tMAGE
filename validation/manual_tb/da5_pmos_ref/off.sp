* offset follower
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_pmos_ref.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 0.31
xf out out in 0 vdd da5_pmos_ref
cl out 0 1p
.op
.dc vin 0.3 0.32 0.001
.meas dc vos find par('v(out)-v(in)') at=0.31
.meas dc pwr find par('-1.2*i(vdd)') at=0.31
.end
