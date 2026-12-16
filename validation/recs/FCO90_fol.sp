* e11
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/golden90/04_FCO/dut.inc'
vdd vdd 0 1.2
vin in 0 0.6
x1 vdd 0 out in out fco_sedra
.dc vin 0 1.2 0.01
.print dc v(out)
.end
