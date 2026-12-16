* comp_tran: decisions and clk->dynamic-output delay vs differential input, 500 MHz clock
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7 accurate=1
.temp 25
.param vdd_v=1.2 vcm=0.7 vid=10m
vdd vdd 0 'vdd_v'
vss vss 0 0
* clock 500 MHz (2 ns), 20 ps edges, low first (reset), rising 50 % point at t = 0.11 ns
vclk clk 0 pulse(0 'vdd_v' 0.1n 20p 20p 0.98n 2n)
vinp inp 0 'vcm+vid/2'
vinn inn 0 'vcm-vid/2'
xdut inp inn clk outp outn vdd vss comp
* |dp-dn| : becomes large once regeneration has developed, whichever side wins
edd dd 0 vol='abs(v(xdut.dp)-v(xdut.dn))'
.tran 1p 2.5n sweep vid poi 18 -100m -30m -10m -3m -1m -0.3m -0.1m -0.03m -0.01m 0.01m 0.03m 0.1m 0.3m 1m 3m 10m 30m 100m
.meas tran td_s trig v(clk) val=0.6 rise=1 targ v(dd) val=0.6 rise=1
.meas tran dec_v find par('v(outp)-v(outn)') at=0.95n
.meas tran dec_hold_v find par('v(outp)-v(outn)') at=2.05n
.end
