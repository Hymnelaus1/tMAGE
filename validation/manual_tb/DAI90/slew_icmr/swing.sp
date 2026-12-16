* swing
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_ibias.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.64 1.16 5n 10p 10p 20n 50n)
ibf vdd nibf 8e-05
xf out out in nibf 0 vdd da_ibias
cl out 0 1p
.tran 5p 50n
.meas tran vhi find v(out) at=24n
.meas tran vlo find v(out) at=49n
.end
