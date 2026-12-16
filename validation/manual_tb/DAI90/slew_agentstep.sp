* slew with the agent step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_ibias.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.49 0.916 5e-09 5e-11 5e-11 200n 400n)
ibf vdd nibf 2e-05
xf out out in nibf 0 vdd da_ibias
cl out 0 1p
.tran 1p 60n
.meas tran srpk max deriv('v(out)') from=5e-09 to=3.4999999999999996e-08
.meas tran t20 when v(out)=0.5752 rise=1 td=5e-09
.meas tran t80 when v(out)=0.8308 rise=1 td=5e-09
.meas tran sr2080 param='0.2556/(t80-t20)'
.end
