* manual slew 0.650->0.955
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/golden90/01_DA/dut.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vin in 0 pulse(0.6500 0.9550 5n 10p 10p 20n 50n)
xf nb vdd out in out 0 diffamp_basic
cl out 0 1p
.tran 2p 50n
.meas tran itail find par('abs(i1(xf.m2))') at=4n
.meas tran t20 when v(out)=0.71100 rise=1
.meas tran t80 when v(out)=0.89400 rise=1
.meas tran f80 when v(out)=0.89400 fall=1
.meas tran f20 when v(out)=0.71100 fall=1
.end
