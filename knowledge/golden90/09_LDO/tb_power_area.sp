* 09_LDO power_area : quiescent current at no external load, VIN = 1.2 V (includes EA tail, divider, internal bleeder)
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
.dc vin 1.2 1.2 1
.meas dc iq_a param='-iin_a'
.meas dc iin_a find i(vin) at=1.2
.meas dc pwr_w param='iq_a*1.2'
.meas dc vout_v find v(vout) at=1.2
.end
