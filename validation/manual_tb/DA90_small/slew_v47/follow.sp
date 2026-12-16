* follower DC range
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/validation/manual_tb/DA90_small.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vin in 0 0.6
xf nb vdd out in out 0 diffamp_basic
.dc vin 0 1.2 0.005
.print dc v(in) v(out)
.end
