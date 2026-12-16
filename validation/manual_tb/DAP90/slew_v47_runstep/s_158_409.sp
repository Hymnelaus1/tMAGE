* manual slew at run step
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_pmos.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.8
vdd vdd 0 1.2
vin in 0 pulse(0.1580 0.4090 5n 10p 10p 20n 50n)
xf vdd 0 in out out nb da_pmos
cl out 0 1p
.tran 2p 50n
.meas tran t20 when v(out)=0.20820 rise=1
.meas tran t80 when v(out)=0.35880 rise=1
.meas tran f80 when v(out)=0.35880 fall=1
.meas tran f20 when v(out)=0.20820 fall=1
.end
