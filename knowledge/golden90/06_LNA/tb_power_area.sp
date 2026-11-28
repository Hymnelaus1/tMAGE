* 06_LNA power_area: supply current and power at VDD = 1.2 V, area from dut.inc (book_check.py / make_outputs.py)
* EXPECT_SAT: xlna.m1,xlna.m2,xlna.m3
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
rs rfin 0 50
rl rfout 0 50
xlna vdd 0 rfin rfout lna_cs_casc
.op
.dc vdd 1.2 1.2 0.1
.meas dc idd_a param='-i_vdd'
.meas dc i_vdd find i(vdd) at=1.2
.meas dc power_w param='1.2*idd_a'
.end
