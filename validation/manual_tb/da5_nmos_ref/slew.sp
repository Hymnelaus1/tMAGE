* slew follower 0.63->1.03
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_nmos_ref.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.63 1.03 20n 10p 10p 200n 400n)
xf vdd 0 in out out da5_nmos_ref
cl out 0 1p
.tran 1p 120n
.meas tran t20 when v(out)=0.71 rise=1 td=19n
.meas tran t80 when v(out)=0.9500000000000001 rise=1 td=19n
.meas tran sr2080 param='0.2400000000000001/(t80-t20)'
.meas tran srpk max deriv('v(out)') from=19n to=60n
.meas tran vhi find v(out) at=100n
.end
