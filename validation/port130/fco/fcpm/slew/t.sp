.option post=2 measdgt=7 nomod
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vinp vinp 0 pulse(0.63 0.8 20n 100p 100p 100n 200n)
xota vinp vout vout vdd 0 fcpm_90
cl vout 0 1p
.tran 20p 200n
.print tran v(vout) i(cl) v(vinp)
.end
