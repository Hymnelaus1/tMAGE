* osc_scaling: 11-stage ring oscillator (HW2 inverter), f / period / duty / swing / startup
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7
.temp 25
vdd vdd 0 1.2
vss vss 0 0
xdut out vdd vss osc11
* deterministic startup: small imbalance (not numerical noise): n1 slightly off the 0.6 V metastable point
.ic v(xdut.n1)=0.55 v(xdut.n2)=0.6 v(xdut.n3)=0.6 v(xdut.n4)=0.6 v(xdut.n5)=0.6 v(xdut.n6)=0.6 v(xdut.n7)=0.6 v(xdut.n8)=0.6 v(xdut.n9)=0.6 v(xdut.n10)=0.6 v(out)=0.6
.op
.tran 1p 12n
* cycles 21..41 (well after startup), 20 periods averaged
.meas tran t20_s trig v(out) val=0.6 rise=21 targ v(out) val=0.6 rise=41
.meas tran period_s param='t20_s/20'
.meas tran freq_hz param='1/period_s'
.meas tran vmax_v max v(out) from=4n to=12n
.meas tran vmin_v min v(out) from=4n to=12n
.meas tran vswing_v param='vmax_v-vmin_v'
* duty: high time of one cycle (50 % to 50 %) / period
.meas tran thigh_s trig v(out) val=0.6 rise=30 targ v(out) val=0.6 fall=30
.meas tran duty_pct param='100*thigh_s/period_s'
* startup: first time out reaches 90 % of final high level (1.08 V) / reaches within 10 % of rail
.meas tran tstart_s when v(out)=1.08 rise=1
.end
