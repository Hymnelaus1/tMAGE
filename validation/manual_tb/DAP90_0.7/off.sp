* offset follower
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_pmos.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.7
vdd vdd 0 1.2
vin in 0 0.26
xf vdd 0 in out out nb da_pmos
cl out 0 1p
.op
.dc vin 0.25 0.27 0.001
.meas dc vos find par('v(out)-v(in)') at=0.26
.meas dc pwr find par('-1.2*i(vdd)') at=0.26
.end
