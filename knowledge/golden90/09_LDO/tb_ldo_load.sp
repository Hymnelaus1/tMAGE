* 09_LDO ldo_load : DC sweep of ILOAD 0..5 mA at VIN = 1.2 V (internal bleeder ~67 uA stays connected)
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
iload vout 0 0
.dc iload 0 5m 0.1m
.meas dc vout_0ma_v find v(vout) at=0
.meas dc vout_1ma_v find v(vout) at=1m
.meas dc vout_5ma_v find v(vout) at=5m
.meas dc vout_4ma_v find v(vout) at=4m
.meas dc vout_0p2ma_v find v(vout) at=0.2m
.meas dc rout_5ma_ohm param='(vout_4ma_v-vout_5ma_v)/1m'
.meas dc rout_0ma_ohm param='(vout_0ma_v-vout_0p2ma_v)/0.2m'
.meas dc load_reg_mv_ma param='(vout_5ma_v-vout_0ma_v)/5*1e3'
.meas dc load_reg_pct param='(vout_5ma_v-vout_0ma_v)/vout_1ma_v*100'
.meas dc rout_cl_ohm param='abs(vout_5ma_v-vout_0ma_v)/5m'
.end
