* manual slew 0.195->0.490
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_pmos_ref.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vin in 0 pulse(0.1950 0.4900 5n 10p 10p 20n 50n)
xf out out in 0 vdd da5_pmos_ref
cl out 0 1p
.tran 2p 50n
.meas tran itail find par('abs(i1(xf.mt))') at=4n
.meas tran t20 when v(out)=0.25400 rise=1
.meas tran t80 when v(out)=0.43100 rise=1
.meas tran f80 when v(out)=0.43100 fall=1
.meas tran f20 when v(out)=0.25400 fall=1
.end
