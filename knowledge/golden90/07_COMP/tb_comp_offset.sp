* comp_offset: systematic input offset by Vid sweep (decision sign vs Vid), resolution = sweep step (0.01 mV)
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7 accurate=1 reltol=1e-5 vntol=1n
.temp 25
.param vdd_v=1.2 vcm=0.7 vid=0
vdd vdd 0 'vdd_v'
vss vss 0 0
vclk clk 0 pulse(0 'vdd_v' 0.1n 20p 20p 0.98n 2n)
vinp inp 0 'vcm+vid/2'
vinn inn 0 'vcm-vid/2'
xdut inp inn clk outp outn vdd vss comp
* decision (+1.2 V => outp high => inp > inn) latched after the evaluation edge
.tran 1p 1.2n sweep vid -1m 1m 10u
.meas tran dec_v find par('v(outp)-v(outn)') at=0.95n
.end
