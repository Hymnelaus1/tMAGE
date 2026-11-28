* 02_CM op (cm_basic): Iref=20 uA, Vout held at 0.6 V
* EXPECT_SAT: xi0.m1,xi0.m2
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
iref 0 din dc 20u
vo vo 0 dc 0.6
xi0 din vo 0 cm_basic
.op
.dc vo 0.6 0.6 0.1
.meas dc iout_a find par('-i(vo)') at=0.6
.meas dc ratio_v_v param='iout_a/20u'
.meas dc vref_node_v find v(din) at=0.6
.end
