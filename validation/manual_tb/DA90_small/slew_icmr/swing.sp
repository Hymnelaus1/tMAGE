* swing
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/validation/manual_tb/DA90_small.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vin in 0 pulse(0.65 1.15 5n 10p 10p 20n 50n)
xf nb vdd out in out 0 diffamp_basic
cl out 0 1p
.tran 5p 50n
.meas tran vhi find v(out) at=24n
.meas tran vlo find v(out) at=49n
.end
