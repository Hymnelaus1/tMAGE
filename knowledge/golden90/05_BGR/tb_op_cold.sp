* 05_BGR op_cold : operating point at -40 C (region check at temperature extremes)
* EXPECT_SAT: xbgr.m1,xbgr.m2,xbgr.m3,xbgr.xea.mt,xbgr.xea.mpa,xbgr.xea.mpb,xbgr.xea.mna,xbgr.xea.mnb
.option post=2 measdgt=7
.temp -40
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vbias vbias 0 0.8
xbgr vdd 0 vbias vref bgr_banba
.op
.dc vdd 1.2 1.2 1
.meas dc vref_v find v(vref) at=1.2
.meas dc va_v find v(xbgr.na) at=1.2
.meas dc vb_v find v(xbgr.nb) at=1.2
.meas dc idd_a find i(vdd) at=1.2
.end
