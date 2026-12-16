* power_area: energy per comparison (integral of supply current over one clock period) and average power at 500 MHz
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7 accurate=1
.temp 25
.param vdd_v=1.2 vcm=0.7 vid=10m
vdd vdd 0 'vdd_v'
vss vss 0 0
vclk clk 0 pulse(0 'vdd_v' 0.1n 20p 20p 0.98n 2n)
* data toggles sign every clock period (flip placed in the reset phase): worst-case SR-latch activity
vinp inp 0 pulse('vcm+vid/2' 'vcm-vid/2' 1.6n 20p 20p 1.98n 4n)
vinn inn 0 pulse('vcm-vid/2' 'vcm+vid/2' 1.6n 20p 20p 1.98n 4n)
xdut inp inn clk outp outn vdd vss comp
* 5 clock periods; the 2nd..5th are steady-state (decision alternates every period)
.tran 1p 10.1n sweep vid poi 8 0.1m 1m 3m 10m 30m 100m 300m 500m
* one full clock period = rising 50 % point of clk #3 to #4
.meas tran t_a_s when v(clk)=0.6 rise=3
.meas tran t_b_s when v(clk)=0.6 rise=4
.meas tran qint_c integ i(vdd) from=t_a_s to=t_b_s
.meas tran dec3_v find par('v(outp)-v(outn)') at=5.5n
.meas tran e_j param='-qint_c*vdd_v'
.meas tran pavg_w param='e_j/(t_b_s-t_a_s)'

* neighbouring periods (consistency check of the steady-state assumption)
.meas tran t_p2_s when v(clk)=0.6 rise=2
.meas tran t_p5_s when v(clk)=0.6 rise=5
.meas tran e_prev_j param='-vdd_v*integ_prev'
.meas tran integ_prev integ i(vdd) from=t_p2_s to=t_a_s
.meas tran integ_next integ i(vdd) from=t_b_s to=t_p5_s
.meas tran e_next_j param='-vdd_v*integ_next'
.end
