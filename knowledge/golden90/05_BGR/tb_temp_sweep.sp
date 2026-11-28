* 05_BGR temp_sweep : Vref over -40..125 C, box-method TC
* EXPECT_SAT: none
.option post=2 measdgt=7
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vbias vbias 0 0.8
xbgr vdd 0 vbias vref bgr_banba
.dc temp -40 125 5
.meas dc vref_max_v max v(vref)
.meas dc vref_min_v min v(vref)
.meas dc vref_25c_v find v(vref) at=25
.meas dc vref_m40c_v find v(vref) at=-40
.meas dc vref_125c_v find v(vref) at=125
.meas dc vref_tc_ppm_c param='(vref_max_v-vref_min_v)/(vref_25c_v*165)*1e6'
.meas dc vbe1_25c_v find v(xbgr.na) at=25
.meas dc vbe1_m40c_v find v(xbgr.na) at=-40
.meas dc vbe1_125c_v find v(xbgr.na) at=125
.meas dc vref_tmin_c when v(vref)=vref_min_v
.meas dc vref_tmax_c when v(vref)=vref_max_v
.end
