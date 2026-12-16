.option post=2 measdgt=7 nomod
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vb1 vcm1 0 0.58
vb2 vcm2 0 0.64
vinp vinp 0 pulse(0.59 0.79 20n 100p 100p 100n 200n)
xota vinp vout vout vdd 0 vcm1 vcm2 fcpml_90
cl vout 0 1p
.tran 20p 200n
.print tran v(vout) i(cl) v(vinp)
.end
