* 01_DA tran_slew : unity-gain follower (vout -> vinn), 0.7 -> 1.0 -> 0.7 V step (inside ICMR 0.65-1.15 V; Ad stays > 33 dB so follower error is small), CL = 1 pF
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vin vinp 0 pulse 0.7 1.0 20n 100p 100p 150n 400n
xi0 vbias vdd vout vinp vout vss diffamp_basic
cl vout 0 1p
* 1 fF derivative sensor: i(vder) = 1f * dVout/dt  (0.1 % of CL, negligible)
cder vout dsn 1e-15
vder dsn 0 0
.op
.tran 5p 350n
* primary (Sedra 2.8.3 / Razavi): max |dVout/dt| during slewing
.meas tran sr_pos_vus param='sr_pos_raw*1e-6'
.meas tran sr_pos_raw max par('i(vder)/1e-15') from=20n to=100n
.meas tran sr_neg_raw min par('i(vder)/1e-15') from=170n to=250n
.meas tran sr_neg_vus param='abs(sr_neg_raw)*1e-6'
* tMAGE convention (F6): 20-80 % of the step
.meas tran t_r2080_s trig v(vout) val=0.76 rise=1 targ v(vout) val=0.94 rise=1
.meas tran sr_pos_2080_vus param='0.18/t_r2080_s*1e-6'
.meas tran t_f2080_s trig v(vout) val=0.94 fall=1 targ v(vout) val=0.76 fall=1
.meas tran sr_neg_2080_vus param='0.18/t_f2080_s*1e-6'
* 1 % (of the 0.3 V step = 3 mV) settling
.meas tran vfin_rise_v find v(vout) at=160n
.meas tran ts_rise_s trig v(vinp) val=0.85 rise=1 targ v(vout) val='vfin_rise_v-0.003' rise=1
.meas tran vfin_fall_v find v(vout) at=340n
.meas tran ts_fall_s trig v(vinp) val=0.85 fall=1 targ v(vout) val='vfin_fall_v+0.003' fall=1
.meas tran itail_rise_a max par('abs(i(vss))') from=20n to=100n
.meas tran itail_fall_a max par('abs(i(vss))') from=170n to=250n
.meas tran itail_idle_a find par('abs(i(vss))') at=15n
.meas tran vos_rise_v param='vfin_rise_v-1.0'
.meas tran vos_fall_v param='vfin_fall_v-0.7'
.end
