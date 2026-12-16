* 09_LDO op : nominal, ILOAD = 1 mA
* EXPECT_SAT: xl.mp,xl.xea.m0,xl.xea.m6,xl.xea.m2,xl.xea.m4,xl.xea.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
iload vout 0 1m
.op
.dc vin 1.2 1.2 1
.meas dc vout_v find v(vout) at=1.2
.meas dc vg_v find v(xl.vg) at=1.2
.meas dc iin_a find i(vin) at=1.2
.end
