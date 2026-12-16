* 02_CM op (cm_cascode): Iref=20 uA, Vout held at 1.0 V (inside cascode compliance)
* EXPECT_SAT: xi0.m1,xi0.m2,xi0.m3,xi0.m4
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
iref 0 din dc 20u
vo vo 0 dc 1.0
xi0 din vo 0 cm_cascode
.op
.dc vo 1.0 1.0 0.1
.meas dc iout_a find par('-i(vo)') at=1.0
.meas dc ratio_v_v param='iout_a/20u'
.meas dc vref_node_v find v(din) at=1.0
.end
