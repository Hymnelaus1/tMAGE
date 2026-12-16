* 05_BGR power_area : supply current/power at 1.2 V, 25 C; area is computed from dut.inc by book_check.py
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vbias vbias 0 0.8
xbgr vdd 0 vbias vref bgr_banba
.dc vdd 1.2 1.2 1
.meas dc idd_a find i(vdd) at=1.2
.meas dc pwr_w param='-idd_a*1.2'
.meas dc vref_v find v(vref) at=1.2
.end
