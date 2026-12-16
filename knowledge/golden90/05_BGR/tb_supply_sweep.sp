* 05_BGR supply_sweep : DC sweep of VDD, line regulation 1.08..1.32 V and minimum operating supply
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vbias vbias 0 0.8
xbgr vdd 0 vbias vref bgr_banba
.dc vdd 0.6 1.4 0.01
.meas dc vref_nom_v find v(vref) at=1.2
.meas dc vref_lo_v find v(vref) at=1.08
.meas dc vref_hi_v find v(vref) at=1.32
.meas dc line_reg_mv_v param='(vref_hi_v-vref_lo_v)/0.24*1e3'
.meas dc line_reg_pct_v param='(vref_hi_v-vref_lo_v)/vref_nom_v/0.24*100'
.meas dc vdd_min_v when v(vref)='0.99*vref_nom_v' cross=1
.meas dc vref_at_0p6_v find v(vref) at=0.6
.end
