* comp_trip_op: operating point inside the evaluation phase (t = 0.115 ns, ~5 ps after the clk 50 % point: first instant the input pair is saturated,
* before the cross-coupled pair regenerates), Vid = 0. Used by book_check.py for the offset estimate Vos = (Id/gm)*dW/W.
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7
.temp 25
.param vdd_v=1.2 vcm=0.7
vdd vdd 0 'vdd_v'
vss vss 0 0
vclk clk 0 pulse(0 'vdd_v' 0.1n 20p 20p 0.98n 2n)
vinp inp 0 'vcm'
vinn inn 0 'vcm'
xdut inp inn clk outp outn vdd vss comp
.tran 1p 0.3n
.op 0.115n
.end
