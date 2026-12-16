* comp_kickback: input kickback with source resistance Rs = 1 kOhm in series with each input
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7 accurate=1
.temp 25
.param vdd_v=1.2 vcm=0.7 vid=10m rs=1k
vdd vdd 0 'vdd_v'
vss vss 0 0
vclk clk 0 pulse(0 'vdd_v' 0.1n 20p 20p 0.98n 2n)
vsp sp 0 'vcm+vid/2'
vsn sn 0 'vcm-vid/2'
rsp sp inp 'rs'
rsn sn inn 'rs'
xdut inp inn clk outp outn vdd vss comp
.tran 1p 2n sweep vid poi 3 1m 10m 100m
* disturbance = deviation of the DUT input pin from the ideal source value (0 for an ideal, kickback-free comparator)
.meas tran kb_p_max_v max par('v(inp)-v(sp)') from=0.05n to=2n
.meas tran kb_p_min_v min par('v(inp)-v(sp)') from=0.05n to=2n
.meas tran kb_n_max_v max par('v(inn)-v(sn)') from=0.05n to=2n
.meas tran kb_n_min_v min par('v(inn)-v(sn)') from=0.05n to=2n
* differential kickback seen by the next stage
.meas tran kb_d_max_v max par('(v(inp)-v(inn))-(v(sp)-v(sn))') from=0.05n to=2n
.meas tran kb_d_min_v min par('(v(inp)-v(inn))-(v(sp)-v(sn))') from=0.05n to=2n
.meas tran dec_v find par('v(outp)-v(outn)') at=0.95n
.end
