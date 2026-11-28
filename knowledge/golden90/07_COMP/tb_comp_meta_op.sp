* comp_meta_op: DC operating point of the regeneration (metastable) state: clk high, Vid = 0.
* Used only by book_check.py for tau = C/Gm (Sedra 18.4.2, eq. 18.35). The DC solver returns the symmetric (unstable) equilibrium.
* EXPECT_SAT: none
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.option post=2 measdgt=7
.temp 25
.param vdd_v=1.2 vcm=0.7
vdd vdd 0 'vdd_v'
vss vss 0 0
vclk clk 0 'vdd_v'
vinp inp 0 'vcm'
vinn inn 0 'vcm'
xdut inp inn clk outp outn vdd vss comp
.op
.end
