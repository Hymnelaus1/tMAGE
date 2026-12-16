* slew follower 0.14->0.38
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_pmos.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.7
vdd vdd 0 1.2
vin in 0 pulse(0.14 0.38 20n 10p 10p 200n 400n)
xf vdd 0 in out out nb da_pmos
cl out 0 1p
.tran 1p 120n
.meas tran t20 when v(out)=0.188 rise=1 td=19n
.meas tran t80 when v(out)=0.332 rise=1 td=19n
.meas tran sr2080 param='0.14400000000000002/(t80-t20)'
.meas tran srpk max deriv('v(out)') from=19n to=60n
.meas tran vhi find v(out) at=100n
.end
