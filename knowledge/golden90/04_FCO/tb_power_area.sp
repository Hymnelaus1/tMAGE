* 04_FCO power_area: static supply current / power at VDD = 1.2 V (VCM = 0.75 V); gate area from dut.inc (area script in book_check.py)
* EXPECT_SAT: xota.mq1,xota.mq2,xota.mq3,xota.mq4,xota.mq5,xota.mq6,xota.mq7,xota.mq8,xota.mq9,xota.mq10,xota.mq11
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vcm vinp 0 0.75
lfb vout vinn 1g
xota vdd 0 vinn vinp vout fco_sedra
cl vout 0 1p
.op
.dc vcm 0.75 0.75 0.1
.meas dc idd_a param='-i_vdd'
.meas dc i_vdd find i(vdd) at=0.75
.meas dc power_w param='1.2*idd_a'
.end
