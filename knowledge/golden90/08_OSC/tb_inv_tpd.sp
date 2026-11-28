* inv_tpd: tpHL/tpLH of one HW2 inverter, FO1 and FO4, realistic input edge from an identical driver inverter
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include '../common/inverter_hw2.inc'
.option post=2 measdgt=7
.temp 25
vdd vdd 0 1.2
* input pulse: period 2 ns, 20 ps edges, 50 % duty
vin in 0 pulse(0 1.2 0.5n 20p 20p 0.98n 2n)
* identical driver per chain (each driver sees exactly ONE DUT inverter as load, like in the ring)
xdrv1 vdd in a1 vss inverter
xdrv4 vdd in a4 vss inverter
* FO1: DUT 'b1' drives one identical inverter
x1  vdd a1 b1 vss inverter
xl1 vdd b1 c1 vss inverter
* FO4: DUT 'b4' drives four identical inverters
x4  vdd a4 b4 vss inverter
xl4a vdd b4 c4a vss inverter
xl4b vdd b4 c4b vss inverter
xl4c vdd b4 c4c vss inverter
xl4d vdd b4 c4d vss inverter
* FO1 with an (almost) ideal step input (1 ps edges, no driver) - isolates the input-slope contribution
vstp a0 0 pulse(0 1.2 0.5n 1p 1p 0.98n 2n)
x0  vdd a0 b0 vss inverter
xl0 vdd b0 c0 vss inverter
vss vss 0 0
.op
.tran 1p 4n
* a rises -> b falls (tpHL); a falls -> b rises (tpLH). 50 % = 0.6 V, 2nd pulse used (settled)
.meas tran tphl_fo1_s trig v(a1) val=0.6 rise=2 targ v(b1) val=0.6 fall=2
.meas tran tplh_fo1_s trig v(a1) val=0.6 fall=2 targ v(b1) val=0.6 rise=2
.meas tran tpd_fo1_s param='(tphl_fo1_s+tplh_fo1_s)/2'
.meas tran tphl_fo4_s trig v(a4) val=0.6 rise=2 targ v(b4) val=0.6 fall=2
.meas tran tplh_fo4_s trig v(a4) val=0.6 fall=2 targ v(b4) val=0.6 rise=2
.meas tran tpd_fo4_s param='(tphl_fo4_s+tplh_fo4_s)/2'
.meas tran tphl_fo1step_s trig v(a0) val=0.6 rise=2 targ v(b0) val=0.6 fall=2
.meas tran tplh_fo1step_s trig v(a0) val=0.6 fall=2 targ v(b0) val=0.6 rise=2
.meas tran tpd_fo1step_s param='(tphl_fo1step_s+tplh_fo1step_s)/2'
* 10-90 % edge times of the FO1 output (input slope realism check)
.meas tran tf_fo1_s trig v(b1) val=1.08 fall=2 targ v(b1) val=0.12 fall=2
.meas tran tr_fo1_s trig v(b1) val=0.12 rise=2 targ v(b1) val=1.08 rise=2
.end
