* 05_BGR stb : loop stability of the bandgap feedback loop, break at op-amp output (vbrk, 0 V source inside dut)
* EXPECT_SAT: xbgr.m1,xbgr.m2,xbgr.m3,xbgr.xea.mt,xbgr.xea.mpa,xbgr.xea.mpb,xbgr.xea.mna,xbgr.xea.mnb
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vbias vbias 0 0.8
xbgr vdd 0 vbias vref bgr_banba
cl vref 0 1p
.op
.lstb mode=single vsource=xbgr.vbrk
.ac dec 20 1 1g
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
.meas lstb gm_db gain_margin
.end
