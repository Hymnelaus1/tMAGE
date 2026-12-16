* cardgen vcm sweep bias_vbias_1050
.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/knowledge/golden90/01_DA/dut.inc'
vcg_p vdd 0 1.2
vcg_n vss 0 0.0
vcg_b_vbias vbias 0 1.05
vcg_sw vinp 0 0.6
vcg_ref cg_ref 0 0.6
ecg_fb vinn 0 vout cg_ref 1e4 max=1.5 min=-0.3
xdut vbias vdd vinn vinp vout vss diffamp_basic
ccg_l vout 0 1e-12
.dc vcg_sw 0 1.2 0.05
.print dc lx3(xdut.m2) lv10(xdut.m2) lx2(xdut.m2) lv9(xdut.m2) lx4(xdut.m2) lx3(xdut.m6) lv10(xdut.m6) lx2(xdut.m6)
.print dc lv9(xdut.m6) lx4(xdut.m6) lx3(xdut.m0) lv10(xdut.m0) lx2(xdut.m0) lv9(xdut.m0) lx4(xdut.m0) lx3(xdut.m4)
.print dc lv10(xdut.m4) lx2(xdut.m4) lv9(xdut.m4) lx4(xdut.m4) lx3(xdut.m5) lv10(xdut.m5) lx2(xdut.m5) lv9(xdut.m5)
.print dc lx4(xdut.m5)
.end
