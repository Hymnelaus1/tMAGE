* osc_supply: f vs VDD (1.08..1.32 V), Kvdd = df/dVDD
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7
.param vddv=1.2
.temp 25
vdd vdd 0 'vddv'
vss vss 0 0
xdut out vdd vss osc
.ic v(xdut.n1)='0.5*vddv-0.05' v(xdut.n2)='0.5*vddv' v(xdut.n3)='0.5*vddv' v(xdut.n4)='0.5*vddv' v(out)='0.5*vddv'
.op
.tran 1p 8n sweep vddv poi 5 1.08 1.14 1.2 1.26 1.32
.meas tran t20_s trig v(out) val='0.5*vddv' rise=21 targ v(out) val='0.5*vddv' rise=41
.meas tran period_s param='t20_s/20'
.meas tran freq_hz param='1/period_s'
.meas tran vmax_v max v(out) from=3n to=8n
.meas tran vmin_v min v(out) from=3n to=8n

.end
