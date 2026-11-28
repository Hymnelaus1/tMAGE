* 09_LDO ldo_line : DC sweep of VIN 0.9..1.4 V at ILOAD = 1 mA (not 5 mA: at 5 mA the pass device is near dropout below 1.2 V)
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
iload vout 0 1m
.dc vin 0.9 1.4 0.005
.meas dc vout_nom_v find v(vout) at=1.2
.meas dc vout_1p1_v find v(vout) at=1.1
.meas dc vout_1p32_v find v(vout) at=1.32
.meas dc vg_1p1_v find v(xl.vg) at=1.1
.meas dc vg_1p32_v find v(xl.vg) at=1.32
.meas dc line_reg_mv_v param='(vout_1p32_v-vout_1p1_v)/0.22*1e3'
.meas dc line_reg_pct_v param='(vout_1p32_v-vout_1p1_v)/vout_nom_v/0.22*100'
.end
