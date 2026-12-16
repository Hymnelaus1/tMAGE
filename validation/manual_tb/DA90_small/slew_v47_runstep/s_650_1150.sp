* manual slew at run step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/validation/manual_tb/DA90_small.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vin in 0 pulse(0.6500 1.1500 5n 10p 10p 20n 50n)
xf nb vdd out in out 0 diffamp_basic
cl out 0 1p
.tran 2p 50n
.meas tran t20 when v(out)=0.75000 rise=1
.meas tran t80 when v(out)=1.05000 rise=1
.meas tran f80 when v(out)=1.05000 fall=1
.meas tran f20 when v(out)=0.75000 fall=1
.end
