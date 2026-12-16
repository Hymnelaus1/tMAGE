* 03_TSO tran_slew: unity-gain follower, large step 0.25 V -> 0.60 V (inside ICMR 0.16..0.62), tr=tf=0.2 ns.
* SR = max |dVout/dt| during slewing (Sedra 13.1.6 / Razavi), measured with an ideal buffer + 1 F capacitor
* (i(vdiff) = dV/dt in V/s; the buffer isolates the output). 20-80 % slope and 1 % settling also reported.
* The first 2 ns after the input edge are excluded from the max-derivative window: the edge couples through
* Cgd2/Cc and gives a 54 V/us spike that is not slewing (sustained slope is ~34 V/us).
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 pulse(0.25 0.60 20n 0.2n 0.2n 200n 400n)
ib ibias vss 20u
xota vin vout vout vdd vss ibias tso
cl vout 0 10p
ebuf nb 0 vout 0 1
cdiff nb nz 1
vdiff nz 0 0
.tran 0.02n 420n
.meas tran sr_pos_vus max par('i(vdiff)*1e-6') from=22n to=100n
.meas tran sr_neg_vus min par('i(vdiff)*1e-6') from=222n to=300n
.meas tran t20r_s when v(vout)=0.32 rise=1
.meas tran t80r_s when v(vout)=0.53 rise=1
.meas tran sr_pos_2080_vus param='0.6*0.35/(t80r_s-t20r_s)*1e-6'
.meas tran t80f_s when v(vout)=0.32 fall=1
.meas tran t20f_s when v(vout)=0.53 fall=1
.meas tran sr_neg_2080_vus param='-0.6*0.35/(t80f_s-t20f_s)*1e-6'
.meas tran tset_pos_s when par('abs(v(vout)-0.60)')=3.5m fall=last from=20n to=220n
.meas tran settle_pos_s param='tset_pos_s-20n'
.meas tran tset_neg_s when par('abs(v(vout)-0.25)')=3.5m fall=last from=220n to=420n
.meas tran settle_neg_s param='tset_neg_s-220n'
.meas tran overshoot_pos_v max v(vout) from=20n to=220n
.meas tran vfinal_pos_v find v(vout) at=215n
.print tran v(vout)
.end
