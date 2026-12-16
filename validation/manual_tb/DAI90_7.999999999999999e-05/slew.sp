* slew follower 0.69->1.09
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_ibias.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.69 1.09 20n 10p 10p 200n 400n)
ibf vdd nibf 7.999999999999999e-05
xf out out in nibf 0 vdd da_ibias
cl out 0 1p
.tran 1p 120n
.meas tran t20 when v(out)=0.77 rise=1 td=19n
.meas tran t80 when v(out)=1.01 rise=1 td=19n
.meas tran sr2080 param='0.24/(t80-t20)'
.meas tran srpk max deriv('v(out)') from=19n to=60n
.meas tran vhi find v(out) at=100n
.end
