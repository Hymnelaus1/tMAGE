* 04_FCO tran_slew: unity-gain follower, large step 0.5 V <-> 0.9 V (inside ICMR / output swing), CL = 1 pF
* EXPECT_SAT: none
* SR defined as max |dVout/dt| during slewing (Sedra 13.2.5 Eq 13.70, SR = IB/CL). Since CL is the only load,
* i(cl) = CL*dVout/dt, so SR = max/min of i(cl) / CL (exact derivative, no 20-80 % estimate).
* The 20-80 % slope is also reported for comparison (tMAGE style); settling time = 1 % of the step (4 mV).
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vinp vinp 0 pulse(0.6 0.6+0.2 20n 100p 100p 100n 200n)
xota vdd 0 vout vinp vout fco_sedra
cl vout 0 1p
.tran 20p 200n
.meas tran icl_max_a max i(cl) from=20n to=100n
.meas tran icl_min_a min i(cl) from=120n to=200n
.meas tran sr_pos_vus param='icl_max_a/1p*1e-6'
.meas tran sr_neg_vus param='icl_min_a/1p*1e-6'
.meas tran t_r2080_s trig v(vout) val=0.58 rise=1 targ v(vout) val=0.82 rise=1
.meas tran t_f2080_s trig v(vout) val=0.82 fall=1 targ v(vout) val=0.58 fall=1
.meas tran sr_2080_pos_vus param='0.24/t_r2080_s*1e-6'
.meas tran sr_2080_neg_vus param='0.24/t_f2080_s*1e-6'
.meas tran vfin_hi_v find v(vout) at=115n
.meas tran vfin_lo_v find v(vout) at=195n
.meas tran vmax_v max v(vout) from=20n to=120n
.meas tran vmin_v min v(vout) from=120n to=200n
.meas tran ovs_pos_v param='vmax_v-vfin_hi_v'
.meas tran ovs_neg_v param='vfin_lo_v-vmin_v'
.meas tran ts_pos_s trig v(vinp) val=0.7 rise=1 targ v(vout) val='vfin_hi_v-0.004' rise=1
.meas tran ts_neg_s trig v(vinp) val=0.7 fall=1 targ v(vout) val='vfin_lo_v+0.004' fall=1
.end
