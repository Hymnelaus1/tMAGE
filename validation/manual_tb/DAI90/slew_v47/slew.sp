* manual slew 0.640->0.960
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_ibias.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.6400 0.9600 5n 10p 10p 20n 50n)
ibf vdd nibf 8e-05
xf out out in nibf 0 vdd da_ibias
cl out 0 1p
.tran 2p 50n
.meas tran itail find par('abs(i1(xf.mt))') at=4n
.meas tran t20 when v(out)=0.70400 rise=1
.meas tran t80 when v(out)=0.89600 rise=1
.meas tran f80 when v(out)=0.89600 fall=1
.meas tran f20 when v(out)=0.70400 fall=1
.end
