* 05_BGR psrr : small-signal vref/vdd, AC 1 V on VDD, bias pin held by ideal DC source (declared)
* EXPECT_SAT: xbgr.m1,xbgr.m2,xbgr.m3,xbgr.xea.mt,xbgr.xea.mpa,xbgr.xea.mpb,xbgr.xea.mna,xbgr.xea.mnb
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2 ac 1
vbias vbias 0 0.8
xbgr vdd 0 vbias vref bgr_banba
cl vref 0 1p
.op
.ac dec 20 1 1g
.meas ac psrr_dc_db param='-vdb_dc'
.meas ac vdb_dc find vdb(vref) at=1
.meas ac psrr_1k_db param='-vdb_1k'
.meas ac vdb_1k find vdb(vref) at=1k
.meas ac psrr_1m_db param='-vdb_1m'
.meas ac vdb_1m find vdb(vref) at=1meg
.end
