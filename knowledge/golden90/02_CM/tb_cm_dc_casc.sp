* 02_CM cm_dc (cm_cascode): Vout sweep 0 -> 1.25 V at Iref = 20 uA. Reference output voltage for 'plateau' = 1.0 V
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
iref 0 din dc 20u
vo vo 0 dc 0
xi0 din vo 0 cm_cascode
.op
.dc vo 0 1.25 2m
.meas dc vref_node_v find v(din) at=1.0
.meas dc iout_ref_a find par('-i(vo)') at=1.0
.meas dc ratio_at_vref_node_v_v find par('-i(vo)/20u') at=vref_node_v
.meas dc ratio_at_plateau_v_v param='iout_ref_a/20u'
.meas dc i_plus_a find par('-i(vo)') at=1.05
.meas dc i_minus_a find par('-i(vo)') at=.95
.meas dc rout_dc_ohm param='0.1/(i_plus_a-i_minus_a)'
.meas dc vcomp_v when par('-i(vo)')='0.99*iout_ref_a' cross=1
.end
