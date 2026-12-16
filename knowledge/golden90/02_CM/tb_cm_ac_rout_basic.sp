* 02_CM cm_ac_rout (cm_basic): AC 1 V on the output voltage source (Iref DC only) -> Rout = 1/|i(vo)|; Vout bias = 0.6 V
* EXPECT_SAT: xi0.m1,xi0.m2
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
iref 0 din dc 20u
vo vo 0 dc 0.6 ac 1
xi0 din vo 0 cm_basic
.op
.ac dec 10 10 1g
.meas ac im_1khz_a find im(vo) at=1k
.meas ac rout_ohm param='1/im_1khz_a'
.meas ac im_100khz_a find im(vo) at=100k
.meas ac rout_100khz_ohm param='1/im_100khz_a'
.meas ac im_10meg_a find im(vo) at=10meg
.meas ac rout_10meg_ohm param='1/im_10meg_a'
.end
