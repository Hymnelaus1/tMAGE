* manual slew 0.670->0.930
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_nmos_res.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.6700 0.9300 5n 10p 10p 20n 50n)
xf vdd 0 in out out da5_nmos_res
cl out 0 1p
.tran 2p 50n
.meas tran itail find par('abs(i1(xf.mt))') at=4n
.meas tran t20 when v(out)=0.72200 rise=1
.meas tran t80 when v(out)=0.87800 rise=1
.meas tran f80 when v(out)=0.87800 fall=1
.meas tran f20 when v(out)=0.72200 fall=1
.end
