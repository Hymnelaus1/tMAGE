* slew with the agent step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_nmos_ref.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.58 0.94 5e-09 5e-11 5e-11 200n 400n)
xf vdd 0 in out out da5_nmos_ref
cl out 0 1p
.tran 1p 60n
.meas tran srpk max deriv('v(out)') from=5e-09 to=3.4999999999999996e-08
.meas tran t20 when v(out)=0.6519999999999999 rise=1 td=5e-09
.meas tran t80 when v(out)=0.8679999999999999 rise=1 td=5e-09
.meas tran sr2080 param='0.216/(t80-t20)'
.end
