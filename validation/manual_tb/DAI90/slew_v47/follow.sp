* follower DC range
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_ibias.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 0.6
ibf vdd nibf 8e-05
xf out out in nibf 0 vdd da_ibias
.dc vin 0 1.2 0.005
.print dc v(in) v(out)
.end
