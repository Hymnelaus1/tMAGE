* 05_BGR tran_start : VDD ramps 0->1.2 V in 10 us; the zero-current state must not be stable
* EXPECT_SAT: none
.option post=2 measdgt=7 
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 pwl(0 0 10u 1.2 400u 1.2)
vbias vbias 0 pwl(0 0 10u 0.8 400u 0.8)
xbgr vdd 0 vbias vref bgr_banba
cl vref 0 1p
.tran 0.1u 400u
.meas tran vref_final_v find v(vref) at=390u
.meas tran vref_max_v max v(vref) from=10u to=400u
.meas tran overshoot_mv param='(vref_max_v-vref_final_v)*1e3'
.meas tran t99_s when v(vref)='0.99*vref_final_v' cross=1
.meas tran t_hi_s when v(vref)='1.01*vref_final_v' cross=last
.meas tran t_lo_s when v(vref)='0.99*vref_final_v' cross=last
.meas tran t_settle_s param='max(t_lo_s,t_hi_s)'
.meas tran idd_final_a find i(vdd) at=390u
.end
