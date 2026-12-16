* slew with the agent step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_pmos_ref.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.12 0.42 5e-09 5e-11 5e-11 200n 400n)
xf out out in 0 vdd da5_pmos_ref
cl out 0 1p
.tran 1p 60n
.meas tran srpk max deriv('v(out)') from=5e-09 to=3.4999999999999996e-08
.meas tran t20 when v(out)=0.18 rise=1 td=5e-09
.meas tran t80 when v(out)=0.36 rise=1 td=5e-09
.meas tran sr2080 param='0.18/(t80-t20)'
.end
