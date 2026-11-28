* 14_DA_CASC tran_slew : unity-gain follower (vout -> vinn), 0.66 -> 0.86 -> 0.66 V step inside ICMR, CL = 1 pF
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vbn vbn 0 1.1
vbp vbp 0 0.61
vin vinp 0 pulse 0.66 0.86 20n 100p 100p 150n 400n
xi0 vbias vbn vbp vdd vout vinp vout vss da_casc
cl vout 0 1p
* 1 fF derivative sensor: i(vder) = 1f * dVout/dt  (0.1 % of CL, negligible)
cder vout dsn 1e-15
vder dsn 0 0
.op
.tran 5p 350n
* primary (Sedra 2.8.3 / Razavi): max |dVout/dt| during slewing
.meas tran sr_pos_raw max par('i(vder)/1e-15') from=20n to=100n
.meas tran sr_pos_vus param='sr_pos_raw*1e-6'
.meas tran sr_neg_raw min par('i(vder)/1e-15') from=170n to=250n
.meas tran sr_neg_vus param='abs(sr_neg_raw)*1e-6'
* tMAGE convention (F6): 20-80 % of the output step; the levels come from the measured plateaus
* (the follower of a low-gain DA does not reach Vin, so fixed levels would never be crossed)
.meas tran vlo_v find v(vout) at=15n
.meas tran vfin_rise_v find v(vout) at=160n
.meas tran vfin_fall_v find v(vout) at=340n
.meas tran vstep_v param='vfin_rise_v-vlo_v'
.meas tran t_r2080_s trig v(vout) val='vlo_v+0.2*vstep_v' rise=1 targ v(vout) val='vlo_v+0.8*vstep_v' rise=1
.meas tran sr_pos_2080_vus param='0.6*vstep_v/t_r2080_s*1e-6'
.meas tran t_f2080_s trig v(vout) val='vlo_v+0.8*vstep_v' fall=1 targ v(vout) val='vlo_v+0.2*vstep_v' fall=1
.meas tran sr_neg_2080_vus param='0.6*vstep_v/t_f2080_s*1e-6'
* 1 % of the output step settling (measured from the input edge)
.meas tran ts_rise_s trig v(vinp) val=0.76 rise=1 targ v(vout) val='vfin_rise_v-0.01*vstep_v' rise=1
.meas tran ts_fall_s trig v(vinp) val=0.76 fall=1 targ v(vout) val='vfin_fall_v+0.01*vstep_v' fall=1
.meas tran itail_rise_a max par('abs(i(vss))') from=20n to=100n
.meas tran itail_fall_a max par('abs(i(vss))') from=170n to=250n
.meas tran itail_idle_a find par('abs(i(vss))') at=15n
.meas tran vos_rise_v param='vfin_rise_v-0.86'
.meas tran vos_fall_v param='vfin_fall_v-0.66'
.end
