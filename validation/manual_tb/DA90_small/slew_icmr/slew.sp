* slew full-ICMR input step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/validation/manual_tb/DA90_small.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vin in 0 pulse(0.65 1.15 5n 10p 10p 20n 50n)
xf nb vdd out in out 0 diffamp_basic
cl out 0 1p
cder out dsn 1f
vder dsn 0 0
.op
.tran 1p 50n
.meas tran itail find par('abs(i1(xf.m2))') at=4n
.meas tran t20 when v(out)=0.72074 rise=1
.meas tran t80 when v(out)=0.93588 rise=1
.meas tran f80 when v(out)=0.93588 fall=1
.meas tran f20 when v(out)=0.72074 fall=1
.meas tran pk_r max par('i(vder)/1f') from='t20' to='t80'
.meas tran pk_f min par('i(vder)/1f') from='f80' to='f20'
.end
