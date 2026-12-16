* 09_LDO ldo_dropout : ILOAD = 5 mA, VIN swept 0.7..1.4 V. Definition: Vout_nom = Vout(VIN=1.2 V, 5 mA); dropout = Vin - Vout at the (first, rising VIN) point where Vout = 0.99*Vout_nom
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
iload vout 0 5m
.dc vin 0.7 1.4 0.005
.meas dc vout_nom_v find v(vout) at=1.2
.meas dc vin_do_v when v(vout)='0.99*vout_nom_v' cross=1
.meas dc vdropout_v param='vin_do_v-0.99*vout_nom_v'
.end
