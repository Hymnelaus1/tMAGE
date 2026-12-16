* 05_BGR tran_zero_state_nostart : VDD already at 1.2 V, circuit forced into the zero-current state (.ic, vg=VDD) -> must self-start
* (startup su_m=1e-6 ; the _nostart variant is the negative control: msu effectively removed)
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vbias vbias 0 0.8
xbgr vdd 0 vbias vref bgr_banba su_m=1e-6
.ic v(vref)=0 v(xbgr.na)=0 v(xbgr.nb)=0 v(xbgr.ne)=0 v(xbgr.vg)=1.2 v(xbgr.vgo)=1.2 v(xbgr.vs)=1.2 v(xbgr.xea.net_d)=0 v(xbgr.vsn)=0
.tran 0.1u 300u uic
.meas tran vref_final_v find v(vref) at=290u
.end
