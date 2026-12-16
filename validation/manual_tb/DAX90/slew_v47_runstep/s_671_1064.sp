* manual slew at run step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_swapped.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vin in 0 pulse(0.6710 1.0640 5n 10p 10p 20n 50n)
xf nb out vdd out 0 in da_swapped
cl out 0 1p
.tran 2p 50n
.meas tran t20 when v(out)=0.74960 rise=1
.meas tran t80 when v(out)=0.98540 rise=1
.meas tran f80 when v(out)=0.98540 fall=1
.meas tran f20 when v(out)=0.74960 fall=1
.end
