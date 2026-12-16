* comp_vcm: input common-mode range check: decision (Vid = +1 mV) and delay vs VCM
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7 accurate=1
.temp 25
.param vdd_v=1.2 vcm=0.7 vid=1m
vdd vdd 0 'vdd_v'
vss vss 0 0
* clock 500 MHz (2 ns), 20 ps edges, low first (reset), rising 50 % point at t = 0.11 ns
vclk clk 0 pulse(0 'vdd_v' 0.1n 20p 20p 0.98n 2n)
vinp inp 0 'vcm+vid/2'
vinn inn 0 'vcm-vid/2'
xdut inp inn clk outp outn vdd vss comp
* |dp-dn| : becomes large once regeneration has developed, whichever side wins
edd dd 0 vol='abs(v(xdut.dp)-v(xdut.dn))'
.tran 1p 1.2n sweep vcm poi 8 0.3 0.4 0.5 0.6 0.7 0.8 0.9 1.0
.meas tran td_s trig v(clk) val=0.6 rise=1 targ v(dd) val=0.6 rise=1
.meas tran dec_v find par('v(outp)-v(outn)') at=0.95n
.end
