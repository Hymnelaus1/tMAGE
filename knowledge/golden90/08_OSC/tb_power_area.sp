* power_area: average supply power and energy per oscillation cycle of the 5-stage ring
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7
.temp 25
vdd vdd 0 1.2
vss vss 0 0
xdut out vdd vss osc
.ic v(xdut.n1)=0.55 v(xdut.n2)=0.6 v(xdut.n3)=0.6 v(xdut.n4)=0.6 v(out)=0.6
.op
.tran 1p 8n
* integrate over exactly 20 cycles (rise 21..41, same window as osc_tran)
.meas tran t_a_s when v(out)=0.6 rise=21
.meas tran t_b_s when v(out)=0.6 rise=41
.meas tran e20_j integ i(vdd) from=t_a_s to=t_b_s
.meas tran eavg_j param='-1.2*e20_j/20'
.meas tran pavg_w param='-1.2*e20_j/(t_b_s-t_a_s)'
.meas tran iavg_a avg i(vdd) from=t_a_s to=t_b_s
.end
