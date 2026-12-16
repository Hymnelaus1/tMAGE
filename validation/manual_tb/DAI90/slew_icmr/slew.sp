* slew full-ICMR input step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_ibias.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.64 1.16 5n 10p 10p 20n 50n)
ibf vdd nibf 8e-05
xf out out in nibf 0 vdd da_ibias
cl out 0 1p
cder out dsn 1f
vder dsn 0 0
.op
.tran 1p 50n
.meas tran itail find par('abs(i1(xf.mt))') at=4n
.meas tran t20 when v(out)=0.73169 rise=1
.meas tran t80 when v(out)=1.00500 rise=1
.meas tran f80 when v(out)=1.00500 fall=1
.meas tran f20 when v(out)=0.73169 fall=1
.meas tran pk_r max par('i(vder)/1f') from='t20' to='t80'
.meas tran pk_f min par('i(vder)/1f') from='f80' to='f20'
.end
