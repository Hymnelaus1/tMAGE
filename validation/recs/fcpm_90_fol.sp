* e11
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/fco/fcpm_90.inc'
vdd vdd 0 1.2
vin in 0 0.6
x1 in out out vdd 0 fcpm_90
.dc vin 0 1.2 0.01
.print dc v(out)
.end
