* swing
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_pmos_ref.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.12 0.49 5n 10p 10p 20n 50n)
xf out out in 0 vdd da5_pmos_ref
cl out 0 1p
.tran 5p 50n
.meas tran vhi find v(out) at=24n
.meas tran vlo find v(out) at=49n
.end
