.option post=2 measdgt=7 nomod
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vb1 vcm1 0 0.58
vb2 vcm2 0 0.64
vcm vinp 0 0.72
lfb vout vinn 1g
xota vinp vinn vout vdd 0 vcm1 vcm2 fcpml_90
cl vout 0 1p
.op
.end
